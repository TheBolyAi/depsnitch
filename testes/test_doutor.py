"""`depsnitch doutor`: confere se a maquina esta pronta, e diz o que falta (AB#10925, ADR-0036)."""
from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import doutor as D
from depsnitch import ferramentas as F


@pytest.fixture(autouse=True)
def sem_base_local(tmp_path, monkeypatch):
    monkeypatch.setenv("DEPSNITCH_BASES", str(tmp_path / "bases-vazias"))


def saida(out="", codigo=0):
    return SimpleNamespace(out=out, err="", codigo=codigo, expirou=False, duracao_s=0.1)


class Maquina:
    """O que os comandos de consulta respondem. Guarda o que foi rodado, para provar que nada mais foi."""

    def __init__(self, monkeypatch, *, no_path=("git", "dotnet", "docker"), sdks="10.0.403 [C:\\dotnet\\sdk]\n",
                 ferramentas_dotnet="Id do Pacote      Versão      Comandos\n----\ncyclonedx      5.5.0      dotnet-CycloneDX\n",
                 docker=(True, "27.4.0"), imagens=(F.IMG_GITLEAKS, F.IMG_OSV)):
        self.rodados: list[list[str]] = []
        self.sdks, self.ferramentas_dotnet, self.imagens = sdks, ferramentas_dotnet, imagens
        monkeypatch.setattr(D.nucleo, "tem_executavel", lambda nome: nome in no_path)
        monkeypatch.setattr(D.nucleo, "docker_disponivel", lambda: docker)
        monkeypatch.setattr(D.nucleo, "rodar", self.rodar)

    def rodar(self, cmd, cwd=None, timeout=0):
        self.rodados.append(cmd)
        if cmd[:2] == ["git", "--version"]:
            return saida("git version 2.52.0\n")
        if cmd == ["dotnet", "--list-sdks"]:
            return saida(self.sdks)
        if cmd == ["dotnet", "tool", "list", "-g"]:
            return saida(self.ferramentas_dotnet)
        if cmd[:3] == ["docker", "image", "inspect"]:
            return saida("sha256:abc", 0 if cmd[-1] in self.imagens else 1)
        raise AssertionError(f"o doutor rodou um comando que não é de consulta: {cmd}")


def por_nome(itens):
    return {i.nome: i for i in itens}


# ------------------------------------------------------------------ python
def test_python_na_versao_testada_e_com_as_dependencias_esta_pronto():
    itens = D.python((3, 13, 1), lambda m: True)
    assert [(i.nome, i.estado, i.detalhe) for i in itens] == [("Python", "pronto", "3.13.1"), ("Dependências do Python", "pronto", "pyyaml, jsonschema")]


def test_python_abaixo_do_testado_e_aviso_e_abaixo_do_minimo_e_falta():
    assert D.python((3, 12, 0), lambda m: True)[0].estado == "aviso"
    velho = D.python((3, 9, 7), lambda m: True)[0]
    assert velho.estado == "falta" and velho.trava == ("todas",) and "3.11" in velho.detalhe


def test_dependencia_do_python_que_falta_diz_qual_e_como_instalar():
    item = D.python((3, 13, 1), lambda m: m != "jsonschema")[1]
    assert (item.estado, item.detalhe, item.resolver) == ("falta", "não instalado: jsonschema", "na pasta do depsnitch: pip install -r requirements.txt")


# ------------------------------------------------------------------ git, dotnet e as ferramentas dele
def test_maquina_completa_fica_toda_pronta_e_so_roda_comando_de_consulta(monkeypatch, tmp_path):
    m = Maquina(monkeypatch)
    itens = [D.git(), D.dotnet(), D.cyclonedx(True), D.extrator(True, tmp_path / "nao-existe.dll"), *D.docker()]
    estados = {i.nome: (i.estado, i.detalhe) for i in itens}
    assert estados["git"] == ("pronto", "2.52.0") and estados["SDK do .NET"] == ("pronto", "10.0.403")
    assert estados["CycloneDX (SBOM)"] == ("pronto", "5.5.0") and estados["Docker"] == ("pronto", "27.4.0")
    assert estados["Imagem do gitleaks"] == ("pronto", F.IMG_GITLEAKS)
    assert estados["Extrator de estrutura"][0] == "aviso"                 # nao compilado: a primeira corrida compila
    proibidos = {"pull", "install", "restore", "build", "run", "rm", "push", "clone", "fetch"}
    assert not [c for c in m.rodados if proibidos.intersection(c)], "o doutor não baixa, não instala e não altera nada"


def test_sem_git_falta_e_trava_tudo(monkeypatch):
    Maquina(monkeypatch, no_path=("dotnet", "docker"))
    assert (D.git().estado, D.git().trava) == ("falta", ("todas",))


