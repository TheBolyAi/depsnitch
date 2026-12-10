"""Monorepo: uma corrida por modulo, cada um com o seu `.depsnitch.yml` (AB#10935, ADR-0044)."""
from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import __main__ as M
from depsnitch import doutor as D
from depsnitch import ferramentas as F
from depsnitch import modulo as MO
from depsnitch.nucleo import Achado, Severidade

YML = "dotnet:\n  solution: Loja.Pedidos.slnx\netapas: [testes]\n"


def arquivo(raiz: Path, caminho: str, texto: str = "") -> Path:
    p = raiz / caminho
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    return p


# ------------------------------------------------------------------ qual e o modulo
def test_o_modulo_e_a_pasta_do_depsnitch_yml_mais_perto_de_onde_o_depsnitch_foi_chamado(tmp_path):
    arquivo(tmp_path, "pedidos/.depsnitch.yml", YML)
    arquivo(tmp_path, "pedidos/src/Loja.Pedidos/Pedido.cs")
    assert MO.achar(tmp_path, tmp_path / "pedidos") == "pedidos"
    assert MO.achar(tmp_path, tmp_path / "pedidos" / "src" / "Loja.Pedidos") == "pedidos"       # de dentro de uma subpasta
    assert MO.achar(tmp_path, tmp_path) == "" and MO.achar(tmp_path, tmp_path / "estoque") == ""   # sem .depsnitch.yml no caminho


def test_na_raiz_com_depsnitch_yml_o_modulo_e_vazio_e_o_mais_perto_vence(tmp_path):
    arquivo(tmp_path, ".depsnitch.yml", YML)
    arquivo(tmp_path, "pedidos/.depsnitch.yml", YML)
    arquivo(tmp_path, "estoque/src/x.cs")
    assert MO.achar(tmp_path, tmp_path) == ""
    assert MO.achar(tmp_path, tmp_path / "estoque" / "src") == ""          # sobe ate a raiz
    assert MO.achar(tmp_path, tmp_path / "pedidos") == "pedidos"           # o da pasta vence o da raiz


def test_modulo_em_pasta_de_dois_niveis_e_pasta_fora_do_repositorio(tmp_path):
    arquivo(tmp_path, "servicos/pedidos/.depsnitch.yml", YML)
    assert MO.achar(tmp_path, tmp_path / "servicos" / "pedidos") == "servicos/pedidos"
    assert MO.achar(tmp_path / "servicos", tmp_path) == ""                 # pasta acima da raiz dada: nao e modulo


def test_lista_os_modulos_do_repositorio_sem_as_pastas_de_build(tmp_path):
    for pasta in ("voz", "pedidos", "servicos/estoque", "pedidos/bin/Debug", "node_modules/pacote", ".git/x"):
        arquivo(tmp_path, f"{pasta}/.depsnitch.yml", YML)
    arquivo(tmp_path, ".depsnitch.yml", YML)                                   # o da raiz nao e modulo: e o repositorio
    assert MO.outros(tmp_path) == ["pedidos", "servicos/estoque", "voz"]


@pytest.mark.parametrize("modulo, caminho, esta", [
    ("", "qualquer/coisa.cs", True), ("pedidos", "pedidos/src/a.cs", True), ("pedidos", "pedidos", True),
    ("pedidos", "pedidos\\tests\\Loja.Testes", True), ("pedidos", "pedidos-antigo/a.cs", False), ("pedidos", "estoque/a.cs", False),
    ("pedidos", "", False), ("servicos/pedidos", "servicos/pedidos/a.cs", True), ("servicos/pedidos", "servicos/a.cs", False),
])
def test_o_que_esta_dentro_do_modulo(modulo, caminho, esta):
    """`pedidos-antigo` nao esta dentro de `pedidos`: o que separa e a barra, nao o comeco do nome."""
    assert MO.dentro(modulo, caminho) is esta


