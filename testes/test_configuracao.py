"""`.depsnitch.yml` no repositorio do produto (V1 #1): leitura, validacao e a copia do commit analisado."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from depsnitch import configuracao as C
from depsnitch import ferramentas as F
from depsnitch import nucleo as N
from depsnitch.nucleo import Saida

ETAPAS = frozenset({"segredos", "testes", "sbom", "estrutura"})
MINIMO = "dotnet:\n  solution: Produto.sln\n"


def test_minimo_recebe_as_etapas_padrao_e_fica_em_modo_relatorio():
    perfil = C.ler(MINIMO, frozenset(C.ETAPAS_PADRAO))
    assert perfil["etapas"] == list(C.ETAPAS_PADRAO)
    assert perfil["dotnet"] == {"solution": "Produto.sln"}          # sem test_projects: o depsnitch acha sozinho
    assert "politica" not in perfil                                  # sem politica, nenhum gate barra


def test_exemplo_da_documentacao_e_valido():
    perfil = C.ler(C.EXEMPLO, frozenset(C.ETAPAS_PADRAO))
    assert perfil["politica"] == {"modo": "portao", "regras": ["G1", "G2"]}


def test_etapas_e_politica_do_arquivo_valem():
    perfil = C.ler(MINIMO + "etapas: [segredos, testes]\npolitica:\n  modo: portao\n  regras: [G2]\n", ETAPAS)
    assert perfil["etapas"] == ["segredos", "testes"] and perfil["politica"]["regras"] == ["G2"]


@pytest.mark.parametrize("texto, trecho", [
    (None, "nao tem .depsnitch.yml na raiz"),
    ("", "esta vazio"),
    ("- so\n- uma lista\n", "nao e um mapa"),
    ("dotnet: [", "nao e YAML valido"),
    ("nome: Produto\n", "falta dotnet.solution"),
    ("dotnet:\n  solution: ''\n", "falta dotnet.solution"),
    (MINIMO + "etapas: []\n", "ao menos uma etapa"),
    # etapa com nome errado nao pode ser ignorada em silencio: seria verificacao que nao rodou
    (MINIMO + "etapas: [segredos, testess]\n", "etapas desconhecidas: testess"),
    (MINIMO + "politica:\n  modo: portao\n", "portao sem nenhuma regra"),
    (MINIMO + "politica:\n  modo: portao\n  regras: [G9]\n", "regras desconhecidas"),
    (MINIMO + "politica: portao\n", "politica tem de ser um mapa"),
    ("dotnet:\n  solution: P.sln\n  test_projects: tests\n", "tem de ser uma lista"),
])
def test_arquivo_invalido_diz_o_que_esta_errado(texto, trecho):
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.ler(texto, ETAPAS)


def test_arquivo_ausente_mostra_o_exemplo_a_copiar():
    with pytest.raises(C.ErroDeConfiguracao) as erro:
        C.ler(None, ETAPAS)
    assert "solution: <arquivo>.sln" in str(erro.value)


# ------------------------------------------------------------------ projetos de teste achados sozinhos
def _build_ok(monkeypatch, tmp_path, perfil_dotnet):
    (tmp_path / "App.sln").write_text("", encoding="utf-8")
    teste = tmp_path / "tests" / "App.Tests"
    teste.mkdir(parents=True)
    (teste / "App.Tests.csproj").write_text('<Project><PackageReference Include="Microsoft.NET.Test.Sdk" /></Project>', encoding="utf-8")
    chamadas = []

    def fake(cmd, cwd=None, timeout=0):
        chamadas.append(cmd)
        return Saida(0, "  App -> x\\App.dll", "", 1.0)
    monkeypatch.setattr(F, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(F, "rodar", fake)
    r = F.build_e_testes(tmp_path, {"dotnet": perfil_dotnet})
    return r, [c for c in chamadas if c[:2] == ["dotnet", "test"]]


def test_sem_a_chave_test_projects_todo_projeto_de_teste_do_clone_roda(monkeypatch, tmp_path):
    r, testes = _build_ok(monkeypatch, tmp_path, {"solution": "App.sln"})
    assert len(testes) == 1 and testes[0][2].endswith("App.Tests")
    assert "teste-fora-do-perfil" not in {a.regra for a in r.achados}


def test_com_a_chave_vazia_vale_a_lista_e_o_projeto_fora_dela_e_acusado(monkeypatch, tmp_path):
    r, testes = _build_ok(monkeypatch, tmp_path, {"solution": "App.sln", "test_projects": []})
    assert testes == []
    assert "teste-fora-do-perfil" in {a.regra for a in r.achados}


# ------------------------------------------------------------------ repositorio local e copia do commit (git de verdade)
def _git(pasta: Path, *args: str) -> str:
    base = ["git", "-c", "user.name=fx", "-c", "user.email=fx@example.invalid", "-c", "core.autocrlf=false"]
    return subprocess.run(base + list(args), cwd=pasta, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    raiz = tmp_path / "meu produto"                      # espaco no nome, de proposito
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "main")
    (raiz / ".depsnitch.yml").write_text(MINIMO, encoding="utf-8")
    (raiz / "a.txt").write_text("commitado\n", encoding="utf-8")
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "c1")
    yield raiz
    N.apagar_arvore(tmp_path)


def test_repositorio_local_le_commit_branch_e_alteracao_pendente(repo):
    local = N.repositorio_local(repo)
    assert local.raiz.name == "meu produto" and local.branch == "main" and len(local.commit) == 40
    assert (local.origem, local.nao_commitados) == ("", 0)
    (repo / "a.txt").write_text("mexido\n", encoding="utf-8")
    (repo / "novo.txt").write_text("x\n", encoding="utf-8")
    assert N.repositorio_local(repo / ".").nao_commitados == 2


def test_fora_de_repositorio_o_erro_diz_o_que_fazer(tmp_path):
    with pytest.raises(RuntimeError, match="nao esta dentro de um repositorio git"):
        N.repositorio_local(tmp_path)


def test_a_copia_tem_so_o_que_esta_commitado_e_nao_mexe_na_origem(repo, tmp_path):
    commit = N.repositorio_local(repo).commit
    (repo / "a.txt").write_text("mexido e nao commitado\n", encoding="utf-8")
    (repo / "novo.txt").write_text("x\n", encoding="utf-8")
    alvo = N.clonar_commit(repo, commit, tmp_path / "copia")
    assert (alvo / "a.txt").read_text(encoding="utf-8") == "commitado\n"
    assert not (alvo / "novo.txt").exists() and (alvo / ".depsnitch.yml").exists()
    assert _git(alvo, "rev-parse", "HEAD") == commit
    assert (repo / "a.txt").read_text(encoding="utf-8") == "mexido e nao commitado\n"   # a origem fica como estava


def test_a_copia_funciona_com_head_solto(repo, tmp_path):
    primeiro = N.repositorio_local(repo).commit
    (repo / "a.txt").write_text("segundo\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "c2")
    _git(repo, "checkout", "-q", "--detach", primeiro)
    local = N.repositorio_local(repo)
    assert local.branch == "" and local.commit == primeiro
    alvo = N.clonar_commit(repo, local.commit, tmp_path / "copia")
    assert (alvo / "a.txt").read_text(encoding="utf-8") == "commitado\n"


# ------------------------------------------------------------------ limiares de arquitetura (AB#10892, ADR-0018)
def test_sem_o_bloco_valem_os_limiares_de_partida():
    perfil = C.ler(MINIMO, ETAPAS)
    assert C.limiares_de_arquitetura(perfil) == {"complexidadeDeFonte": 15, "complexidadeIl": 20, "linhasLogicas": 20, "parametros": 5,
        "aninhamentoDeFonte": 4, "variaveis": 8, "distancia": 0.7,
        "profundidadeDeHeranca": 6, "dependenciasDoTipo": 50, "lcom": 0.8, "lcomHs": 1.0}


def test_limiar_declarado_troca_so_o_dele():
    perfil = C.ler(MINIMO + "arquitetura:\n  limiares:\n    complexidade_de_fonte: 10\n    distancia: 0.5\n"
                            "    dependencias_do_tipo: 30\n    lcom_hs: 0.9\n    aninhamento: 6\n", ETAPAS)
    assert C.limiares_de_arquitetura(perfil) == {
        "complexidadeDeFonte": 10, "complexidadeIl": 20, "linhasLogicas": 20, "parametros": 5,
        "aninhamentoDeFonte": 6, "variaveis": 8, "distancia": 0.5,
        "profundidadeDeHeranca": 6, "dependenciasDoTipo": 30, "lcom": 0.8, "lcomHs": 0.9}


def test_as_onze_chaves_do_arquivo_tem_limiar_de_partida_e_vice_versa():
    """Chave aceita sem limiar por tras seria promessa falsa; limiar sem chave nao poderia ser trocado."""
    from depsnitch.arquitetura import metricas
    assert sorted(C.LIMIARES_DE_ARQUITETURA.values()) == sorted(metricas.LIMIARES_PADRAO)
    assert len(C.LIMIARES_DE_ARQUITETURA) == 11


def test_bloco_vazio_e_o_mesmo_que_nao_ter_bloco():
    for bloco in ("arquitetura:\n", "arquitetura:\n  limiares:\n", "arquitetura:\n  limiares: {}\n"):
        assert C.limiares_de_arquitetura(C.ler(MINIMO + bloco, ETAPAS))["complexidadeDeFonte"] == 15


@pytest.mark.parametrize("bloco, trecho", [
    ("arquitetura: limiares\n", "arquitetura tem de ser um mapa"),
    ("arquitetura:\n  limiares: [15]\n", "arquitetura.limiares tem de ser um mapa"),
    ("arquitetura:\n  regras: {}\n", "chaves desconhecidas em arquitetura: regras"),
    # nome errado nao pode ser ignorado: o dev acharia que apertou a regua
    ("arquitetura:\n  limiares:\n    complexidade: 10\n", "limiares desconhecidos em arquitetura.limiares: complexidade "),
    # o nome do codigo (TypeCe) nao e o nome publico
    ("arquitetura:\n  limiares:\n    tipo_ce: 40\n", "limiares desconhecidos em arquitetura.limiares: tipo_ce"),
    ("arquitetura:\n  limiares:\n    lcom: 1.2\n", "arquitetura.limiares.lcom vai de 0 a 1"),
    ("arquitetura:\n  limiares:\n    lcom_hs: 2.5\n", "arquitetura.limiares.lcom_hs vai de 0 a 2"),
    ("arquitetura:\n  limiares:\n    profundidade_de_heranca: 0\n", "numero maior que zero"),
    ("arquitetura:\n  limiares:\n    parametros: 0\n", "arquitetura.limiares.parametros tem de ser um numero maior que zero"),
    ("arquitetura:\n  limiares:\n    parametros: -3\n", "numero maior que zero"),
    ("arquitetura:\n  limiares:\n    parametros: cinco\n", "numero maior que zero"),
    ("arquitetura:\n  limiares:\n    parametros: true\n", "numero maior que zero"),
    ("arquitetura:\n  limiares:\n    parametros: .nan\n", "numero maior que zero"),
    ("arquitetura:\n  limiares:\n    parametros:\n", "numero maior que zero"),
    ("arquitetura:\n  limiares:\n    distancia: 1.5\n", "distancia vai de 0 a 1"),
])
def test_bloco_de_arquitetura_invalido_diz_o_que_esta_errado(bloco, trecho):
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.ler(MINIMO + bloco, ETAPAS)
    # o perfil de `perfis/` nao passa pelo `ler`: a funcao que a etapa chama acusa o mesmo erro
    import yaml
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.limiares_de_arquitetura(yaml.safe_load(MINIMO + bloco))


# ------------------------------------------------------------------ camadas (AB#10904, ADR-0019)
CAMADAS = ("arquitetura:\n  camadas:\n    dominio:\n      assemblies: [Core]\n"
           "    api:\n      namespaces: ['Loja.Api.*', Loja.Contratos]\n"
           "    infra:\n      assemblies: [Infra]\n      namespaces: [Loja.Dados.*]\n")


def test_sem_o_bloco_nao_ha_camada():
    assert C.camadas_de_arquitetura(C.ler(MINIMO, ETAPAS)) == {}
    assert C.camadas_de_arquitetura(C.ler(MINIMO + "arquitetura:\n  camadas:\n", ETAPAS)) == {}
    assert C.camadas_de_arquitetura(C.ler(MINIMO + "arquitetura:\n  camadas: {}\n", ETAPAS)) == {}


def test_camadas_declaradas_saem_na_ordem_do_arquivo_com_as_duas_listas():
    camadas = C.camadas_de_arquitetura(C.ler(MINIMO + CAMADAS, ETAPAS))
    assert list(camadas) == ["dominio", "api", "infra"]
    assert camadas["dominio"] == {"assemblies": ["Core"], "namespaces": []}
    assert camadas["api"] == {"assemblies": [], "namespaces": ["Loja.Api.*", "Loja.Contratos"]}
    assert camadas["infra"] == {"assemblies": ["Infra"], "namespaces": ["Loja.Dados.*"]}


def test_camadas_e_limiares_convivem_no_mesmo_bloco():
    perfil = C.ler(MINIMO + CAMADAS + "  limiares:\n    parametros: 7\n", ETAPAS)
    assert C.limiares_de_arquitetura(perfil)["parametros"] == 7 and len(C.camadas_de_arquitetura(perfil)) == 3


@pytest.mark.parametrize("bloco, trecho", [
    ("camadas: [dominio]\n", "arquitetura.camadas tem de ser um mapa"),
    ("camadas:\n    dominio: Core\n", "arquitetura.camadas.dominio tem de ser um mapa com assemblies ou namespaces"),
    ("camadas:\n    dominio:\n      assembly: [Core]\n", "chaves desconhecidas em arquitetura.camadas.dominio: assembly"),
    ("camadas:\n    dominio: {}\n", "arquitetura.camadas.dominio nao diz o que e a camada"),
    ("camadas:\n    dominio:\n      assemblies: []\n", "nao diz o que e a camada"),
    ("camadas:\n    dominio:\n      assemblies: Core\n", "arquitetura.camadas.dominio.assemblies tem de ser uma lista de nomes"),
    ("camadas:\n    dominio:\n      namespaces: [1, 2]\n", "namespaces tem de ser uma lista de nomes"),
    ("camadas:\n    dominio:\n      assemblies: ['Loja.*']\n", "Assembly e pelo nome exato"),
    ("camadas:\n    dominio:\n      namespaces: ['Loja.*.Dominio']\n", "tem '\\*' fora do lugar"),
    ("camadas:\n    dominio:\n      namespaces: ['*']\n", "fora do lugar"),
    ("camadas:\n    dominio:\n      namespaces: ['Loja*']\n", "fora do lugar"),
    # o mesmo assembly em duas camadas da para ver sem ler o produto
    ("camadas:\n    a:\n      assemblies: [Core]\n    b:\n      assemblies: [Core]\n", "o assembly 'Core' esta em duas camadas: a e b"),
])
def test_camadas_com_formato_errado_dizem_o_que_esta_errado(bloco, trecho):
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.ler(MINIMO + "arquitetura:\n  " + bloco, ETAPAS)


# ------------------------------------------------------------------ dependencia proibida (AB#10905, ADR-0020)
def test_sem_o_bloco_nao_ha_regra():
    assert C.proibido_de_arquitetura(C.ler(MINIMO, ETAPAS)) == []
    assert C.proibido_de_arquitetura(C.ler(MINIMO + CAMADAS, ETAPAS)) == []
    assert C.proibido_de_arquitetura(C.ler(MINIMO + CAMADAS + "  proibido: []\n", ETAPAS)) == []


def test_regra_com_lista_vira_um_par_por_combinacao_sem_repetir():
    perfil = C.ler(MINIMO + CAMADAS + "  proibido:\n    - de: dominio\n      para: [api, infra]\n"
                                      "    - de: [api, dominio]\n      para: infra\n", ETAPAS)
    assert [(r["de"], r["para"]) for r in C.proibido_de_arquitetura(perfil)] == [("dominio", "api"), ("dominio", "infra"), ("api", "infra")]
    assert all(r["exceto"] == [] for r in C.proibido_de_arquitetura(perfil))


@pytest.mark.parametrize("bloco, trecho", [
    ("proibido:\n    de: dominio\n    para: api\n", "arquitetura.proibido tem de ser uma lista de regras"),
    ("proibido: [dominio]\n", "arquitetura.proibido, regra 1: tem de ser um mapa com de e para"),
    ("proibido:\n    - de: dominio\n", "regra 1: de e para sao obrigatorios"),
    ("proibido:\n    - de: dominio\n      para: []\n", "de e para sao obrigatorios"),
    ("proibido:\n    - de: dominio\n      para: api\n      motivo: x\n", "regra 1: chaves desconhecidas: motivo"),
    # camada com nome errado: a regra passaria sempre, sem proteger nada
    ("proibido:\n    - de: dominio\n      para: api\n    - de: dominio\n      para: infraestrutura\n",
     "regra 2: camada nao declarada em arquitetura.camadas: infraestrutura \\(declaradas: dominio, api, infra\\)"),
    ("proibido:\n    - de: [dominio, api]\n      para: [infra, api]\n", "regra 1: api aparece em de e em para"),
])
def test_regra_com_formato_errado_diz_qual_regra_e_o_que_esta_errado(bloco, trecho):
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.ler(MINIMO + CAMADAS + "  " + bloco, ETAPAS)


def test_regra_sem_nenhuma_camada_declarada_e_erro():
    with pytest.raises(C.ErroDeConfiguracao, match=r"camada nao declarada.*\(declaradas: nenhuma\)"):
        C.ler(MINIMO + "arquitetura:\n  proibido:\n    - de: dominio\n      para: infra\n", ETAPAS)


# ------------------------------------------------------------------ excecao a uma regra (AB#10906, ADR-0021)
EXCETO = ("  proibido:\n    - de: api\n      para: [infra, dominio]\n      exceto:\n"
          "        - tipo: Loja.Api.Configuracao.InjecaoDeDependencia\n          motivo: '  ponto de montagem  '\n")


def test_excecao_vale_para_cada_par_da_regra_e_o_motivo_sai_sem_espaco_sobrando():
    regras = C.proibido_de_arquitetura(C.ler(MINIMO + CAMADAS + EXCETO, ETAPAS))
    esperada = [{"tipo": "Loja.Api.Configuracao.InjecaoDeDependencia", "motivo": "ponto de montagem"}]
    assert regras == [{"de": "api", "para": "infra", "exceto": esperada}, {"de": "api", "para": "dominio", "exceto": esperada}]


def test_par_repetido_em_duas_regras_junta_as_excecoes():
    perfil = C.ler(MINIMO + CAMADAS + EXCETO + "    - de: api\n      para: infra\n      exceto:\n"
                   "        - tipo: Loja.Api.Program\n          motivo: arranque\n", ETAPAS)
    (infra, dominio) = C.proibido_de_arquitetura(perfil)
    assert [e["tipo"] for e in infra["exceto"]] == ["Loja.Api.Configuracao.InjecaoDeDependencia", "Loja.Api.Program"]
    assert [e["tipo"] for e in dominio["exceto"]] == ["Loja.Api.Configuracao.InjecaoDeDependencia"]


@pytest.mark.parametrize("exceto, trecho", [
    ("exceto: Loja.Api.Program\n", "regra 1: exceto tem de ser uma lista de excecoes"),
    ("exceto: [Loja.Api.Program]\n", "regra 1, excecao 1: tem de ser um mapa com tipo e motivo"),
    # o motivo e obrigatorio: e ele que o revisor le no merge request
    ("exceto:\n        - tipo: Loja.Api.Program\n", "regra 1, excecao 1: falta motivo"),
    ("exceto:\n        - tipo: Loja.Api.Program\n          motivo: '   '\n", "excecao 1: falta motivo"),
    ("exceto:\n        - motivo: arranque\n", "excecao 1: falta tipo"),
    ("exceto:\n        - tipo: Loja.Api.Program\n          motivo: arranque\n          ate: 2027-01-01\n",
     "excecao 1: chaves desconhecidas: ate"),
    ("exceto:\n        - tipo: 'Loja.Api.*'\n          motivo: tudo\n", "Excecao e para um tipo, pelo nome completo"),
    ("exceto:\n        - tipo: Loja.Api.Program\n          motivo: a\n        - tipo: Loja.Api.Program\n          motivo: b\n",
     "excecao 2: o tipo Loja.Api.Program ja tem excecao nesta regra"),
])
def test_excecao_com_formato_errado_diz_qual_regra_e_qual_excecao(exceto, trecho):
    regra = "  proibido:\n    - de: api\n      para: infra\n      " + exceto
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.ler(MINIMO + CAMADAS + regra, ETAPAS)


# ------------------------------------------------------------------ numeros da divida (AB#10913, ADR-0027)
def test_sem_o_bloco_valem_os_numeros_de_partida_da_divida():
    assert C.divida_de_arquitetura(C.ler(MINIMO, ETAPAS)) == {
        "diasPorMilLinhas": 18, "horasPorDia": 8, "minutosPorLigacaoProibida": 30, "minutosPorTipoComDependenciasDemais": 60}
    for bloco in ("arquitetura:\n  divida:\n", "arquitetura:\n  divida: {}\n"):
        assert C.divida_de_arquitetura(C.ler(MINIMO + bloco, ETAPAS))["horasPorDia"] == 8


def test_numero_da_divida_declarado_troca_so_o_dele():
    perfil = C.ler(MINIMO + "arquitetura:\n  divida:\n    horas_por_dia: 6\n    minutos_por_ligacao_proibida: 45\n", ETAPAS)
    assert C.divida_de_arquitetura(perfil) == {
        "diasPorMilLinhas": 18, "horasPorDia": 6, "minutosPorLigacaoProibida": 45, "minutosPorTipoComDependenciasDemais": 60}


def test_as_chaves_da_divida_no_arquivo_tem_numero_de_partida_e_vice_versa():
    from depsnitch.arquitetura import divida
    assert sorted(C.NUMEROS_DA_DIVIDA.values()) == sorted(divida.CONSTANTES_PADRAO)


@pytest.mark.parametrize("bloco, trecho", [
    ("divida: 8\n", "arquitetura.divida tem de ser um mapa"),
    ("divida:\n    horas: 8\n", "chaves desconhecidas em arquitetura.divida: horas "),
    # o tempo por ciclo vem da regra do NDepend e fica fixo: nao e aceito sem efeito
    ("divida:\n    minutos_por_ciclo: 60\n", "chaves desconhecidas em arquitetura.divida: minutos_por_ciclo"),
    ("divida:\n    horas_por_dia: 0\n", "arquitetura.divida.horas_por_dia tem de ser um numero maior que zero"),
    ("divida:\n    dias_por_mil_linhas: -1\n", "numero maior que zero"),
    ("divida:\n    minutos_por_ligacao_proibida: trinta\n", "numero maior que zero"),
    ("divida:\n    minutos_por_ligacao_proibida: true\n", "numero maior que zero"),
    ("divida:\n    horas_por_dia: 25\n", "horas_por_dia nao pode passar de 24"),
])
def test_bloco_de_divida_invalido_diz_o_que_esta_errado(bloco, trecho):
    with pytest.raises(C.ErroDeConfiguracao, match=trecho.replace(".", r"\.")):
        C.ler(MINIMO + "arquitetura:\n  " + bloco, ETAPAS)


# ------------------------------------------------------------------ solution so quando alguma etapa a le (AB#10936)
CONHECIDAS_TODAS = frozenset(C.ETAPAS_PADRAO) | {"sast"}


@pytest.mark.parametrize("yml", ["etapas: [segredos]\n", "etapas: [segredos, dependencias]\n", "etapas: [segredos, sast]\nsast:\n  caminho: web\n"])
def test_depsnitch_yml_sem_etapa_de_dotnet_nao_precisa_de_solution(yml):
    """O da raiz de um monorepo: so segredos. Nao ha solution para declarar."""
    perfil = C.ler(yml, CONHECIDAS_TODAS)
    assert "dotnet" not in perfil and perfil["etapas"][0] == "segredos"


@pytest.mark.parametrize("yml, trecho", [
    ("etapas: [segredos, testes]\n", "falta dotnet.solution (o caminho da solution, a partir da raiz do repositorio); quem precisa dela: testes"),
    ("etapas: [estrutura, sbom]\n", "quem precisa dela: estrutura, sbom"),
    ("nome: Loja\n", "falta dotnet.solution"),                       # sem `etapas` valem todas, e elas leem a solution
    ("etapas: [segredos]\ndotnet:\n  solution: ''\n", "falta dotnet.solution"),   # declarou e deixou vazia: e engano
    ("etapas: [segredos]\ndotnet: Loja.sln\n", "dotnet tem de ser um mapa de chaves"),
])
def test_solution_continua_exigida_quando_uma_etapa_a_le_ou_quando_foi_declarada_vazia(yml, trecho):
    with pytest.raises(C.ErroDeConfiguracao) as erro:
        C.ler(yml, CONHECIDAS_TODAS)
    assert trecho in str(erro.value)


def test_toda_etapa_de_dotnet_do_padrao_esta_na_lista_das_que_leem_a_solution():
    assert set(C.ETAPAS_QUE_LEEM_A_SOLUTION) == set(C.ETAPAS_PADRAO) - {"segredos", "dependencias"}


# ------------------------------------------------------------------ chave desconhecida (AB#79)
@pytest.mark.parametrize("texto, trecho", [
    # o caso que motivou: o projeto ficava sem gate e ninguem percebia
    (MINIMO + "politca:\n  modo: portao\n  regras: [G1]\n", "chaves desconhecidas no .depsnitch.yml: politca (quis dizer politica?)"),
    (MINIMO + "etapa: [testes]\n", "etapa (quis dizer etapas?)"),
    (MINIMO + "build: {}\n", "chaves desconhecidas no .depsnitch.yml: build (aceitas: nome, etapas"),
    ("dotnet:\n  solution: Produto.sln\n  testprojects: [t]\n", "chaves desconhecidas em dotnet: testprojects (quis dizer test_projects?)"),
    (MINIMO + "sast:\n  pasta: web/src\n", "chaves desconhecidas em sast: pasta"),
    (MINIMO + "politica:\n  modo: portao\n  regra: [G1]\n", "chaves desconhecidas em politica: regra (quis dizer regras?)"),
    (MINIMO + "timeouts:\n  teste: 600\n", "chaves desconhecidas em timeouts: teste (quis dizer testes?)"),
    (MINIMO + "timeouts:\n  testes: 0\n", "timeouts.testes tem de ser um numero de segundos maior que zero"),
    (MINIMO + "timeouts: 600\n", "timeouts tem de ser um mapa"),
    (MINIMO + "sast: web/src\n", "sast tem de ser um mapa"),
])
def test_chave_que_o_depsnitch_nao_conhece_para_a_corrida_e_diz_o_nome_certo(texto, trecho):
    with pytest.raises(C.ErroDeConfiguracao, match=None) as erro:
        C.ler(texto, C.ETAPAS_CONHECIDAS)
    assert trecho in str(erro.value)


def test_todas_as_chaves_que_o_codigo_le_sao_aceitas():
    texto = (MINIMO + "nome: Loja\netapas: [segredos, sast, testes, estrutura, cobertura]\n"
             "  \nsast:\n  caminho: web/src\n  regras: [r.yml]\npolitica:\n  modo: portao\n  regras: [G1]\n"
             "timeouts:\n  segredos: 1\n  dependencias: 1\n  sast: 1\n  testes: 1\n  estrutura: 1\n  cobertura: 1\n"
             "arquitetura:\n  limiares:\n    parametros: 6\n")
    texto = texto.replace("dotnet:\n  solution: Produto.sln\n", "dotnet:\n  solution: Produto.sln\n  test_projects: [t]\n")
    assert C.ler(texto, C.ETAPAS_CONHECIDAS)["timeouts"]["estrutura"] == 1


def test_as_etapas_que_o_arquivo_aceita_sao_as_que_a_corrida_roda():
    from depsnitch import __main__ as M
    assert C.ETAPAS_CONHECIDAS == frozenset(F.CATALOGO) | frozenset(M.COM_ARTEFATO)
