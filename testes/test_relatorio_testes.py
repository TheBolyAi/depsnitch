"""A aba "Build e testes" com os numeros dos testes (AB#10945): do junit.xml para o resumo, o envelope e a tela."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from depsnitch import envelope as E
from depsnitch import junit
from depsnitch import relatorio as R
from depsnitch import relatorio_do_envelope as RE
from depsnitch import relatorio_testes as T
from depsnitch.nucleo import Estado, Resultado
from testes.test_envelope import VEREDITO, _corrida, _resultados


def _envelope() -> dict:
    """Uma corrida com a etapa de testes: e ela que da a aba onde o cartao entra."""
    etapas = [*_resultados()[:2], ("testes", Resultado("dotnet-test", "testes", Estado.OK, 2.0, "1 projeto de teste"))]
    return E.montar(_corrida(), etapas, VEREDITO, [("depsnitch", "0" * 40)])

TRX = """<?xml version="1.0" encoding="utf-8"?>
<TestRun id="1" xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">
 <Times start="2026-12-01T10:00:00.0000000-03:00" />
 <Results>
  <UnitTestResult testId="a" testName="Loja.Testes.PedidoTests.Fecha_o_pedido" outcome="Passed" duration="00:00:02.5000000" />
  <UnitTestResult testId="b" testName="Loja.Testes.PedidoTests.Soma_os_itens" outcome="Passed" duration="00:00:00.0100000" />
  <UnitTestResult testId="c" testName="Loja.Testes.PedidoTests.Recusa_sem_estoque" outcome="Failed" duration="00:00:00.2000000">
   <Output><ErrorInfo><Message>esperado 1, veio 2</Message><StackTrace>em PedidoTests.cs:linha 10</StackTrace></ErrorInfo></Output>
  </UnitTestResult>
  <UnitTestResult testId="d" testName="Loja.Testes.BancoTests.Grava_no_banco" outcome="NotExecuted" duration="00:00:00.0010000">
   <Output><ErrorInfo><Message>Precisa da variavel LOJA_BANCO_DE_TESTE</Message></ErrorInfo></Output>
  </UnitTestResult>
  <UnitTestResult testId="e" testName="Loja.Testes.BancoTests.Le_do_banco" outcome="NotExecuted" duration="00:00:00.0010000">
   <Output><ErrorInfo><Message>Precisa da variavel LOJA_BANCO_DE_TESTE</Message></ErrorInfo></Output>
  </UnitTestResult>
  <UnitTestResult testId="f" testName="Loja.Testes.BancoTests.Sem_motivo" outcome="NotExecuted" duration="00:00:00" />
 </Results>
 <TestDefinitions>
  <UnitTest id="a" storage="c:/x/loja.testes.dll"><TestMethod className="Loja.Testes.PedidoTests" codeBase="C:/x/Loja.Testes.dll" /></UnitTest>
  <UnitTest id="b"><TestMethod className="Loja.Testes.PedidoTests" /></UnitTest>
  <UnitTest id="c"><TestMethod className="Loja.Testes.PedidoTests" /></UnitTest>
  <UnitTest id="d"><TestMethod className="Loja.Testes.BancoTests" /></UnitTest>
  <UnitTest id="e"><TestMethod className="Loja.Testes.BancoTests" /></UnitTest>
  <UnitTest id="f"><TestMethod className="Loja.Testes.BancoTests" /></UnitTest>
 </TestDefinitions>
