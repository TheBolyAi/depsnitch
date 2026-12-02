"""O mapa de calor do codigo (AB#10955, ADR-0055): o dado que vai para a pagina e a conta dos retangulos."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from depsnitch import relatorio_arquitetura as RA
from depsnitch import relatorio_calor as C
from depsnitch.arquitetura import analise

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))
DOC = analise.analisar(ESTRUTURA)
DADOS = C.dados(DOC)
NODE = shutil.which("node")
com_node = pytest.mark.skipif(NODE is None, reason="sem Node na máquina: a conta dos retângulos não é exercitada")


def test_o_dado_tem_um_item_por_tipo_escrito_a_mao_com_linha_de_codigo():
    desenhados = [t for t in sorted(DOC["tipos"], key=lambda t: t["nome"]) if not t["gerado"] and t["pontosDeSequencia"] > 0]
    assert len(DADOS["t"]) == len(desenhados) > 0
    for item, t in zip(DADOS["t"], desenhados):
        asm, ns = DADOS["ns"][item[0]]
        assert (DADOS["asm"][asm], ns) == (t["assembly"], t["namespace"]) and item[2] == t["pontosDeSequencia"]
        assert not (ns and item[1].startswith(ns + ".")) and len(item) == 3 + len(C.METRICAS)
    fora = DADOS["fora"]
    assert fora["gerados"] + fora["semLinha"] + len(desenhados) == len(DOC["tipos"])


def test_numero_que_a_corrida_nao_tem_vai_como_null_e_nunca_como_zero():
    sem = {**DOC, "tipos": [{**t, "lcom": None, "maiorComplexidadeDeFonte": None} for t in DOC["tipos"]]}
    d = C.dados(sem)
    i_cx, i_lcom = 3 + [m[0] for m in C.METRICAS].index("complexidade"), 3 + [m[0] for m in C.METRICAS].index("coesao")
    assert all(t[i_cx] is None and t[i_lcom] is None for t in d["t"])


def test_o_dado_nao_depende_da_ordem_e_ida_e_volta_da_compactacao_nao_perde_nada():
    assert C.dados({**DOC, "tipos": list(reversed(DOC["tipos"]))}) == DADOS
    z = C.compactar(DADOS)
    assert C.descompactar(z) == json.loads(json.dumps(DADOS)) and "=" not in z and C.compactar(DADOS) == z


def test_o_cartao_entra_em_onde_mexer_escondido_ate_o_script_ligar_e_sem_tipo_nao_aparece():
    html = RA.secao(DOC)
    onde = html.split("id='arq-onde'")[1]
    assert "<div class='cartao largo arq-calor' hidden>" in onde and "data-calor='" in onde and "<script" not in html
    assert ".js [hidden].arq-calor{display:block}" in RA.CSS and "DepsnitchCalor" in RA.JS
    assert C.html_do_calor({**DOC, "tipos": []}) == ""
    assert C.html_do_calor({**DOC, "tipos": [{**t, "pontosDeSequencia": 0} for t in DOC["tipos"]]}) == ""


def test_o_limiar_de_cada_metrica_acompanha_o_da_corrida():
    limiares = {**DOC["limiares"], "dependenciasDoTipo": 7}
    d = C.dados({**DOC, "limiares": limiares})
    assert d["lim"] == [None, limiares["complexidadeDeFonte"], 7, limiares["lcom"]]


SONDA = r"""
const C=require(process.argv[2]),fs=require('fs');
const d=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const r=C.arrumar(d,1200,620,3,16),r2=C.arrumar(d,1200,620,3,16);
const f=(v,l)=>C.faixa(v,l,[30,120,480,1440]);
console.log(JSON.stringify({r:r,igual:JSON.stringify(r)===JSON.stringify(r2),
  simples:C.repartir([{k:0,v:6},{k:1,v:6},{k:2,v:4},{k:3,v:3},{k:4,v:2},{k:5,v:2},{k:6,v:1},{k:7,v:0}],0,0,6,4),
  faixas:[f(null,10),f(0,null),f(29,null),f(30,null),f(479,null),f(480,null),f(5000,null),f(5,10),f(10,10),f(11,10),f(20,10),f(21,10)]}));
"""


@pytest.fixture(scope="module")
def conta(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("calor")
    (pasta / "nucleo.js").write_text(C.NUCLEO_JS, encoding="utf-8")
    (pasta / "sonda.js").write_text(SONDA, encoding="utf-8")
    (pasta / "dados.json").write_text(json.dumps(DADOS), encoding="utf-8")
    r = subprocess.run([NODE, str(pasta / "sonda.js"), str(pasta / "nucleo.js"), str(pasta / "dados.json")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@com_node
def test_a_area_de_cada_retangulo_e_proporcional_ao_valor_e_nada_fica_de_fora_ou_sobreposto(conta):
    rs = conta["simples"]
    assert sorted(r["k"] for r in rs) == [0, 1, 2, 3, 4, 5, 6]                       # valor zero nao ganha retangulo
    valores = {0: 6, 1: 6, 2: 4, 3: 3, 4: 2, 5: 2, 6: 1}
    for r in rs:
        assert abs(r["w"] * r["h"] - valores[r["k"]]) < 1e-6
        assert -1e-9 <= r["x"] and r["x"] + r["w"] <= 6 + 1e-9 and -1e-9 <= r["y"] and r["y"] + r["h"] <= 4 + 1e-9
    for i, a in enumerate(rs):
        for b in rs[i + 1:]:
            assert (a["x"] + a["w"] <= b["x"] + 1e-9 or b["x"] + b["w"] <= a["x"] + 1e-9
                    or a["y"] + a["h"] <= b["y"] + 1e-9 or b["y"] + b["h"] <= a["y"] + 1e-9)


@com_node
def test_cada_tipo_fica_dentro_do_seu_namespace_e_o_namespace_dentro_do_assembly_e_o_desenho_e_sempre_o_mesmo(conta):
    r = conta["r"]
    assert conta["igual"] and len(r["t"]) == len(DADOS["t"]) and len(r["asm"]) == len(DADOS["asm"])
    ns = {g["k"]: g for g in r["ns"]}
    asm = {a["k"]: a for a in r["asm"]}

    def dentro(f, p):
        return p["x"] - .01 <= f["x"] and f["x"] + f["w"] <= p["x"] + p["w"] + .01 and p["y"] - .01 <= f["y"] and f["y"] + f["h"] <= p["y"] + p["h"] + .01
    assert all(dentro(t, ns[DADOS["t"][t["k"]][0]]) for t in r["t"])
    assert all(dentro(g, asm[DADOS["ns"][g["k"]][0]]) for g in r["ns"])
    # dentro de um namespace, o tipo com mais linhas tem a area maior
    por_ns: dict[int, list[dict]] = {}
    for t in r["t"]:
        por_ns.setdefault(DADOS["t"][t["k"]][0], []).append(t)
    for itens in por_ns.values():
        maior = max(itens, key=lambda t: DADOS["t"][t["k"]][2])
        assert maior["w"] * maior["h"] >= max(t["w"] * t["h"] for t in itens) - .01


@com_node
def test_a_faixa_de_cor_segue_o_limiar_e_a_divida_segue_o_tempo_de_trabalho(conta):
    assert conta["faixas"] == [-1, 0, 0, 1, 2, 3, 4, 0, 1, 2, 3, 4]


@com_node
def test_o_script_do_mapa_de_calor_e_javascript_valido(tmp_path):
    arq = tmp_path / "calor.js"
    arq.write_text(C.JS, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(arq)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
