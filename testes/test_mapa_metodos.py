"""O mapa ate o metodo (AB#75): a classe aberta mostra os metodos dela e as chamadas entre metodos.
Usa a fixture de arquitetura gravada (testes/fixtures/arq/estrutura.json)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from depsnitch import relatorio_mapa as M
from depsnitch.arquitetura import analise
from testes.test_relatorio_mapa import NODE, com_node

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))
DOC = analise.analisar(ESTRUTURA)
DADOS = M.dados(DOC)
NOS = DADOS["nos"]


def _bloco(nome: str, e: str = "t") -> int:
    """O indice do bloco pelo nome inteiro (tipo) ou pelo nome curto de metodo dentro de um tipo ("Tipo.metodo")."""
    if e == "t":
        tipos = sorted(DOC["tipos"], key=lambda t: t["nome"])
        primeiro = next(i for i, n in enumerate(NOS) if n["e"] == "t")
        return primeiro + [t["nome"] for t in tipos].index(nome)
    tipo, _, metodo = nome.rpartition(".")
    pai = _bloco(tipo)
    return next(i for i, n in enumerate(NOS) if n["e"] == "m" and n["p"] == pai and n["n"] == metodo)


def test_o_nome_curto_do_metodo():
    assert M.nome_curto_do_metodo("CriarAsync(System.Collections.Generic.IEnumerable`1<Fx.Item>,System.Decimal)") == "CriarAsync(IEnumerable, Decimal)"
    assert M.nome_curto_do_metodo(".ctor(System.String,System.Decimal)") == "construtor(String, Decimal)"
    assert M.nome_curto_do_metodo("Total()") == "Total()"
    assert M.nome_curto_do_metodo("Ler(System.Collections.Generic.Dictionary`2<System.String,System.Int32>)") == "Ler(Dictionary)"


def test_cada_metodo_e_um_bloco_dentro_do_seu_tipo():
    metodos = [n for n in NOS if n["e"] == "m"]
    assert metodos and all(NOS[n["p"]]["e"] == "t" for n in metodos)
    assert len(DADOS["metodos"]) == len(metodos)
    assert sum(len(v) for v in DOC["chamadas"].values()) == len(metodos)
    assert "Total()" in [n["n"] for n in metodos if n["p"] == _bloco("Fx.Nucleo.Dominio.Pedido")]


def test_a_chamada_entre_tipos_vira_ligacao_entre_os_metodos():
    """Aplicacao.RodarAsync (Fx.App) chama Pedido.Total (Fx.Nucleo): o extrator le a chamada atravessando o assembly."""
    origem = _bloco("Fx.App.Aplicacao.RodarAsync()", "m")
    item = next(p for p in DADOS["metodos"] if p[0] == origem)
    chamados = {DADOS["metodos"][k][0] for k in item[1]}
    assert _bloco("Fx.Nucleo.Dominio.Pedido.Total()", "m") in chamados
    assert _bloco("Fx.Nucleo.Servicos.ServicoDePedidos.CriarAsync(IEnumerable, Decimal)", "m") in chamados


def test_documento_antigo_sem_chamadas_fica_sem_o_nivel_de_metodo():
    antigo = {k: v for k, v in DOC.items() if k != "chamadas"}
    d = M.dados(antigo)
    assert not any(n["e"] == "m" for n in d["nos"]) and "metodos" not in d


def test_produto_com_metodos_demais_para_na_classe(monkeypatch):
    monkeypatch.setattr(M, "LIMITE_DE_METODOS", 5)
    d = M.dados(DOC)
    assert not any(n["e"] == "m" for n in d["nos"]) and d["metodosDemais"] == len([n for n in NOS if n["e"] == "m"])


def test_tipo_gerado_e_metodo_que_o_compilador_escreveu_nao_viram_bloco():
    gerados = {t["nome"] for t in DOC["tipos"] if t["gerado"]}
    assert gerados and not gerados & set(DOC["chamadas"])
    assert not any(n["n"].startswith("<") for n in NOS if n["e"] == "m")


SONDA = r"""
const M=require(process.argv[2]);const d=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
const abrir=JSON.parse(process.argv[4]);
const m=M.criar(d);d.nos.forEach((n,i)=>{if(n.e==='a'||n.e==='n'||abrir.indexOf(i)>=0)m.aberto[i]=true});
console.log(JSON.stringify(M.desenhar(m).arestas.map(a=>[a.de,a.para,a.peso,a.chamadas])));
"""


@pytest.fixture
def desenhar(tmp_path):
    (tmp_path / "nucleo.js").write_text(M.NUCLEO_JS, encoding="utf-8")
    (tmp_path / "sonda.js").write_text(SONDA, encoding="utf-8")
    (tmp_path / "dados.json").write_text(json.dumps(DADOS), encoding="utf-8")

    def rodar(abertos: list[int]) -> list[list[int]]:
        r = subprocess.run([NODE, str(tmp_path / "sonda.js"), str(tmp_path / "nucleo.js"), str(tmp_path / "dados.json"), json.dumps(abertos)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return rodar


@com_node
def test_com_a_classe_fechada_a_ligacao_e_entre_tipos_como_antes(desenhar):
    aplicacao, pedido = _bloco("Fx.App.Aplicacao"), _bloco("Fx.Nucleo.Dominio.Pedido")
    arestas = desenhar([])
    assert any(a[0] == aplicacao and a[1] == pedido and not a[3] for a in arestas)


@com_node
def test_com_a_classe_aberta_a_ligacao_sai_do_metodo(desenhar):
    aplicacao, pedido = _bloco("Fx.App.Aplicacao"), _bloco("Fx.Nucleo.Dominio.Pedido")
    rodar = _bloco("Fx.App.Aplicacao.RodarAsync()", "m")
    arestas = desenhar([aplicacao])
    assert not any(a[0] == aplicacao for a in arestas)                       # a classe aberta nao liga mais nada sozinha
    assert any(a[0] == rodar and a[1] == pedido and a[3] >= 1 for a in arestas)  # o metodo chama o tipo fechado


@com_node
def test_com_as_duas_classes_abertas_a_ligacao_e_de_metodo_para_metodo(desenhar):
    aplicacao, pedido = _bloco("Fx.App.Aplicacao"), _bloco("Fx.Nucleo.Dominio.Pedido")
    rodar, total = _bloco("Fx.App.Aplicacao.RodarAsync()", "m"), _bloco("Fx.Nucleo.Dominio.Pedido.Total()", "m")
    arestas = desenhar([aplicacao, pedido])
    assert [a[3] for a in arestas if a[0] == rodar and a[1] == total] == [1]