</TestRun>"""


def _junit(*trxs: str) -> str:
    raiz, ilegiveis = junit.montar([(f"testes-{i}", t) for i, t in enumerate(trxs)], lambda t: t)
    assert not ilegiveis
    return ET.tostring(raiz, encoding="unicode")


RESUMO = T.resumo_do_junit(_junit(TRX))


# ------------------------------------------------------------------ junit.xml: o motivo do pulado
def test_o_junit_passa_a_levar_o_motivo_do_teste_pulado_quando_o_executor_escreveu():
    raiz = ET.fromstring(_junit(TRX))
    pulados = {c.get("name"): c.find("skipped") for c in raiz.iter("testcase") if c.find("skipped") is not None}
    assert pulados["Grava_no_banco"].get("message") == "Precisa da variavel LOJA_BANCO_DE_TESTE"
    assert pulados["Sem_motivo"].get("message") is None and len(pulados) == 3


# ------------------------------------------------------------------ o resumo
def test_resumo_conta_por_projeto_e_a_conta_fecha():
    (p,) = RESUMO["projetos"]
    assert (p["projeto"], p["total"], p["passaram"], p["falharam"], p["ignorados"]) == ("Loja.Testes", 6, 2, 1, 3)
    assert p["total"] == p["passaram"] + p["falharam"] + p["ignorados"] and p["duracaoS"] == 2.712
    assert p["falhas"] == [{"teste": "Loja.Testes.PedidoTests.Recusa_sem_estoque", "mensagem": "esperado 1, veio 2"}]


def test_resumo_poe_os_mais_lentos_primeiro_e_os_pulados_com_o_motivo():
    assert [t["nome"] for t in RESUMO["lentos"]][:2] == ["Fecha_o_pedido", "Recusa_sem_estoque"]
    assert all(t["segundos"] > 0 for t in RESUMO["lentos"])                    # teste de tempo zero nao e "lento"
    assert [(t["nome"], t["motivo"]) for t in RESUMO["pulados"]] == [
        ("Grava_no_banco", "Precisa da variavel LOJA_BANCO_DE_TESTE"), ("Le_do_banco", "Precisa da variavel LOJA_BANCO_DE_TESTE"),
        ("Sem_motivo", "")]


def test_o_que_nao_e_junit_ou_nao_tem_teste_nao_vira_resumo():
    assert T.resumo_do_junit("isto nao e xml") is None and T.resumo_do_junit("") is None
    assert T.resumo_do_junit("<testsuites><testsuite name='vazio' /></testsuites>") is None
    assert T.secao(None) == "" and T.do_envelope(None) is None


def test_junit_antigo_sem_motivo_no_pulado_e_lido_do_mesmo_jeito():
    antigo = "<testsuites><testsuite name='Loja.Testes'><testcase classname='A' name='b' time='0.1'><skipped /></testcase></testsuite></testsuites>"
    r = T.resumo_do_junit(antigo)
    assert r["pulados"][0]["motivo"] == "" and r["projetos"][0]["ignorados"] == 1
    assert "sem motivo escrito no resultado" in T.secao(r)


# ------------------------------------------------------------------ o envelope
def test_o_bloco_testes_do_envelope_passa_no_schema_e_so_leva_os_projetos():
    env = _envelope()
    assert env["testes"] is None                                                # sem junit.xml, continua null
    env["testes"] = T.do_envelope(RESUMO)
    assert E.validar(env) == [] and list(env["testes"]) == ["projetos"]
    assert env["testes"]["projetos"][0]["falhas"][0]["mensagem"] == "esperado 1, veio 2"


# ------------------------------------------------------------------ a tela
def test_a_secao_mostra_os_numeros_a_tabela_as_falhas_os_lentos_e_os_pulados_por_motivo():
    h = T.secao(RESUMO)
    for parte in ("<b>6</b><span>testes</span>", "<b>2</b><span>passaram</span>", "<b>1</b><span>falharam</span>",
                  "<b>3</b><span>pulados</span>", "Falharam (1)", "esperado 1, veio 2",
                  "Os 5 testes mais lentos", "Os 3 testes pulados, por motivo",
                  "<b>2</b> · Precisa da variavel LOJA_BANCO_DE_TESTE", "<b>1</b> · <span class='vazio'>sem motivo"):
        assert parte in h, parte
    assert h.index("Precisa da variavel") < h.index("sem motivo escrito")       # o motivo mais comum primeiro


def test_a_secao_escapa_o_que_vem_do_teste_e_corta_nome_longo_demais():
    feio = "<testsuites><testsuite name='S'><testcase classname='C' name='" + "x" * 300 + "&lt;img src=x onerror=alert(1)&gt;' time='1'/></testsuite></testsuites>"
    h = T.secao(T.resumo_do_junit(feio))
    assert "<img" not in h and "&lt;img" in h and "x" * 159 + "…" in h


def test_sem_teste_nenhum_falhou_o_bloco_de_falhas_nao_aparece():
    so_verde = "<testsuites><testsuite name='S'><testcase classname='C' name='a' time='0.5'/></testsuite></testsuites>"
    h = T.secao(T.resumo_do_junit(so_verde))
    assert "Falharam (" not in h and "pulados, por motivo" not in h and "Os 1 testes mais lentos" in h


def test_o_cartao_entra_na_aba_de_testes_antes_da_lista_de_achados(tmp_path):
    env = _envelope()
    com = RE.gerar(env, tmp_path / "com.html", testes=RESUMO).read_text(encoding="utf-8")
    sem = RE.gerar(env, tmp_path / "sem.html").read_text(encoding="utf-8")
    aba = com.split("id='aba-testes'")[1].split("</section>")[0]
    assert "<div class='cartao largo tt'>" in aba and aba.index("cartao largo tt") < aba.index("ferr-barra")
    assert "cartao largo tt" not in sem and ".tt-tiles" not in sem and ".tt-tiles" in com
    assert com.count("cartao largo tt") == 1                                    # so na aba de testes


def test_relatorio_refeito_le_o_junit_da_pasta_e_sem_ele_usa_os_projetos_do_envelope(tmp_path):
    env = _envelope()
    env["testes"] = T.do_envelope(RESUMO)
    (tmp_path / E.ARQUIVO).write_text(__import__("json").dumps(env), encoding="utf-8")
    so_envelope = RE.refazer(tmp_path)[0].read_text(encoding="utf-8")
    assert "<b>6</b><span>testes</span>" in so_envelope and "mais lentos" not in so_envelope
    (tmp_path / RE.ARQUIVO_DOS_TESTES).write_text(_junit(TRX), encoding="utf-8")
    com_junit = RE.refazer(tmp_path)[0].read_text(encoding="utf-8")
    assert "Os 5 testes mais lentos" in com_junit and "por motivo" in com_junit
    (tmp_path / RE.ARQUIVO_DOS_TESTES).write_text("quebrado", encoding="utf-8")
    assert "<b>6</b><span>testes</span>" in RE.refazer(tmp_path)[0].read_text(encoding="utf-8")   # junit ilegivel nao derruba