def test_sem_dotnet_faltam_as_etapas_de_dotnet_o_sbom_e_o_extrator(monkeypatch):
    Maquina(monkeypatch, no_path=("git", "docker"))
    sdk = D.dotnet()
    assert sdk.estado == "falta" and sdk.trava == D.ETAPAS_DOTNET and "PATH" in sdk.detalhe
    assert D.cyclonedx(False).estado == "falta" and D.extrator(False).estado == "falta"


def test_dotnet_so_com_runtime_nao_serve(monkeypatch):
    Maquina(monkeypatch, sdks="")
    item = D.dotnet()
    assert item.estado == "falta" and "sem SDK" in item.detalhe and "não só o runtime" in item.resolver


def test_le_varias_versoes_do_sdk_inclusive_previa():
    listagem = "8.0.416 [C:\\Program Files\\dotnet\\sdk]\n10.0.100-rc.1.25451.107 [C:\\Program Files\\dotnet\\sdk]\n\n10.0.403 [/usr/share/dotnet/sdk]\n"
    assert D.sdks(listagem) == ["8.0.416", "10.0.100-rc.1.25451.107", "10.0.403"] and D.sdks("") == []


def test_sem_a_ferramenta_do_sbom_falta_e_diz_o_comando(monkeypatch):
    Maquina(monkeypatch, ferramentas_dotnet="Id do Pacote      Versão      Comandos\n----\n")
    item = D.cyclonedx(True)
    assert (item.estado, item.trava, item.resolver) == ("falta", ("sbom",), "dotnet tool install --global CycloneDX")


def test_extrator_ja_compilado_esta_pronto(tmp_path):
    dll = tmp_path / "depsnitch-estrutura.dll"
    dll.write_bytes(b"x")
    assert D.extrator(True, dll).estado == "pronto"


# ------------------------------------------------------------------ docker
@pytest.mark.parametrize("motivo, como", [
    ("docker nao esta no PATH", "instale o Docker"),
    ("daemon do Docker nao respondeu (Docker Desktop fechado?)", "abra o Docker Desktop e espere ele dizer que está rodando"),
])
def test_sem_docker_falta_diz_o_que_trava_e_nao_pergunta_pelas_imagens(monkeypatch, motivo, como):
    m = Maquina(monkeypatch, docker=(False, motivo))
    itens = D.docker()
    assert len(itens) == 1 and (itens[0].estado, itens[0].detalhe, itens[0].resolver) == ("falta", motivo, como)
    assert itens[0].trava == ("segredos", "dependencias", "a versão que corrige os pacotes") and m.rodados == []  # o sast nao usa Docker (ADR-0063)


def test_imagem_que_nao_esta_na_maquina_e_aviso_com_o_comando_para_baixar(monkeypatch):
    Maquina(monkeypatch, imagens=(F.IMG_GITLEAKS,))
    itens = por_nome(D.docker())
    assert itens["Imagem do gitleaks"].estado == "pronto"
    osv = itens["Imagem do osv-scanner"]
    assert osv.estado == "aviso" and osv.resolver.endswith(f"docker pull {F.IMG_OSV}") and "etapa dependencias" in osv.resolver


# ------------------------------------------------------------------ o repositorio da pasta
def _git(pasta: Path, *args: str):
    subprocess.run(["git", *args], cwd=pasta, check=True, capture_output=True)


def _repo(tmp_path: Path, yml: str | None, sln: bool = True) -> Path:
    raiz = tmp_path / "loja"
    raiz.mkdir()
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "teste@exemplo.com")
    _git(raiz, "config", "user.name", "Teste")
    (raiz / "LEIAME.md").write_text("loja", encoding="utf-8")
    if yml is not None:
        (raiz / ".depsnitch.yml").write_text(yml, encoding="utf-8")
    if sln:
        (raiz / "Loja.sln").write_text("", encoding="utf-8")
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "inicio")
    return raiz


def test_repositorio_com_depsnitch_yml_valido_e_solution_esta_pronto(tmp_path):
    itens = por_nome(D.repositorio(_repo(tmp_path, "dotnet:\n  solution: Loja.sln\netapas: [testes, sbom]\n")))
    assert itens[".depsnitch.yml"].estado == "pronto" and itens[".depsnitch.yml"].detalhe == "válido; etapas: testes, sbom"
    assert (itens["Solution"].estado, itens["Solution"].detalhe) == ("pronto", "Loja.sln") and "Alterações não commitadas" not in itens


def test_pasta_que_nao_e_repositorio_e_aviso(tmp_path):
    item, = D.repositorio(tmp_path)
    assert item.estado == "aviso" and "não é um repositório git" in item.detalhe


