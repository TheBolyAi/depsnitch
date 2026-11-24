"""Funcoes puras que ja existem, testadas como ESTAO HOJE.

Onde o comportamento atual esta errado, o teste congela o errado e cita o achado (`CONHECIDO:`). A
onda que corrige muda o teste de proposito, e a diferenca aparece no diff do teste.
"""
from __future__ import annotations

import pytest

from prumo import ferramentas as F
from prumo import nucleo as N
from prumo.nucleo import Saida, Severidade
from prumo.relatorio import _duracao


# ------------------------------------------------------------------ _sev_osv
@pytest.mark.parametrize("v, esperado", [
    ({"database_specific": {"severity": "CRITICAL"}}, Severidade.CRITICA),
    ({"database_specific": {"severity": "HIGH"}}, Severidade.ALTA),
    ({"database_specific": {"severity": "MODERATE"}}, Severidade.MEDIA),
    ({"database_specific": {"severity": "LOW"}}, Severidade.BAIXA),
    ({}, Severidade.MEDIA),  # sem severidade: MEDIA de proposito (docstring)
    # CONHECIDO: o vetor CVSS nunca e um dos rotulos do mapa, entao todo CVSS vira MEDIA
    ({"severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}]}, Severidade.MEDIA),
])
def test_sev_osv(v, esperado):
    assert F._sev_osv(v) is esperado


# ------------------------------------------------------------------ _sev_ca
@pytest.mark.parametrize("regra, esperado", [
    ("CA5351", Severidade.ALTA),   # MD5: a fixture planta este
    ("CA5394", Severidade.ALTA),   # toda CA5xxx e alta
    ("CA2100", Severidade.ALTA),
    ("CA1031", Severidade.MEDIA),
    ("CA2000", Severidade.MEDIA),
    ("CA1848", Severidade.BAIXA),  # estilo e microperformance
    ("CA2007", Severidade.BAIXA),
])
def test_sev_ca(regra, esperado):
    assert F._sev_ca(regra) is esperado


# ------------------------------------------------------------------ licencas
@pytest.mark.parametrize("componente, esperado", [
    ({"licenses": [{"license": {"id": "MIT"}}]}, "MIT"),
    ({"licenses": [{"license": {"name": "Unknown - See URL"}}]}, "Unknown - See URL"),
    ({"licenses": [{"expression": "MIT OR Apache-2.0"}]}, "MIT OR Apache-2.0"),
    ({"licenses": []}, ""),
    ({}, ""),
    # CONHECIDO (ADR-0011): so a 1a entrada e lida
    ({"licenses": [{"license": {"id": "MIT"}}, {"license": {"id": "GPL-3.0-only"}}]}, "MIT"),
])
def test_licenca(componente, esperado):
    assert F._licenca(componente) == esperado


@pytest.mark.parametrize("rotulo, esperado", [
    ("", True),
    ("Unknown - See URL", True),
    ("MIT", False),
    ("Apache-2.0", False),
    # CONHECIDO (ADR-0011): proprietaria e conhecida e precisa de revisao, mas cai como desconhecida
    ("Proprietary", True),
])
def test_licenca_desconhecida(rotulo, esperado):
    assert F._licenca_desconhecida(rotulo) is esperado


@pytest.mark.parametrize("rotulo, esperado", [
    ("GPL-3.0-only", True),
    ("AGPL-3.0", True),
    ("MPL-2.0", True),
    ("MIT", False),
    ("Apache-2.0", False),
    # CONHECIDO (ADR-0011): lista negra por substring
    ("LGPL-2.1-only", True),          # vira ALTA; deveria ser revisao
    ("MIT OR GPL-2.0-only", True),    # falso positivo: o dev pode escolher MIT
    ("EUPL-1.2", False),              # falso negativo
    ("BUSL-1.1", False),              # falso negativo
    ("Elastic-2.0", False),           # falso negativo
])
def test_copyleft(rotulo, esperado):
    assert F._copyleft(rotulo) is esperado


# ------------------------------------------------------------------ decodificar
def test_decodificar_utf8():
    assert N.decodificar("ação".encode("utf-8")) == "ação"


def test_decodificar_cp1252():
    assert N.decodificar("ação".encode("cp1252")) == "ação"


def test_decodificar_bom_fica():
    # CONHECIDO: utf-8 vem antes de utf-8-sig na cascata, entao o BOM sobrevive como
    assert N.decodificar("ação".encode("utf-8-sig")) == "﻿ação"


# ------------------------------------------------------------------ _duracao
@pytest.mark.parametrize("s, esperado", [
    (0, "0 s"), (59.4, "59 s"),
    (59.6, "60 s"),  # CONHECIDO: arredonda para "60 s" em vez de "1 min 00 s"
    (60, "1 min 00 s"), (754, "12 min 34 s"),
])
def test_duracao(s, esperado):
    assert _duracao(s) == esperado


# ------------------------------------------------------------------ _mascarar
def test_mascarar_com_token(monkeypatch):
    monkeypatch.setenv("PRUMO_GIT_TOKEN", "FAKE-token-0001")
    assert N._mascarar("falhou em https://oauth2:FAKE-token-0001@host/x.git") == "falhou em https://oauth2:***@host/x.git"


def test_mascarar_sem_token(monkeypatch):
    monkeypatch.delenv("PRUMO_GIT_TOKEN", raising=False)
    assert N._mascarar("nada a trocar") == "nada a trocar"


# ------------------------------------------------------------------ regex do Roslyn (ferramentas.py:277)
def _roslyn(monkeypatch, tmp_path, saida: str, codigo: int = 0):
    (tmp_path / "Fx.csproj").write_text("<Project />", encoding="utf-8")
    monkeypatch.setattr(F, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(F, "rodar", lambda *a, **k: Saida(codigo, saida, "", 1.0))
    return F.sast_dotnet(tmp_path, {"dotnet": {"solution": "Fx.csproj"}})


def _compilou(tmp_path) -> str:
    # a linha que prova que o projeto compilou (ADR-0015, d3); igual em ingles e em pt-BR
    return f"  Fx -> {tmp_path}\\bin\\Debug\\net10.0\\Fx.dll"


def test_roslyn_ingles(monkeypatch, tmp_path):
    linha = f"{tmp_path}\\src\\Cripto.cs(8,25): warning CA5351: Do Not Use Broken Cryptographic Algorithms [{tmp_path}\\Fx.csproj]"
    r = _roslyn(monkeypatch, tmp_path, linha)
    assert [(a.arquivo, a.linha, a.regra, a.severidade) for a in r.achados] == [("src\\Cripto.cs", 8, "CA5351", Severidade.ALTA)]
    assert r.achados[0].titulo == "Do Not Use Broken Cryptographic Algorithms"


def test_roslyn_pt_br(monkeypatch, tmp_path):
    # medido na Fase 1 (C5): em pt-BR a mensagem traduz, mas a palavra "warning" fica em ingles
    linha = f"{tmp_path}\\src\\Cripto.cs(8,25): warning CA5351: Hash usa um algoritmo de criptografia desfeito MD5 [{tmp_path}\\Fx.csproj]"
    r = _roslyn(monkeypatch, tmp_path, linha)
    assert [(a.regra, a.titulo) for a in r.achados] == [("CA5351", "Hash usa um algoritmo de criptografia desfeito MD5")]


def test_roslyn_duplicata_por_tfm_e_erro_de_compilacao(monkeypatch, tmp_path):
    w = f"{tmp_path}\\a.cs(1,1): warning CA1848: Use LoggerMessage [{tmp_path}\\Fx.csproj]"
    erro = f"{tmp_path}\\b.cs(2,2): error CS1002: ; expected [{tmp_path}\\Fx.csproj]"
    r = _roslyn(monkeypatch, tmp_path, "\n".join([w, w, erro]), codigo=1)
    assert [a.regra for a in r.achados] == ["CA1848"]  # o CA lido antes da falha fica
    # ADR-0015, d3 (MOD-001): era CONHECIDO "ok"; build quebrado agora e falhou, com o erro sem o caminho do clone
    assert r.estado.value == "falhou"
    assert r.mensagem == "build falhou (rc=1): b.cs(2,2): error CS1002: ; expected"


def test_roslyn_com_prova_fica_ok(monkeypatch, tmp_path):
    w = f"{tmp_path}\\a.cs(1,1): warning CA1848: Use LoggerMessage [{tmp_path}\\Fx.csproj]"
    r = _roslyn(monkeypatch, tmp_path, "\n".join([w, _compilou(tmp_path)]))
    assert r.estado.value == "ok"
    assert "1 achados em 1 regras" in r.mensagem


def test_roslyn_rc0_sem_projeto_compilado_falha(monkeypatch, tmp_path):
    # rc=0 sozinho nao prova leitura: sem a linha "X -> X.dll" nenhum projeto foi analisado
    r = _roslyn(monkeypatch, tmp_path, "Build succeeded.\n    0 Warning(s)")
    assert r.estado.value == "falhou"
    assert r.mensagem.startswith("sem prova de leitura")


@pytest.mark.parametrize("codigo, out, esperado", [
    (0, "  Fx -> C:\\x\\Fx.dll", ""),
    (0, "  Fx -> C:\\x\\Fx.exe", ""),
    (0, "Compilação com êxito.", "sem prova de leitura"),
    (1, "", "build falhou (rc=1)"),
    (1, "  Fx -> C:\\x\\Fx.dll\nC:\\x\\b.cs(2,2): error CS1002: ; expected [C:\\x\\Fx.csproj]",
     "build falhou (rc=1): C:\\x\\b.cs(2,2): error CS1002: ; expected"),
])
def test_prova_roslyn(codigo, out, esperado):
    assert F.prova_roslyn(codigo, out).startswith(esperado) if esperado else F.prova_roslyn(codigo, out) == ""


# ------------------------------------------------------------------ semgrep recusa C# (ADR-0015, d2)
def _semgrep(monkeypatch, tmp_path, regras, dados: dict):
    import json
    chamou = []
    monkeypatch.setattr(F, "docker_disponivel", lambda: (True, ""))

    def fake(*a, **k):
        chamou.append(a)
        return Saida(0, json.dumps(dados), "", 1.0)
    monkeypatch.setattr(F, "rodar_container", fake)
    r = F.sast(tmp_path, {"sast": {"caminho": "web/src", "regras": regras}})
    return r, chamou


@pytest.mark.parametrize("regras", [["p/csharp"], ["p/typescript", "p/CSharp"], ["r/csharp.lang.security"]])
def test_semgrep_recusa_regra_de_csharp_sem_rodar(monkeypatch, tmp_path, regras):
    r, chamou = _semgrep(monkeypatch, tmp_path, regras, {})
    assert r.estado.value == "falhou"
    assert "ADR-0015" in r.mensagem and "sast-dotnet" in r.mensagem
    assert chamou == []  # nem sobe o conteiner


def test_semgrep_parsing_em_cs_falha_e_mantem_achados(monkeypatch, tmp_path):
    dados = {
        "paths": {"scanned": ["/alvo/web/src/App.tsx", "/alvo/web/src/A.cs", "/alvo/web/src/B.cs"]},
        # os dois formatos de `type` medidos em 13/11; o mesmo arquivo duas vezes conta uma
        "errors": [{"type": "PartialParsing", "path": "/alvo/web/src/A.cs"},
                   {"type": ["PartialParsing", []], "path": "/alvo/web/src/B.cs"},
                   {"type": "Syntax error", "path": "/alvo/web/src/B.cs"}],
        "results": [{"check_id": "x.y.regular-expression-dos", "path": "/alvo/web/src/App.tsx",
                     "start": {"line": 3}, "extra": {"severity": "WARNING", "message": "ReDoS"}}],
    }
    r, _ = _semgrep(monkeypatch, tmp_path, ["p/default"], dados)
    assert r.estado.value == "falhou"
    assert r.mensagem.startswith("2 arquivo(s) .cs lido(s) so em parte")
    assert [a.arquivo for a in r.achados] == ["web/src/App.tsx"]


def test_semgrep_parsing_so_no_front_continua_ok(monkeypatch, tmp_path):
    dados = {"paths": {"scanned": ["/alvo/web/src/App.tsx"]},
             "errors": [{"type": "PartialParsing", "path": "/alvo/web/src/App.tsx"}], "results": []}
    r, _ = _semgrep(monkeypatch, tmp_path, ["p/typescript"], dados)
    assert r.estado.value == "ok"
    assert r.mensagem == "1 arquivos lidos · ⚠️ 1 com erro de parsing (achado ausente pode ser cegueira, nao limpeza)"
