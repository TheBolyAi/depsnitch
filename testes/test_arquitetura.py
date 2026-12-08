"""Metricas de arquitetura: cada formula com valor calculado a mao, e o grafo da fixture aresta por aresta.

Nada aqui precisa de SDK: a estrutura da fixture esta gravada em `fixtures/arq/estrutura.json`
(`python -m testes.gravar_estrutura` regrava). O teste que recompila e compara e `test_estrutura_extrator.py`.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from depsnitch.arquitetura import analise, grafo, metricas

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ formulas
@pytest.mark.parametrize("ca, ce, esperado", [(0, 0, None), (3, 1, 0.25), (0, 5, 1.0), (5, 0, 0.0)])
def test_instabilidade(ca, ce, esperado):
    assert metricas.instabilidade(ca, ce) == esperado


@pytest.mark.parametrize("abstratos, tipos, esperado", [(0, 0, None), (2, 10, 0.2), (4, 4, 1.0)])
def test_abstracao(abstratos, tipos, esperado):
    assert metricas.abstracao(abstratos, tipos) == esperado


@pytest.mark.parametrize("a, i, d, z", [
    (0.5, 0.5, 0.0, "equilibrio"),      # em cima da sequencia principal
    (0.0, 0.0, 1.0, "dor"),             # concreto e estavel
    (1.0, 1.0, 1.0, "inutilidade"),     # abstrato e sem ninguem usando
    (0.2, 0.0, 0.8, "dor"),
    (0.2, 0.1, 0.7, "equilibrio"),      # o limiar e "maior que 0,7"
    (None, 0.5, None, ""),
])
def test_distancia_e_zona(a, i, d, z):
    obtido = metricas.distancia(a, i)
    assert obtido == pytest.approx(d) if d is not None else obtido is None
    assert metricas.zona(a, i) == z


def test_coesao_relacional():
    assert metricas.coesao_relacional(5, 4) == 1.5          # (5 + 1) / 4
    assert metricas.coesao_relacional(0, 0) is None


def test_lcom_calculado_a_mao():
    # 3 metodos, 2 campos, cada campo usado por 2 metodos: 1 - 4/(3x2)
    assert metricas.lcom(3, [2, 2]) == pytest.approx(1 / 3)
    assert metricas.lcom_hs(3, [2, 2]) == pytest.approx(0.5)      # (3 - 4/2) / (3 - 1)
    # cada campo usado por 1 metodo
    assert metricas.lcom(3, [1, 1]) == pytest.approx(2 / 3)
    assert metricas.lcom_hs(3, [1, 1]) == pytest.approx(1.0)
    # extremos e casos sem resposta
    assert metricas.lcom(2, [2, 2]) == 0.0
    assert metricas.lcom(2, [0, 0]) == 1.0
    assert metricas.lcom(0, [1]) is None and metricas.lcom(3, []) is None
    assert metricas.lcom_hs(1, [1]) is None


def test_grupos_de_coesao():
    assert metricas.grupos_de_coesao({"A": ["x"], "B": ["y"]}, {}) == 2
    assert metricas.grupos_de_coesao({"A": ["x"], "B": ["x", "y"], "C": ["y"]}, {}) == 1     # B liga os dois
    assert metricas.grupos_de_coesao({"A": ["x"], "B": []}, {"B": ["A"]}) == 1               # chamada tambem liga
    assert metricas.grupos_de_coesao({"A": [], "B": []}, {"A": ["Fora"]}) == 2               # chamada a quem nao esta na lista nao liga
    assert metricas.grupos_de_coesao({}, {}) == 0


def test_complexidade_il():
    assert metricas.complexidade_il(0) == 1 and metricas.complexidade_il(4) == 5


# ------------------------------------------------------------------ grafo
def test_ciclos_acha_so_componentes_com_mais_de_um_no():
    g = {"a": {"b"}, "b": {"c"}, "c": {"a"}, "d": {"a"}, "e": {"e"}, "f": set()}
    assert grafo.ciclos(g) == [["a", "b", "c"]]              # "e" usa a si mesmo: nao e ciclo entre elementos
    assert grafo.ciclos({"a": {"b"}, "b": set()}) == []


def test_ciclos_dois_grupos_separados_e_destino_que_nao_e_chave():
    g = {"a": {"b"}, "b": {"a", "z"}, "x": {"y"}, "y": {"x"}}
    assert grafo.ciclos(g) == [["a", "b"], ["x", "y"]]


def test_componentes_em_grafo_fundo_nao_estouram_a_recursao():
    n = 5000
    g = {i: {i + 1} for i in range(n)} | {n: {0}}
    assert len(grafo.ciclos(g)[0]) == n + 1


def test_niveis():
    g = {"folha": set(), "so_terceiro": set(), "meio": {"folha"}, "topo": {"meio", "so_terceiro"},
         "p": {"q"}, "q": {"p"}, "acima_do_ciclo": {"p"}}
    n = grafo.niveis(g, {"so_terceiro": True})
    assert n == {"folha": 0, "so_terceiro": 1, "meio": 1, "topo": 2, "p": None, "q": None, "acima_do_ciclo": None}


def test_rank_tem_media_um_e_premia_quem_e_mais_usado():
    r = grafo.rank({"a": {"nucleo"}, "b": {"nucleo"}, "c": {"nucleo"}, "nucleo": set()})
    assert sum(r.values()) / len(r) == pytest.approx(1.0)
    assert r["nucleo"] > r["a"] == pytest.approx(r["b"])
    assert grafo.rank({}) == {}


# ------------------------------------------------------------------ fixture: o grafo esperado, escrito a mao
DOC = analise.analisar(ESTRUTURA)
TIPO = {t["nome"]: t for t in DOC["tipos"]}
NS = {n["nome"]: n for n in DOC["namespaces"]}
ASM = {a["nome"]: a for a in DOC["assemblies"]}

# tipo -> tipos DO PRODUTO que ele usa, lido do fonte de testes/fixtures/arq
D, S, C, K = "Fx.Nucleo.Dominio.", "Fx.Nucleo.Servicos.", "Fx.Nucleo.Ciclo.", "Fx.Nucleo.Coesao."
USA_NO_PRODUTO = {
    D + "Entidade": set(),
    D + "Estado": set(),
    D + "Item": set(),
    D + "IRepositorio`1": {D + "Entidade"},                           # restricao "where T : Entidade"
    D + "Pedido": {D + "Entidade", D + "Item", D + "Estado"},
    S + "ServicoDePedidos": {D + "IRepositorio`1", D + "Pedido", D + "Item"},
    C + "Ida.Ping": {C + "Volta.Pong"},
    C + "Volta.Pong": {C + "Ida.Ping"},
    K + "Coesa": set(),
    K + "SemCoesao": set(),
    "Fx.App.RepositorioEmMemoria": {D + "IRepositorio`1", D + "Pedido"},
    "Fx.App.Aplicacao": {S + "ServicoDePedidos", "Fx.App.RepositorioEmMemoria", D + "Item", D + "Pedido"},
    # Fx.Exe: Program.cs com instrucoes de nivel superior. O compilador cria a classe Program, sem namespace.
    "Fx.Exe.ISaudacao": set(),
    "Fx.Exe.Saudacao": {"Fx.Exe.ISaudacao"},
    "Program": {"Fx.Exe.ISaudacao", "Fx.Exe.Saudacao"},                 # os dois typeof e o new dentro do lambda
    # gerados por ferramenta: ficam no modelo, com a marca
    "Fx.Exe.ClienteGerado": {"Fx.Exe.ClienteGerado+Resposta"},
    "Fx.Exe.ClienteGerado+Resposta": set(),
    "Fx.Exe.Complexidade": set(),
    "Fx.Exe.Raiz1": set(),
    "Fx.Exe.Filha2": {"Fx.Exe.Raiz1"},
    "Fx.Exe.Neta3": {"Fx.Exe.Filha2"},
    "Fx.Exe.ErroDeNegocio4": set(),
    "Fx.Exe.Ponto2": set(),
}


def test_nenhum_tipo_gerado_pelo_compilador_no_modelo():
    nomes = [t["nome"] for a in ESTRUTURA["assemblies"] for t in a["tipos"]]
    assert sorted(nomes) == sorted(USA_NO_PRODUTO)                    # nem closure, nem maquina de estados, nem <Module>
    assert not [n for n in nomes if "<" in n]
    assert "Microsoft.CodeAnalysis.EmbeddedAttribute" not in nomes       # atributo embutido continua fora


@pytest.mark.parametrize("tipo", sorted(USA_NO_PRODUTO))
def test_dependencias_no_produto_sao_exatamente_as_esperadas(tipo):
    produto = set(USA_NO_PRODUTO)
    bruto = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == tipo)
    obtido = {d["tipo"] for d in bruto["dependencias"] if d["tipo"] in produto}
    assert obtido == USA_NO_PRODUTO[tipo]                             # toda aresta esperada, e nenhuma a mais


def test_origem_da_dependencia():
    def origens(tipo, alvo):
        bruto = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == tipo)
        return next(d["origens"] for d in bruto["dependencias"] if d["tipo"] == alvo)
    assert "heranca" in origens(D + "Pedido", D + "Entidade")
    assert "campo" in origens(D + "Pedido", D + "Estado")
    assert "interface" in origens("Fx.App.RepositorioEmMemoria", D + "IRepositorio`1")
    assert set(origens(C + "Ida.Ping", C + "Volta.Pong")) == {"assinatura", "corpo"}
    # Item so aparece dentro de lambda e de async em ServicoDePedidos: tem de contar no tipo, pelo corpo
    assert origens(S + "ServicoDePedidos", D + "Item")["corpo"] > 0


def test_codigo_gerado_conta_no_metodo_de_origem():
    servico = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == S + "ServicoDePedidos")
    metodo = {m["nome"].split("(")[0]: m for m in servico["metodos"]}
    # a funcao local Registrar, dentro do async CriarAsync, toca os dois campos
    assert metodo["CriarAsync"]["camposAcessados"] == ["_criados", "_repositorio"]
    # o iterador Caros le _repositorio de dentro da maquina de estados
    assert metodo["Caros"]["camposAcessados"] == ["_repositorio"]
    assert metodo["CriarAsync"]["pontosDeSequencia"] > 5 and metodo["CriarAsync"]["linha"] is not None
    assert sorted(metodo) == [".ctor", "Caros", "Criados", "CriarAsync"]   # nenhum "<CriarAsync>g__Registrar"


def test_acoplamento_dos_tipos():
    assert {n: TIPO[n]["ceNoProduto"] for n in USA_NO_PRODUTO} == {n: len(v) for n, v in USA_NO_PRODUTO.items()}
    usado_por = {n: sum(1 for v in USA_NO_PRODUTO.values() if n in v) for n in USA_NO_PRODUTO}
    assert {n: TIPO[n]["ca"] for n in USA_NO_PRODUTO} == usado_por
    assert TIPO[D + "Pedido"]["ca"] == 3 and TIPO[D + "Entidade"]["ca"] == 2


def test_coesao_na_fixture():
    assert (TIPO[K + "Coesa"]["lcom"], TIPO[K + "Coesa"]["lcomHs"], TIPO[K + "Coesa"]["gruposDeCoesao"]) == (0.3333, 0.5, 1)
    assert (TIPO[K + "SemCoesao"]["lcom"], TIPO[K + "SemCoesao"]["lcomHs"], TIPO[K + "SemCoesao"]["gruposDeCoesao"]) == (0.6667, 1.0, 2)
    # record: Equals, ToString, copia etc. nao entram; sobram o construtor e 5 acessores (Nome, Preco, EqualityContract)
    assert TIPO[D + "Item"]["metodos"] == 6 and TIPO[D + "Item"]["gruposDeCoesao"] is None
    assert TIPO[D + "Estado"]["lcom"] is None and TIPO[D + "IRepositorio`1"]["gruposDeCoesao"] is None


def test_pacotes_da_fixture():
    nucleo, app = ASM["Fx.Nucleo"], ASM["Fx.App"]
    assert (nucleo["tipos"], nucleo["tiposAbstratos"], nucleo["abstracao"]) == (10, 2, 0.2)   # Entidade e IRepositorio
    assert (app["tipos"], app["tiposAbstratos"]) == (2, 0)              # classe estatica nao e abstrata
    assert (nucleo["ca"], nucleo["ceNoProduto"], app["ca"], app["ceNoProduto"]) == (2, 0, 0, 4)
    # no produto: o nucleo so e usado (I = 0) e e quase todo concreto (A = 0,2): D = 0,8, zona da dor
    assert (nucleo["instabilidadeNoProduto"], nucleo["distanciaNoProduto"], nucleo["zonaNoProduto"]) == (0.0, 0.8, "dor")
    assert (app["instabilidadeNoProduto"], app["distanciaNoProduto"], app["zonaNoProduto"]) == (1.0, 0.0, "equilibrio")
    # com terceiros no Ce (definicao do NDepend) tudo fica perto de 1
    assert nucleo["instabilidade"] > 0.9 and nucleo["ce"] > 20
    # relacoes internas do nucleo: 1 + 3 + 3 + 1 + 1 = 9 -> H = (9 + 1) / 10
    assert nucleo["coesaoRelacional"] == 1.0
    assert (app["usa"], nucleo["usadoPor"], nucleo["nivel"], app["nivel"]) == (["Fx.Nucleo"], ["Fx.App"], 1, 2)


def test_namespaces_e_ciclo_da_fixture():
    # "" e o namespace global, onde mora o Program das instrucoes de nivel superior
    assert sorted(NS) == ["", "Fx.App", "Fx.Exe", C + "Ida", C + "Volta", "Fx.Nucleo.Coesao", "Fx.Nucleo.Dominio", "Fx.Nucleo.Servicos"]
    assert DOC["ciclos"]["namespaces"] == [[C + "Ida", C + "Volta"]]
    assert DOC["ciclos"]["tipos"] == [[C + "Ida.Ping", C + "Volta.Pong"]]
    assert NS[C + "Ida"]["nivel"] is None and NS["Fx.Nucleo.Dominio"]["nivel"] == 1
    assert NS["Fx.Nucleo.Servicos"]["nivel"] == 2 and NS["Fx.App"]["nivel"] == 3
    assert NS["Fx.Nucleo.Dominio"]["usadoPor"] == ["Fx.App", "Fx.Nucleo.Servicos"]
    assert {(d["de"], d["para"]): d["tipos"] for d in DOC["dependencias"]["namespaces"]} == {
        ("Fx.App", "Fx.Nucleo.Dominio"): 4, ("Fx.App", "Fx.Nucleo.Servicos"): 1,
        (C + "Ida", C + "Volta"): 1, (C + "Volta", C + "Ida"): 1, ("Fx.Nucleo.Servicos", "Fx.Nucleo.Dominio"): 3,
        ("", "Fx.Exe"): 2}
    assert DOC["resumo"]["ciclosDeNamespace"] == 1 and DOC["resumo"]["tipos"] == 23


def test_assembly_de_teste_fica_fora_das_metricas():
    doc = analise.analisar(ESTRUTURA, frozenset({"Fx.App"}))
    assert [a["nome"] for a in doc["assemblies"]] == ["Fx.Exe", "Fx.Nucleo"]
    assert doc["assemblies"][1]["ca"] == 0                              # quem dependia era so o "teste"
    assert doc["resumo"]["assembliesDeTesteIgnorados"] == ["Fx.App"]


def test_analise_e_deterministica_e_recusa_esquema_desconhecido():
    assert json.dumps(analise.analisar(ESTRUTURA), sort_keys=True) == json.dumps(DOC, sort_keys=True)
    with pytest.raises(ValueError, match="esquema"):
        analise.analisar({"esquema": "outro/9", "assemblies": []})


def test_nenhum_caminho_absoluto_nem_nome_de_maquina_na_estrutura():
    texto = json.dumps(ESTRUTURA)
    assert ":\\\\" not in texto and str(Path.home().name) not in texto
    arquivos = {t["arquivo"] for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["arquivo"]}
    assert all(not a.startswith("/") and "\\" not in a for a in arquivos)


# ------------------------------------------------------------------ LCOM pela definicao do NDepend (AB#10872)
def _metodo(nome, especie="metodo", campos=(), chama=(), sintetizado=False, estatico=False):
    return {"nome": nome, "especie": especie, "estatico": estatico, "abstrato": False, "sintetizado": sintetizado,
            "camposAcessados": list(campos), "metodosChamados": list(chama), "pontosDeSequencia": 1, "instrucoes": 1, "desviosIl": 0}


def _tipo(campos, metodos):
    return {"nome": "X.T", "namespace": "X", "assembly": "X", "especie": "classe", "abstrato": False, "visibilidade": "public",
            "arquivo": None, "linha": None, "metodos": metodos,
            "campos": [{"nome": n, "tipo": "System.Int32", "estatico": False, "autoPropriedade": auto} for n, auto in campos]}


def _medir(tipo):
    return analise._metricas_do_tipo(tipo, set(), set(), set(), 0, 1.0)


def test_classe_so_de_propriedades_automaticas_nao_tem_lcom():
    """Duas propriedades automaticas e dois metodos que as leem. Pelo NDepend: M = 3 (construtor e os dois
    metodos), F = 0. Sem campo declarado, LCOM nao se aplica. Antes saia 0,875 numa classe igual do piloto."""
    t = _medir(_tipo(
        [("Total", True), ("Parte", True)],
        [_metodo(".ctor()", "construtor"),
         _metodo("CalcularTotal()", chama=["get_Total()", "set_Total(System.Int32)"]),
         _metodo("CalcularParte()", chama=["get_Parte()", "set_Parte(System.Int32)"]),
         _metodo("get_Total()", "acessor", ["Total"], sintetizado=True), _metodo("set_Total(System.Int32)", "acessor", ["Total"], sintetizado=True),
         _metodo("get_Parte()", "acessor", ["Parte"], sintetizado=True), _metodo("set_Parte(System.Int32)", "acessor", ["Parte"], sintetizado=True)]))
    assert (t["metodos"], t["campos"]) == (7, 2)                      # o total continua sendo o total
    assert (t["metodosNaCoesao"], t["camposNaCoesao"]) == (3, 0)
    assert t["lcom"] is None and t["lcomHs"] is None
    assert t["gruposDeCoesao"] == 2                                   # os dois calculos nao conversam: isso nao mudou


def test_lcom_com_campo_declarado_e_propriedade_escrita_a_mao():
    """Campos _x e _y; propriedade X escrita a mao (le _x); propriedade automatica Nome.
    M = construtor, Dobrar, Zerar, Fabrica (estatico) = 4. F = _x, _y = 2 (Nome e de propriedade automatica).
    MF(_x) = construtor, Dobrar = 2 (o get_X le _x, mas acessor nao esta em M). MF(_y) = construtor, Zerar = 2.
    LCOM = 1 - 4/(4*2) = 0,5.  LCOM HS = (4 - 4/2)/(4 - 1) = 0,6667."""
    t = _medir(_tipo(
        [("_x", False), ("_y", False), ("Nome", True)],
        [_metodo(".ctor()", "construtor", ["_x", "_y", "Nome"]),
         _metodo("Dobrar()", campos=["_x"]), _metodo("Zerar()", campos=["_y"]),
         _metodo("Fabrica()", estatico=True),
         _metodo("get_X()", "acessor", ["_x"]),
         _metodo("get_Nome()", "acessor", ["Nome"], sintetizado=True), _metodo("set_Nome(System.String)", "acessor", ["Nome"], sintetizado=True)]))
    assert (t["metodosNaCoesao"], t["camposNaCoesao"]) == (4, 2)
    assert (t["lcom"], t["lcomHs"]) == (0.5, 0.6667)


def test_tipos_da_fixture_com_propriedade_automatica_ficam_sem_lcom():
    com_auto = [t for t in DOC["tipos"] if t["campos"] > t["camposNaCoesao"]]
    assert com_auto, "a fixture deveria ter ao menos um tipo com propriedade automatica"
    for t in DOC["tipos"]:
        assert t["metodosNaCoesao"] <= t["metodos"] and t["camposNaCoesao"] <= t["campos"]
        if t["camposNaCoesao"] == 0:
            assert t["lcom"] is None and t["lcomHs"] is None, t["nome"]


# ------------------------------------------------------------------ linhas logicas sem as chaves (AB#10872)
def test_linhas_logicas_nao_contam_as_chaves():
    """`ServicoDePedidos.CriarAsync`, contado a mao no fonte da fixture (Fx.Nucleo/Servicos/ServicoDePedidos.cs):

    - `await Task.Yield();` e `var pedido = new Pedido();`                         2
    - o `foreach`, que o compilador divide em quatro pontos (foreach, colecao, in, variavel)   4
    - o corpo do lambda `i.Preco >= minimo`                                        1
    - `pedido.Adicionar(item);`, `Registrar(pedido);` e `return pedido;`           3
    - na funcao local: `_repositorio.Salvar(novo);` e `_criados++;`                2

    Total 12. As quatro chaves (as do metodo e as da funcao local) ficam de fora: com elas dava 16.
    """
    servico = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == S + "ServicoDePedidos")
    criar = next(m for m in servico["metodos"] if m["nome"].startswith("CriarAsync("))
    assert criar["pontosDeSequencia"] == 12
    assert criar["linha"] is not None      # a posicao continua vindo do primeiro ponto visivel


def test_membro_de_expressao_vale_uma_linha_logica():
    """`public int Soma() => _a + _b;` nao tem chave: e 1 antes e depois."""
    coesa = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == K + "Coesa")
    soma = next(m for m in coesa["metodos"] if m["nome"] == "Soma()")
    assert soma["pontosDeSequencia"] == 1


# ------------------------------------------------------------------ Program de nivel superior (AB#10872)
def test_program_de_nivel_superior_entra_no_modelo():
    """Fx.Exe/Program.cs nao declara classe. Lido no fonte: dois `typeof` (ISaudacao, Saudacao) e um `new Saudacao()`
    dentro de um lambda. Sem o Program no modelo, Saudacao saia com Ca = 0, como se ninguem a usasse."""
    programa = TIPO["Program"]
    assert (programa["namespace"], programa["assembly"], programa["especie"]) == ("", "Fx.Exe", "classe")
    assert programa["ceNoProduto"] == 2 and programa["ca"] == 0
    assert TIPO["Fx.Exe.Saudacao"]["ca"] == 1                       # so o Program
    assert TIPO["Fx.Exe.ISaudacao"]["ca"] == 2                      # o Program e a classe que a implementa


def test_lambda_do_program_conta_no_metodo_principal():
    """As tres instrucoes do Program.cs e o corpo do lambda: 4 linhas logicas, todas no metodo `<Main>$`."""
    bruto = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == "Program")
    principal = next(m for m in bruto["metodos"] if m["nome"].startswith("<Main>$("))
    assert principal["pontosDeSequencia"] == 4
    assert principal["arquivo"] == "Fx.Exe/Program.cs"
    assert not ESTRUTURA["avisos"]                                   # nenhum corpo gerado ficou sem metodo de origem


def test_pacote_do_executavel():
    exe = ASM["Fx.Exe"]
    assert (exe["tipos"], exe["tiposAbstratos"], exe["ca"], exe["ceNoProduto"]) == (11, 1, 0, 0)
    assert (exe["usa"], exe["usadoPor"]) == ([], [])                # nao referencia os outros dois projetos
    assert NS[""]["usa"] == ["Fx.Exe"] and NS["Fx.Exe"]["usadoPor"] == [""]


def test_tipos_de_mesmo_nome_em_assemblies_diferentes_nao_se_sobrescrevem():
    """Dois executaveis, cada um com o seu `Program` no namespace global. `Program` de A usa `A.Servico`;
    `Program` de B usa `B.Servico` e o `Program` de A nao tem nada a ver com ele. Antes ficava so um `Program`."""
    def tipo(nome, usa=()):
        return {"nome": nome, "namespace": nome.rsplit(".", 1)[0] if "." in nome else "", "especie": "classe", "abstrato": False,
                "visibilidade": "public", "arquivo": None, "linha": None, "campos": [], "metodos": [],
                "dependencias": [{"tipo": t, "assembly": a, "origens": {"corpo": 1}} for t, a in usa]}

    doc = analise.analisar({"esquema": analise.ESQUEMA_DA_ESTRUTURA, "assemblies": [
        {"nome": "A", "temPdb": True, "tipos": [tipo("Program", [("A.Servico", "A")]), tipo("A.Servico")]},
        {"nome": "B", "temPdb": True, "tipos": [tipo("Program", [("B.Servico", "B")]), tipo("B.Servico")]},
    ]})
    por_nome = {t["nome"]: t for t in doc["tipos"]}
    assert sorted(por_nome) == ["A.Servico", "B.Servico", "Program (A)", "Program (B)"]
    assert (por_nome["Program (A)"]["assembly"], por_nome["Program (B)"]["assembly"]) == ("A", "B")
    assert (por_nome["A.Servico"]["ca"], por_nome["B.Servico"]["ca"]) == (1, 1)      # cada servico tem o seu Program
    assert por_nome["Program (A)"]["ceNoProduto"] == 1 and doc["resumo"]["tipos"] == 4
    assert {(d["de"], d["para"]) for d in doc["dependencias"]["namespaces"]} == {("", "A"), ("", "B")}


# ------------------------------------------------------------------ tipo gerado por ferramenta (AB#10872)
def test_tipo_gerado_por_ferramenta_fica_no_modelo_com_a_marca():
    """Fx.Exe/ClienteGerado.cs: a classe tem [GeneratedCode]; a classe de dentro nao tem, mas esta dentro dela."""
    gerados = sorted(t["nome"] for t in DOC["tipos"] if t["gerado"])
    assert gerados == ["Fx.Exe.ClienteGerado", "Fx.Exe.ClienteGerado+Resposta"]
    assert TIPO["Program"]["gerado"] is False                         # o Program e codigo escrito, apesar da marca do compilador
    # continua no grafo: a dependencia entre os dois gerados aparece como qualquer outra
    assert TIPO["Fx.Exe.ClienteGerado"]["ceNoProduto"] == 1 and TIPO["Fx.Exe.ClienteGerado+Resposta"]["ca"] == 1


def test_contagem_de_gerados_no_resumo_e_nos_pacotes():
    assert DOC["resumo"]["tiposGerados"] == 2
    assert (ASM["Fx.Exe"]["tiposGerados"], ASM["Fx.Nucleo"]["tiposGerados"], ASM["Fx.App"]["tiposGerados"]) == (2, 0, 0)
    assert NS["Fx.Exe"]["tiposGerados"] == 2 and NS["Fx.Exe"]["tipos"] == 10   # os gerados contam no pacote


def test_estrutura_antiga_sem_o_campo_gerado_e_lida_como_nao_gerado():
    antiga = {**ESTRUTURA, "assemblies": [{**a, "tipos": [{k: v for k, v in t.items() if k != "gerado"} for t in a["tipos"]]}
                                          for a in ESTRUTURA["assemblies"]]}
    assert analise.analisar(antiga)["resumo"]["tiposGerados"] == 0


# ------------------------------------------------------------------ complexidade de fonte (AB#10874, ADR-0017)
import re as _re

_COMPLEXIDADE = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == "Fx.Exe.Complexidade")
_POR_NOME = {m["nome"].split("(")[0]: m for m in _COMPLEXIDADE["metodos"]}
_COM_NUMERO = sorted(n for n in _POR_NOME if _re.search(r"\d+$", n))


@pytest.mark.parametrize("metodo", _COM_NUMERO)
def test_complexidade_de_fonte_pela_lista_do_ndepend(metodo):
    """Fx.Exe/Complexidade.cs tem um metodo por item da lista do NDepend. O numero no fim do nome e o esperado,
    contado a mao no fonte: 1 + as expressoes da lista. Os que tem "NaoConta" exercitam o que fica de fora."""
    assert _POR_NOME[metodo]["complexidadeDeFonte"] == int(_re.search(r"\d+$", metodo)[0])


def test_a_lista_do_ndepend_esta_toda_coberta_pela_fixture():
    assert len(_COM_NUMERO) >= 22
    for item in ("If2", "While2", "For2", "ForEach2", "Switch4", "Continue4", "Goto3", "E2", "Ou3", "Catch3", "Ternario2",
                 "Coalesce2", "Padroes3", "DoNaoConta1", "NuloCondicionalNaoConta1", "ExpressaoSwitchNaoConta1"):
        assert item in _POR_NOME, item


def test_complexidade_de_construtor_propriedade_e_program():
    assert _POR_NOME[".ctor"]["complexidadeDeFonte"] == 2            # construtor declarado: 1 + if
    assert (_POR_NOME["get_Nome"]["complexidadeDeFonte"], _POR_NOME["set_Nome"]["complexidadeDeFonte"]) == (2, 2)
    assert _POR_NOME["get_Total"]["complexidadeDeFonte"] == 2        # propriedade de expressao: 1 + ?:
    assert _POR_NOME["get_Automatica"]["complexidadeDeFonte"] == 1
    programa = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == "Program")
    principal = next(m for m in programa["metodos"] if m["nome"].startswith("<Main>$("))
    assert principal["complexidadeDeFonte"] == 1                     # tres instrucoes soltas e um lambda, sem desvio


def test_sem_declaracao_no_fonte_a_complexidade_nao_e_registrada_e_nao_vira_aviso():
    """Construtor que o compilador cria, metodo de interface e membro de record: `null`, nunca zero nem um."""
    def de(tipo, prefixo):
        t = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == tipo)
        return next(m for m in t["metodos"] if m["nome"].startswith(prefixo))["complexidadeDeFonte"]

    assert de("Fx.Exe.Saudacao", ".ctor(") is None                   # construtor implicito
    assert de("Fx.Exe.ISaudacao", "Dizer(") is None                  # sem corpo
    assert de(D + "Item", "ToString(") is None                       # o compilador escreveu
    assert de("Fx.Exe.Saudacao", "Dizer(") == 1
    assert not ESTRUTURA["avisos"]


def test_membro_de_expressao_de_um_caractere_vale_uma_linha_logica():
    """`int Reto1() => 1;`: o corpo tem um caractere, como uma chave. O extrator confere o caractere no fonte."""
    assert _POR_NOME["Reto1"]["pontosDeSequencia"] == 1 and _POR_NOME["Sobrecarga1"]["pontosDeSequencia"] == 1


def test_maior_complexidade_de_fonte_por_tipo():
    assert TIPO["Fx.Exe.Complexidade"]["maiorComplexidadeDeFonte"] == 4          # Switch4 e Continue4
    assert TIPO["Fx.Exe.ISaudacao"]["maiorComplexidadeDeFonte"] is None          # so metodo sem corpo


def test_limiares_por_metodo():
    assert metricas.acima_do_limiar(15, 20, 20, 5) == []                          # no limiar nao passa
    assert metricas.acima_do_limiar(16, 21, 21, 6) == ["complexidadeDeFonte", "complexidadeIl", "linhasLogicas", "parametros"]
    assert metricas.acima_do_limiar(None, 40, 3, 0) == ["complexidadeIl"]         # nao registrada nao passa de nada


def test_metodos_acima_do_limiar_no_documento():
    """A fixture nao tem metodo grande: a lista sai vazia, e o resumo diz zero."""
    assert DOC["metodos"] == [] and DOC["resumo"]["metodosAcimaDoLimiar"] == 0

    def metodo(nome, fonte, desvios, linhas, parametros, sintetizado=False):
        return {"nome": nome, "especie": "metodo", "estatico": False, "abstrato": False, "sintetizado": sintetizado,
                "camposAcessados": [], "metodosChamados": [], "pontosDeSequencia": linhas, "instrucoes": 9, "desviosIl": desvios,
                "complexidadeDeFonte": fonte, "parametros": parametros, "arquivo": "src/A.cs", "linha": 7}

    def tipo(nome, metodos, gerado=False):
        return {"nome": nome, "namespace": "N", "especie": "classe", "abstrato": False, "visibilidade": "public", "gerado": gerado,
                "arquivo": "src/A.cs", "linha": 1, "campos": [], "metodos": metodos, "dependencias": []}

    doc = analise.analisar({"esquema": analise.ESQUEMA_DA_ESTRUTURA, "assemblies": [{"nome": "A", "temPdb": True, "tipos": [
        tipo("N.Grande", [metodo("Simples()", 2, 1, 3, 0), metodo("Longo()", 5, 4, 45, 1),
                          metodo("Enrolado(System.Int32)", 31, 60, 80, 7), metodo("Gerado()", 99, 99, 99, 9, sintetizado=True)]),
        tipo("N.Cliente", [metodo("Chamar()", 40, 50, 90, 2)], gerado=True),
    ]}]})
    assert [(m["tipo"], m["nome"], m["acima"]) for m in doc["metodos"]] == [
        ("N.Grande", "Enrolado(System.Int32)", ["complexidadeDeFonte", "complexidadeIl", "linhasLogicas", "parametros"]),
        ("N.Cliente", "Chamar()", ["complexidadeDeFonte", "complexidadeIl", "linhasLogicas"]),
        ("N.Grande", "Longo()", ["linhasLogicas"]),
    ]
    assert doc["metodos"][0]["complexidadeIl"] == 61 and doc["metodos"][1]["gerado"] is True
    assert doc["resumo"]["metodosAcimaDoLimiar"] == 2                 # o de tipo gerado nao conta


# ------------------------------------------------------------------ profundidade de heranca (AB#10874)
@pytest.mark.parametrize("tipo", ["Fx.Exe.Raiz1", "Fx.Exe.Filha2", "Fx.Exe.Neta3", "Fx.Exe.ErroDeNegocio4", "Fx.Exe.Ponto2"])
def test_profundidade_de_heranca_conta_as_classes_base_ate_object(tipo):
    """Fx.Exe/Heranca.cs: o numero no fim do nome e o esperado, contando System.Object. ErroDeNegocio4 tem quatro
    classes base (InvalidOperationException, SystemException, Exception, Object), tres delas do .NET; Ponto2 e struct (ValueType, Object)."""
    assert TIPO[tipo]["profundidadeDeHeranca"] == int(tipo[-1])


def test_profundidade_de_heranca_do_que_ja_estava_na_fixture():
    assert (TIPO[D + "Entidade"]["profundidadeDeHeranca"], TIPO[D + "Pedido"]["profundidadeDeHeranca"]) == (1, 2)
    assert TIPO["Fx.App.Aplicacao"]["profundidadeDeHeranca"] == 1      # classe estatica herda de object
    assert TIPO[D + "IRepositorio`1"]["profundidadeDeHeranca"] is None  # interface: nao se aplica
    assert TIPO[D + "Estado"]["profundidadeDeHeranca"] is None          # enum: nao se aplica
    assert not ESTRUTURA["avisos"]                                      # toda classe base foi achada


# ------------------------------------------------------------------ limiares da corrida (AB#10892, ADR-0018)
def test_limiar_por_metodo_trocado_vale_no_lugar_do_de_partida():
    limiares = {**metricas.LIMIARES_PADRAO, "complexidadeDeFonte": 10, "parametros": 2}
    assert metricas.acima_do_limiar(10, 1, 1, 2, limiares) == []                  # no limiar nao passa
    assert metricas.acima_do_limiar(11, 1, 1, 3, limiares) == ["complexidadeDeFonte", "parametros"]
    assert metricas.acima_do_limiar(11, 1, 1, 3) == []                            # pelos de partida, nada


def test_sem_limiar_declarado_o_documento_e_o_de_antes_mais_a_regua_usada():
    assert DOC["limiares"] == {"complexidadeDeFonte": 15, "complexidadeIl": 20, "linhasLogicas": 20, "parametros": 5,
        "aninhamentoDeFonte": 4, "variaveis": 8, "distancia": 0.7,
        "profundidadeDeHeranca": 6, "dependenciasDoTipo": 50, "lcom": 0.8, "lcomHs": 1.0}
    assert analise.analisar(ESTRUTURA, limiares={}) == DOC
    assert analise.analisar(ESTRUTURA, limiares=dict(metricas.LIMIARES_PADRAO)) == DOC


def test_limiar_de_complexidade_mais_baixo_poe_mais_metodo_na_lista():
    """Fx.Exe/Complexidade.cs tem um metodo por expressao da lista, com o valor esperado no nome: nenhum passa de 15."""
    doc = analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3})
    assert doc["limiares"]["complexidadeDeFonte"] == 3 and doc["limiares"]["parametros"] == 5
    assert doc["metodos"] and all(m["complexidadeDeFonte"] > 3 and m["acima"] == ["complexidadeDeFonte"] for m in doc["metodos"])
    assert {m["nome"].split("(")[0] for m in doc["metodos"]} >= {"Switch4", "Continue4"}
    assert doc["resumo"]["metodosAcimaDoLimiar"] == len(doc["metodos"])
    # so a lista de metodos muda: tipos, pacotes e ciclos nao dependem deste limiar
    for chave in ("assemblies", "namespaces", "tipos", "dependencias", "ciclos"):
        assert doc[chave] == DOC[chave]


def test_aninhamento_e_variaveis_acima_do_limiar_poem_o_metodo_na_lista_e_na_divida():
    """ADR-0061, desde 08/12: os cortes do NDepend, aninhamento acima de 4 e mais de 8 variaveis."""
    assert metricas.acima_do_limiar(1, 1, 1, 1, aninhamento=5, variaveis=9) == ["aninhamentoDeFonte", "variaveis"]
    assert metricas.acima_do_limiar(1, 1, 1, 1, aninhamento=4, variaveis=8) == []        # no limiar: nao passa
    assert metricas.acima_do_limiar(1, 1, 1, 1) == []                                    # estrutura antiga, sem as medidas
    # limiar que o perfil nao conhece (documento antigo) nao derruba nada
    assert metricas.acima_do_limiar(1, 1, 1, 1, {"complexidadeDeFonte": 15, "complexidadeIl": 20, "linhasLogicas": 20,
                                                 "parametros": 5}, aninhamento=9) == []
    doc = analise.analisar(ESTRUTURA, limiares={"aninhamentoDeFonte": 1, "variaveis": 2})
    aninhados = [m for m in doc["metodos"] if "aninhamentoDeFonte" in m["acima"]]
    com_variaveis = [m for m in doc["metodos"] if "variaveis" in m["acima"]]
    assert aninhados and all(m["aninhamentoDeFonte"] > 1 for m in aninhados)
    assert com_variaveis and all(m["variaveis"] > 2 for m in com_variaveis)
    assert not [m for m in DOC["metodos"] if {"aninhamentoDeFonte", "variaveis"} & set(m["acima"])]   # na regua de partida, nenhum
    assert doc["divida"]["porProblema"][0]["itens"] > 0 and doc["divida"]["minutos"] > DOC["divida"]["minutos"]  # metodo dificil de ler entra na divida como os outros


def test_limiar_de_distancia_muda_a_zona_e_nao_a_distancia():
    """Na fixture, Fx.Nucleo.Dominio esta a 0,6 do equilibrio (dentro do produto) e Fx.Nucleo.Ciclo.Ida a 0,5."""
    assert NS["Fx.Nucleo.Dominio"]["distanciaNoProduto"] == 0.6 and NS["Fx.Nucleo.Dominio"]["zonaNoProduto"] == "equilibrio"
    ns = {n["nome"]: n for n in analise.analisar(ESTRUTURA, limiares={"distancia": 0.5})["namespaces"]}
    assert ns["Fx.Nucleo.Dominio"]["distanciaNoProduto"] == 0.6
    assert ns["Fx.Nucleo.Dominio"]["zonaNoProduto"] in ("dor", "inutilidade")
    assert ns["Fx.Nucleo.Ciclo.Ida"]["zonaNoProduto"] == "equilibrio"            # exatamente no limiar: nao passa


def test_limiar_com_nome_que_a_analise_nao_conhece_e_recusado():
    with pytest.raises(ValueError, match="limiar desconhecido: complexidade_de_fonte"):
        analise.analisar(ESTRUTURA, limiares={"complexidade_de_fonte": 3})


# ------------------------------------------------------------------ tipos acima do limiar (AB#10892, ADR-0018)
def test_limiares_por_tipo():
    acima = metricas.tipo_acima_do_limiar
    assert acima(5, 50, 0.8, 1.0, 11, 11) == []                                   # todos no limiar ou abaixo
    assert acima(6, 50, 0.8, 1.0, 11, 11) == ["profundidadeDeHeranca"]            # heranca: o proprio limiar ja passa
    assert acima(1, 51, 0.81, 1.01, 11, 11) == ["dependenciasDoTipo", "lcom", "lcomHs"]
    assert acima(None, 3, None, None, 0, 0) == []                                 # interface: nada se aplica


@pytest.mark.parametrize("metodos, campos, esperado", [
    (11, 11, ["lcom", "lcomHs"]),
    (10, 11, []),             # "mais de 10": com 10 metodos ainda e tipo pequeno
    (11, 10, []),
    (50, 2, []),              # muitos metodos e dois campos: o indice salta, e nao diz nada
])
def test_coesao_so_passa_em_tipo_com_mais_de_dez_campos_e_dez_metodos(metodos, campos, esperado):
    assert metricas.tipo_acima_do_limiar(1, 3, 0.95, 1.4, metodos, campos) == esperado


def test_limiar_por_tipo_trocado_vale_no_lugar_do_de_partida():
    limiares = {**metricas.LIMIARES_PADRAO, "profundidadeDeHeranca": 3, "dependenciasDoTipo": 10, "lcom": 0.5}
    assert metricas.tipo_acima_do_limiar(3, 11, 0.6, 0.7, 11, 11, limiares) == ["profundidadeDeHeranca", "dependenciasDoTipo", "lcom"]
    assert metricas.tipo_acima_do_limiar(3, 11, 0.6, 0.7, 11, 11) == []


def test_na_fixture_nenhum_tipo_passa_dos_limiares_de_partida():
    assert all(t["acima"] == [] for t in DOC["tipos"]) and DOC["resumo"]["tiposAcimaDoLimiar"] == 0


def test_limiar_de_heranca_mais_baixo_marca_os_tipos_da_fixture():
    """Fx.Exe/Heranca.cs: o numero no fim do nome e a profundidade. Com limiar 3, passam Neta3 e ErroDeNegocio4."""
    doc = analise.analisar(ESTRUTURA, limiares={"profundidadeDeHeranca": 3})
    marcados = {t["nome"]: t["acima"] for t in doc["tipos"] if t["acima"]}
    assert marcados["Fx.Exe.Neta3"] == ["profundidadeDeHeranca"] and marcados["Fx.Exe.ErroDeNegocio4"] == ["profundidadeDeHeranca"]
    assert "Fx.Exe.Filha2" not in marcados and "Fx.Exe.Ponto2" not in marcados
    assert all(TIPO[nome]["profundidadeDeHeranca"] >= 3 for nome in marcados)
    assert doc["resumo"]["tiposAcimaDoLimiar"] == sum(1 for t in doc["tipos"] if t["acima"] and not t["gerado"])
    # so `acima` e a contagem mudam: nenhuma metrica depende do limiar
    # (e a divida, que sai do `acima`)
    assert [{k: v for k, v in t.items() if k not in ("acima", "dividaMinutos")} for t in doc["tipos"]] == \
           [{k: v for k, v in t.items() if k not in ("acima", "dividaMinutos")} for t in DOC["tipos"]]
    assert doc["metodos"] == DOC["metodos"] and doc["namespaces"] == DOC["namespaces"]


def test_limiar_de_dependencias_usa_o_ce_total_do_tipo():
    maior = max(DOC["tipos"], key=lambda t: t["ce"])
    doc = analise.analisar(ESTRUTURA, limiares={"dependenciasDoTipo": maior["ce"] - 1})
    marcados = [t for t in doc["tipos"] if "dependenciasDoTipo" in t["acima"]]
    assert marcados and all(t["ce"] >= maior["ce"] for t in marcados)
    no_limiar = analise.analisar(ESTRUTURA, limiares={"dependenciasDoTipo": maior["ce"]})
    assert not any("dependenciasDoTipo" in t["acima"] for t in no_limiar["tipos"])   # igual ao limiar nao passa


def test_tipo_gerado_acima_do_limiar_fica_marcado_e_fora_da_contagem():
    gerados = [t["nome"] for t in DOC["tipos"] if t["gerado"]]
    assert gerados                                                                  # a fixture tem dois
    doc = analise.analisar(ESTRUTURA, limiares={"dependenciasDoTipo": 0.5, "profundidadeDeHeranca": 1})
    por_nome = {t["nome"]: t for t in doc["tipos"]}
    assert all(por_nome[g]["acima"] for g in gerados)
    assert doc["resumo"]["tiposAcimaDoLimiar"] == sum(1 for t in doc["tipos"] if t["acima"]) - len(gerados)


# ------------------------------------------------------------------ camadas (AB#10904, ADR-0019)
from depsnitch.arquitetura import camadas as CAM   # noqa: E402

FX_CAMADAS = {
    "dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]},
    "servicos": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]},
    "ciclo": {"assemblies": [], "namespaces": ["Fx.Nucleo.Ciclo.*"]},
    "app": {"assemblies": ["Fx.App"], "namespaces": []},
}


@pytest.mark.parametrize("namespace, padrao, esperado", [
    ("Loja.Dominio", "Loja.Dominio", True),
    ("Loja.Dominio.Pedidos", "Loja.Dominio", False),        # sem `.*`, so o exato
    ("Loja.Dominio", "Loja.Dominio.*", True),               # o proprio namespace entra
    ("Loja.Dominio.Pedidos.Itens", "Loja.Dominio.*", True),
    ("Loja.DominioAntigo", "Loja.Dominio.*", False),        # nome que so comeca igual nao entra
    ("Loja", "Loja.Dominio.*", False),
    ("", "Loja.*", False),                                  # namespace global
])
def test_padrao_de_namespace(namespace, padrao, esperado):
    assert CAM.casa(namespace, padrao) is esperado


def test_sem_camada_declarada_o_documento_so_ganha_os_campos_vazios():
    assert DOC["camadas"] == [] and DOC["dependencias"]["camadas"] == []
    assert DOC["resumo"]["camadas"] == 0 and DOC["resumo"]["tiposSemCamada"] is None
    assert all(t["camada"] is None for t in DOC["tipos"])


def test_cada_tipo_sai_com_a_camada_que_o_arquivo_declarou():
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS)
    por_tipo = {t["nome"]: t for t in doc["tipos"]}
    for t in doc["tipos"]:
        if t["namespace"] == "Fx.Nucleo.Dominio":
            esperada = "dominio"
        elif t["namespace"] == "Fx.Nucleo.Servicos":
            esperada = "servicos"
        elif t["namespace"].startswith("Fx.Nucleo.Ciclo."):
            esperada = "ciclo"
        elif t["assembly"] == "Fx.App":
            esperada = "app"
        else:
            esperada = None
        assert t["camada"] == esperada, t["nome"]
    assert [c["nome"] for c in doc["camadas"]] == ["dominio", "servicos", "ciclo", "app"]      # a ordem do arquivo
    assert sum(c["tipos"] for c in doc["camadas"]) + doc["resumo"]["tiposSemCamada"] == len(doc["tipos"])
    assert doc["resumo"]["camadas"] == 4 and doc["resumo"]["tiposSemCamada"] > 0     # Fx.Exe e Fx.Nucleo.Coesao ficam de fora
    assert por_tipo["Fx.Exe.Raiz1"]["camada"] is None
    # so os campos de camada sao novos: nenhuma metrica depende da declaracao
    sem = lambda d: [{k: v for k, v in t.items() if k != "camada"} for t in d["tipos"]]   # noqa: E731
    assert sem(doc) == sem(DOC)
    for chave in ("assemblies", "namespaces", "metodos", "ciclos", "limiares"):
        assert doc[chave] == DOC[chave]


def test_dependencias_entre_camadas_contam_as_ligacoes_entre_tipos():
    """Refaz a conta por fora, a partir de quem cada tipo usa na estrutura, e compara com o documento."""
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS)
    camada = {t["nome"]: t["camada"] for t in doc["tipos"]}
    esperado: dict[tuple[str, str], int] = {}
    for a in ESTRUTURA["assemblies"]:
        for t in a["tipos"]:
            destinos = {d["tipo"] for d in t["dependencias"] if d["tipo"] in camada and d["tipo"] != t["nome"]}
            for d in destinos:
                de, para = camada[t["nome"]], camada[d]
                if de and para and de != para:
                    esperado[(de, para)] = esperado.get((de, para), 0) + 1
    assert {(d["de"], d["para"]): d["tipos"] for d in doc["dependencias"]["camadas"]} == esperado
    assert ("servicos", "dominio") in esperado and ("dominio", "servicos") not in esperado    # a fixture e em camadas
    por_nome = {c["nome"]: c for c in doc["camadas"]}
    assert "dominio" in por_nome["servicos"]["usa"] and "servicos" in por_nome["dominio"]["usadaPor"]
    assert por_nome["dominio"]["usa"] == []


def test_tipo_em_duas_camadas_e_erro_que_diz_o_tipo_e_as_camadas():
    duas = {"nucleo": {"assemblies": ["Fx.Nucleo"], "namespaces": []},
            "dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]}}
    with pytest.raises(CAM.ErroDeCamadas) as erro:
        analise.analisar(ESTRUTURA, camadas=duas)
    texto = str(erro.value)
    assert "estao nas camadas 'nucleo' e 'dominio' ao mesmo tempo" in texto and "Fx.Nucleo.Dominio." in texto


def test_camada_que_nao_pega_tipo_nenhum_e_erro_que_mostra_os_assemblies_do_produto():
    with pytest.raises(CAM.ErroDeCamadas) as erro:
        analise.analisar(ESTRUTURA, camadas={"dominio": {"assemblies": ["Fx.Nucelo"], "namespaces": []}})
    assert "camada(s) sem nenhum tipo: dominio" in str(erro.value)
    assert "os assemblies do produto sao Fx.App, Fx.Exe, Fx.Nucleo" in str(erro.value)


def test_assembly_de_teste_nao_e_do_produto_e_camada_so_com_ele_fica_vazia():
    with pytest.raises(CAM.ErroDeCamadas, match="sem nenhum tipo: app"):
        analise.analisar(ESTRUTURA, frozenset({"Fx.App"}), camadas={"app": {"assemblies": ["Fx.App"], "namespaces": []}})


def test_mensagem_de_erro_com_muitos_tipos_mostra_cinco_e_conta_o_resto():
    tipos = {f"N.T{i}": {"assembly": "A", "namespace": "N"} for i in range(8)}
    with pytest.raises(CAM.ErroDeCamadas, match=r"8 tipo\(s\) estao nas camadas 'x' e 'y'.*N\.T4 e mais 3"):
        CAM.classificar(tipos, {"x": {"assemblies": ["A"]}, "y": {"namespaces": ["N"]}})


# ------------------------------------------------------------------ dependencia proibida (AB#10905, ADR-0020)
def test_sem_regra_o_documento_so_ganha_os_campos_vazios():
    assert DOC["regrasDeCamada"] == []
    assert (DOC["resumo"]["regrasDeCamada"], DOC["resumo"]["regrasQuebradas"], DOC["resumo"]["ligacoesProibidas"]) == (0, 0, 0)


def test_regra_quebrada_lista_as_ligacoes_e_regra_cumprida_aparece_com_zero():
    """Na fixture, servicos usa dominio e dominio nao usa servicos."""
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS, proibido=[("servicos", "dominio"), ("dominio", "servicos")])
    quebrada, cumprida = doc["regrasDeCamada"]
    peso = {(d["de"], d["para"]): d["tipos"] for d in doc["dependencias"]["camadas"]}
    assert (quebrada["de"], quebrada["para"]) == ("servicos", "dominio")
    assert quebrada["violacoes"] == peso[("servicos", "dominio")] == len(quebrada["ligacoes"]) > 0
    camada = {t["nome"]: t["camada"] for t in doc["tipos"]}
    for l in quebrada["ligacoes"]:
        assert camada[l["de"]] == "servicos" and camada[l["para"]] == "dominio"
        assert l["arquivo"] == TIPO[l["de"]]["arquivo"] and l["linha"] == TIPO[l["de"]]["linha"]
    assert cumprida == {"de": "dominio", "para": "servicos", "violacoes": 0, "ligacoesDeGerados": 0, "ligacoesEmExcecao": 0,
                        "excecoes": [], "ligacoes": []}
    assert (doc["resumo"]["regrasDeCamada"], doc["resumo"]["regrasQuebradas"]) == (2, 1)
    assert doc["resumo"]["ligacoesProibidas"] == quebrada["violacoes"]
    # a regra nao muda mais nada no documento
    sem = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS)
    for chave in ("camadas", "tipos", "dependencias", "metodos", "ciclos", "namespaces", "assemblies"):
        assert doc[chave] == sem[chave]


def test_ligacao_que_sai_de_tipo_gerado_nao_e_violacao_mas_e_contada():
    tipos = {"A.Servico": {"gerado": False, "arquivo": "src/Servico.cs", "linha": 9},
             "A.ClienteGerado": {"gerado": True, "arquivo": "src/Reference.cs", "linha": 1},
             "I.Repositorio": {"gerado": False, "arquivo": "src/Repo.cs", "linha": 3},
             "I.Fila": {"gerado": False, "arquivo": "src/Fila.cs", "linha": 5}}
    camada_de = {"A.Servico": "aplicacao", "A.ClienteGerado": "aplicacao", "I.Repositorio": "infra", "I.Fila": "infra"}
    usa = {"A.Servico": {"I.Repositorio", "I.Fila"}, "A.ClienteGerado": {"I.Fila"}, "I.Repositorio": {"A.Servico"}, "I.Fila": set()}
    (regra,) = CAM.conferir([("aplicacao", "infra")], camada_de, usa, tipos)
    assert regra["violacoes"] == 2 and regra["ligacoesDeGerados"] == 1
    assert regra["ligacoes"] == [
        {"de": "A.Servico", "para": "I.Fila", "arquivo": "src/Servico.cs", "linha": 9},
        {"de": "A.Servico", "para": "I.Repositorio", "arquivo": "src/Servico.cs", "linha": 9}]


def test_a_regra_tem_sentido_o_inverso_nao_e_violacao():
    tipos = {"A.X": {"gerado": False}, "I.Y": {"gerado": False}}
    (regra,) = CAM.conferir([("aplicacao", "infra")], {"A.X": "aplicacao", "I.Y": "infra"}, {"A.X": set(), "I.Y": {"A.X"}}, tipos)
    assert regra["violacoes"] == 0


def test_regra_sobre_camada_que_a_analise_nao_recebeu_e_recusada():
    with pytest.raises(ValueError, match="cita camada nao declarada: infra"):
        analise.analisar(ESTRUTURA, camadas=FX_CAMADAS, proibido=[("dominio", "infra")])


# ------------------------------------------------------------------ excecao a uma regra (AB#10906, ADR-0021)
_T = {"Api.Controle": {"gerado": False, "arquivo": "src/Controle.cs", "linha": 4},
      "Api.Montagem": {"gerado": False, "arquivo": "src/Montagem.cs", "linha": 7},
      "Api.Gerado": {"gerado": True, "arquivo": "src/Ref.cs", "linha": 1},
      "Infra.Repo": {"gerado": False}, "Infra.Fila": {"gerado": False}}
_C = {"Api.Controle": "api", "Api.Montagem": "api", "Api.Gerado": "api", "Infra.Repo": "infra", "Infra.Fila": "infra"}
_U = {"Api.Controle": {"Infra.Repo"}, "Api.Montagem": {"Infra.Repo", "Infra.Fila"}, "Api.Gerado": {"Infra.Fila"},
      "Infra.Repo": set(), "Infra.Fila": set()}


def test_ligacao_de_tipo_em_excecao_sai_das_violacoes_e_e_contada_na_excecao():
    sem = CAM.conferir([("api", "infra")], _C, _U, _T)[0]
    assert sem["violacoes"] == 3 and sem["excecoes"] == [] and sem["ligacoesEmExcecao"] == 0

    com = CAM.conferir([{"de": "api", "para": "infra", "exceto": [{"tipo": "Api.Montagem", "motivo": "ponto de montagem"}]}], _C, _U, _T)[0]
    assert com["violacoes"] == 1 and [l["de"] for l in com["ligacoes"]] == ["Api.Controle"]
    assert com["excecoes"] == [{"tipo": "Api.Montagem", "motivo": "ponto de montagem", "ligacoes": 2}]
    assert com["ligacoesEmExcecao"] == 2 and com["ligacoesDeGerados"] == 1
    # nada some: violacoes + em excecao + de gerados e o total de ligacoes entre as duas camadas
    assert com["violacoes"] + com["ligacoesEmExcecao"] + com["ligacoesDeGerados"] == sem["violacoes"] + sem["ligacoesDeGerados"]


def test_excecao_que_nao_cobre_ligacao_nenhuma_sai_com_zero_e_nao_e_erro():
    """Tres jeitos de ficar sem uso: o tipo nao existe mais (ou foi digitado errado), esta noutra camada, ou parou de usar."""
    exceto = [{"tipo": "Api.NaoExiste", "motivo": "a"}, {"tipo": "Infra.Repo", "motivo": "b"}, {"tipo": "Api.Controle", "motivo": "c"}]
    usa = {**_U, "Api.Controle": set()}
    (regra,) = CAM.conferir([{"de": "api", "para": "infra", "exceto": exceto}], _C, usa, _T)
    assert [e["ligacoes"] for e in regra["excecoes"]] == [0, 0, 0]
    assert regra["violacoes"] == 2                                   # as de Api.Montagem continuam aparecendo


def test_excecao_em_tipo_gerado_nao_conta_duas_vezes():
    (regra,) = CAM.conferir([{"de": "api", "para": "infra", "exceto": [{"tipo": "Api.Gerado", "motivo": "x"}]}], _C, _U, _T)
    assert regra["ligacoesDeGerados"] == 1 and regra["excecoes"][0]["ligacoes"] == 0


def test_excecao_na_fixture_tira_do_resultado_so_as_ligacoes_daquele_tipo():
    sem = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS, proibido=[("servicos", "dominio")])
    origem = sem["regrasDeCamada"][0]["ligacoes"][0]["de"]
    dele = sum(1 for l in sem["regrasDeCamada"][0]["ligacoes"] if l["de"] == origem)
    doc = analise.analisar(ESTRUTURA, camadas=FX_CAMADAS,
                           proibido=[{"de": "servicos", "para": "dominio", "exceto": [{"tipo": origem, "motivo": "teste"}]}])
    regra = doc["regrasDeCamada"][0]
    assert regra["violacoes"] == sem["regrasDeCamada"][0]["violacoes"] - dele
    assert regra["excecoes"] == [{"tipo": origem, "motivo": "teste", "ligacoes": dele}]
    assert all(l["de"] != origem for l in regra["ligacoes"])
    r = doc["resumo"]
    assert (r["excecoesDeCamada"], r["excecoesSemUso"], r["ligacoesEmExcecao"]) == (1, 0, dele)
    assert r["ligacoesProibidas"] == regra["violacoes"]
    assert doc["dependencias"] == sem["dependencias"]                # a dependencia entre camadas continua a mesma


def test_sem_excecao_o_resumo_traz_os_campos_zerados():
    r = DOC["resumo"]
    assert (r["excecoesDeCamada"], r["excecoesSemUso"], r["ligacoesEmExcecao"]) == (0, 0, 0)


# ------------------------------------------------------------------ ciclo falso por tipo gerado (AB#10973)
def _estrutura_com_program_e_gerado(gerado: bool) -> dict:
    """Um `Program` sem namespace que usa o dominio, e um tipo do dominio que usa um tipo sem namespace."""
    def tipo(nome, usa=(), marca=False):
        return {"nome": nome, "namespace": nome.rsplit(".", 1)[0] if "." in nome else "", "especie": "classe", "abstrato": False,
                "visibilidade": "public", "arquivo": None, "linha": None, "campos": [], "metodos": [], "gerado": marca,
                "dependencias": [{"tipo": t, "assembly": "Loja", "origens": {"corpo": 1}} for t in usa]}

    return {"esquema": analise.ESQUEMA_DA_ESTRUTURA, "assemblies": [{"nome": "Loja", "temPdb": True, "tipos": [
        tipo("Program", ["Loja.Dominio.Pedido", "Loja.Api.Rotas"]),
        tipo("Loja.Api.Rotas", ["Loja.Dominio.Pedido"]),
        tipo("Loja.Dominio.Pedido", ["<PrivateImplementationDetails>+__StaticArrayInitTypeSize=12"]),
        tipo("<PrivateImplementationDetails>+__StaticArrayInitTypeSize=12", marca=gerado)]}]}


def test_tipo_gerado_no_namespace_vazio_nao_fecha_ciclo_com_o_program():
    doc = analise.analisar(_estrutura_com_program_e_gerado(gerado=True))
    assert doc["ciclos"]["namespaces"] == [] and doc["resumo"]["ciclosDeNamespace"] == 0 and doc["resumo"]["namespacesEmCiclo"] == 0
    # a ligacao continua no modelo e nas metricas: so o grafo dos ciclos a ignora
    assert ("Loja.Dominio", "") in {(d["de"], d["para"]) for d in doc["dependencias"]["namespaces"]}


def test_o_mesmo_desenho_com_tipo_escrito_a_mao_e_ciclo_de_verdade():
    doc = analise.analisar(_estrutura_com_program_e_gerado(gerado=False))
    assert doc["ciclos"]["namespaces"] == [["", "Loja.Api", "Loja.Dominio"]]      # o Program usa a Api, que usa o dominio, que volta


def test_ligacao_que_sai_de_tipo_gerado_tambem_nao_fecha_ciclo():
    def tipo(nome, usa=(), marca=False):
        return {"nome": nome, "namespace": nome.rsplit(".", 1)[0], "especie": "classe", "abstrato": False, "visibilidade": "public",
                "arquivo": None, "linha": None, "campos": [], "metodos": [], "gerado": marca,
                "dependencias": [{"tipo": t, "assembly": "Loja", "origens": {"corpo": 1}} for t in usa]}

    doc = analise.analisar({"esquema": analise.ESQUEMA_DA_ESTRUTURA, "assemblies": [{"nome": "Loja", "temPdb": True, "tipos": [
        tipo("Loja.Api.Rotas", ["Loja.Dados.Cliente"]), tipo("Loja.Dados.Cliente"),
        tipo("Loja.Dados.ClienteGerado", ["Loja.Api.Rotas"], marca=True)]}]})
    assert doc["ciclos"]["namespaces"] == []


# ------------------------------------------------------------------ construtor de record posicional (ADR-0058)
def _metodo_do_record(nome, especie="metodo", parametros=0, sintetizado=False, linhas=1):
    return {"nome": nome, "especie": especie, "estatico": False, "abstrato": False, "visibilidade": "public", "sintetizado": sintetizado,
            "parametros": parametros, "instrucoes": 5, "desviosIl": 0, "complexidadeDeFonte": 1, "pontosDeSequencia": linhas,
            "arquivo": "src/Loja/Pedido.cs", "linha": 7, "camposAcessados": [], "metodosChamados": []}


def _tipo_com(nome, metodos):
    return {"nome": nome, "namespace": nome.rsplit(".", 1)[0], "especie": "classe", "abstrato": False, "visibilidade": "public",
            "arquivo": "src/Loja/Pedido.cs", "linha": 5, "campos": [], "metodos": metodos, "dependencias": [], "gerado": False}


def _record(nome, campos, extra=()):
    lista = ",".join(["System.String"] * campos)
    return _tipo_com(nome, [_metodo_do_record(f".ctor({lista})", "construtor", campos),
                            _metodo_do_record(f"Deconstruct({lista})", parametros=campos, sintetizado=True),
                            _metodo_do_record("PrintMembers(System.Text.StringBuilder)", parametros=1, sintetizado=True),
                            _metodo_do_record("<Clone>$()", sintetizado=True), *extra])


def _doc_de(*tipos):
    return analise.analisar({"esquema": analise.ESQUEMA_DA_ESTRUTURA, "assemblies": [{"nome": "Loja", "temPdb": True, "tipos": list(tipos)}]})


def test_construtor_de_record_posicional_nao_e_metodo_com_parametros_demais():
    doc = _doc_de(_record("Loja.Pedido", 9))
    assert doc["metodos"] == [] and doc["resumo"]["metodosAcimaDoLimiar"] == 0
    assert doc["recordsComMuitosCampos"] == [{"tipo": "Loja.Pedido", "assembly": "Loja", "arquivo": "src/Loja/Pedido.cs", "linha": 7,
                                              "campos": 9, "gerado": False}]
    assert doc["resumo"]["recordsComMuitosCampos"] == 1
    por_problema = {p["problema"]: p for p in doc["divida"]["porProblema"]}
    assert por_problema["metodoComParametrosDemais"] == {"problema": "metodoComParametrosDemais", "itens": 0, "minutos": 0}


def test_record_com_poucos_campos_nao_aparece_em_lugar_nenhum():
    doc = _doc_de(_record("Loja.Item", 3))
    assert doc["metodos"] == [] and doc["recordsComMuitosCampos"] == []


def test_classe_comum_com_construtor_grande_continua_devendo():
    doc = _doc_de(_tipo_com("Loja.Servico", [_metodo_do_record(".ctor(" + ",".join(["System.String"] * 9) + ")", "construtor", 9)]))
    assert [m["acima"] for m in doc["metodos"]] == [["parametros"]] and doc["recordsComMuitosCampos"] == []
    assert doc["divida"]["porProblema"][1]["itens"] == 1


def test_no_record_so_o_construtor_da_lista_e_poupado_o_outro_construtor_e_os_metodos_nao():
    outro = _metodo_do_record(".ctor(" + ",".join(["System.Int32"] * 7) + ")", "construtor", 7)
    metodo = _metodo_do_record("Calcular(" + ",".join(["System.Int32"] * 8) + ")", parametros=8)
    doc = _doc_de(_record("Loja.Pedido", 9, extra=[outro, metodo]))
    assert sorted((m["nome"].split("(")[0], m["parametros"]) for m in doc["metodos"]) == [(".ctor", 7), ("Calcular", 8)]
    assert [r["campos"] for r in doc["recordsComMuitosCampos"]] == [9]


def test_construtor_de_record_que_passa_de_outro_limiar_continua_na_lista_por_esse_motivo():
    t = _record("Loja.Pedido", 9)
    t["metodos"][0]["pontosDeSequencia"] = 200
    doc = _doc_de(t)
    assert [m["acima"] for m in doc["metodos"]] == [["linhasLogicas"]] and len(doc["recordsComMuitosCampos"]) == 1


def test_deconstruct_escrito_a_mao_nao_faz_de_uma_classe_um_record():
    lista = ",".join(["System.String"] * 9)
    doc = _doc_de(_tipo_com("Loja.Par", [_metodo_do_record(f".ctor({lista})", "construtor", 9), _metodo_do_record(f"Deconstruct({lista})", parametros=9)]))
    assert doc["recordsComMuitosCampos"] == [] and len(doc["metodos"]) == 2


def test_a_regua_diz_que_o_construtor_de_record_nao_conta():
    assert _doc_de(_record("Loja.Pedido", 9))["divida"]["constantes"]["construtorDeRecordPosicionalConta"] is False


# ------------------------------------------------------------------ ADR-0061: aninhamento, comentario, variaveis e privado sem chamada
def _metodo_da_fixture(tipo: str, comeco: str) -> dict:
    t = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"] == tipo)
    return next(m for m in t["metodos"] if m["nome"].startswith(comeco))


def test_aninhamento_conta_comando_dentro_de_comando_e_else_if_nao_aprofunda():
    medido = {n: _metodo_da_fixture("Fx.Exe.Complexidade", n)["aninhamentoDeFonte"]
              for n in ("Reto1", "If2", "IfElseIf3", "Continue4", "Catch3", "Switch4")}
    assert medido == {"Reto1": 0, "If2": 1, "IfElseIf3": 1, "Continue4": 2, "Catch3": 1, "Switch4": 1}


def test_comentario_e_variaveis_saem_do_fonte_e_do_il():
    ctor = _metodo_da_fixture("Fx.Exe.Complexidade", ".ctor")
    assert ctor["linhasDeComentario"] == 1 and _metodo_da_fixture("Fx.Exe.Complexidade", "Reto1")["linhasDeComentario"] == 0
    assert _metodo_da_fixture("Fx.Exe.Complexidade", "Continue4")["variaveis"] >= 2   # s e i, mais as temporarias do compilador


def test_privado_que_ninguem_chama_e_listado_e_o_resto_nao():
    def m(nome, vis="private", chama=(), sint=False):
        return {"nome": nome, "visibilidade": vis, "sintetizado": sint, "metodosChamados": list(chama), "pontosDeSequencia": 3,
                "arquivo": "src/Loja/Pedido.cs", "linha": 9}
    tipos = {
        "Loja.Pedido": {"assembly": "Loja", "gerado": False, "metodos": [
            m("Fechar()", vis="public", chama=["Validar()", "OnMudou(System.Object)"]),
            m("Validar()"), m("Esquecido()"), m("OnMudou(System.Object)"),
            m(".ctor()"), m("System.IDisposable.Dispose()"), m("get_Id()", sint=True), m("Interno()", vis="internal")]},
        "Loja.Gerado": {"assembly": "Loja", "gerado": True, "metodos": [m("Esquecido()")]}}
    assert [(x["tipo"], x["metodo"]) for x in analise.metodos_sem_chamada(tipos)] == [("Loja.Pedido", "Esquecido()")]


def test_o_resumo_e_o_documento_trazem_os_privados_sem_chamada():
    assert DOC["resumo"]["metodosSemChamada"] == len(DOC["metodosSemChamada"])
