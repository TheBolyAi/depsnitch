"""A imagem do depsnitch (AB#10969, ADR-0057): dentro dela as ferramentas sao programas, sem docker.

O que roda de verdade dentro da imagem foi conferido a mao (docs/imagem.md, "Como foi conferido"); aqui fica o que
da para travar sem construir a imagem: o modo, os comandos, e as regras do Dockerfile.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import __main__ as M
from depsnitch import bases as B
from depsnitch import doutor as D
from depsnitch import etapa_estrutura as E
from depsnitch import ferramentas as F
from depsnitch import nucleo as N
from depsnitch import proveniencia as P
from depsnitch.nucleo import Estado

RAIZ = Path(__file__).resolve().parent.parent
DOCKERFILE = (RAIZ / "imagem" / "Dockerfile").read_text(encoding="utf-8")


@pytest.fixture
def dentro(monkeypatch):
    monkeypatch.setenv(N.VARIAVEL_DA_IMAGEM, "1")


@pytest.fixture
def chamadas(monkeypatch):
    feitas = []

    def rodar(cmd, cwd=None, timeout=0, ambiente=None):
        feitas.append(SimpleNamespace(cmd=cmd, cwd=cwd, ambiente=ambiente))
        return N.Saida(0, "", "", 0.1)
    monkeypatch.setattr(N, "rodar", rodar)
    return feitas


# ------------------------------------------------------------------ o modo
def test_fora_da_imagem_o_modo_esta_desligado_e_so_o_valor_1_liga(monkeypatch):
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    assert not N.na_imagem()
    for valor, esperado in (("1", True), ("0", False), ("", False), ("true", False)):
        monkeypatch.setenv(N.VARIAVEL_DA_IMAGEM, valor)
        assert N.na_imagem() is esperado


def test_a_variavel_do_modo_nao_vaza_para_o_que_roda_codigo_do_produto(dentro):
    assert N.VARIAVEL_DA_IMAGEM not in N.ambiente_dos_filhos()


def test_o_programa_sai_do_nome_da_imagem_da_ferramenta():
    assert N.programa_da_imagem(F.IMG_GITLEAKS) == "gitleaks" and N.programa_da_imagem(F.IMG_OSV) == "osv-scanner"
    assert N.programa_da_imagem("registro.exemplo:5000/grupo/ferramenta@sha256:abc") == "ferramenta"


def test_o_ponto_de_montagem_vira_o_caminho_de_verdade_e_so_ele():
    clone = Path("/tmp/depsnitch-x/alvo")
    cmd = N.comando_na_imagem(F.IMG_GITLEAKS, ["detect", "--source", "/alvo", "--config", "/alvo/.gitleaks.toml", "/alvoroco", "x/alvo"], clone)
    assert cmd == ["gitleaks", "detect", "--source", "/tmp/depsnitch-x/alvo", "--config", "/tmp/depsnitch-x/alvo/.gitleaks.toml", "/alvoroco", "x/alvo"]


def test_entrypoint_vazio_quer_dizer_que_o_programa_ja_esta_nos_argumentos():
    assert N.comando_na_imagem(F.IMG_GITLEAKS, ["gitleaks", "detect", "/alvo/web"], Path("/c"), entrypoint="") == ["gitleaks", "detect", "/c/web"]
    assert N.comando_na_imagem(F.IMG_OSV, ["-V"], Path("/c"), entrypoint="sh") == ["sh", "-V"]


def test_na_imagem_o_docker_nao_e_procurado(dentro, monkeypatch):
    monkeypatch.setattr(N, "tem_executavel", lambda nome: pytest.fail("nao devia procurar o docker"))
    assert N.docker_disponivel() == (True, N.DENTRO_DA_IMAGEM)


def test_na_imagem_a_ferramenta_roda_como_programa_na_pasta_do_clone(dentro, chamadas, tmp_path):
    N.rodar_container(F.IMG_OSV, ["--format", "json", "/alvo"], tmp_path)
    assert chamadas[0].cmd == ["osv-scanner", "--format", "json", tmp_path.as_posix()] and chamadas[0].cwd == tmp_path


def test_fora_da_imagem_continua_sendo_docker_run_so_para_leitura(monkeypatch, chamadas, tmp_path):
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    N.rodar_container(F.IMG_OSV, ["/alvo"], tmp_path)
    assert chamadas[0].cmd[:3] == ["docker", "run", "--rm"] and f"{tmp_path.as_posix()}:/alvo:ro" in chamadas[0].cmd


def test_o_ambiente_escolhido_pelo_depsnitch_chega_ao_comando_e_o_resto_continua_filtrado(monkeypatch):
    monkeypatch.setenv("DEPSNITCH_GIT_TOKEN", "nao-pode-passar")
    s = N.rodar([sys.executable, "-c", "import os; print(os.environ.get('OSV_X'), os.environ.get('DEPSNITCH_GIT_TOKEN'))"],
                ambiente={"OSV_X": "aqui"})
    assert s.out.split() == ["aqui", "None"]


# ------------------------------------------------------------------ a base de avisos
def test_na_imagem_a_base_e_baixada_e_lida_pelo_programa_com_a_pasta_na_variavel_dele(dentro, chamadas, tmp_path):
    B.baixar(tmp_path / "bases", tmp_path / "isca")
    B.conferir_sem_rede(tmp_path / "bases", tmp_path / "corrida", "sbom-dotnet.json")
    baixar, conferir = chamadas
    assert baixar.cmd[0] == conferir.cmd[0] == "osv-scanner" and "docker" not in baixar.cmd + conferir.cmd
    assert "--experimental-download-offline-databases" in baixar.cmd and baixar.cmd[-1] == (tmp_path / "isca" / "isca.json").as_posix()
    assert "--experimental-offline" in conferir.cmd and "--experimental-download-offline-databases" not in conferir.cmd
    assert conferir.cmd[-1] == (tmp_path / "corrida" / "sbom-dotnet.json").as_posix()
    assert baixar.ambiente == conferir.ambiente == {B.VARIAVEL_DO_OSV: (tmp_path / "bases").as_posix()}


def test_fora_da_imagem_a_base_continua_pelo_docker(monkeypatch, chamadas, tmp_path):
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    B.conferir_sem_rede(tmp_path / "bases", tmp_path / "corrida", "sbom-dotnet.json")
    assert chamadas[0].cmd == B.comando_sem_rede(tmp_path / "bases", tmp_path / "corrida", "sbom-dotnet.json")


# ------------------------------------------------------------------ o opengrep na imagem (ADR-0063)
def test_na_imagem_o_opengrep_e_o_programa_instalado_e_nada_e_baixado(dentro, monkeypatch):
    monkeypatch.setattr(F.opengrep.shutil, "which", lambda nome: "/usr/local/bin/opengrep" if nome == "opengrep" else None)
    monkeypatch.setattr(F.opengrep, "baixar", lambda **k: pytest.fail("na imagem nao se baixa nada"))
    assert F.opengrep.obter() == (Path("/usr/local/bin/opengrep"), "")


def test_imagem_antiga_sem_o_opengrep_deixa_a_etapa_indisponivel_e_nao_finge_que_rodou(dentro, monkeypatch, tmp_path):
    monkeypatch.setattr(F.opengrep.shutil, "which", lambda nome: None)
    monkeypatch.setattr(F.opengrep, "baixar", lambda **k: pytest.fail("na imagem nao se baixa nada"))
    r = F.sast(tmp_path, {"sast": {}})
    assert r.estado is Estado.INDISPONIVEL and "nao traz o opengrep" in r.mensagem


# ------------------------------------------------------------------ com que versoes rodou
def test_na_imagem_a_versao_do_depsnitch_e_o_commit_com_que_a_imagem_foi_feita(dentro, monkeypatch, tmp_path):
    monkeypatch.setenv(P.VARIAVEL_DA_VERSAO_DA_IMAGEM, "abc123")
    assert P._versao_do_depsnitch(tmp_path) == "abc123"
    monkeypatch.setenv(P.VARIAVEL_DA_VERSAO_DA_IMAGEM, "")
    assert P._versao_do_depsnitch(tmp_path) == P.NAO_IDENTIFICADO


def test_a_versao_do_programa_e_a_que_ele_mesmo_diz(monkeypatch):
    monkeypatch.setattr(N, "tem_executavel", lambda nome: nome != "opengrep")
    monkeypatch.setattr(N, "rodar", lambda cmd, **k: N.Saida(0, {"gitleaks": "8.30.1\n", "osv-scanner": "osv-scanner version: 1.9.1\ncommit: x\n"}[cmd[0]], "", 0.1))
    assert P.versao_do_programa("gitleaks") == "gitleaks 8.30.1" and P.versao_do_programa("osv-scanner") == "osv-scanner 1.9.1"
    assert P.versao_do_programa("opengrep") == "nao instalado"      # fora da imagem; dentro dela, "nao instalado na imagem"


def test_fora_da_imagem_o_opengrep_entra_no_envelope_como_programa_e_passa_no_schema(monkeypatch, tmp_path):
    """Regressao de 08/12/2026: "2.1.0 · sha256:<12>" era lido como imagem de conteiner e o envelope nao era gravado."""
    from depsnitch import envelope as E
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    monkeypatch.setattr(N, "rodar", lambda cmd, **k: N.Saida(0, "x\n", "", 0.1))
    versoes = dict(P.coletar(tmp_path, tmp_path, ["sast"]))
    assert versoes["opengrep"] == f"opengrep {F.opengrep.VERSAO}"
    ferramenta = E._ferramenta(N.Resultado("opengrep", "sast", N.Estado.OK), versoes)
    assert ferramenta == {"nome": "opengrep", "versao": F.opengrep.VERSAO, "imagem": None}   # imagem so de conteiner


def test_na_imagem_a_proveniencia_nao_chama_o_docker(dentro, monkeypatch, tmp_path):
    vistos = []

    def rodar(cmd, **k):
        vistos.append(cmd[0])
        return N.Saida(0, "1.2.3\n", "", 0.1)
    monkeypatch.setattr(N, "rodar", rodar)
    monkeypatch.setattr(N, "tem_executavel", lambda nome: True)
    itens = dict(P.coletar(tmp_path, tmp_path, ["segredos", "dependencias"]))
    assert "docker" not in vistos and "docker" not in itens
    assert itens["gitleaks"] == "gitleaks 1.2.3" and itens["osv-scanner"] == "osv-scanner 1.2.3"


def test_na_imagem_o_doutor_confere_os_programas_e_avisa_do_que_nao_vem(dentro, monkeypatch):
    monkeypatch.setattr(N, "tem_executavel", lambda nome: nome != "osv-scanner")
    monkeypatch.setattr(P, "versao_do_programa", lambda nome: f"{nome} 1.0.0")
    itens = {i.nome: i for i in D.docker()}
    assert itens["Programa gitleaks"].estado == D.PRONTO and itens["Programa gitleaks"].detalhe == "gitleaks 1.0.0"
    assert itens["Programa osv-scanner"].estado == D.AVISO and itens["Programa osv-scanner"].trava == ("dependencias",)
    assert not any("Docker" in nome for nome in itens)
    monkeypatch.setattr(F.opengrep.shutil, "which", lambda nome: None)
    og = D.programa_opengrep()
    assert og.estado == D.AVISO and og.trava == ("sast",)


# ------------------------------------------------------------------ onde as coisas ficam
def test_na_imagem_o_relatorio_vai_para_a_pasta_montada(dentro):
    assert M.saida_padrao() == Path("/saida")


def test_fora_da_imagem_o_relatorio_continua_na_pasta_do_usuario(monkeypatch):
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    assert M.saida_padrao() == Path.home() / "depsnitch" / "relatorios"


def test_na_imagem_o_extrator_ja_compilado_nao_e_compilado_de_novo(dentro, monkeypatch, tmp_path):
    dll = tmp_path / "bin" / "Release" / "net8.0" / "depsnitch-estrutura.dll"
    dll.parent.mkdir(parents=True)
    dll.write_bytes(b"x")
    monkeypatch.setattr(E, "PROJETO_DO_EXTRATOR", tmp_path)
    monkeypatch.setattr(N, "rodar", lambda *a, **k: pytest.fail("nao devia compilar"))
    assert E.compilar_extrator() == (dll, "", 0.0)


def test_na_imagem_o_fim_de_linha_do_windows_nao_vira_arquivo_alterado(dentro, chamadas, tmp_path, monkeypatch):
    monkeypatch.setattr(N, "rodar", lambda cmd, **k: (chamadas.append(SimpleNamespace(cmd=cmd)), N.Saida(0, "x\n", "", 0.1))[1])
    N.repositorio_local(tmp_path)
    assert ["git", "-c", "core.autocrlf=true", "status", "--porcelain"] in [c.cmd for c in chamadas]


def test_fora_da_imagem_o_git_status_roda_com_a_configuracao_de_quem_chamou(monkeypatch, chamadas, tmp_path):
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    monkeypatch.setattr(N, "rodar", lambda cmd, **k: (chamadas.append(SimpleNamespace(cmd=cmd)), N.Saida(0, "x\n", "", 0.1))[1])
    N.repositorio_local(tmp_path)
    assert ["git", "status", "--porcelain"] in [c.cmd for c in chamadas]


# ------------------------------------------------------------------ as regras do Dockerfile
def test_toda_imagem_de_base_e_fixada_por_digest():
    bases_usadas = re.findall(r"^FROM (\S+)", DOCKERFILE, re.M) + re.findall(r"^ARG SDK=(\S+)", DOCKERFILE, re.M)
    de_fora = [b for b in bases_usadas if b != "${SDK}"]
    assert len(de_fora) == 5 and all(re.search(r"@sha256:[0-9a-f]{64}$", b) for b in de_fora), de_fora


def test_todo_programa_baixado_e_conferido_por_sha256_antes_de_entrar():
    baixados = len(re.findall(r"curl -fsSL -o", DOCKERFILE))
    assert baixados == 3 and DOCKERFILE.count("sha256sum -c -") == baixados
    for nome in ("GITLEAKS", "OSV", "OPENGREP"):
        assert re.search(rf"^ARG {nome}_VERSAO=\d+\.\d+\.\d+$", DOCKERFILE, re.M) and re.search(rf"^ARG {nome}_SHA256=[0-9a-f]{{64}}$", DOCKERFILE, re.M)


def test_as_versoes_da_imagem_sao_as_mesmas_que_o_depsnitch_usa_fora_dela():
    assert f"GITLEAKS_VERSAO={F.IMG_GITLEAKS.split(':v')[1]}" in DOCKERFILE and f"OSV_VERSAO={F.IMG_OSV.split(':v')[1]}" in DOCKERFILE
    # o opengrep da imagem e o mesmo que o depsnitch baixa fora dela (ADR-0063)
    assert f"OPENGREP_VERSAO={F.opengrep.VERSAO}" in DOCKERFILE
    assert f"OPENGREP_SHA256={F.opengrep.BINARIOS[('linux', 'x86_64')][1]}" in DOCKERFILE


def test_a_imagem_nao_roda_como_root_e_liga_o_modo():
    depois_do_usuario = DOCKERFILE.split("\nUSER depsnitch\n")[1]
    assert "USER root" not in depois_do_usuario and "DEPSNITCH_NA_IMAGEM=1" in depois_do_usuario
    assert 'ENTRYPOINT ["python", "-m", "depsnitch"]' in depois_do_usuario


def test_so_entra_na_imagem_o_que_o_depsnitch_precisa_para_rodar():
    ignorar = (RAIZ / ".dockerignore").read_text(encoding="utf-8")
    regras = [l for l in ignorar.splitlines() if l.strip() and not l.startswith("#")]
    assert regras[0] == "*" and {r for r in regras if r.startswith("!")} == {"!requirements.txt", "!depsnitch/", "!estrutura/"}
    copiados = re.findall(r"^COPY (?:--chown=\S+ )?(\S+) ", DOCKERFILE, re.M)
    assert [c for c in copiados if not c.startswith("--from")] == ["requirements.txt", "estrutura/", "depsnitch/"]


# ------------------------------------------------------------------ a distribuicao do app de desktop (AB#64)
def test_com_a_marca_da_distribuicao_o_extrator_nao_e_compilado_e_a_versao_vem_dela(monkeypatch, tmp_path):
    from depsnitch import etapa_estrutura as EE
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    marca = tmp_path / "depsnitch-versao.txt"
    marca.write_text("abc123 · app de desktop\n", encoding="utf-8")
    monkeypatch.setattr(N, "MARCA_DA_DISTRIBUICAO", marca)
    projeto = tmp_path / "estrutura" / "Depsnitch.Estrutura"
    dll = projeto / "bin" / "Release" / "net8.0" / "depsnitch-estrutura.dll"
    dll.parent.mkdir(parents=True)
    dll.write_bytes(b"x")
    monkeypatch.setattr(EE, "PROJETO_DO_EXTRATOR", projeto)
    monkeypatch.setattr(N, "rodar", lambda *a, **k: pytest.fail("a distribuicao pronta nao compila nada"))
    assert N.distribuicao_pronta() and EE.compilar_extrator() == (dll, "", 0.0)
    assert P._versao_do_depsnitch(tmp_path) == "abc123 · app de desktop"


def test_sem_a_marca_o_depsnitch_do_repositorio_continua_lendo_o_git(monkeypatch, tmp_path):
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    monkeypatch.setattr(N, "MARCA_DA_DISTRIBUICAO", tmp_path / "nao-existe.txt")
    assert not N.distribuicao_pronta()
    vistos = []
    monkeypatch.setattr(N, "rodar", lambda cmd, **k: vistos.append(cmd) or N.Saida(0, "f00d\n", "", 0.1))
    P._versao_do_depsnitch(tmp_path)
    assert vistos[0][:2] == ["git", "rev-parse"]


def test_na_distribuicao_do_app_as_ferramentas_rodam_como_programa_e_o_docker_nao_e_chamado(monkeypatch, chamadas, tmp_path):
    """AB#65: com a marca da distribuicao, o gitleaks e o osv-scanner rodam como programa, como dentro da imagem."""
    monkeypatch.delenv(N.VARIAVEL_DA_IMAGEM, raising=False)
    marca = tmp_path / "depsnitch-versao.txt"
    marca.write_text("abc · app de desktop", encoding="utf-8")
    monkeypatch.setattr(N, "MARCA_DA_DISTRIBUICAO", marca)
    monkeypatch.setattr(N, "tem_executavel", lambda nome: pytest.fail("nao devia procurar o docker"))
    assert N.ferramentas_como_programa() and N.docker_disponivel() == (True, N.DENTRO_DO_APP)
    N.rodar_container(F.IMG_GITLEAKS, ["detect", "--source", "/alvo"], tmp_path)
    assert chamadas[0].cmd == ["gitleaks", "detect", "--source", tmp_path.as_posix()] and chamadas[0].cwd == tmp_path
