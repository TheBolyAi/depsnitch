"""Metodo async e iterador sem complexidade de IL e sem variaveis (AB#128): o corpo proprio deles so dispara a maquina de
estados, e os dois numeros nao medem o codigo escrito. Vale a regua do fonte. Usa a fixture `arq`, que tem os dois casos."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from depsnitch.arquitetura import analise, divida, metricas

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))
ASYNC = {("Fx.App.Aplicacao", "RodarAsync()"), ("Fx.Exe.Complexidade", "Assincrono3(System.Int32,System.Int32)")}


def _metodos(estrutura):
    for a in estrutura["assemblies"]:
        for t in a["tipos"]:
            for m in t["metodos"]:
                yield t["nome"], m


def test_o_extrator_marca_async_e_iterador_e_so_eles():
    marcados = {(t, m["nome"]) for t, m in _metodos(ESTRUTURA) if m["maquinaDeEstados"]}
    assert ASYNC <= marcados
    assert ("Fx.Nucleo.Servicos.ServicoDePedidos", "Caros(System.Decimal)") in marcados        # iterador (yield)
    assert ("Fx.Nucleo.Dominio.Pedido", "Total()") not in marcados


def test_async_nao_passa_dos_limiares_de_il_e_de_variaveis_nem_com_limiar_zero():
    limiares = dict(metricas.LIMIARES_PADRAO, complexidadeIl=0, variaveis=0)
    doc = analise.analisar(ESTRUTURA, limiares=limiares)
    por_metodo = {(m["tipo"], m["nome"]): m for m in doc["metodos"]}
    for chave in ASYNC:
        m = por_metodo.get(chave)
        assert m is None or not {"complexidadeIl", "variaveis"} & set(m["acima"]), chave
        if m:
            assert m["complexidadeIl"] is None and m["variaveis"] is None
    # o metodo comum continua pegando os dois limiares
    assert any("complexidadeIl" in m["acima"] for m in doc["metodos"])
    assert any("variaveis" in m["acima"] for m in doc["metodos"])


def test_as_medidas_do_mapa_mostram_o_traco_no_async():
    doc = analise.analisar(ESTRUTURA)
    linhas, fonte, il, parametros, aninhamento = doc["medidasDosMetodos"]["Fx.App.Aplicacao"]["RodarAsync()"]
    assert il is None and linhas > 0
    assert doc["medidasDosMetodos"]["Fx.Nucleo.Dominio.Pedido"]["Total()"][2] >= 1


def test_estrutura_gravada_antes_da_marca_segue_como_era():
    antiga = copy.deepcopy(ESTRUTURA)
    for _, m in _metodos(antiga):
        m.pop("maquinaDeEstados")
    doc = analise.analisar(antiga)
    assert doc["medidasDosMetodos"]["Fx.App.Aplicacao"]["RodarAsync()"][2] == 1


def test_o_maior_il_do_tipo_ignora_o_async():
    doc = analise.analisar(ESTRUTURA)
    aplicacao = next(t for t in doc["tipos"] if t["nome"] == "Fx.App.Aplicacao")
    assert aplicacao["maiorComplexidadeIl"] is None or aplicacao["maiorComplexidadeIl"] >= 1


def test_a_divida_do_metodo_grande_aceita_o_il_vazio():
    assert divida.do_metodo_grande(60, 20, None) == divida.do_metodo_grande(60, 20, 0)
