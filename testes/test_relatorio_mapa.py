"""O mapa de dependencia navegavel (AB#10941): o dado que vai para a pagina e a conta do desenho.

A conta do desenho e JavaScript puro, sem pagina. Os testes dela rodam no Node; sem Node na maquina, sao pulados
(o dado e a moldura continuam conferidos em Python).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from depsnitch import relatorio_arquitetura as RA
from depsnitch import relatorio_mapa as M
from depsnitch.arquitetura import analise

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))
DOC = analise.analisar(ESTRUTURA)
DADOS = M.dados(DOC)
NODE = shutil.which("node")
com_node = pytest.mark.skipif(NODE is None, reason="sem Node na máquina: a conta do desenho não é exercitada")


# ------------------------------------------------------------------ o campo novo do documento
def test_cada_tipo_diz_quais_tipos_do_produto_usa_e_a_conta_fecha_com_o_numero_que_ja_existia():
    nomes = {t["nome"] for t in DOC["tipos"]}
    for t in DOC["tipos"]:
        assert t["usa"] == sorted(t["usa"]) and len(t["usa"]) == t["ceNoProduto"]
        assert set(t["usa"]) <= nomes and t["nome"] not in t["usa"]


def test_as_ligacoes_entre_tipos_agrupadas_dao_as_ligacoes_entre_assemblies_do_documento():
    asm_de = {t["nome"]: t["assembly"] for t in DOC["tipos"]}
    conta = Counter((t["assembly"], asm_de[u]) for t in DOC["tipos"] for u in t["usa"] if asm_de[u] != t["assembly"])
    assert dict(conta) == {(d["de"], d["para"]): d["tipos"] for d in DOC["dependencias"]["assemblies"]}


# ------------------------------------------------------------------ o dado que vai para a pagina
def test_o_dado_tem_um_bloco_por_assembly_e_um_por_namespace_dentro_do_assembly():
    assemblies = [n for n in DADOS["nos"] if n["e"] == "a"]
    namespaces = [n for n in DADOS["nos"] if n["e"] == "n"]
    metodos = sum(1 for n in DADOS["nos"] if n["e"] == "m")
    assert [n["e"] for n in DADOS["nos"]] == ["a"] * len(assemblies) + ["n"] * len(namespaces) + ["t"] * len(DOC["tipos"]) + ["m"] * metodos
    assert [a["n"] for a in assemblies] == sorted({t["assembly"] for t in DOC["tipos"]})
    assert all(a["p"] == -1 for a in assemblies) and all(DADOS["nos"][n["p"]]["e"] == "a" for n in namespaces)
    assert len(namespaces) == len({(t["assembly"], t["namespace"]) for t in DOC["tipos"]})
    assert sum(a["t"] for a in assemblies) == sum(n["t"] for n in namespaces) == len(DOC["tipos"]) == len(DADOS["tipos"])
    for a in range(len(assemblies)):       # o assembly soma os namespaces dele
        assert assemblies[a]["t"] == sum(n["t"] for n in namespaces if n["p"] == a)


def test_o_dado_nao_depende_da_ordem_da_entrada():
    virado = {**DOC, "tipos": list(reversed(DOC["tipos"]))}
    assert M.dados(virado) == DADOS


def test_cada_tipo_e_um_bloco_dentro_do_seu_namespace_com_o_nome_sem_o_namespace():
    tipos = sorted(DOC["tipos"], key=lambda t: t["nome"])
    blocos = [n for n in DADOS["nos"] if n["e"] == "t"]
    primeiro = _primeiro_tipo(DADOS)
    assert [par[0] for par in DADOS["tipos"]] == list(range(primeiro, primeiro + len(blocos)))
    for t, b in zip(tipos, blocos):
        pai = DADOS["nos"][b["p"]]
        assert pai["e"] == "n" and pai["n"] == t["namespace"] and DADOS["nos"][pai["p"]]["n"] == t["assembly"]
        assert b["n"] == M.nome_curto(t) and b["k"] == M.ESPECIE[t["especie"]] and bool(b.get("g")) == t["gerado"]
        assert not (t["namespace"] and b["n"].startswith(t["namespace"] + "."))
    assert M.nome_curto({"nome": "Program", "namespace": ""}) == "Program"
    assert M.nome_curto({"nome": "Loja.Vendas.Pedido", "namespace": "Loja.Vendas"}) == "Pedido"
    assert M.nome_curto({"nome": "Loja.VendasExtra", "namespace": "Loja.Vendas"}) == "Loja.VendasExtra"


def test_o_dado_nao_leva_caminho_de_arquivo():
    bruto = json.dumps(DADOS)
    assert not any(t["arquivo"] and t["arquivo"] in bruto for t in DOC["tipos"])


# ------------------------------------------------------------------ a moldura
def test_a_aba_traz_o_mapa_escondido_ate_o_script_ligar_e_o_grafo_fixo_para_quem_nao_tem_script():
    html = RA.secao(DOC)
    assert "<div class='arq-mapa' hidden data-mapa-dados='" in html and "<script" not in html
    assert "<div class='arq-sem-mapa-js'>" in html and "class='arq-grafo'" in html       # o fixo continua na pagina
    assert ".js [hidden].arq-mapa{display:block}" in RA.CSS and ".js .arq-sem-mapa-js{display:none}" in RA.CSS
    assert "DepsnitchMapa" in RA.JS


def test_corrida_gravada_antes_do_campo_fica_com_o_grafo_fixo_e_sem_mapa():
    antigo = {**DOC, "tipos": [{k: v for k, v in t.items() if k != "usa"} for t in DOC["tipos"]]}
    html = RA.secao(antigo)
    assert not M.tem_dado(antigo) and M.html_do_mapa(antigo) == ""
    assert "data-mapa-dados" not in html and "arq-sem-mapa-js" not in html and "class='arq-grafo'" in html


def test_nome_com_aspa_e_tag_nao_escapa_do_atributo_de_dados():
    import html as H
    feio = "'><img src=x onerror=alert(1)>"
    doc = {**DOC, "tipos": [{**t, "namespace": feio if i == 0 else t["namespace"]} for i, t in enumerate(DOC["tipos"])]}
    pagina = M.html_do_mapa(doc)
    assert "<img" not in pagina and "onerror=alert(1)>" not in pagina
    dentro = pagina.split("data-mapa-dados='")[1].split("'")[0]
    assert set(dentro) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")   # compactado: nada a escapar
    assert any(n["n"] == feio for n in M.descompactar(dentro)["nos"])


# ------------------------------------------------------------------ a conta do desenho (Node)
SONDA = r"""
const M=require(process.argv[2]),fs=require('fs');
const d=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
function foto(abrir){
  const m=M.criar(d);
  d.nos.forEach((n,i)=>{if(abrir(n,i))m.aberto[i]=true});
  const r=M.desenhar(m);
  return {caixas:r.caixas,w:r.w,h:r.h,emCiclo:r.emCiclo,
          arestas:r.arestas.map(a=>({de:a.de,para:a.para,peso:a.peso,ciclo:a.ciclo,atalho:a.atalho,d:a.d}))};
}
console.log(JSON.stringify({fechado:foto(()=>false),aberto:foto(n=>n.e==='a'),denovo:foto(n=>n.e==='a'),tudo:foto(n=>n.e!=='t')}));
"""


@pytest.fixture(scope="module")
def desenho(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("mapa")
    (pasta / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (pasta / "sonda.js").write_text(SONDA, encoding="utf-8")
    (pasta / "dados.json").write_text(json.dumps(DADOS), encoding="utf-8")
    r = subprocess.run([NODE, str(pasta / "sonda.js"), str(pasta / "nucleo.js"), str(pasta / "dados.json")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _primeiro_tipo(d: dict) -> int:
    """O indice do primeiro bloco de tipo: depois deles vem os metodos (AB#75)."""
    return next(i for i, n in enumerate(d["nos"]) if n["e"] == "t")


def _nome(i: int) -> str:
    return DADOS["nos"][int(i)]["n"]


@com_node
def test_fechado_o_mapa_mostra_os_assemblies_com_as_ligacoes_do_documento(desenho):
    f = desenho["fechado"]
    assert sorted(_nome(i) for i in f["caixas"]) == sorted(a["nome"] for a in DOC["assemblies"])
    assert {(_nome(a["de"]), _nome(a["para"])): a["peso"] for a in f["arestas"]} \
        == {(d["de"], d["para"]): d["tipos"] for d in DOC["dependencias"]["assemblies"]}


@com_node
def test_aberto_as_ligacoes_entre_namespaces_batem_com_as_do_documento(desenho):
    """Somadas por nome de namespace (o mesmo namespace em dois assemblies sao dois blocos no mapa)."""
    soma = Counter()
    for a in desenho["aberto"]["arestas"]:
        if _nome(a["de"]) != _nome(a["para"]):
            soma[(_nome(a["de"]), _nome(a["para"]))] += a["peso"]
    assert dict(soma) == {(d["de"], d["para"]): d["tipos"] for d in DOC["dependencias"]["namespaces"]}


@com_node
def test_aberto_o_ciclo_entre_namespaces_aparece_marcado_e_so_ele(desenho):
    a = desenho["aberto"]
    assert sorted(_nome(i) for i in a["emCiclo"]) == sorted(n for c in DOC["ciclos"]["namespaces"] for n in c)
    no_ciclo = {(_nome(x["de"]), _nome(x["para"])) for x in a["arestas"] if x["ciclo"]}
    assert no_ciclo == {("Fx.Nucleo.Ciclo.Ida", "Fx.Nucleo.Ciclo.Volta"), ("Fx.Nucleo.Ciclo.Volta", "Fx.Nucleo.Ciclo.Ida")}
    assert not any(x["ciclo"] and x["atalho"] for x in a["arestas"])            # ligacao de ciclo nunca e escondida


@com_node
def test_com_tudo_aberto_cada_tipo_e_um_bloco_e_as_ligacoes_sao_as_do_campo_usa(desenho):
    t = desenho["tudo"]
    tipos = sorted(DOC["tipos"], key=lambda x: x["nome"])
    primeiro = _primeiro_tipo(DADOS)
    nome_de = {primeiro + i: x["nome"] for i, x in enumerate(tipos)}
    assert sum(1 for i in t["caixas"] if DADOS["nos"][int(i)]["e"] == "t") == len(tipos)
    assert all(a["peso"] == 1 for a in t["arestas"])
    assert {(nome_de[a["de"]], nome_de[a["para"]]) for a in t["arestas"]} == {(x["nome"], u) for x in tipos for u in x["usa"]}
    no_ciclo = {n for c in DOC["ciclos"]["tipos"] for n in c}
    assert {nome_de[i] for i in t["emCiclo"]} == no_ciclo


@com_node
def test_os_blocos_nao_se_sobrepoem_e_os_filhos_ficam_dentro_do_pai(desenho):
    for foto in (desenho["fechado"], desenho["aberto"], desenho["tudo"]):
        caixas = {int(i): c for i, c in foto["caixas"].items()}
        for i, c in caixas.items():
            pai = DADOS["nos"][i]["p"]
            if pai >= 0:
                p = caixas[pai]
                assert p["aberto"] and p["x"] <= c["x"] + .01 and c["x"] + c["w"] <= p["x"] + p["w"] + .01
                assert p["y"] < c["y"] and c["y"] + c["h"] <= p["y"] + p["h"] + .01
            assert 0 <= c["x"] and c["x"] + c["w"] <= foto["w"] + .01 and 0 <= c["y"] and c["y"] + c["h"] <= foto["h"] + .01
        irmaos: dict[int, list[int]] = {}
        for i in caixas:
            irmaos.setdefault(DADOS["nos"][i]["p"], []).append(i)
        for grupo in irmaos.values():
            for k, a in enumerate(grupo):
                for b in grupo[k + 1:]:
                    ca, cb = caixas[a], caixas[b]
                    separados = (ca["x"] + ca["w"] <= cb["x"] or cb["x"] + cb["w"] <= ca["x"]
                                 or ca["y"] + ca["h"] <= cb["y"] or cb["y"] + cb["h"] <= ca["y"])
                    assert separados, (_nome(a), _nome(b))


@com_node
def test_o_desenho_e_sempre_o_mesmo(desenho):
    assert desenho["aberto"] == desenho["denovo"]


@com_node
def test_o_script_da_pagina_e_javascript_valido(tmp_path):
    arq = tmp_path / "pagina.js"
    arq.write_text(M.JS, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr


# ------------------------------------------------------------------ o que a branch mudou, no mapa (fatia 3)
def _base_sem(nomes_de_tipo: set[str], ligacoes: set[tuple[str, str]]) -> dict:
    """O documento do commit base: o de agora, sem alguns tipos e sem algumas ligacoes."""
    import copy
    base = copy.deepcopy(DOC)
    base["tipos"] = [t for t in base["tipos"] if t["nome"] not in nomes_de_tipo]
    for t in base["tipos"]:
        t["usa"] = [u for u in t["usa"] if u not in nomes_de_tipo and (t["nome"], u) not in ligacoes]
    return base


def _comparado(base: dict) -> dict:
    import copy
    from depsnitch.arquitetura import comparacao
    return comparacao.comparar(copy.deepcopy(DOC), base)


def _um_tipo_que_usa_alguem() -> dict:
    return next(t for t in sorted(DOC["tipos"], key=lambda t: t["nome"]) if t["usa"] and not t["gerado"])


def test_tipo_e_ligacao_que_a_base_nao_tinha_saem_marcados_e_contados():
    t = _um_tipo_que_usa_alguem()
    outro = next(x for x in DOC["tipos"] if x["nome"] != t["nome"] and not x["gerado"] and x["nome"] not in t["usa"])
    doc = _comparado(_base_sem({outro["nome"]}, {(t["nome"], t["usa"][0])}))
    por_nome = {x["nome"]: x for x in doc["tipos"]}
    assert por_nome[outro["nome"]]["novo"] and por_nome[outro["nome"]]["usaNovo"] == [u for u in outro["usa"]]
    assert not por_nome[t["nome"]]["novo"] and t["usa"][0] in por_nome[t["nome"]]["usaNovo"]
    c = doc["comparacao"]
    assert c["tiposNovos"] == 1 and c["tiposRemovidos"] == 0 and c["ligacoesEntreTiposRemovidas"] == 0
    assert c["ligacoesEntreTiposNovas"] == sum(len(x["usaNovo"]) for x in doc["tipos"]) >= 1


def test_base_igual_nao_marca_nada_e_tipo_que_saiu_conta_como_removido():
    import copy
    igual = _comparado(copy.deepcopy(DOC))
    assert not any(t["novo"] or t["usaNovo"] for t in igual["tipos"])
    assert (igual["comparacao"]["tiposNovos"], igual["comparacao"]["ligacoesEntreTiposNovas"]) == (0, 0)
    a_mais = copy.deepcopy(DOC)
    a_mais["tipos"].append({**_um_tipo_que_usa_alguem(), "nome": "Loja.Antigo.Removido"})
    c = _comparado(a_mais)["comparacao"]
    assert c["tiposRemovidos"] == 1 and c["ligacoesEntreTiposRemovidas"] == len(_um_tipo_que_usa_alguem()["usa"])


def test_base_calculada_antes_do_campo_usa_nao_e_comparada_e_o_mapa_sai_sem_o_destaque():
    import copy
    velha = copy.deepcopy(DOC)
    for t in velha["tipos"]:
        del t["usa"]
    doc = _comparado(velha)
    assert "tiposNovos" not in doc["comparacao"] and not any("novo" in t for t in doc["tipos"])
    assert "comp" not in M.dados(doc)


def test_sem_base_o_documento_nao_guarda_marca_de_novo():
    from depsnitch.arquitetura import comparacao
    doc = _comparado(_base_sem(set(), set()))
    comparacao.comparar(doc, None)
    assert not any("novo" in t or "usaNovo" in t for t in doc["tipos"]) and "comp" not in M.dados(doc)


def test_o_dado_do_mapa_leva_o_que_a_branch_mudou():
    t = _um_tipo_que_usa_alguem()
    outro = next(x for x in DOC["tipos"] if x["nome"] != t["nome"] and not x["gerado"] and x["nome"] not in t["usa"])
    doc = _comparado(_base_sem({outro["nome"]}, {(t["nome"], t["usa"][0])}))
    d = M.dados(doc)
    tipos = sorted(doc["tipos"], key=lambda x: x["nome"])
    primeiro = _primeiro_tipo(d)
    indice = {x["nome"]: i for i, x in enumerate(tipos)}
    assert d["comp"]["tiposNovos"] == 1 and d["comp"]["ligacoesNovas"] == doc["comparacao"]["ligacoesEntreTiposNovas"]
    assert [d["nos"][primeiro + i].get("v", 0) for i in range(len(tipos))] == [int(x["nome"] == outro["nome"]) for x in tipos]
    par = d["tipos"][indice[t["nome"]]]
    assert len(par) == 3 and indice[t["usa"][0]] in par[2] and set(par[2]) <= set(par[1])
    assert all(len(p) == 2 for i, p in enumerate(d["tipos"]) if not tipos[i]["usaNovo"])
    assert "comp" not in DADOS and all(len(p) == 2 for p in DADOS["tipos"])        # sem comparacao, o dado e o de antes


def test_metodo_que_passou_de_limiar_marca_o_tipo_dele_e_namespace_que_entrou_em_ciclo_e_marcado():
    import copy
    doc = _comparado(copy.deepcopy(DOC))
    alvo = _um_tipo_que_usa_alguem()
    doc["metodos"] = [{"tipo": M.nome_curto(alvo), "assembly": alvo["assembly"], "nome": "Fechar()", "cruzou": ["linhasLogicas"], "piorou": []},
                      {"tipo": "NaoExiste", "assembly": alvo["assembly"], "nome": "X()", "cruzou": ["linhasLogicas"], "piorou": []}]
    doc["comparacao"]["namespacesQueEntraramEmCiclo"] = [alvo["namespace"]]
    d = M.dados(doc)
    com_l = [n for n in d["nos"] if n.get("l")]
    assert len(com_l) == 1 and com_l[0]["n"] == M.nome_curto(alvo) and com_l[0]["l"] == 1
    assert [n["n"] for n in d["nos"] if n.get("c")] == [alvo["namespace"]]


SONDA_DA_BRANCH = r"""
const M=require(process.argv[2]),fs=require('fs');
const d=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const m=M.criar(d),fechado=M.desenhar(m).arestas.map(a=>[a.de,a.para,a.peso,a.novas]);
d.nos.forEach((n,i)=>{if(n.e!=='t')m.aberto[i]=true});
const tudo=M.desenhar(m).arestas.map(a=>[a.de,a.para,a.peso,a.novas]);
console.log(JSON.stringify({fechado:fechado,tudo:tudo,marcas:M.marcas(m),texto:d.nos.map((n,i)=>M.textoDaMarca(m,i))}));
"""


@com_node
def test_no_desenho_as_ligacoes_novas_somam_o_total_em_qualquer_nivel_e_as_marcas_sobem_ate_o_assembly(tmp_path):
    t = _um_tipo_que_usa_alguem()
    outro = next(x for x in DOC["tipos"] if x["nome"] != t["nome"] and not x["gerado"] and x["nome"] not in t["usa"])
    doc = _comparado(_base_sem({outro["nome"]}, {(t["nome"], t["usa"][0])}))
    d = M.dados(doc)
    (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (tmp_path / "sonda.js").write_text(SONDA_DA_BRANCH, encoding="utf-8")
    (tmp_path / "dados.json").write_text(json.dumps(d), encoding="utf-8")
    r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    s = json.loads(r.stdout)
    assert sum(a[3] for a in s["tudo"]) == d["comp"]["ligacoesNovas"] and all(a[3] <= a[2] for a in s["tudo"] + s["fechado"])
    asm_de = {x["nome"]: x["assembly"] for x in doc["tipos"]}
    entre_assemblies = sum(1 for x in doc["tipos"] for u in x["usaNovo"] if asm_de[u] != x["assembly"])
    assert sum(a[3] for a in s["fechado"]) == entre_assemblies
    novo = next(i for i, n in enumerate(d["nos"]) if n.get("v"))
    cadeia, x = [], novo
    while x >= 0:
        cadeia.append(x)
        x = d["nos"][x]["p"]
    assert len(cadeia) == 3 and all(s["marcas"][i]["v"] == 1 for i in cadeia)
    assert "＋" in s["texto"][novo] and "＋1" in s["texto"][cadeia[-1]]
    assert sum(k["v"] for i, k in enumerate(s["marcas"]) if d["nos"][i]["e"] == "a") == 1


# ------------------------------------------------------------------ AB#10978: tipo gerado nao fecha ciclo na tela
def _doc_com_gerado(gerado: bool) -> dict:
    from .test_arquitetura import _estrutura_com_program_e_gerado
    return analise.analisar(_estrutura_com_program_e_gerado(gerado))


def test_a_matriz_nao_marca_ciclo_que_so_existe_por_tipo_gerado():
    from depsnitch import relatorio_arquitetura as RA
    gerado, escrito = _doc_com_gerado(True), _doc_com_gerado(False)
    m = RA.matriz_de_dependencia(gerado["namespaces"], gerado["dependencias"]["namespaces"])
    corpo = m.split("<tbody>")[1]                                           # a legenda, antes da tabela, cita o simbolo
    assert "↺" not in corpo and "arq-tras" not in corpo
    m2 = RA.matriz_de_dependencia(escrito["namespaces"], escrito["dependencias"]["namespaces"])
    assert "↺" in m2.split("<tbody>")[1]
    # documento gravado antes do campo novo: vale o grafo inteiro, como era
    antigo = [{k: v for k, v in n.items() if k != "usaSemGerados"} for n in gerado["namespaces"]]
    assert "↺" in RA.matriz_de_dependencia(antigo, gerado["dependencias"]["namespaces"]).split("<tbody>")[1]


def test_o_nivel_do_namespace_nao_some_por_causa_de_tipo_gerado():
    niveis = {n["nome"]: n["nivel"] for n in _doc_com_gerado(True)["namespaces"]}
    assert all(v is not None for v in niveis.values()), niveis
    assert any(n["nivel"] is None for n in _doc_com_gerado(False)["namespaces"])


@com_node
def test_o_mapa_nao_marca_ciclo_que_so_existe_por_tipo_gerado(tmp_path):
    def desenhar(doc):
        (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
        (tmp_path / "sonda.js").write_text(SONDA, encoding="utf-8")
        (tmp_path / "dados.json").write_text(json.dumps(M.dados(doc)), encoding="utf-8")
        r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json")],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)["aberto"]
    com_gerado = desenhar(_doc_com_gerado(True))
    assert com_gerado["emCiclo"] == [] and not any(a["ciclo"] for a in com_gerado["arestas"])
    assert com_gerado["arestas"]                                              # a ligacao continua desenhada
    assert desenhar(_doc_com_gerado(False))["emCiclo"]


def test_o_dado_do_mapa_vai_compactado_e_volta_igual():
    """AB#75: com os metodos, o dado passa de 100 KB num produto medio; compactado, cai para cerca de um quinto."""
    pagina = M.html_do_mapa(DOC)
    dentro = pagina.split("data-mapa-dados='")[1].split("'")[0]
    assert M.descompactar(dentro) == json.loads(json.dumps(DADOS))
    assert "DecompressionStream" in M.PAGINA_JS and "arq-sem-mapa-js" in M.PAGINA_JS     # sem o recurso, fica o grafo fixo