# ------------------------------------------------------------------ os caminhos do .depsnitch.yml do modulo
def test_os_caminhos_do_depsnitch_yml_do_modulo_sao_relativos_a_pasta_dele():
    perfil = {"dotnet": {"solution": "Loja.Pedidos.slnx", "test_projects": ["tests/Loja.Testes", "tests\\Loja.Integracao"]},
              "sast": {"caminho": "web/src", "regras": ["p/react"]}, "etapas": ["testes"]}
    novo = MO.aplicar(perfil, "pedidos")
    assert novo["modulo"] == "pedidos" and novo["dotnet"]["solution"] == "pedidos/Loja.Pedidos.slnx"
    assert novo["dotnet"]["test_projects"] == ["pedidos/tests/Loja.Testes", "pedidos/tests/Loja.Integracao"]
    assert novo["sast"] == {"caminho": "pedidos/web/src", "regras": ["p/react"]}
    assert perfil["dotnet"]["solution"] == "Loja.Pedidos.slnx" and "modulo" not in perfil      # o original nao e mexido


def test_na_raiz_o_perfil_sai_igual_so_com_o_modulo_vazio():
    perfil = {"dotnet": {"solution": "Loja.sln"}, "etapas": ["testes"]}
    assert MO.aplicar(perfil, "") == {**perfil, "modulo": ""}
    assert MO.do_perfil(MO.aplicar(perfil, "")) == "" and MO.do_perfil({}) == "" and MO.do_perfil(MO.aplicar(perfil, "voz")) == "voz"


def test_sast_sem_caminho_declarado_vira_a_pasta_do_modulo_e_perfil_sem_dotnet_nao_quebra():
    assert MO.aplicar({"sast": {"regras": ["p/react"]}}, "web")["sast"]["caminho"] == "web"
    assert MO.aplicar({"etapas": ["segredos"]}, "voz") == {"etapas": ["segredos"], "modulo": "voz"}


def test_o_nome_da_corrida_de_um_modulo():
    assert MO.rotulo("loja", "") == "loja" and MO.rotulo("loja", "pedidos") == "loja-pedidos"
    assert MO.rotulo("loja", "servicos/pedidos") == "loja-servicos-pedidos"


# ------------------------------------------------------------------ as etapas olham so o modulo
def _teste(raiz: Path, pasta: str) -> None:
    arquivo(raiz, f"{pasta}/{Path(pasta).name}.csproj", '<Project><ItemGroup><PackageReference Include="Microsoft.NET.Test.Sdk" /></ItemGroup></Project>')


def test_a_etapa_de_testes_so_enxerga_os_projetos_de_teste_da_pasta_do_modulo(tmp_path):
    _teste(tmp_path, "pedidos/tests/Loja.Pedidos.Testes")
    _teste(tmp_path, "estoque/tests/Loja.Estoque.Testes")
    todos = F.projetos_de_teste(tmp_path)
    assert todos == ["estoque/tests/Loja.Estoque.Testes", "pedidos/tests/Loja.Pedidos.Testes"]
    assert [p for p in todos if MO.dentro("pedidos", p)] == ["pedidos/tests/Loja.Pedidos.Testes"]
    assert [p for p in todos if MO.dentro("", p)] == todos                 # na raiz, todos, como sempre
    fonte = Path(F.__file__).read_text(encoding="utf-8")
    assert "no_clone = [p for p in projetos_de_teste(alvo) if modulo.dentro(modulo.do_perfil(perfil), p)]" in fonte


def test_na_corrida_de_um_modulo_ficam_os_segredos_da_pasta_dele_e_os_outros_sao_ditos():
    """A regra da etapa `segredos`, com os mesmos passos dela: filtra pelo arquivo e conta o que ficou de fora."""
    achados = [Achado("gitleaks", "segredos", Severidade.CRITICA, "Segredo detectado: x", arquivo=a)
               for a in ("pedidos/appsettings.json", "estoque/chave.pem", ".github/regras.yml")]
    dentro = [a for a in achados if MO.dentro("pedidos", a.arquivo)]
    assert [a.arquivo for a in dentro] == ["pedidos/appsettings.json"] and len(achados) - len(dentro) == 2
    fonte = Path(F.__file__).read_text(encoding="utf-8")
    assert "segredo(s) em outras pastas do repositorio nao entram na corrida" in fonte
    assert '"/alvo" + (f"/{modulo.do_perfil(perfil)}" if modulo.do_perfil(perfil) else "")' in fonte      # o osv le so a pasta do modulo


