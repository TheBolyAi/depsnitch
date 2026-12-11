"""A busca no codigo (AB#68): o formulario escreve a busca como texto, e o nucleo do mapa a roda sobre o dado do mapa.
Conferida contra o estrutura.json da fixture `arq`, que e a fonte dos numeros."""
from __future__ import annotations

import json
import subprocess

import pytest

from depsnitch import relatorio_mapa as M
from testes.test_mapa_metodos import DADOS, DOC, ESTRUTURA, NOS
from testes.test_relatorio_mapa import NODE, com_node

SONDA = r"""
const M=require(process.argv[2]);const d=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
const m=M.criar(d);const out=[];
for(const t of JSON.parse(process.argv[4])){
  try{const c=M.lerBusca(t);const r=M.buscar(m,c);out.push({texto:M.textoDaBusca(c),achados:r,consulta:c})}
  catch(e){out.push({erro:e.message})}
}
console.log(JSON.stringify(out));
"""


@pytest.fixture
def buscar(tmp_path):
    (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (tmp_path / "sonda.js").write_text(SONDA, encoding="utf-8")
    (tmp_path / "dados.json").write_text(json.dumps(DADOS), encoding="utf-8")

    def rodar(*textos: str) -> list[dict]:
        r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json"), json.dumps(textos)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return rodar


def _metodos_da_estrutura(minimo: int, namespace: str) -> set[tuple[str, str]]:
    """O que a busca tem de achar, lido direto do estrutura.json: metodo escrito (sem o que o compilador gerou), de tipo
    escrito, no namespace ou abaixo dele, com mais de `minimo` parametros. Volta (tipo, nome curto)."""
    saida = set()
    for a in ESTRUTURA["assemblies"]:
        for t in a["tipos"]:
            ns = t["namespace"]
            if t.get("gerado") or not (ns == namespace or ns.startswith(namespace + ".")):
                continue
            for m in t["metodos"]:
                if m["sintetizado"] or m["nome"].startswith("<") or m["parametros"] <= minimo:
                    continue
                saida.add((t["nome"], M.nome_curto_do_metodo(m["nome"])))
    return saida


def _achados(r: dict) -> set[tuple[str, str]]:
    saida = set()
    for v in r["achados"]:
        tipo = NOS[NOS[v]["p"]]
        ns = NOS[tipo["p"]]["n"]
        saida.add(((ns + "." if ns else "") + tipo["n"], NOS[v]["n"]))
    return saida


@com_node
@pytest.mark.parametrize("minimo,namespace", [(1, "Fx.Nucleo"), (0, "Fx.Nucleo.Servicos"), (2, "Fx.Nucleo"), (0, "Fx.App")])
def test_metodos_com_mais_de_n_parametros_no_namespace_batem_com_a_estrutura(buscar, minimo, namespace):
    esperado = _metodos_da_estrutura(minimo, namespace)
    [r] = buscar(f"métodos · parâmetros > {minimo} · namespace {namespace}")
    assert _achados(r) == esperado
    assert esperado or minimo >= 2                       # os casos de 0 e 1 parametro tem o que achar


@com_node
def test_o_texto_vai_e_volta_igual(buscar):
    textos = ["métodos · parâmetros > 5 · namespace Fx.Nucleo", "tipos · usado por >= 1 · dívida = 0 · assembly Fx.Nucleo",
              "namespaces · tipos > 1", "tipos · instabilidade <= 0,5"]
    for t, r in zip(textos, buscar(*textos)):
        assert r["texto"] == t


@com_node
def test_tipos_por_quem_os_usa(buscar):
    [r] = buscar("tipos · usado por >= 2")
    esperado = {i for i, n in enumerate(NOS) if n["e"] == "t" and not n.get("g") and n["x"][2] >= 2}
    assert set(r["achados"]) == esperado and esperado


@com_node
def test_tipo_gerado_fica_de_fora(buscar):
    [r] = buscar("tipos")
    assert all(not NOS[v].get("g") for v in r["achados"])
    assert len(r["achados"]) == sum(1 for n in NOS if n["e"] == "t" and not n.get("g"))


@com_node
def test_namespace_soma_os_tipos_dele(buscar):
    [r] = buscar("namespaces · linhas > 0 · namespace Fx.Nucleo")
    for v in r["achados"]:
        filhos = [n for n in NOS if n["p"] == v and n["e"] == "t"]
        assert NOS[v]["n"].startswith("Fx.Nucleo") and sum(n["x"][0] for n in filhos) > 0


@com_node
def test_busca_que_nao_da_para_ler_diz_o_porque(buscar):
    r = buscar("classes · linhas > 1", "métodos · tamanho > 3", "métodos · parâmetros mais que 3")
    assert "começa por tipos, métodos ou namespaces" in r[0]["erro"]
    assert '"tamanho" não é campo de métodos' in r[1]["erro"]
    assert "não entendi" in r[2]["erro"]


@com_node
def test_camada_filtra_tipos_e_metodos(tmp_path):
    import copy
    doc = copy.deepcopy(DOC)
    for t in doc["tipos"]:
        t["camada"] = "dominio" if t["namespace"].startswith("Fx.Nucleo.Dominio") else None
    d = M.dados(doc)
    (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (tmp_path / "sonda.js").write_text(SONDA, encoding="utf-8")
    (tmp_path / "dados.json").write_text(json.dumps(d), encoding="utf-8")
    r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json"),
                        json.dumps(["tipos · camada dominio", "métodos · camada dominio"])], capture_output=True, text=True, encoding="utf-8", timeout=60)
    tipos, metodos = json.loads(r.stdout)
    nos = d["nos"]
    assert tipos["achados"] and all(nos[nos[v]["p"]]["n"].startswith("Fx.Nucleo.Dominio") for v in tipos["achados"])
    assert metodos["achados"] and all(nos[nos[nos[v]["p"]]["p"]]["n"].startswith("Fx.Nucleo.Dominio") for v in metodos["achados"])


def test_a_moldura_tem_o_botao_e_o_painel_da_busca():
    h = M.html_do_mapa(DOC)
    assert "data-mapa='buscar'" in h and "class='arq-consulta' hidden" in h
