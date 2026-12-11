"""O modo explorar do mapa (AB#67): a matriz ao lado do mapa, com a mesma selecao, e o que forma cada ligacao.
A conta (`matriz` e `detalhe` do nucleo) roda no Node, com a fixture de arquitetura gravada."""
from __future__ import annotations

import json
import subprocess

import pytest

from depsnitch import relatorio_mapa as M
from testes.test_mapa_metodos import DADOS, DOC, NOS, _bloco
from testes.test_relatorio_mapa import NODE, com_node

SONDA = r"""
const M=require(process.argv[2]);const d=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
const p=JSON.parse(process.argv[4]);
const m=M.criar(d);p.abertos.forEach(i=>{m.aberto[i]=true});
const des=M.desenhar(m);
const out={arestas:des.arestas.map(a=>[a.de,a.para,a.peso]),matriz:M.matriz(m,des,p.sel,p.limite)};
if(p.par)out.detalhe=M.detalhe(m,p.par[0],p.par[1]);
console.log(JSON.stringify(out));
"""

APP, EXE, NUCLEO = 0, 1, 2
NS_DOMINIO, NS_SERVICOS, NS_IDA, NS_VOLTA = 9, 10, 6, 7


@pytest.fixture
def explorar(tmp_path):
    (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (tmp_path / "sonda.js").write_text(SONDA, encoding="utf-8")
    (tmp_path / "dados.json").write_text(json.dumps(DADOS), encoding="utf-8")

    def rodar(abertos=(), sel=None, limite=None, par=None) -> dict:
        arg = json.dumps({"abertos": list(abertos), "sel": sel, "limite": limite, "par": par})
        r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json"), arg],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return rodar


def test_os_nos_do_fixture_sao_os_esperados():
    assert [NOS[i]["n"] for i in (APP, EXE, NUCLEO)] == ["Fx.App", "Fx.Exe", "Fx.Nucleo"]
    assert [NOS[i]["n"] for i in (NS_IDA, NS_VOLTA, NS_DOMINIO, NS_SERVICOS)] == [
        "Fx.Nucleo.Ciclo.Ida", "Fx.Nucleo.Ciclo.Volta", "Fx.Nucleo.Dominio", "Fx.Nucleo.Servicos"]


@com_node
def test_com_tudo_fechado_a_matriz_e_dos_assemblies_e_bate_com_o_mapa(explorar):
    r = explorar()
    mx = r["matriz"]
    assert sorted(mx["nos"]) == [APP, EXE, NUCLEO] and not mx["demais"]
    celulas = {(c["de"], c["para"]): c["peso"] for c in mx["celulas"]}
    assert celulas == {(a, b): p for a, b, p in r["arestas"]}          # o mesmo numero do desenho
    # quem e usado vem antes de quem usa: o Nucleo antes do App, e a celula fica abaixo da diagonal
    assert mx["nos"].index(NUCLEO) < mx["nos"].index(APP)
    app_usa_nucleo = next(c for c in mx["celulas"] if c["de"] == APP and c["para"] == NUCLEO)
    assert app_usa_nucleo["l"] > app_usa_nucleo["c"] and not app_usa_nucleo["tras"]


@com_node
def test_com_um_bloco_selecionado_a_matriz_e_ele_e_os_vizinhos(explorar):
    r = explorar(abertos=[NUCLEO], sel=NS_DOMINIO)
    nos = set(r["matriz"]["nos"])
    vizinhos = {a for a, b, _ in r["arestas"] if b == NS_DOMINIO} | {b for a, b, _ in r["arestas"] if a == NS_DOMINIO}
    assert nos == {NS_DOMINIO} | vizinhos
    assert NS_IDA not in nos                     # o ciclo nao toca o Dominio: fica fora


@com_node
def test_bloco_aberto_selecionado_leva_o_que_esta_dentro_dele(explorar):
    r = explorar(abertos=[NUCLEO], sel=NUCLEO)
    nos = set(r["matriz"]["nos"])
    assert {NS_DOMINIO, NS_SERVICOS, NS_IDA, NS_VOLTA} <= nos and NUCLEO not in nos   # aberto nao e linha: os de dentro sao


@com_node
def test_o_ciclo_aparece_acima_da_diagonal(explorar):
    r = explorar(abertos=[NUCLEO])
    entre = [c for c in r["matriz"]["celulas"] if {c["de"], c["para"]} == {NS_IDA, NS_VOLTA}]
    assert len(entre) == 2 and [c["tras"] for c in entre].count(True) == 1


@com_node
def test_tela_com_blocos_demais_pede_para_selecionar(explorar):
    r = explorar(abertos=[APP, EXE, NUCLEO], limite=3)
    assert r["matriz"]["nos"] == [] and r["matriz"]["demais"] > 3


@com_node
def test_a_celula_mostra_os_tipos_que_formam_a_ligacao(explorar):
    r = explorar(par=[APP, NUCLEO])
    peso = next(p for a, b, p in r["arestas"] if a == APP and b == NUCLEO)
    dt = r["detalhe"]
    assert dt["total"] == peso == len(dt["pares"])
    assert all(NOS[a]["e"] == "t" and NOS[b]["e"] == "t" for a, b, _ in dt["pares"])
    assert [_bloco("Fx.App.Aplicacao"), _bloco("Fx.Nucleo.Dominio.Pedido"), 0] in dt["pares"]


@com_node
def test_com_a_classe_aberta_a_celula_mostra_as_chamadas(explorar):
    aplicacao, rodar = _bloco("Fx.App.Aplicacao"), _bloco("Fx.App.Aplicacao.RodarAsync()", "m")
    r = explorar(abertos=[APP, NUCLEO, NS_DOMINIO, aplicacao, 3], par=[rodar, _bloco("Fx.Nucleo.Dominio.Pedido")])
    dt = r["detalhe"]
    assert dt["total"] >= 1 and all(a == rodar and NOS[b]["e"] == "m" for a, b, _ in dt["pares"])


def test_a_moldura_tem_o_botao_e_o_lugar_da_matriz():
    h = M.html_do_mapa(DOC)
    assert "data-mapa='explorar'" in h and "aria-pressed='false'" in h
    assert "class='arq-mapa-matriz' hidden" in h and "class='arq-mapa-lado'" in h


def test_o_documento_tem_o_que_a_sonda_espera():
    assert DADOS["tipos"] and DADOS.get("metodos") and DOC["tipos"]


# ------------------------------------------------------------------ fatia 2: as metricas da selecao
def test_a_analise_grava_as_medidas_dos_mesmos_metodos_do_mapa():
    medidas = DOC["medidasDosMetodos"]
    assert {t: set(ms) for t, ms in medidas.items()} == {t: set(ms) for t, ms in DOC["chamadas"].items()}
    linhas, fonte, il, parametros, aninhamento = medidas["Fx.Nucleo.Servicos.ServicoDePedidos"]["CriarAsync(System.Collections.Generic.IEnumerable`1<Fx.Nucleo.Dominio.Item>,System.Decimal)"]
    assert linhas > 0 and parametros == 2 and il is None          # async: sem IL (AB#128)


def test_o_tipo_leva_as_metricas_que_o_arquitetura_json_tem():
    por_nome = {t["nome"]: t for t in DOC["tipos"]}
    pedido = por_nome["Fx.Nucleo.Dominio.Pedido"]
    assert NOS[_bloco("Fx.Nucleo.Dominio.Pedido")]["x"] == [pedido["pontosDeSequencia"], pedido["metodos"], pedido["ca"], pedido["ce"],
                                                           round(pedido["dividaMinutos"], 1)]


def test_o_metodo_leva_as_medidas_e_a_divida_de_quem_passou_do_limiar():
    import copy
    doc = copy.deepcopy(DOC)
    assinatura = "Total()"
    doc["metodos"] = [{"tipo": "Fx.Nucleo.Dominio.Pedido", "nome": assinatura, "dividaMinutos": 12.345}]
    d = M.dados(doc)
    pai = _bloco("Fx.Nucleo.Dominio.Pedido")
    no = next(n for n in d["nos"] if n["e"] == "m" and n["p"] == pai and n["n"] == assinatura)
    assert no["x"] == DOC["medidasDosMetodos"]["Fx.Nucleo.Dominio.Pedido"][assinatura] + [12.3]
    outro = next(n for n in d["nos"] if n["e"] == "m" and n["p"] == pai and n["n"] != assinatura)
    assert outro["x"][-1] == 0


def test_documento_sem_as_medidas_dos_metodos_sai_sem_elas():
    antigo = {k: v for k, v in DOC.items() if k != "medidasDosMetodos"}
    d = M.dados(antigo)
    assert all("x" not in n for n in d["nos"] if n["e"] == "m")
    assert all("x" in n for n in d["nos"] if n["e"] == "t")


def test_a_camada_do_tipo_vai_pelo_indice():
    import copy
    doc = copy.deepcopy(DOC)
    for t in doc["tipos"]:
        t["camada"] = "dominio" if t["namespace"].startswith("Fx.Nucleo.Dominio") else ("app" if t["assembly"] == "Fx.App" else None)
    d = M.dados(doc)
    assert d["camadas"] == ["app", "dominio"]
    tipos = [n for n in d["nos"] if n["e"] == "t"]
    assert {d["camadas"][n["y"]] for n in tipos if "y" in n} == {"app", "dominio"}
    assert "camadas" not in DADOS                      # sem camada declarada, nada


def test_a_moldura_tem_o_lugar_das_metricas():
    assert "class='arq-mapa-metricas' hidden" in M.html_do_mapa(DOC)


# ------------------------------------------------------------------ fatia 3: a selecao no endereco da pagina
SONDA_CAMINHO = r"""
const M=require(process.argv[2]);const d=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
const m=M.criar(d);const out=[];
for(let i=0;i<d.nos.length;i++){const c=M.endereco(m,i);out.push([c,M.noDoEndereco(m,c.split('/'))])}
const extra=JSON.parse(process.argv[4]).map(c=>M.noDoEndereco(m,c.split('/')));
console.log(JSON.stringify({ida:out,extra:extra}));
"""


@com_node
def test_todo_bloco_tem_um_endereco_que_volta_para_ele(tmp_path):
    (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (tmp_path / "sonda.js").write_text(SONDA_CAMINHO, encoding="utf-8")
    (tmp_path / "dados.json").write_text(json.dumps(DADOS), encoding="utf-8")
    pedido = _bloco("Fx.Nucleo.Dominio.Pedido")
    extra = ["Fx.Nucleo/Fx.Nucleo.Dominio/NaoExiste", "Outro", "Fx.Nucleo/%E0%A4%A"]
    r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json"), json.dumps(extra)],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    saida = json.loads(r.stdout)
    assert [volta for _, volta in saida["ida"]] == list(range(len(NOS)))       # ida e volta, bloco a bloco
    caminhos = [c for c, _ in saida["ida"]]
    assert caminhos[pedido] == "Fx.Nucleo/Fx.Nucleo.Dominio/Pedido"
    assert NOS[4]["n"] == "" and caminhos[4] == NOS[NOS[4]["p"]]["n"] + "/~"     # o namespace global
    criar = _bloco("Fx.Nucleo.Servicos.ServicoDePedidos.CriarAsync(IEnumerable, Decimal)", "m")
    assert caminhos[criar].endswith("/ServicoDePedidos/CriarAsync(IEnumerable%2C%20Decimal)")   # a assinatura vai codificada
    # caminho que para no meio leva ao bloco mais de dentro que existe; nome que nao existe, a nada
    assert saida["extra"] == [NS_DOMINIO, -1, NUCLEO]


def test_a_aba_guarda_o_resto_do_endereco_para_o_mapa():
    from depsnitch import relatorio
    assert "ir(b0>=0?h0.slice(0,b0):(h0||'geral'),false,b0>=0?h0.slice(b0):'')" in relatorio.JS
    assert "'#aba-'+id+(resto||'')" in relatorio.JS
    assert r"#aba-arquitetura\/(explorar|mapa|buscar)" in M.JS
