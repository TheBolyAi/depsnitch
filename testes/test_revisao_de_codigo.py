"""Os defeitos que a revisao de codigo de 03/12/2026 confirmou (AB#10977). Um teste por defeito, com o cenario dela."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import __main__ as M
from depsnitch import alcance, configuracao, envelope, ferramentas, nucleo, relatorio, relatorio_testes
from depsnitch.acentos import acentuar
from depsnitch.linha_de_base import Base
from depsnitch.nucleo import Estado, Resultado, Saida


def _git(pasta: Path, *args: str) -> str:
    base = ["git", "-c", "user.name=t", "-c", "user.email=t@exemplo.invalid", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
    return subprocess.run(base + list(args), cwd=pasta, capture_output=True, text=True, check=True).stdout.strip()


# ------------------------------------------------------------------ 1. .gitleaksignore alterado na branch
@pytest.fixture
def copia_na_branch(tmp_path):
    """Um repositorio com a main e uma branch que mexe no .gitleaksignore, e a copia dele feita com a pasta JA na branch:
    na copia, `origin/HEAD` e a propria branch, como acontece no `depsnitch executar` sem perfil."""
    origem = tmp_path / "origem"
    origem.mkdir()
    _git(origem, "init", "-q", "-b", "main")
    (origem / "a.txt").write_text("a\n", encoding="utf-8")
    _git(origem, "add", "-A")
    _git(origem, "commit", "-q", "-m", "c1")
    na_main = _git(origem, "rev-parse", "HEAD")
    _git(origem, "checkout", "-q", "-b", "feature/x")
    (origem / ".gitleaksignore").write_text("abc123:config.json:generic-api-key:3\n", encoding="utf-8")
    _git(origem, "add", "-A")
    _git(origem, "commit", "-q", "-m", "ignora um segredo")
    copia = tmp_path / "copia"
    _git(tmp_path, "clone", "-q", str(origem), str(copia))
    yield copia, na_main
    nucleo.apagar_arvore(tmp_path)


def test_sem_a_base_da_corrida_a_copia_na_propria_branch_nao_via_a_linha_nova(copia_na_branch):
    copia, _ = copia_na_branch
    assert ferramentas.gitleaksignore_alterado(copia) == []          # o defeito: comparava a branch com ela mesma


def test_com_a_base_da_corrida_a_linha_que_ignora_o_segredo_aparece(copia_na_branch):
    copia, na_main = copia_na_branch
    assert ferramentas.gitleaksignore_alterado(copia, Base(commit=na_main, ramo="main")) == ["+abc123:config.json:generic-api-key:3"]


def test_commit_da_propria_principal_nao_tem_o_que_comparar_e_sem_base_conhecida_e_nao_sei(copia_na_branch):
    copia, _ = copia_na_branch
    na_principal = Base(ramo="main", motivo="o commit analisado ja esta em main: nao ha branch para comparar")
    assert ferramentas.gitleaksignore_alterado(copia, na_principal) == []
    assert ferramentas.gitleaksignore_alterado(copia, Base(motivo="nao achei a branch principal do repositorio")) is None
    perdida = Base(ramo="origin/feature/x", motivo="o commit analisado ja esta em origin/feature/x, que o repositorio aponta como "
                                                 "branch principal, e nao achei main nem master de onde ele tenha saido")
    assert ferramentas.gitleaksignore_alterado(copia, perdida) is None


# ------------------------------------------------------------------ 2 e 4. o clone some em qualquer saida; etapa que nao existe e erro
def _args(**k):
    return SimpleNamespace(**{"historico": False, "perfil": None, "so": None, "manter_clone": False, "repo": None, "ref": None, "saida": None, "permitir_ambiente": None, **k})


def _corrida(tmp_path: Path) -> M.Corrida:
    alvo = tmp_path / "depsnitch-x" / "alvo"
    alvo.mkdir(parents=True)
    (alvo / "arquivo.txt").write_text("x", encoding="utf-8")
    return M.Corrida("loja", {"etapas": ["segredos"]}, alvo, "0" * 40, "main", "", tmp_path / "saida")


def test_erro_no_meio_da_corrida_ainda_apaga_o_clone(monkeypatch, tmp_path):
    c = _corrida(tmp_path)
    monkeypatch.setattr(M, "_corrida_do_repositorio", lambda args: c)
    monkeypatch.setattr(M, "_rodar_a_corrida", lambda *a: (_ for _ in ()).throw(KeyError("nota")))
    with pytest.raises(KeyError):
        M.cmd_executar(_args())
    assert not c.alvo.parent.exists()


def test_com_manter_clone_o_clone_fica_mesmo_com_erro(monkeypatch, tmp_path):
    c = _corrida(tmp_path)
    monkeypatch.setattr(M, "_corrida_do_repositorio", lambda args: c)
    monkeypatch.setattr(M, "_rodar_a_corrida", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    with pytest.raises(RuntimeError):
        M.cmd_executar(_args(manter_clone=True))
    assert c.alvo.exists()


def test_etapa_que_nao_existe_para_a_corrida_com_erro_do_depsnitch_e_o_clone_some(monkeypatch, tmp_path, capsys):
    c = _corrida(tmp_path)
    monkeypatch.setattr(M, "_corrida_do_repositorio", lambda args: c)
    with pytest.raises(SystemExit) as saiu:
        M.cmd_executar(_args(so="segredo"))                           # faltou o "s"
    assert saiu.value.code == M.ERRO_DEPSNITCH and "etapa desconhecida: segredo" in capsys.readouterr().err
    assert not c.alvo.parent.exists()


def test_toda_etapa_do_catalogo_e_conhecida():
    assert M.etapas_desconhecidas(["segredos", "sbom", "estrutura", "testes"]) == [] and M.etapas_desconhecidas(["segredo", "sbom"]) == ["segredo"]


# ------------------------------------------------------------------ 3. apagar a arvore no Python 3.11
def test_apagar_arvore_usa_o_parametro_que_a_versao_do_python_conhece(monkeypatch, tmp_path):
    vistos = {}
    monkeypatch.setattr(nucleo.shutil, "rmtree", lambda caminho, **k: vistos.update(k))
    (tmp_path / "x").mkdir()
    for versao, esperado in (((3, 11, 9), "onerror"), ((3, 12, 0), "onexc"), ((3, 13, 1), "onexc")):
        vistos.clear()
        monkeypatch.setattr(nucleo.sys, "version_info", versao)
        nucleo.apagar_arvore(tmp_path / "x")
        assert list(vistos) == [esperado], versao


def test_apagar_arvore_de_verdade_apaga_arquivo_somente_leitura(tmp_path):
    pasta = tmp_path / "clone"
    pasta.mkdir()
    arq = pasta / "objeto"
    arq.write_text("x", encoding="utf-8")
    arq.chmod(0o444)
    assert nucleo.apagar_arvore(pasta) and not pasta.exists()


# ------------------------------------------------------------------ 6. ponto do historico sem nota
def test_ponto_do_historico_sem_nota_nao_derruba_a_tendencia():
    """Um `depsnitch-historico.json` com ponto que tem a razao e nao tem a nota passa na leitura; o desenho nao pode cair."""
    import json

    from depsnitch import historico
    from depsnitch import relatorio_arquitetura as RA
    from depsnitch.arquitetura import analise

    from .test_arquitetura import ESTRUTURA
    doc = analise.analisar(ESTRUTURA)
    antigos = [{"commit": letra * 40, "data": f"2026-11-0{i}T10:00:00+00:00", "razao": 0.10 + i / 100, "minutos": 100, "linhasLogicas": 1000}
               for i, letra in enumerate("ab", 1)]
    texto = json.dumps({"formato": historico.FORMATO, "pontos": antigos})
    doc["tendencia"] = historico.tendencia(texto, doc, "c" * 40, "2026-12-01T10:00:00+00:00")
    assert doc["tendencia"]["estado"] == "comHistorico"
    html = RA.tendencia_html(doc)
    assert html.count("nota —") >= 2 and "KeyError" not in html


# ------------------------------------------------------------------ 7. acento nao mexe em nome do produto
@pytest.mark.parametrize("texto", [
    "CICLO NOVO: o namespace Relatorio entrou em ciclo com Historico",
    "LIMIAR: o tipo Analise passou de dependenciasDoTipo 31 (limiar 30)",
    "NOVA: Dependencias usa Politica (regra Relatorio -> Codigo)",
])
def test_nome_de_namespace_ou_tipo_com_inicial_maiuscula_fica_como_esta(texto):
    assert acentuar(texto) == texto


def test_o_texto_do_gate_em_volta_do_nome_continua_sendo_acentuado():
    assert acentuar("tratada como renomeacao, nao reprova: Historico virou Relatorio") == "tratada como renomeação, não reprova: Historico virou Relatorio"


# ------------------------------------------------------------------ 8. quem nao leu nao diz "nenhum achado"
def test_ferramenta_que_falhou_nao_aparece_com_nenhum_achado():
    falhou = relatorio._secao_ferramenta(Resultado("semgrep", "sast", Estado.FALHOU, 1.0, "regra de C# recusada"), "", "0" * 40)
    leu = relatorio._secao_ferramenta(Resultado("gitleaks", "segredos", Estado.OK, 1.0, ""), "", "0" * 40)
    assert "nenhum achado" not in falhou and "Nenhum achado." not in falhou and "sem leitura" in falhou and "não leu o código" in falhou
    assert "nenhum achado" in leu and "Nenhum achado." in leu


# ------------------------------------------------------------------ 10. o nome vira nome de pasta
MINIMO = "dotnet:\n  solution: Loja.sln\n"


@pytest.mark.parametrize("nome", ["../../fora", "C:/Windows/Temp/x", "a\\b", "loja*", "..", " ", "x" * 81])
def test_nome_que_levaria_a_corrida_para_fora_da_pasta_de_saida_e_recusado(nome):
    with pytest.raises(configuracao.ErroDeConfiguracao, match="nome so pode ter"):
        configuracao.ler(MINIMO + f"nome: '{nome}'\n", frozenset(configuracao.ETAPAS_PADRAO))


@pytest.mark.parametrize("nome", ["loja", "Loja Web", "loja-api_v2.1", "Módulo de Preços"])
def test_nome_comum_continua_valendo(nome):
    assert configuracao.ler(MINIMO + f"nome: '{nome}'\n", frozenset(configuracao.ETAPAS_PADRAO))["nome"] == nome


# ------------------------------------------------------------------ 11. arquivo com acento no nome
def test_o_log_dos_pontos_quentes_pede_o_nome_do_arquivo_sem_escape(monkeypatch, tmp_path):
    from depsnitch import etapa_estrutura as E
    vistos = []
    monkeypatch.setattr(E.nucleo, "rodar", lambda cmd, **k: (vistos.append(cmd), Saida(1, "", "", 0.1))[1])
    monkeypatch.setattr(E, "_commit_e_data", lambda alvo: ("a" * 40, "2026-12-01T10:00:00+00:00"))
    E.pontos_quentes_do_repositorio(tmp_path, {"tipos": [], "metodos": []})
    log = next(c for c in vistos if "log" in c)
    assert log[:4] == ["git", "-c", "core.quotepath=false", "log"]


# ------------------------------------------------------------------ 12. so projeto de codigo conta no alcance
def test_projeto_que_nao_e_de_codigo_nao_vira_lacuna():
    sln = ('Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "Loja.Api", "src\\Loja.Api\\Loja.Api.csproj", "{1}"\nEndProject\n'
           'Project("{E53339B2-1760-4266-BCC7-CA923CBCF16C}") = "docker-compose", "docker-compose.dcproj", "{2}"\nEndProject\n'
           'Project("{D954291E-2A0B-460D-934E-DC6B0785DB48}") = "Loja.Comum", "src\\Loja.Comum\\Loja.Comum.shproj", "{3}"\nEndProject\n')
    assert alcance.projetos_no_texto(sln, "Loja.sln") == ["Loja.Api"]
    assert alcance.projetos_no_texto('<Solution><Project Path="src/Loja.Web/Loja.Web.esproj" /><Project Path="src/Loja.Api/Loja.Api.fsproj" /></Solution>',
                                     "Loja.slnx") == ["Loja.Api"]
    assert alcance.projetos_da_solution(Path("src/Loja.Api/Loja.Api.vbproj")) == ["Loja.Api"]


# ------------------------------------------------------------------ 13. SBOM ilegivel
@pytest.mark.parametrize("conteudo", ["isto nao e json", "[]", '{"bomFormat": "SPDX", "components": []}', '{"bomFormat": "CycloneDX", "components": "x"}'])
def test_sbom_que_nao_e_um_cyclonedx_legivel_falha_em_vez_de_dizer_zero_componentes(monkeypatch, tmp_path, conteudo):
    (tmp_path / "Loja.sln").write_text("", encoding="utf-8")
    saida = tmp_path / "saida"

    def cyclonedx(cmd, cwd=None, timeout=0):
        saida.mkdir(parents=True, exist_ok=True)
        (saida / "sbom-dotnet.json").write_text(conteudo, encoding="utf-8")
        return Saida(0, "", "", 0.1)
    monkeypatch.setattr(ferramentas, "rodar", cyclonedx)
    monkeypatch.setattr(ferramentas, "tem_executavel", lambda nome: True)
    r = ferramentas.sbom_dotnet(tmp_path, {"dotnet": {"solution": "Loja.sln"}}, saida)
    assert r.estado is Estado.FALHOU and "sem prova de leitura" in r.mensagem and not r.achados


def test_sbom_legivel_e_vazio_continua_ok(monkeypatch, tmp_path):
    (tmp_path / "Loja.sln").write_text("", encoding="utf-8")
    saida = tmp_path / "saida"

    def cyclonedx(cmd, cwd=None, timeout=0):
        saida.mkdir(parents=True, exist_ok=True)
        (saida / "sbom-dotnet.json").write_text('{"bomFormat": "CycloneDX", "specVersion": "1.6"}', encoding="utf-8")
        return Saida(0, "", "", 0.1)
    monkeypatch.setattr(ferramentas, "rodar", cyclonedx)
    monkeypatch.setattr(ferramentas, "tem_executavel", lambda nome: True)
    assert ferramentas.sbom_dotnet(tmp_path, {"dotnet": {"solution": "Loja.sln"}}, saida).estado is Estado.OK


# ------------------------------------------------------------------ 14. versao da ferramenta, dentro da imagem
def test_na_imagem_a_versao_do_programa_vai_para_a_etapa_do_envelope():
    r = Resultado("gitleaks", "segredos", Estado.OK, 1.0, "")
    assert envelope._ferramenta(r, {"gitleaks": "gitleaks 8.30.1"}) == {"nome": "gitleaks", "versao": "8.30.1", "imagem": None}
    assert envelope._ferramenta(r, {"gitleaks": "nao instalado na imagem"}) == {"nome": "gitleaks", "versao": None, "imagem": None}
    digest = "sha256:" + "a" * 64
    assert envelope._ferramenta(r, {"gitleaks": f"zricethezav/gitleaks:v8.30.1 · {digest}"}) == {
        "nome": "gitleaks", "versao": "v8.30.1", "imagem": f"zricethezav/gitleaks@{digest}"}


# ------------------------------------------------------------------ 15. tempo
def test_tempo_nunca_mostra_sessenta_segundos():
    assert relatorio_testes.tempo(119.7) == "2 min 0 s" and relatorio_testes.tempo(59.96) == "1 min 0 s"
    assert relatorio_testes.tempo(72.2) == "1 min 12 s" and relatorio_testes.tempo(59.4).endswith(" s") and "min" not in relatorio_testes.tempo(59.4)


# ------------------------------------------------------------------ 16. link do arquivo
def test_link_de_arquivo_so_quando_o_servidor_e_um_gitlab():
    commit = "a" * 40
    assert "/-/blob/" in relatorio.link_arquivo("https://gitlab.exemplo.com/loja/loja.git", commit, "src/A.cs", 3)
    assert relatorio.link_arquivo("https://github.com/org/gitlab-tools.git", commit, "src/A.cs", 3) == ""
    assert relatorio.link_arquivo("https://exemplo.com/gitlab/loja.git", commit, "src/A.cs", 3) == ""


def test_as_definicoes_sem_uso_sairam():
    from depsnitch import correcao
    from depsnitch.arquitetura import metricas
    assert not hasattr(ferramentas, "IMG_CDX_NPM") and not hasattr(correcao, "CENTRAL") and not hasattr(metricas, "COESAO_RELACIONAL_BOA")
    assert not hasattr(Resultado, "resumo_severidade") and sys.version_info >= (3, 11)