def test_na_raiz_os_comandos_das_etapas_sao_os_de_sempre(monkeypatch, tmp_path):
    """Modulo vazio: o osv continua lendo /alvo. E o comando que as gravacoes dos golden conhecem."""
    vistos = []
    monkeypatch.setattr(F, "docker_disponivel", lambda: (True, "ok"))
    monkeypatch.setattr(F, "rodar_container", lambda imagem, args, alvo, **kw: vistos.append(args) or SimpleNamespace(
        out="", err="", codigo=1, expirou=True, duracao_s=0.1))
    F.dependencias_osv(tmp_path, {"modulo": ""})
    F.dependencias_osv(tmp_path, {})
    F.dependencias_osv(tmp_path, {"modulo": "pedidos"})
    assert [a[-1] for a in vistos] == ["/alvo", "/alvo", "/alvo/pedidos"]


# ------------------------------------------------------------------ de ponta a ponta, num repositorio de verdade
def _git(pasta: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=pasta, check=True, capture_output=True)


@pytest.fixture
def monorepo(tmp_path):
    raiz = tmp_path / "loja"
    arquivo(raiz, "pedidos/.depsnitch.yml", YML)
    arquivo(raiz, "pedidos/Loja.Pedidos.slnx", "<Solution />")
    arquivo(raiz, "estoque/.depsnitch.yml", YML.replace("Pedidos", "Estoque"))
    arquivo(raiz, "LEIAME.md", "loja")
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "teste@exemplo.com")
    _git(raiz, "config", "user.name", "Teste")
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "inicio")
    return raiz


def _corrida(pasta: Path, tmp_path: Path):
    return M._corrida_do_repositorio(SimpleNamespace(repo=str(pasta), ref=None, saida=str(tmp_path / "saida"), perfil=None))


def test_chamado_de_dentro_do_modulo_o_depsnitch_usa_o_depsnitch_yml_dele(monorepo, tmp_path, capsys):
    c = _corrida(monorepo / "pedidos", tmp_path)
    try:
        assert c.rotulo == "loja-pedidos" and c.perfil["modulo"] == "pedidos"
        assert c.perfil["dotnet"]["solution"] == "pedidos/Loja.Pedidos.slnx" and (c.alvo / c.perfil["dotnet"]["solution"]).is_file()
        assert c.raiz_local == monorepo / "pedidos"                           # e la que o --historico grava
        assert "modulo pedidos: vale o .depsnitch.yml dessa pasta" in capsys.readouterr().out
    finally:
        M.apagar_arvore(c.alvo.parent)


def test_na_raiz_de_um_monorepo_sem_depsnitch_yml_o_erro_lista_os_modulos(monorepo, tmp_path, capsys):
    with pytest.raises(SystemExit) as saiu:
        _corrida(monorepo, tmp_path)
    erro = capsys.readouterr().err
    assert saiu.value.code == M.ERRO_DEPSNITCH
    assert "Este repositorio tem .depsnitch.yml em 2 pasta(s): estoque, pedidos." in erro and "o depsnitch roda uma vez por modulo" in erro


def test_depsnitch_yml_de_modulo_que_nao_foi_commitado_nao_existe_para_o_depsnitch(monorepo, tmp_path, capsys):
    """O depsnitch analisa o que esta commitado. Um `.depsnitch.yml` novo, so na pasta de trabalho, ainda nao vale."""
    arquivo(monorepo, "voz/.depsnitch.yml", YML)
    with pytest.raises(SystemExit):
        _corrida(monorepo / "voz", tmp_path)
    assert "estoque, pedidos" in capsys.readouterr().err                       # e o erro mostra os que valem


