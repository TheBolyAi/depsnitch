"""Gates G1 e G2 e codigo de saida (ADR-0013). Um teste por linha da tabela do veredito.

Tabela: prumo-notas-ci-local/gates-F1-desenho.md §2.3 (linhas 1-21) e §9 (linhas 22-25).
Nada aqui usa Docker, SDK ou rede: as ferramentas sao trocadas por respostas montadas a mao, no
mesmo formato das gravacoes da Onda 0.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

from depsnitch import __main__ as M
from depsnitch import ferramentas as F
from depsnitch import gates as G
from depsnitch import relatorio as R
from depsnitch.nucleo import Achado, Estado, Resultado, Saida, Severidade

HOJE = date(2026, 11, 12)
FP = "3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3"
PERFIL = {
    "dotnet": {"solution": "App.sln", "test_projects": ["tests/App.Tests"]},
    "politica": {"modo": "portao", "regras": ["G1", "G2"]},
}
INV_DOTNET = {"tem_dotnet": True, "sln": 1, "csproj": 2}
INV_FRONT = {"tem_dotnet": False, "sln": 0, "csproj": 0}


# --------------------------------------------------------------------------- montagem
def segredos(estado=Estado.OK, n=0, msg=""):
    ach = [Achado("gitleaks", "segredos", Severidade.CRITICA, "Segredo detectado: x", regra="x") for _ in range(n)]
    return Resultado("gitleaks", "segredos", estado, 1, msg, ach)


def res_testes(*regras, estado=Estado.OK, msg=""):
    sev = {"build-quebrado": Severidade.CRITICA, "teste-vermelho": Severidade.CRITICA}
    ach = [Achado("dotnet-test", "testes", sev.get(r, Severidade.INFO), f"titulo {r}", regra=r) for r in regras]
    return Resultado("dotnet-test", "testes", estado, 1, msg, ach)


def aviso(categoria="dependencias", estado=Estado.OK):
    return Resultado("osv-scanner", categoria, estado, 1, "")


def veredito(resultados, perfil=PERFIL, inv=INV_DOTNET, ignore_txt=None, alteradas=(), hoje=HOJE):
    return G.avaliar(perfil, resultados, inv, G.ler_gitleaksignore(ignore_txt),
                     list(alteradas) if alteradas is not None else None, hoje)


def estado(v, nome):
    return next(g.estado for g in v.gates if g.nome == nome)


VERDE = ("build-ok", "teste-verde")


# --------------------------------------------------------------------------- tabela, linhas 1-21
def test_01_tudo_ok():
    v = veredito([segredos(), res_testes(*VERDE)])
    assert (estado(v, "G1"), estado(v, "G2"), v.codigo) == (G.PASSOU, G.PASSOU, 0)
    assert v.frase == "PODE MERGEAR"


def test_02_aviso_incompleto_nao_bloqueia():
    v = veredito([segredos(), res_testes(*VERDE), aviso(estado=Estado.FALHOU)])
    assert (estado(v, "G1"), estado(v, "G2"), v.codigo) == (G.PASSOU, G.PASSOU, 2)
    assert v.incompletas == ["osv-scanner (falhou)"]


def test_03_teste_vermelho_reprova():
    v = veredito([segredos(), res_testes("build-ok", "teste-vermelho")])
    assert (estado(v, "G1"), v.codigo) == (G.REPROVADO, 1)


def test_04_build_quebrado_reprova():
    v = veredito([segredos(), res_testes("build-quebrado", estado=Estado.FALHOU)])
    assert (estado(v, "G1"), v.codigo) == (G.REPROVADO, 1)


def test_05_segredo_reprova():
    v = veredito([segredos(n=2), res_testes(*VERDE)])
    assert (estado(v, "G2"), v.codigo) == (G.REPROVADO, 1)


def test_06_gitleaks_indisponivel_nao_passa():
    v = veredito([segredos(Estado.INDISPONIVEL, msg="daemon do Docker nao respondeu"), res_testes(*VERDE)])
    assert (estado(v, "G2"), v.codigo) == (G.NAO_EXECUTADO, 4)


def test_07_gitleaks_sem_prova_nao_passa(monkeypatch, tmp_path):
    """Imagem inexistente: o docker sai 125 e nao ha "commits scanned" (golden fx-falhas, F1)."""
    monkeypatch.setattr(F, "docker_disponivel", lambda: (True, "27.4.0"))
    monkeypatch.setattr(F, "rodar_container", lambda *a, **k: Saida(125, "", "Unable to find image", 1.0))
    r = F.segredos(tmp_path, {})
    assert r.estado is Estado.FALHOU and "sem prova de leitura" in r.mensagem
    v = veredito([r, res_testes(*VERDE)])
    assert (estado(v, "G2"), v.codigo) == (G.NAO_EXECUTADO, 4)


def test_08_testes_timeout_nao_executado(alvo_dotnet, rodar_falso):
    rodar_falso(build=Saida(-1, "", "timeout apos 2700s", 2700, expirou=True))
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    assert r.estado is Estado.TIMEOUT and r.achados[0].regra == "build-nao-executou"
    assert veredito([segredos(), r]).codigo == 4
    # e o timeout do proprio dotnet test tambem
    rodar_falso(teste=Saida(-1, "", "timeout apos 3600s", 3600, expirou=True))
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    assert estado(veredito([segredos(), r]), "G1") == G.NAO_EXECUTADO


def test_09_restore_sem_rede_nao_e_build_quebrado(alvo_dotnet, rodar_falso):
    saida = "x.csproj : error NU1301: Unable to load the service index for source https://api.nuget.org/v3/index.json."
    rodar_falso(build=Saida(1, saida, "", 5))
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    assert r.achados[0].regra == "build-nao-executou"
    v = veredito([segredos(), r])
    assert (estado(v, "G1"), v.codigo) == (G.NAO_EXECUTADO, 4)


def test_10_testhost_nao_sobe(alvo_dotnet, rodar_falso):
    rodar_falso(teste=Saida(1, "", "You must install or update .NET to run this application.", 2), trx=None)
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    assert any(a.regra == "teste-nao-executou" for a in r.achados)
    assert estado(veredito([segredos(), r]), "G1") == G.NAO_EXECUTADO


def test_11_dotnet_sem_projeto_de_teste_nao_executado(tmp_path, rodar_falso):
    """Resposta 2-b da Fase 1: repositorio .NET sem teste nunca passa no G1."""
    (tmp_path / "App.sln").write_text("", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "App.csproj").write_text("<Project />", encoding="utf-8")
    perfil = {**PERFIL, "dotnet": {"solution": "App.sln", "test_projects": []}}
    rodar_falso()
    r = F.build_e_testes(tmp_path, perfil)
    assert [a.regra for a in r.achados] == ["build-ok", "sem-projeto-de-teste"]
    v = veredito([segredos(), r], perfil=perfil)
    assert (estado(v, "G1"), v.codigo) == (G.NAO_EXECUTADO, 4)


def test_12_projeto_do_perfil_ausente(alvo_dotnet, rodar_falso):
    rodar_falso()
    perfil = {**PERFIL, "dotnet": {"solution": "App.sln", "test_projects": ["tests/App.Tests", "tests/Sumiu"]}}
    r = F.build_e_testes(alvo_dotnet, perfil)
    assert "teste-ausente-no-clone" in {a.regra for a in r.achados}
    assert estado(veredito([segredos(), r], perfil=perfil), "G1") == G.NAO_EXECUTADO


def test_13_projeto_de_teste_fora_do_perfil(alvo_dotnet, rodar_falso):
    outro = alvo_dotnet / "tests" / "Outro.Tests"
    outro.mkdir(parents=True)
    (outro / "Outro.Tests.csproj").write_text('<PackageReference Include="Microsoft.NET.Test.Sdk" />', encoding="utf-8")
    rodar_falso()
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    fora = [a for a in r.achados if a.regra == "teste-fora-do-perfil"]
    assert [a.arquivo for a in fora] == ["tests/Outro.Tests"]
    assert estado(veredito([segredos(), r]), "G1") == G.NAO_EXECUTADO


def test_14_trx_com_zero_executados(alvo_dotnet, rodar_falso):
    rodar_falso(trx=dict(total=0, executed=0, passed=0, failed=0))
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    assert any(a.regra == "zero-testes" for a in r.achados)
    assert estado(veredito([segredos(), r]), "G1") == G.NAO_EXECUTADO


def test_15_repo_sem_dotnet_nao_se_aplica():
    v = veredito([segredos()], perfil={**PERFIL, "dotnet": {}}, inv=INV_FRONT)
    assert (estado(v, "G1"), estado(v, "G2"), v.codigo) == (G.NAO_SE_APLICA, G.PASSOU, 0)


def test_16_perfil_diz_nao_dotnet_mas_clone_tem_csproj():
    v = veredito([segredos()], perfil={**PERFIL, "dotnet": {}}, inv=INV_DOTNET)
    g1 = next(g for g in v.gates if g.nome == "G1")
    assert g1.estado == G.NAO_EXECUTADO and "2 .csproj" in g1.motivo
    assert v.codigo == 4


def test_17_so_etapa_de_aviso_nao_avalia_gate():
    v = veredito([aviso("sast")])
    assert (estado(v, "G1"), estado(v, "G2"), v.codigo) == (G.NAO_EXECUTADO, G.NAO_EXECUTADO, 4)


def test_18_reprovado_vence_nao_executado():
    v = veredito([segredos(n=1)])
    assert (estado(v, "G1"), estado(v, "G2"), v.codigo) == (G.NAO_EXECUTADO, G.REPROVADO, 1)


def test_19_perfil_invalido_sai_3(tmp_path, monkeypatch):
    (tmp_path / "perfis").mkdir()
    (tmp_path / "perfis" / "ruim.yml").write_text(
        "repo: {url: x}\npolitica: {modo: portao, regras: [G1, G9]}\n", encoding="utf-8")
    monkeypatch.setattr(M, "RAIZ", tmp_path)
    with pytest.raises(SystemExit) as e:
        M.carregar_perfil("ruim")
    assert e.value.code == 3
    with pytest.raises(SystemExit) as e:
        M.carregar_perfil("nao-existe")
    assert e.value.code == 3


def test_19b_clone_falhou_sai_3(tmp_path, monkeypatch):
    (tmp_path / "perfis").mkdir()
    (tmp_path / "perfis" / "p.yml").write_text("repo: {url: 'https://x.invalid/r.git', ref: main}\n", encoding="utf-8")
    monkeypatch.setattr(M, "RAIZ", tmp_path)

    def falha(url, ref):
        raise RuntimeError("clone falhou: nao achei")

    monkeypatch.setattr(M, "clonar_limpo", falha)
    monkeypatch.setattr(sys, "argv", ["depsnitch", "executar", "--perfil", "p"])
    with pytest.raises(SystemExit) as e:
        M.main()
    assert e.value.code == 3


def test_20_excecao_fora_das_etapas_sai_3_e_nao_1(monkeypatch):
    def explode(args):
        raise ValueError("bug do depsnitch")

    monkeypatch.setattr(M, "cmd_plano", explode)
    monkeypatch.setattr(sys, "argv", ["depsnitch", "plano", "--perfil", "qualquer"])
    assert M.main() == 3


def test_21_sem_politica_e_modo_relatorio():
    sem = {"dotnet": PERFIL["dotnet"]}
    v = veredito([segredos(n=3), res_testes("build-quebrado")], perfil=sem)
    assert (v.modo, v.gates, v.codigo) == ("relatorio", [], 0)
    v = veredito([segredos(n=3), aviso(estado=Estado.TIMEOUT)], perfil=sem)
    assert v.codigo == 2  # D6: relatorio com buraco nao sai igual a um completo


# --------------------------------------------------------------------------- baseline, linhas 22-25
BASE_OK = f"# depsnitch:baseline card=AB#1234 valido-ate=2026-12-31\n{FP}\n"


def test_22_so_baseline_em_vigor_passa():
    v = veredito([segredos(), res_testes(*VERDE)], ignore_txt=BASE_OK)
    g2 = next(g for g in v.gates if g.nome == "G2")
    assert (g2.estado, v.codigo) == (G.PASSOU, 0)
    assert any("baseline em vigor: 1 segredo(s) legado(s), AB#1234, valido ate 2026-12-31" in d for d in g2.detalhes)


def test_23_baseline_vencida_reprova():
    v = veredito([segredos(), res_testes(*VERDE)], ignore_txt=BASE_OK, hoje=date(2027, 1, 1))
    g2 = next(g for g in v.gates if g.nome == "G2")
    assert (g2.estado, v.codigo) == (G.REPROVADO, 1)
    assert "vencida" in g2.motivo


@pytest.mark.parametrize("cabecalho", [
    "# depsnitch:baseline valido-ate=2026-12-31",                 # sem card
    "# depsnitch:baseline card=AB#1234",                          # sem data
    "# depsnitch:baseline card=AB#1234 valido-ate=31/12/2026",    # data invalida
    "# depsnitch:baseline card=1234 valido-ate=2026-12-31",       # card sem AB#
])
def test_24_bloco_mal_formado_nao_executa(cabecalho):
    v = veredito([segredos(), res_testes(*VERDE)], ignore_txt=f"{cabecalho}\n{FP}\n")
    assert (estado(v, "G2"), v.codigo) == (G.NAO_EXECUTADO, 4)


def test_25_segredo_novo_com_baseline_reprova():
    v = veredito([segredos(n=1), res_testes(*VERDE)], ignore_txt=BASE_OK)
    assert (estado(v, "G2"), v.codigo) == (G.REPROVADO, 1)


# --------------------------------------------------------------------------- .gitleaksignore
def test_linha_malformada_vira_aviso_e_nao_bloqueia():
    """Fase 3: comentario na mesma linha do fingerprint nao suprime e nao avisa (resposta 1-a)."""
    ig = G.ler_gitleaksignore(f"{FP} # AB#0000 rotacionado\n# AB#1 rotacionado\n{FP}\n")
    assert ig.malformadas == [f"{FP} # AB#0000 rotacionado"] and ig.comuns == 1
    v = veredito([segredos(), res_testes(*VERDE)], ignore_txt=f"{FP} # AB#0000\n")
    g2 = next(g for g in v.gates if g.nome == "G2")
    assert g2.estado == G.PASSOU
    assert any(d.startswith("AVISO: linha do .gitleaksignore que o gitleaks nao reconhece") for d in g2.detalhes)


def test_linhas_alteradas_aparecem_no_g2():
    v = veredito([segredos(), res_testes(*VERDE)], ignore_txt=BASE_OK, alteradas=[f"+{FP}"])
    g2 = next(g for g in v.gates if g.nome == "G2")
    assert f"ALTERADO NESTA BRANCH (confira no MR): +{FP}" in g2.detalhes


def test_sem_comparacao_com_principal_avisa():
    v = veredito([segredos(), res_testes(*VERDE)], alteradas=None)
    g2 = next(g for g in v.gates if g.nome == "G2")
    assert "AVISO: nao foi possivel comparar o .gitleaksignore com a branch principal" in g2.detalhes


# --------------------------------------------------------------------------- prova do gitleaks
ERR_OK = "\x1b[90m6:29PM\x1b[0m \x1b[32mINF\x1b[0m 5 commits scanned.\n6:29PM INF no leaks found\n"
ERR_2 = "6:29PM INF 5 commits scanned.\n6:29PM WRN leaks found: 2\n"


@pytest.mark.parametrize("codigo,err,dados,ok", [
    (0, ERR_OK, [], True),                                                    # leu, nada achado
    (1, ERR_2, [{}, {}], True),                                               # leu, 2 achados
    (125, "Unable to find image", None, False),                               # imagem inexistente (F1)
    (0, "ERR failed to scan Git repository\nINF no leaks found\n", [], False),  # pasta sem .git (MOD-001)
    (0, "INF 0 commits scanned.\nINF no leaks found\n", [], False),           # leu zero commits
    (1, ERR_2, [{}], False),                                                  # incoerente: 2 no log, 1 no JSON
])
def test_prova_gitleaks(codigo, err, dados, ok):
    assert (F.prova_gitleaks(codigo, err, dados) == "") is ok


def test_fingerprint_no_detalhe(monkeypatch, tmp_path):
    out = ('[{"RuleID":"gitlab-pat","File":"a.json","StartLine":3,"Commit":"3e0b8424038b",'
           f'"Fingerprint":"{FP}","Author":"fixture","Date":"2026-11-12"}}]')
    monkeypatch.setattr(F, "docker_disponivel", lambda: (True, "27.4.0"))
    monkeypatch.setattr(F, "rodar_container", lambda *a, **k: Saida(1, out, "INF 1 commits scanned.\nWRN leaks found: 1\n", 1))
    r = F.segredos(tmp_path, {})
    assert r.estado is Estado.OK and r.mensagem == "1 commits lidos"
    assert f"fingerprint {FP}" in r.achados[0].detalhe


# --------------------------------------------------------------------------- TRX
TRX = ('﻿<?xml version="1.0" encoding="utf-8"?>\n<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">'
       '<ResultSummary outcome="{o}"><Counters total="{total}" executed="{executed}" passed="{passed}" '
       'failed="{failed}" error="0" /></ResultSummary></TestRun>')


@pytest.mark.parametrize("cont,esperado", [
    (dict(total=10, executed=10, passed=10, failed=0), "teste-verde"),
    (dict(total=2, executed=2, passed=1, failed=1), "teste-vermelho"),
    (dict(total=0, executed=0, passed=0, failed=0), "zero-testes"),
    (None, "teste-nao-executou"),
])
def test_trx(cont, esperado, alvo_dotnet, rodar_falso):
    rodar_falso(trx=cont, teste=Saida(0 if esperado != "teste-vermelho" else 1, "", "", 1))
    r = F.build_e_testes(alvo_dotnet, PERFIL)
    assert [a.regra for a in r.achados] == ["build-ok", esperado]


def test_trx_independe_do_idioma(tmp_path):
    p = tmp_path / "x.trx"
    p.write_text(TRX.format(o="Com falha", total=2, executed=2, passed=1, failed=1), encoding="utf-8")
    assert F.ler_trx(p) == {"total": 2, "executed": 2, "passed": 1, "failed": 1}


# --------------------------------------------------------------------------- topo do HTML (painel)
def _html(tmp_path, resultados, v, repo="https://gitlab.exemplo/g/r.git", commit="40a630c093a40e5f730fe5c1274bb704fe23054f"):
    return R.gerar("p", "feat/x", commit, resultados, tmp_path / "r.html", 1, veredito=v, repo=repo).read_text(encoding="utf-8")


def test_topo_do_html(tmp_path):
    commit = "40a630c093a40e5f730fe5c1274bb704fe23054f"
    res = [segredos(n=1), res_testes(*VERDE)]
    url = G.url_sem_credencial("https://oauth2:glpat-abcdefghijklmnopqrst@gitlab.exemplo/g/r.git")  # gitleaks:allow (valor falso de teste)
    html = _html(tmp_path, res, veredito(res), repo=url)
    assert url == "https://gitlab.exemplo/g/r.git" and "glpat-" not in html
    ver = html.index("<section class='veredito")
    # o veredito vem antes de qualquer painel, tile ou achado
    assert ver < html.index("<section class='painel'") and ver < html.index("<div class='tiles'>")
    cab = html[:ver]
    assert commit in cab and "feat/x" in cab and "https://gitlab.exemplo/g/r.git" in cab
    bloco = html[ver:html.index("</section>", ver)]
    assert "NÃO MERGEAR: reprovado" in bloco and "código de saída 1" in bloco      # com acento so na tela (AB#10966)
    assert "G1 · build e testes" in bloco and "G2 · segredos" in bloco
    assert f"<title>depsnitch · p · {commit[:8]}</title>" in html


def test_painel_e_autocontido(tmp_path):
    """Nada e carregado de fora: o arquivo circula por e-mail e Teams. Links sao so href."""
    import re
    res = [segredos(n=2), res_testes(*VERDE)]
    html = _html(tmp_path, res, veredito(res))
    assert not re.search(r"<link|@import|url\(\s*['\"]?http|<img|<iframe|<script[^>]+src=", html)
    assert not re.search(r"\son[a-z]+=", html)          # nenhum manipulador inline
    assert html.count("<script") == 1                   # so o script embutido


def test_painel_agrupa_por_regra_e_liga_para_a_fonte(tmp_path):
    from depsnitch.nucleo import Achado, Resultado, Severidade as S
    ach = [Achado("roslyn", "sast", S.MEDIA, "msg a", arquivo=r"src\A.cs", linha=3, regra="CA2007"),
           Achado("roslyn", "sast", S.MEDIA, "msg b", arquivo=r"src\B.cs", linha=9, regra="CA2007"),
           Achado("roslyn", "sast", S.ALTA, "cripto", arquivo=r"src\A.cs", linha=7, regra="CA5351")]
    res = [Resultado("roslyn", "sast", Estado.OK, 1, "", ach)]
    html = _html(tmp_path, res, veredito(res))
    assert html.count("<details class='grp'") == 2      # 3 achados, 2 regras
    assert html.index('data-q="ca5351') < html.index('data-q="ca2007')  # nos grupos, a pior severidade vem primeiro
    assert "https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/ca5351" in html
    assert "https://gitlab.exemplo/g/r/-/blob/40a630c093a40e5f730fe5c1274bb704fe23054f/src/A.cs#L7" in html


@pytest.mark.parametrize("regra,parte", [
    ("CA2100", "learn.microsoft.com"), ("GHSA-fjxv-7rqg-78g4", "github.com/advisories"),
    ("CVE-2024-1234", "nvd.nist.gov"), ("generic-api-key", ""), ("", ""),
])
def test_link_da_regra(regra, parte):
    url = R.link_regra(regra)
    assert (parte in url) if parte else url == ""


def test_link_de_arquivo_so_para_gitlab_https_e_hash_completo():
    c = "4" * 40
    assert R.link_arquivo("https://gitlab.x/g/r.git", c, "a/b.cs", 5) == f"https://gitlab.x/g/r/-/blob/{c}/a/b.cs#L5"
    assert R.link_arquivo("D:/repo/local", c, "a.cs", 1) == ""
    assert R.link_arquivo("https://gitlab.x/g/r.git", "abc123", "a.cs", 1) == ""


# --------------------------------------------------------------------------- fixtures
@pytest.fixture
def alvo_dotnet(tmp_path):
    (tmp_path / "App.sln").write_text("", encoding="utf-8")
    t = tmp_path / "tests" / "App.Tests"
    t.mkdir(parents=True)
    (t / "App.Tests.csproj").write_text('<PackageReference Include="Microsoft.NET.Test.Sdk" />', encoding="utf-8")
    return tmp_path


@pytest.fixture
def rodar_falso(monkeypatch):
    """Troca `rodar` e `tem_executavel` em ferramentas. O `dotnet test` escreve o TRX pedido."""
    estado = {}

    def configurar(build=None, teste=None, trx="padrao"):
        estado["build"] = build or Saida(0, "Build succeeded.", "", 1)
        estado["teste"] = teste or Saida(0, "Passed!", "", 1)
        estado["trx"] = dict(total=3, executed=3, passed=3, failed=0) if trx == "padrao" else trx

    def rodar(cmd, cwd=None, timeout=0):
        cmd = [str(c) for c in cmd]
        if cmd[:2] == ["dotnet", "build"]:
            return estado["build"]
        if cmd[:2] == ["dotnet", "test"]:
            if estado["trx"] is not None:
                nome = next(c.split("LogFileName=", 1)[1] for c in cmd if "LogFileName=" in c)
                d = Path(cmd[cmd.index("--results-directory") + 1])
                d.mkdir(parents=True, exist_ok=True)
                c = estado["trx"]
                (d / nome).write_text(TRX.format(o="x", **c), encoding="utf-8")
            return estado["teste"]
        raise AssertionError(f"comando inesperado: {cmd}")

    monkeypatch.setattr(F, "rodar", rodar)
    monkeypatch.setattr(F, "tem_executavel", lambda nome: True)
    configurar()
    return configurar