def test_sem_depsnitch_yml_falta_e_diz_onde_esta_o_modelo(tmp_path):
    item, = D.repositorio(_repo(tmp_path, None))
    assert (item.nome, item.estado, item.trava) == (".depsnitch.yml", "falta", ("todas",)) and "perfis/_modelo-dotnet.yml" in item.resolver


def test_depsnitch_yml_invalido_diz_o_mesmo_erro_que_o_executar_diria(tmp_path):
    from depsnitch import configuracao

    yml = "dotnet:\n  solution: Loja.sln\netapas: [etapa-que-nao-existe]\n"
    with pytest.raises(configuracao.ErroDeConfiguracao) as erro:
        configuracao.ler(yml, configuracao.ETAPAS_CONHECIDAS)      # as mesmas da corrida (AB#79)
    item, = D.repositorio(_repo(tmp_path, yml))
    assert item.estado == "falta" and item.detalhe == str(erro.value)


def test_solution_que_nao_existe_falta(tmp_path):
    itens = por_nome(D.repositorio(_repo(tmp_path, "dotnet:\n  solution: Loja.sln\n", sln=False)))
    assert itens["Solution"].estado == "falta" and itens["Solution"].trava == D.ETAPAS_DOTNET


def test_alteracao_nao_commitada_e_aviso_porque_o_depsnitch_analisa_o_commitado(tmp_path):
    raiz = _repo(tmp_path, "dotnet:\n  solution: Loja.sln\n")
    (raiz / "LEIAME.md").write_text("mudei", encoding="utf-8")
    item = por_nome(D.repositorio(raiz))["Alterações não commitadas"]
    assert item.estado == "aviso" and item.detalhe == "1 arquivo(s)" and "commite antes de rodar" in item.resolver


# ------------------------------------------------------------------ o resultado
def test_o_codigo_e_0_com_aviso_e_1_quando_falta_algo():
    pronto, aviso, falta = D.Item("a", D.PRONTO), D.Item("b", D.AVISO), D.Item("c", D.FALTA)
    assert D.codigo([pronto]) == 0 and D.codigo([pronto, aviso]) == 0 and D.codigo([pronto, aviso, falta]) == 1 and D.codigo([]) == 0


def test_o_texto_mostra_o_estado_o_que_trava_e_o_que_fazer():
    itens = [D.Item("git", D.PRONTO, "2.52.0"),
             D.Item("Docker", D.FALTA, "daemon parado", ("segredos", "sast"), "abra o Docker Desktop"),
             D.Item("Imagem do osv-scanner", D.AVISO, "não está na máquina", (), "docker pull x")]
    saida_ = D.texto(itens)
    assert "  pronto  git: 2.52.0\n" in saida_
    assert "  falta   Docker: daemon parado\n          sem isto não roda: segredos, sast\n          o que fazer: abra o Docker Desktop\n" in saida_
    assert saida_.endswith('[depsnitch] doutor: falta(m) 1 item(ns) e há 1 aviso(s). Resolva o que está marcado como "falta" e rode de novo.')
    assert D.texto(itens[:1]).endswith("[depsnitch] doutor: a máquina está pronta.")
    assert D.texto([itens[0], itens[2]]).endswith("[depsnitch] doutor: a máquina está pronta, com 1 aviso(s).")


def test_conferir_junta_tudo_e_pula_o_repositorio_quando_nao_ha_git(monkeypatch, tmp_path):
    Maquina(monkeypatch, no_path=("dotnet", "docker"))
    nomes = [i.nome for i in D.conferir(tmp_path)]
    assert nomes[:3] == ["Python", "Dependências do Python", "git"] and "Docker" in nomes
    assert ".depsnitch.yml" not in nomes and "Repositório" not in nomes


def test_o_comando_devolve_o_codigo_e_imprime_o_texto(monkeypatch, tmp_path, capsys):
    from depsnitch import __main__ as M

    monkeypatch.setattr(M.doutor, "conferir", lambda pasta: [D.Item("Docker", D.FALTA, "daemon parado")])
    assert M.cmd_doutor(SimpleNamespace(repo=str(tmp_path))) == 1
    assert "falta   Docker: daemon parado" in capsys.readouterr().out


def test_o_doutor_aceita_toda_etapa_que_a_corrida_aceita(tmp_path):
    """Ate 08/12/2026 o doutor nao conhecia a cobertura e dizia invalido um .depsnitch.yml que a corrida aceitava (AB#79)."""
    itens = por_nome(D.repositorio(_repo(tmp_path, "dotnet:\n  solution: Loja.sln\netapas: [testes, cobertura]\n")))
    assert itens[".depsnitch.yml"].estado == D.PRONTO and "cobertura" in itens[".depsnitch.yml"].detalhe