def test_o_doutor_confere_o_depsnitch_yml_do_modulo_e_na_raiz_aponta_os_modulos(monorepo):
    do_modulo = {i.nome: i for i in D.repositorio(monorepo / "pedidos")}
    assert do_modulo[".depsnitch.yml"].estado == "pronto" and do_modulo[".depsnitch.yml"].detalhe.startswith("do módulo pedidos; válido")
    assert (do_modulo["Solution"].estado, do_modulo["Solution"].detalhe) == ("pronto", "pedidos/Loja.Pedidos.slnx")
    da_raiz, = D.repositorio(monorepo)
    assert da_raiz.estado == "falta" and "que tem módulos: estoque, pedidos" in da_raiz.detalhe and "uma vez por módulo" in da_raiz.resolver
    sem_solution = {i.nome: i for i in D.repositorio(monorepo / "estoque")}
    assert sem_solution["Solution"].estado == "falta"                         # estoque/Loja.Estoque.slnx nao existe


def test_modulo_sem_teste_na_pasta_diz_modulo_e_nao_repositorio():
    """Achado no produto real: o maior modulo nao tem teste na pasta dele; os testes ficam numa pasta da raiz."""
    fonte = Path(F.__file__).read_text(encoding="utf-8")
    assert 'f"Modulo {mod} sem nenhum projeto de teste na pasta dele" if mod else "Repositorio .NET sem nenhum projeto de teste"' in fonte
    assert "dotnet.test_projects com o caminho a partir desta pasta (ex.: ../tests/X)" in fonte


# ------------------------------------------------------------------ testes do modulo em outra pasta (AB#88)
def test_o_projeto_de_teste_do_modulo_pode_morar_em_outra_pasta_do_repositorio():
    """Decisao do arquiteto em 09/12/2026: num monorepo, os testes de um modulo podem ficar numa pasta comum
    (`tests/isolamento`). O caminho e escrito a partir da pasta do modulo e sai relativo a raiz, sem `..`."""
    perfil = MO.aplicar({"dotnet": {"solution": "Loja.Pedidos.slnx",
                                    "test_projects": ["tests/Loja.Pedidos.Testes", "../tests/isolamento/Loja.Pedidos.Isolamento"]}},
                        "pedidos")
    assert perfil["dotnet"] == {"solution": "pedidos/Loja.Pedidos.slnx",
                                "test_projects": ["pedidos/tests/Loja.Pedidos.Testes", "tests/isolamento/Loja.Pedidos.Isolamento"]}
    assert MO.aplicar({"dotnet": {"test_projects": ["./tests/A"]}}, "")["dotnet"]["test_projects"] == ["tests/A"]


@pytest.mark.parametrize("modulo, caminho", [("pedidos", "../../fora/Testes"), ("", "../fora"), ("pedidos", "/etc/Testes"),
                                             ("pedidos", "C:/Testes")])
def test_caminho_que_sai_do_repositorio_e_recusado(modulo, caminho):
    with pytest.raises(MO.configuracao.ErroDeConfiguracao, match="sai do repositorio"):
        MO.aplicar({"dotnet": {"test_projects": [caminho]}}, modulo)


def test_a_etapa_de_testes_roda_o_projeto_listado_fora_da_pasta_do_modulo(monkeypatch, tmp_path):
    arquivo(tmp_path, "pedidos/Loja.Pedidos.slnx", "<Solution />")
    _teste(tmp_path, "tests/isolamento/Loja.Pedidos.Isolamento")
    _teste(tmp_path, "estoque/tests/Loja.Estoque.Testes")
    comandos = []

    def rodar(cmd, cwd=None, timeout=None, **kw):
        comandos.append(cmd)
        return SimpleNamespace(out="", err="", codigo=0, expirou=False, duracao_s=0.1)
    monkeypatch.setattr(F, "rodar", rodar)
    monkeypatch.setattr(F, "tem_executavel", lambda nome: True)
    perfil = MO.aplicar({"dotnet": {"solution": "Loja.Pedidos.slnx",
                                    "test_projects": ["../tests/isolamento/Loja.Pedidos.Isolamento"]}}, "pedidos")
    r = F.build_e_testes(tmp_path, perfil)
    testados = [c[2] for c in comandos if c[:2] == ["dotnet", "test"]]
    assert testados == [str(tmp_path / "tests/isolamento/Loja.Pedidos.Isolamento")]
    regras = {a.regra for a in r.achados}
    assert "teste-ausente-no-clone" not in regras and "sem-projeto-de-teste" not in regras
    assert "teste-fora-do-perfil" not in regras            # o projeto do estoque e de outro modulo: nao e cobrado aqui
