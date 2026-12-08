"""O que a branch mudou no codigo (ADR-0060): metodos novos, alterados, removidos e a API publica que quebrou."""
from __future__ import annotations

import copy

from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import codigo


def _m(nome, corpo="aaaa", vis="public", sint=False):
    return {"nome": nome, "visibilidade": vis, "corpo": corpo, "sintetizado": sint, "arquivo": "src/Loja/A.cs", "linha": 3}


def _t(nome, metodos, vis="public", gerado=False):
    return {"nome": nome, "visibilidade": vis, "gerado": gerado, "arquivo": "src/Loja/A.cs", "linha": 1, "metodos": metodos}


BASE = {"assemblies": [
    {"nome": "Loja", "tipos": [
        _t("Loja.Pedido", [_m("Fechar()"), _m("Abrir(System.Int32)", "bbbb"), _m("Interno()", "cccc", vis="internal"),
                           _m("get_Id()", "dddd", sint=True)]),
        _t("Loja.Pedido+Item", [_m("Somar()")]),
        _t("Loja.Sumido", [_m("Fazer()")]),
        _t("Loja.Escondido", [_m("Fazer()")]),
        _t("Loja.Gerado", [_m("X()")], gerado=True)]},
    {"nome": "Loja.Testes", "tipos": [_t("Loja.Testes.PedidoTests", [_m("Testa()")])]}]}


def _agora():
    a = copy.deepcopy(BASE)
    tipos = {t["nome"]: t for t in a["assemblies"][0]["tipos"]}
    pedido = tipos["Loja.Pedido"]["metodos"]
    pedido[0]["corpo"] = "mudou"                                              # Fechar: corpo novo
    pedido[1]["nome"] = "Abrir(System.Int64)"                                 # Abrir: assinatura trocada
    pedido[2]["corpo"] = "mudou tambem"                                       # internal alterado: conta, mas nao e API
    pedido[3]["corpo"] = "x"                                                  # sintetizado: nunca conta
    pedido.append(_m("Cancelar()", "eeee"))
    a["assemblies"][0]["tipos"] = [t for t in a["assemblies"][0]["tipos"] if t["nome"] != "Loja.Sumido"]
    tipos["Loja.Escondido"]["visibilidade"] = "internal"
    tipos["Loja.Gerado"]["metodos"][0]["corpo"] = "mudou"
    a["assemblies"][1]["tipos"][0]["metodos"][0]["corpo"] = "mudou"           # assembly de teste: nunca conta
    return a


def test_sem_base_nao_ha_comparacao():
    assert codigo.comparar(BASE, None) == {"estado": "semBase"}


def test_o_mesmo_codigo_nao_muda_nada():
    r = codigo.comparar(BASE, copy.deepcopy(BASE), {"Loja.Testes"}, {"Loja.Testes"})
    assert r["estado"] == "comparado" and set(r["totais"].values()) == {0}


def test_novos_alterados_removidos_e_a_api_que_quebrou():
    r = codigo.comparar(_agora(), BASE, {"Loja.Testes"}, {"Loja.Testes"})
    assert [i["metodo"] for i in r["metodosAlterados"]] == ["Fechar()", "Interno()"]
    assert [i["metodo"] for i in r["metodosNovos"]] == ["Abrir(System.Int64)", "Cancelar()"]
    assert [(i["tipo"], i.get("metodo")) for i in r["metodosRemovidos"]] == [
        ("Loja.Pedido", "Abrir(System.Int32)"), ("Loja.Sumido", "Fazer()")]
    assert [(q["tipo"], q.get("metodo"), q["oQue"]) for q in r["apiPublicaQuebrada"]] == [
        ("Loja.Escondido", None, "tipo deixou de ser publico"),
        ("Loja.Sumido", None, "tipo removido"),
        ("Loja.Pedido", "Abrir(System.Int32)", "metodo removido ou com a assinatura trocada")]
    assert r["totais"] == {"metodosNovos": 2, "metodosAlterados": 2, "metodosRemovidos": 2, "apiPublicaQuebrada": 3,
                           "tiposNovos": 0, "tiposRemovidos": 1}
    assert r["metodosAlterados"][0]["arquivo"] == "src/Loja/A.cs"


def test_metodo_publico_que_vira_interno_quebra_a_api_e_tipo_aninhado_segue_o_de_fora():
    agora = copy.deepcopy(BASE)
    agora["assemblies"][0]["tipos"][0]["metodos"][0]["visibilidade"] = "internal"
    agora["assemblies"][0]["tipos"][1]["metodos"] = []                      # Pedido+Item perdeu Somar()
    r = codigo.comparar(agora, BASE)
    assert {(q["tipo"], q["metodo"], q["oQue"]) for q in r["apiPublicaQuebrada"]} == {
        ("Loja.Pedido", "Fechar()", "metodo deixou de ser visivel fora do assembly"),
        ("Loja.Pedido+Item", "Somar()", "metodo removido ou com a assinatura trocada")}
    base_interna = copy.deepcopy(BASE)
    base_interna["assemblies"][0]["tipos"][0]["visibilidade"] = "internal"   # o de fora e interno: o aninhado nao e API
    agora_interna = copy.deepcopy(agora)
    agora_interna["assemblies"][0]["tipos"][0]["visibilidade"] = "internal"
    assert all(q["tipo"] not in ("Loja.Pedido", "Loja.Pedido+Item") for q in codigo.comparar(agora_interna, base_interna)["apiPublicaQuebrada"])


def test_base_lida_por_extrator_antigo_nao_inventa_metodo_alterado():
    antiga = copy.deepcopy(BASE)
    for a in antiga["assemblies"]:
        for t in a["tipos"]:
            for m in t["metodos"]:
                m.pop("corpo")
    r = codigo.comparar(_agora(), antiga)
    assert r["estado"] == "semCorpoNaBase" and r["metodosAlterados"] == [] and r["totais"]["metodosNovos"] == 2


def test_o_cartao_mostra_os_totais_e_a_quebra_aberta():
    r = codigo.comparar(_agora(), BASE, {"Loja.Testes"}, {"Loja.Testes"})
    h = RA.mudancas_de_codigo_html({"mudancasDeCodigo": r})
    assert "<h3>O que mudou no código</h3>" in h and "<b>3</b><span>quebras de API pública</span>" in h
    assert "<details class='arq-det' open><summary>Quebras de API pública (3)</summary>" in h and "tipo removido" in h
    assert RA.mudancas_de_codigo_html({"mudancasDeCodigo": {"estado": "semBase"}}) == "" and RA.mudancas_de_codigo_html({}) == ""
