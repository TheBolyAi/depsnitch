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

from prumo import relatorio_arquitetura as RA
from prumo import relatorio_mapa as M
from prumo.arquitetura import analise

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
    assert [n["e"] for n in DADOS["nos"]] == ["a"] * len(assemblies) + ["n"] * len(namespaces) + ["t"] * len(DOC["tipos"])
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
    primeiro = len(DADOS["nos"]) - len(blocos)
    assert [par[0] for par in DADOS["tipos"]] == list(range(primeiro, len(DADOS["nos"])))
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
    assert "PrumoMapa" in RA.JS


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
    assert any(n["n"] == feio for n in json.loads(H.unescape(dentro))["nos"])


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
    primeiro = len(DADOS["nos"]) - len(tipos)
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
