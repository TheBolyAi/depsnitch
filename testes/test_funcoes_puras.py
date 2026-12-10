"""Funcoes puras que ja existem, testadas como ESTAO HOJE.

Onde o comportamento atual esta errado, o teste congela o errado e cita o achado (`CONHECIDO:`). A
onda que corrige muda o teste de proposito, e a diferenca aparece no diff do teste.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from depsnitch import ferramentas as F
from depsnitch import nucleo as N
from depsnitch.nucleo import Saida, Severidade
from depsnitch.relatorio import _duracao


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
    monkeypatch.setenv("DEPSNITCH_GIT_TOKEN", "FAKE-token-0001")
    assert N._mascarar("falhou em https://oauth2:FAKE-token-0001@host/x.git") == "falhou em https://oauth2:***@host/x.git"  # gitleaks:allow (valor falso de teste)


def test_mascarar_sem_token(monkeypatch):
    monkeypatch.delenv("DEPSNITCH_GIT_TOKEN", raising=False)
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


# ------------------------------------------------------------------ sast com o opengrep (ADR-0063); C# recusado (ADR-0015)
def _opengrep(monkeypatch, tmp_path, regras, dados: dict, codigo: int = 0):
    import json
    chamou = []
    monkeypatch.setattr(F.opengrep, "obter", lambda: (Path("opengrep"), ""))

    def fake(cmd, cwd=None, timeout=0, **k):
        chamou.append((cmd, cwd))
        return Saida(codigo, json.dumps(dados) if dados is not None else "", "", 1.0)
    monkeypatch.setattr(F, "rodar", fake)
    r = F.sast(tmp_path, {"sast": {"caminho": "web/src", "regras": regras}})
    return r, chamou


@pytest.mark.parametrize("regras", [["p/csharp"], ["p/typescript", "p/CSharp"], ["r/csharp.lang.security"]])
def test_sast_recusa_regra_de_csharp_sem_rodar(monkeypatch, tmp_path, regras):
    r, chamou = _opengrep(monkeypatch, tmp_path, regras, {})
    assert r.estado.value == "falhou"
    assert "ADR-0015" in r.mensagem and "sast-dotnet" in r.mensagem
    assert chamou == []  # nem chama o programa


def test_sast_roda_o_opengrep_com_as_regras_do_depsnitch_e_seguindo_o_dado_entre_funcoes(monkeypatch, tmp_path):
    r, chamou = _opengrep(monkeypatch, tmp_path, [], {"paths": {"scanned": ["web/src/App.tsx"]}, "results": [], "errors": []})
    (cmd, cwd), = chamou
    assert cmd[:2] == ["opengrep", "scan"] and "--taint-intrafile" in cmd and cwd == tmp_path
    assert cmd[cmd.index("--config") + 1] == str(F.opengrep.REGRAS)
    # AB#85: caminho absoluto, senao o Opengrep segue menos o dado de uma funcao para outra
    assert cmd[-1] == str((tmp_path / "web/src").resolve())
    assert r.estado.value == "ok" and r.ferramenta == "opengrep"


def test_pacote_do_registro_do_semgrep_vira_nota_e_regra_do_repositorio_entra(monkeypatch, tmp_path):
    (tmp_path / "regras").mkdir()
    (tmp_path / "regras" / "loja.yml").write_text("rules: []", encoding="utf-8")
    r, chamou = _opengrep(monkeypatch, tmp_path, ["p/typescript", "p/react", "regras/loja.yml"],
                          {"paths": {"scanned": ["web/src/App.tsx"]}, "results": [], "errors": []})
    (cmd, _), = chamou
    assert cmd.count("--config") == 2 and str((tmp_path / "regras" / "loja.yml").resolve()) in cmd
    assert "p/typescript, p/react no perfil e do registro do semgrep" in r.mensagem and r.estado.value == "ok"


@pytest.mark.parametrize("regra, trecho", [("../fora.yml", "fora do repositorio"), ("regras/nao-existe.yml", "nao existe")])
def test_regra_fora_do_repositorio_ou_que_nao_existe_falha_sem_rodar(monkeypatch, tmp_path, regra, trecho):
    r, chamou = _opengrep(monkeypatch, tmp_path, [regra], {})
    assert r.estado.value == "falhou" and trecho in r.mensagem and chamou == []


def test_sem_o_opengrep_a_etapa_fica_indisponivel_com_o_motivo(monkeypatch, tmp_path):
    monkeypatch.setattr(F.opengrep, "obter", lambda: (None, "nao deu para baixar o opengrep 2.1.0 (sem rede)"))
    r = F.sast(tmp_path, {"sast": {"caminho": "web/src"}})
    assert r.estado.value == "indisponivel" and "sem rede" in r.mensagem


def test_regra_que_nao_carrega_falha_em_vez_de_zero(monkeypatch, tmp_path):
    dados = {"paths": {"scanned": ["web/src/App.tsx"]}, "results": [],
             "errors": [{"type": "Rule parse error", "message": "Invalid pattern"}]}
    r, _ = _opengrep(monkeypatch, tmp_path, [], dados)
    assert r.estado.value == "falhou" and "nao carregou" in r.mensagem


def test_o_mesmo_achado_por_dois_caminhos_vira_um_e_o_caminho_sai_com_barra(monkeypatch, tmp_path):
    achado = {"check_id": "depsnitch.security.injecao-de-sql", "path": "web\\src\\api.ts", "start": {"line": 3},
              "extra": {"severity": "ERROR", "message": "SQL"}}
    dados = {"paths": {"scanned": ["web/src/api.ts"]}, "errors": [], "results": [achado, dict(achado)]}
    r, _ = _opengrep(monkeypatch, tmp_path, [], dados)
    assert [(a.arquivo, a.linha, a.severidade) for a in r.achados] == [("web/src/api.ts", 3, Severidade.ALTA)]


def test_o_id_da_regra_sai_sem_o_caminho_da_pasta_de_regras(monkeypatch, tmp_path):
    """O opengrep poe o caminho da pasta de regras na frente do id: e caminho da maquina, e nao pode sair."""
    (tmp_path / "regras").mkdir()
    (tmp_path / "regras" / "loja.yml").write_text("rules:\n  - id: loja.sem-console\n", encoding="utf-8")
    dados = {"paths": {"scanned": ["web/src/api.ts"]}, "errors": [], "results": [
        {"check_id": "Usuarios.fulano.depsnitch.regras_sast.depsnitch.security.injecao-de-sql", "path": "web/src/api.ts",
         "start": {"line": 3}, "extra": {"severity": "ERROR", "message": "SQL"}},
        {"check_id": "tmp.clone.regras.loja.sem-console", "path": "web/src/api.ts", "start": {"line": 9},
         "extra": {"severity": "WARNING", "message": "console"}}]}
    r, _ = _opengrep(monkeypatch, tmp_path, ["regras"], dados)
    assert [a.regra for a in r.achados] == ["depsnitch.security.injecao-de-sql", "loja.sem-console"]


def test_a_resposta_guardada_na_pasta_da_corrida_tambem_sai_sem_o_caminho(monkeypatch, tmp_path):
    from depsnitch import brutos
    brutos.recolher()
    regras = str(F.opengrep.REGRAS)
    dados = {"paths": {"scanned": ["web/src/api.ts"]}, "errors": [], "results": [
        {"check_id": "Usuarios.fulano.depsnitch.regras_sast.depsnitch.security.injecao-de-sql", "path": "web/src/api.ts",
         "start": {"line": 3}, "extra": {"severity": "ERROR", "message": f"veja {regras}"}}]}
    _opengrep(monkeypatch, tmp_path, [], dados)
    guardado, = [b for b in brutos.recolher() if b.nome == "opengrep.json"]
    assert "Usuarios" not in guardado.texto and regras not in guardado.texto
    assert '"check_id": "depsnitch.security.injecao-de-sql"' in guardado.texto


def test_sast_parsing_em_cs_falha_e_mantem_achados(monkeypatch, tmp_path):
    dados = {
        "paths": {"scanned": ["web/src/App.tsx", "web/src/A.cs", "web/src/B.cs"]},
        # os dois formatos de `type` medidos em 13/11; o mesmo arquivo duas vezes conta uma
        "errors": [{"type": "PartialParsing", "path": "web/src/A.cs"},
                   {"type": ["PartialParsing", []], "path": "web/src/B.cs"},
                   {"type": "Syntax error", "path": "web/src/B.cs"}],
        "results": [{"check_id": "x.y.regular-expression-dos", "path": "web/src/App.tsx",
                     "start": {"line": 3}, "extra": {"severity": "WARNING", "message": "ReDoS"}}],
    }
    r, _ = _opengrep(monkeypatch, tmp_path, [], dados)
    assert r.estado.value == "falhou"
    assert r.mensagem.startswith("2 arquivo(s) .cs lido(s) so em parte")
    assert [a.arquivo for a in r.achados] == ["web/src/App.tsx"]


def test_sast_parsing_so_no_front_continua_ok(monkeypatch, tmp_path):
    dados = {"paths": {"scanned": ["web/src/App.tsx"]},
             "errors": [{"type": "PartialParsing", "path": "web/src/App.tsx"}], "results": []}
    r, _ = _opengrep(monkeypatch, tmp_path, [], dados)
    assert r.estado.value == "ok"
    assert r.mensagem == "1 arquivos lidos · ⚠️ 1 com erro de parsing (achado ausente pode ser cegueira, nao limpeza)"


# ------------------------------------------------------------------ prova de leitura do osv-scanner (Onda 1, MOD-001)
# Saidas medidas em 24/11/2026 na imagem pinada (v1.9.1); a tabela esta em golden/CONHECIDOS.md.
_OSV_LEU_1 = "Scanning dir /alvo\nScanned /alvo/web/package-lock.json file and found 1 package\n"
_OSV_COM_VULN = {"results": [{"source": {"path": "/alvo/web/package-lock.json"}, "packages": [
    {"package": {"name": "lodash", "version": "4.17.15"}, "vulnerabilities": [{"id": "GHSA-x"}, {"id": "GHSA-y"}]}]}]}


@pytest.mark.parametrize("codigo, err, dados, esperado", [
    (0, _OSV_LEU_1, {"results": []}, ""),
    (1, _OSV_LEU_1, _OSV_COM_VULN, ""),
    # SBOM tambem e fonte, e o caminho pode ter espaco
    (0, "Scanned /alvo/meu app/bom.json as CycloneDX SBOM and found 3 packages\n", {"results": []}, ""),
    # F2: imagem que nao sobe. stdout vazio, o json nao existe
    (125, "docker: Error response from daemon: not found.", None, "sem prova de leitura: a saida do osv-scanner nao e JSON (rc=125)"),
    # F4b: sem rede. Ele le o lockfile e morre na consulta, sem JSON
    (129, _OSV_LEU_1 + "API query failed: osv.dev query failed", None, "sem prova de leitura: a saida do osv-scanner nao e JSON (rc=129). API query failed"),
    # JSON valido sem nenhuma linha "Scanned": nao ha prova de que algum arquivo foi lido
    (0, "Scanning dir /alvo\n", {"results": []}, "sem prova de leitura: nenhum 'Scanned"),
    # codigo e JSON precisam contar a mesma historia
    (0, _OSV_LEU_1, _OSV_COM_VULN, "saida incoerente do osv-scanner: rc=0 com 2 vulnerabilidade(s)"),
    (1, _OSV_LEU_1, {"results": []}, "saida incoerente do osv-scanner: rc=1 com 0 vulnerabilidade(s)"),
    (0, _OSV_LEU_1, {"outra": "coisa"}, "sem prova de leitura: a saida do osv-scanner nao e JSON"),
])
def test_prova_osv(codigo, err, dados, esperado):
    obtido = F.prova_osv(codigo, err, dados)
    assert obtido.startswith(esperado) if esperado else obtido == ""


_OSV_GIT_SEM_LOCKFILE = "Scanning dir /alvo\nScanning /alvo/ at commit 5168309db8c06855c468e3bd78c3c969a7660096\n"


def test_osv_sem_fontes_pasta_sem_git():
    assert F.osv_sem_fontes(128, "Scanning dir /alvo\nNo package sources found, --help for usage information.")
    assert not F.osv_sem_fontes(128, "outro erro qualquer")
    assert not F.osv_sem_fontes(0, "No package sources found")


def test_osv_sem_fontes_repositorio_git():
    # medido em 24/11 (e visto no piloto): rc 0 e JSON vazio, sem nenhuma linha "Scanned"
    assert F.osv_sem_fontes(0, _OSV_GIT_SEM_LOCKFILE, {"results": []})
    assert not F.osv_sem_fontes(0, _OSV_LEU_1, {"results": []})          # leu um lockfile limpo: e "ok"
    assert not F.osv_sem_fontes(0, _OSV_GIT_SEM_LOCKFILE, None)          # sem JSON e falha, nao "pulada"
    assert not F.osv_sem_fontes(0, "", {"results": []})                  # sem sinal de que rodou
    assert not F.osv_sem_fontes(1, _OSV_GIT_SEM_LOCKFILE, {"results": []})


def _osv(monkeypatch, tmp_path, codigo: int, out: str, err: str):
    monkeypatch.setattr(F, "docker_disponivel", lambda: (True, "27"))
    monkeypatch.setattr(F, "rodar_container", lambda *a, **k: Saida(codigo, out, err, 1.0))
    return F.dependencias_osv(tmp_path, {})


def test_osv_sem_lockfile_e_pulada_nunca_ok(monkeypatch, tmp_path):
    # repositorio so .NET sem packages.lock.json: o osv nao leu nada, e "ok, 0" pareceria aprovacao
    r = _osv(monkeypatch, tmp_path, 128, "", "Scanning dir /alvo\nNo package sources found, --help for usage information.\n")
    assert r.estado.value == "pulada"
    assert "dependencias-dotnet" in r.mensagem and not r.achados


def test_osv_em_repositorio_dotnet_sem_lockfile_e_pulada(monkeypatch, tmp_path):
    r = _osv(monkeypatch, tmp_path, 0, '{"results": []}', _OSV_GIT_SEM_LOCKFILE)
    assert r.estado.value == "pulada" and "packages.lock.json" in r.mensagem


def test_osv_que_leu_diz_o_que_leu(monkeypatch, tmp_path):
    import json
    r = _osv(monkeypatch, tmp_path, 1, json.dumps(_OSV_COM_VULN), _OSV_LEU_1)
    assert r.estado.value == "ok"
    assert r.mensagem == "1 arquivo(s) de dependencia lido(s): web/package-lock.json"
    assert len(r.achados) == 2


def test_osv_sem_rede_falha_em_vez_de_zero(monkeypatch, tmp_path):
    r = _osv(monkeypatch, tmp_path, 129, "", _OSV_LEU_1 + "API query failed: osv.dev query failed\n")
    assert r.estado.value == "falhou" and r.mensagem.startswith("sem prova de leitura")


# ------------------------------------------------------------------ prova de leitura do dotnet list (Onda 1, MOD-001)
_LIST_EN = ("Project `Fx` has the following vulnerable packages\n   [net10.0]: \n"
            "   Top-level Package      Requested   Resolved   Severity   Advisory URL\n"
            "   > Newtonsoft.Json      12.0.1      12.0.1     High       https://github.com/advisories/GHSA-5crp-9r3c-p9vr\n")
_LIST_PT = "O projeto `Fx` tem os pacotes vulneráveis a seguir\n"
_LIST_LIMPO = "The given project `Fx` has no vulnerable packages given the current sources.\n"


@pytest.mark.parametrize("codigo, out, err, esperado", [
    (0, _LIST_EN, "", ""),
    (0, _LIST_PT, "", ""),
    (0, _LIST_LIMPO, "", ""),
    (0, "The following sources were used:\n   https://api.nuget.org/v3/index.json\n", "", "sem prova de leitura"),
    (1, "", "error: Unable to read a package reference from the project", "dotnet list falhou (rc=1): error: Unable to read"),
    (1, "MSBUILD : error MSB1009: Project file does not exist.", "", "dotnet list falhou (rc=1): MSBUILD : error MSB1009"),
    (1, "", "", "dotnet list falhou (rc=1)"),
])
def test_prova_dotnet_list(codigo, out, err, esperado):
    obtido = F.prova_dotnet_list(codigo, out, err)
    assert obtido.startswith(esperado) if esperado else obtido == ""


@pytest.mark.parametrize("linha, esperado", [
    ("   > Newtonsoft.Json      12.0.1      12.0.1     High       https://github.com/advisories/GHSA-x", Severidade.ALTA),
    ("   > Pacote.Critico       1.0.0       1.0.0      Critical   https://github.com/advisories/GHSA-x", Severidade.CRITICA),
    ("   > Pacote.Moderado      1.0.0       1.0.0      Moderate   https://github.com/advisories/GHSA-x", Severidade.MEDIA),
    # transitivo: sem a coluna "Requested"
    ("   > Pacote.Transitivo    1.0.0       Low        https://github.com/advisories/GHSA-x", Severidade.BAIXA),
    # palavra desconhecida ou linha sem URL: fica ALTA, porque subestimar e pior
    ("   > Pacote.Novo          1.0.0       1.0.0      Severa     https://github.com/advisories/GHSA-x", Severidade.ALTA),
    ("   > Pacote.SemUrl        1.0.0       1.0.0", Severidade.ALTA),
])
def test_sev_dotnet_list(linha, esperado):
    assert F._sev_dotnet_list(linha) is esperado


def _dotnet_list(monkeypatch, tmp_path, codigo: int, out: str, err: str = ""):
    (tmp_path / "Fx.sln").write_text("", encoding="utf-8")
    monkeypatch.setattr(F, "tem_executavel", lambda nome: True)
    respostas = iter([Saida(0, "", "", 1.0), Saida(codigo, out, err, 1.0)])  # restore, depois list
    monkeypatch.setattr(F, "rodar", lambda *a, **k: next(respostas))
    return F.dependencias_dotnet(tmp_path, {"dotnet": {"solution": "Fx.sln"}})


def test_dotnet_list_que_falha_nao_sai_ok(monkeypatch, tmp_path):
    # antes o codigo era ignorado: comando que falhava saia "executou, 0 achados"
    r = _dotnet_list(monkeypatch, tmp_path, 1, "", "error: Unable to read a package reference")
    assert r.estado.value == "falhou" and not r.achados


def test_dotnet_list_com_prova_diz_os_projetos(monkeypatch, tmp_path):
    r = _dotnet_list(monkeypatch, tmp_path, 0, _LIST_EN + _LIST_LIMPO.replace("Fx", "Fx.Testes"))
    assert r.estado.value == "ok"
    assert r.mensagem == "2 projeto(s) conferido(s): Fx, Fx.Testes"
    assert [a.severidade for a in r.achados] == [Severidade.ALTA]


# ------------------------------------------------------------------ prova de leitura do opengrep (Onda 1, MOD-001)
_SG_OK = {"version": "2.1.0", "results": [], "errors": [], "paths": {"scanned": ["web/src/App.tsx"]}}


@pytest.mark.parametrize("codigo, err, dados, esperado", [
    (0, "", _SG_OK, ""),
    (1, "", _SG_OK, ""),                                   # com --error, 1 e "achou"
    (0, "", {"paths": {"scanned": []}}, ""),               # lista vazia nao e falta de prova: quem chama pula
    # opcao que o programa nao conhece: rc 2 e stdout vazio
    (2, "opengrep scan: unknown option --metrics", None,
     "sem prova de leitura: a saida do opengrep nao e JSON com paths.scanned (rc=2)"),
    (0, "", {"results": []}, "sem prova de leitura"),      # JSON sem paths.scanned
    (0, "", {"paths": {"scanned": None}}, "sem prova de leitura"),
    (2, "Fatal error", _SG_OK, "opengrep saiu com rc=2 apesar do JSON. Fatal error"),
])
def test_prova_opengrep(codigo, err, dados, esperado):
    obtido = F.prova_opengrep(codigo, err, dados)
    assert obtido.startswith(esperado) if esperado else obtido == ""


def test_sast_que_nao_abre_arquivo_e_pulado_nunca_ok(monkeypatch, tmp_path):
    # repositorio sem front com a etapa ligada: "0 achados" ali e cegueira
    r, _ = _opengrep(monkeypatch, tmp_path, [], {"paths": {"scanned": []}, "results": [], "errors": []})
    assert r.estado.value == "pulada"
    assert "web/src" in r.mensagem and "TypeScript" in r.mensagem


def test_sast_sem_json_falha_em_vez_de_zero(monkeypatch, tmp_path):
    r, _ = _opengrep(monkeypatch, tmp_path, [], None, codigo=2)
    assert r.estado.value == "falhou" and r.mensagem.startswith("sem prova de leitura")


# ------------------------------------------------------------------ ambiente dos processos filhos (Onda 1, SEG-002)
def test_ambiente_dos_filhos_so_passa_o_que_esta_na_lista():
    base = {"Path": "x", "USERPROFILE": "u", "DOTNET_ROOT": "d", "NUGET_PACKAGES": "n",
            "ProgramFiles(x86)": "p", "DEPSNITCH_GIT_TOKEN": "FAKE-token-0001", "AZURE_CLIENT_SECRET": "FAKE",
            "AWS_SECRET_ACCESS_KEY": "FAKE", "GITLAB_TOKEN": "FAKE"}
    assert sorted(N.ambiente_dos_filhos(base)) == ["DOTNET_ROOT", "NUGET_PACKAGES", "Path", "ProgramFiles(x86)", "USERPROFILE"]


def test_perfil_pode_permitir_variavel_mas_nunca_depsnitch(monkeypatch):
    monkeypatch.setattr(N, "_ambiente_extra", set())
    N.permitir_no_ambiente(["minha_variavel", "DEPSNITCH_GIT_TOKEN"])
    base = {"MINHA_VARIAVEL": "1", "DEPSNITCH_GIT_TOKEN": "FAKE-token-0001", "OUTRA": "2"}
    assert N.ambiente_dos_filhos(base) == {"MINHA_VARIAVEL": "1"}


def test_rodar_nao_entrega_o_token_ao_processo_filho(monkeypatch):
    import sys
    monkeypatch.setenv("DEPSNITCH_GIT_TOKEN", "FAKE-token-0001")
    s = N.rodar([sys.executable, "-c", "import os; print(len(os.environ.get('DEPSNITCH_GIT_TOKEN', '')))"])
    assert s.out.strip() == "0"


# ------------------------------------------------------------------ token fora da URL (Onda 1, SEG-001 d)
def test_clone_sem_token_nao_configura_credencial(monkeypatch):
    monkeypatch.delenv("DEPSNITCH_GIT_TOKEN", raising=False)
    env = N._ambiente_do_clone("https://git.exemplo.invalid/grupo/repo.git")
    assert env["GIT_TERMINAL_PROMPT"] == "0" and "GIT_CONFIG_COUNT" not in env


def test_clone_com_token_manda_cabecalho_so_para_o_servidor_do_repositorio(monkeypatch):
    monkeypatch.setenv("DEPSNITCH_GIT_TOKEN", "FAKE-token-0001")
    env = N._ambiente_do_clone("https://git.exemplo.invalid:8443/grupo/repo.git")
    assert env["GIT_CONFIG_KEY_0"] == "http.https://git.exemplo.invalid:8443/.extraHeader"
    assert env["GIT_CONFIG_VALUE_0"] == "Authorization: Basic " + N._basic("FAKE-token-0001")
    assert (env["GIT_CONFIG_KEY_1"], env["GIT_CONFIG_VALUE_1"]) == ("credential.helper", "")
    assert "DEPSNITCH_GIT_TOKEN" not in env  # o git recebe o cabecalho, nao a variavel


@pytest.mark.parametrize("url", ["D:/repos/produto", "/srv/repos/produto", "http://git.exemplo.invalid/x.git"])
def test_clone_local_ou_sem_tls_nunca_recebe_o_token(monkeypatch, url):
    monkeypatch.setenv("DEPSNITCH_GIT_TOKEN", "FAKE-token-0001")
    assert "GIT_CONFIG_COUNT" not in N._ambiente_do_clone(url)


def test_mascarar_tambem_a_forma_do_cabecalho(monkeypatch):
    monkeypatch.setenv("DEPSNITCH_GIT_TOKEN", "FAKE-token-0001")
    assert N._mascarar("header: Basic " + N._basic("FAKE-token-0001")) == "header: Basic ***"


# ------------------------------------------------------------------ apagar o clone de verdade (Onda 1, SEG-001 a)
def test_apagar_arvore_remove_arquivo_somente_leitura(tmp_path):
    import os
    import stat
    pasta = tmp_path / "clone" / ".git" / "objects"
    pasta.mkdir(parents=True)
    objeto = pasta / "pack.idx"
    objeto.write_bytes(b"x")
    os.chmod(objeto, stat.S_IREAD)  # como os objetos do git no Windows
    assert N.apagar_arvore(tmp_path / "clone") is True
    assert not (tmp_path / "clone").exists()


def test_apagar_arvore_de_pasta_que_nao_existe_e_sucesso(tmp_path):
    assert N.apagar_arvore(tmp_path / "nao-existe") is True


# --------------------------------------------------------------------------- docker_disponivel
@pytest.mark.parametrize("codigo, out, esperado", [
    (0, "27.4.0\n", (True, "27.4.0")),
    # CLI 27.4.0 com o daemon parado: codigo 0, saida vazia, erro no stderr
    (0, "\n", (False, "daemon do Docker nao respondeu (Docker Desktop fechado?)")),
    (0, "", (False, "daemon do Docker nao respondeu (Docker Desktop fechado?)")),
    (1, "", (False, "daemon do Docker nao respondeu (Docker Desktop fechado?)")),
])
def test_docker_so_esta_disponivel_se_o_daemon_disser_a_versao(monkeypatch, codigo, out, esperado):
    from depsnitch import nucleo
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(nucleo, "rodar", lambda cmd, **k: nucleo.Saida(codigo, out, "error during connect", 0.1))
    assert nucleo.docker_disponivel() == esperado


def test_docker_fora_do_path_nao_esta_disponivel(monkeypatch):
    from depsnitch import nucleo
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: False)
    assert nucleo.docker_disponivel() == (False, "docker nao esta no PATH")


# ------------------------------------------------------------------ AB#10979: so quem roda libera variavel
def test_o_depsnitch_yml_do_produto_nao_libera_variavel_para_o_build():
    from depsnitch import configuracao as Cfg
    with pytest.raises(Cfg.ErroDeConfiguracao, match="a chave ambiente nao vale no .depsnitch.yml"):
        Cfg.ler("dotnet:\n  solution: Loja.sln\nambiente:\n  permitir: [AWS_SECRET_ACCESS_KEY]\n", frozenset(Cfg.ETAPAS_PADRAO))


def test_quem_roda_libera_pela_linha_de_comando_e_o_perfil_so_vale_na_forma_antiga():
    from depsnitch import __main__ as Mn
    assert Mn.variaveis_pedidas(["minha_var", "OUTRA,terceira", "MINHA_VAR"], None) == ["MINHA_VAR", "OUTRA", "TERCEIRA"]
    assert Mn.variaveis_pedidas(None, ["DO_PERFIL", "depsnitch_git_token"]) == ["DO_PERFIL"]
    assert Mn.variaveis_pedidas(["DEPSNITCH_GIT_TOKEN", " "], None) == []


def test_perfil_pode_ser_o_caminho_de_um_arquivo_fora_do_depsnitch(tmp_path):
    from depsnitch import __main__ as Mn
    arq = tmp_path / "perfis internos" / "Loja.yml"
    arq.parent.mkdir()
    arq.write_text("nome: Loja\nrepo:\n  url: https://git.exemplo.invalid/loja.git\netapas: [segredos]\n", encoding="utf-8")
    assert Mn.caminho_do_perfil(str(arq)) == arq and Mn.carregar_perfil(str(arq))["nome"] == "Loja"
    assert Mn.rotulo_do_perfil(str(arq)) == "Loja" and Mn.rotulo_do_perfil("loja") == "loja"
    assert Mn.caminho_do_perfil("loja") == Mn.RAIZ / "perfis" / "loja.yml"



def test_os_caminhos_do_opengrep_voltam_relativos_ao_repositorio(tmp_path):
    """AB#85: o depsnitch passa o caminho absoluto ao Opengrep; relatorio e brutos nao levam a pasta da maquina."""
    raiz = str(tmp_path.resolve())
    dados = {
        "results": [{"path": raiz + r"\web\src\a.tsx"}, {"path": raiz + "/web/src/b.tsx"}],
        "errors": [{"path": raiz + r"\web\src\c.tsx", "message": "x"}],
        "paths": {"scanned": [raiz + r"\web\src\a.tsx"], "skipped": [{"path": raiz + "/web/dist/x.js", "reason": "y"}]},
    }
    F.caminhos_relativos_do_opengrep(dados, tmp_path)
    assert [r["path"] for r in dados["results"]] == ["web/src/a.tsx", "web/src/b.tsx"]
    assert dados["errors"][0]["path"] == "web/src/c.tsx"
    assert dados["paths"]["scanned"] == ["web/src/a.tsx"]
    assert dados["paths"]["skipped"][0]["path"] == "web/dist/x.js"
    bruto = F.bruto_do_opengrep("", {"results": [], "errors": [{"message": f"falhou em {raiz}/web/z.ts"}]}, [], tmp_path)
    assert raiz not in bruto and "<repositorio>/web/z.ts" in bruto
