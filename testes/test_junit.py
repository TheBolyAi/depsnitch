"""`junit.xml` da corrida, gerado do TRX dos testes (AB#10923, ADR-0034)."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from depsnitch import brutos as B
from depsnitch import envelope as E
from depsnitch import junit as J

RAIZ = Path(__file__).resolve().parent.parent


def trx_gravado() -> str:
    """Um TRX de verdade, do `dotnet test` da fixture, guardado nas gravacoes (xUnit, SDK em pt-BR): um verde, um vermelho."""
    dados = json.loads((RAIZ / "testes" / "gravacoes" / "fx-falhas.json").read_text(encoding="utf-8"))
    for chamada in dados["chamadas"]:
        for nome, texto in (chamada.get("arquivos") or {}).items():
            if nome.endswith(".trx") and 'outcome="Failed"' in texto and "UnitTestResult" in texto:
                return texto
    raise AssertionError("não achei o TRX nas gravações")


def trx(*resultados: str) -> str:
    """Um TRX minimo: resultados = linhas de <UnitTestResult .../>, ja com o testId 1, 2, 3..."""
    defs = "".join(f'<UnitTest name="t{i}" storage="c:\\\\tmp\\\\loja.testes.dll" id="{i}">'
                   f'<TestMethod codeBase="C:\\\\tmp\\\\Loja.Testes.dll" className="Loja.Testes.Pedido" name="t{i}" /></UnitTest>'
                   for i in range(1, len(resultados) + 1))
    return ('<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010" name="FULANO@MAQ" runUser="DOMINIO\\\\fulano">'
            '<Times start="2026-11-30T10:00:00.1234567-03:00" />'
            f"<Results>{''.join(resultados)}</Results><TestDefinitions>{defs}</TestDefinitions></TestRun>")


VERMELHO = trx_gravado()                      # de verdade: um teste passou e um falhou
VERDE = trx('<UnitTestResult testId="1" testName="Loja.Testes.Pedido.t1" outcome="Passed" duration="00:00:00.1" />')


def limpa(t: str) -> str:
    return t


# ------------------------------------------------------------------ ler o TRX
def test_le_um_trx_de_verdade_com_um_teste_verde_e_um_vermelho():
    lido = J.ler_trx(VERMELHO)
    # a hora e a duracao mudam a cada regravacao do cenario: o teste confere a forma, nao o valor
    assert lido["nome"] == "Fx.Tests" and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", lido["quando"])
    por_nome = {t["nome"]: t for t in lido["testes"]}
    assert set(por_nome) == {"Vermelho", "Verde"}                         # a classe sai do nome: tem campo proprio
    assert por_nome["Verde"]["resultado"] == "passou" and por_nome["Verde"]["classe"] == "Fx.Tests.PlantadoTests"
    vermelho = por_nome["Vermelho"]
    assert vermelho["resultado"] == "falhou" and vermelho["mensagem"].startswith("Assert.Equal() Failure")
    assert "PlantadoTests.cs:line 7" in vermelho["pilha"] and 0 < vermelho["segundos"] < 5


@pytest.mark.parametrize("bruto, esperado", [
    ("Passed", "passou"), ("Failed", "falhou"), ("NotExecuted", "pulado"), ("Inconclusive", "pulado"),
    ("Timeout", "erro"), ("Aborted", "erro"), ("Error", "erro"), ("AlgoQueNinguemPreviu", "erro"), ("", "erro"),
])
def test_cada_resultado_do_trx_cai_num_dos_quatro_do_junit(bruto, esperado):
    """Resultado que o depsnitch nao conhece e erro, nunca "passou": teste que nao provou que passou nao passa."""
    lido = J.ler_trx(trx(f'<UnitTestResult testId="1" testName="t1" outcome="{bruto}" duration="00:00:01" />'))
    assert [t["resultado"] for t in lido["testes"]] == [esperado]
    if esperado == "erro":
        assert lido["testes"][0]["mensagem"] == f"resultado do teste: {bruto or 'desconhecido'}"


@pytest.mark.parametrize("duracao, segundos", [
    ("00:00:00.0020155", 0.0020155), ("00:01:02.5", 62.5), ("01:00:00", 3600), ("1.00:00:01", 86401), ("", 0), (None, 0), ("lixo", 0),
])
def test_a_duracao_do_trx_vira_segundos(duracao, segundos):
    assert J.segundos(duracao) == pytest.approx(segundos)


@pytest.mark.parametrize("texto", ["", "isto não é xml", "<TestRun>", None])
def test_trx_ilegivel_devolve_none(texto):
    assert J.ler_trx(texto) is None


def test_trx_sem_teste_e_legivel_e_vazio():
    assert J.ler_trx('<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"/>') == {"nome": "", "quando": "", "testes": []}


# ------------------------------------------------------------------ montar o junit
def test_cada_trx_e_um_testsuite_e_os_totais_batem_com_os_contadores_do_trx():
    raiz, ilegiveis = J.montar([("testes-0", VERMELHO), ("testes-1", VERDE)], limpa)
    assert ilegiveis == [] and raiz.tag == "testsuites" and len(raiz) == 2
    vermelha = raiz[0]
    assert vermelha.attrib["name"] == "Fx.Tests" and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", vermelha.attrib["timestamp"])
    assert (vermelha.attrib["tests"], vermelha.attrib["failures"], vermelha.attrib["errors"], vermelha.attrib["skipped"]) == ("2", "1", "0", "0")
    assert int(raiz.attrib["tests"]) == sum(int(s.attrib["tests"]) for s in raiz) and raiz.attrib["failures"] == "1"
    assert float(raiz.attrib["time"]) == pytest.approx(sum(float(s.attrib["time"]) for s in raiz), abs=0.002)


def test_teste_que_falhou_traz_a_mensagem_e_a_pilha_e_o_que_passou_nao_traz_nada():
    raiz, _ = J.montar([("testes-0", VERMELHO)], limpa)
    casos = {c.attrib["name"]: c for c in raiz[0]}
    verde = dict(casos["Verde"].attrib)
    assert re.fullmatch(r"\d+\.\d{3}", verde.pop("time"))
    assert verde == {"classname": "Fx.Tests.PlantadoTests", "name": "Verde"} and len(casos["Verde"]) == 0
    falha = casos["Vermelho"][0]
    assert falha.tag == "failure" and falha.attrib["message"].startswith("Assert.Equal() Failure: Values differ")
    assert "Expected: 1" in falha.text and "PlantadoTests.cs:line 7" in falha.text


def test_pulado_vira_skipped_erro_vira_error_e_os_casos_saem_em_ordem():
    raiz, _ = J.montar([("testes-0", trx(
        '<UnitTestResult testId="1" testName="zeta" outcome="NotExecuted" />',
        '<UnitTestResult testId="2" testName="alfa" outcome="Timeout" duration="00:00:30" />',
        '<UnitTestResult testId="3" testName="meio" outcome="Passed" duration="00:00:00.5" />'))], limpa)
    suite = raiz[0]
    assert suite.attrib["name"] == "Loja.Testes" and [c.attrib["name"] for c in suite] == ["alfa", "meio", "zeta"]
    assert [(c[0].tag if len(c) else "") for c in suite] == ["error", "", "skipped"]
    assert (suite.attrib["tests"], suite.attrib["failures"], suite.attrib["errors"], suite.attrib["skipped"], suite.attrib["time"]) == ("3", "0", "1", "1", "30.500")
    assert suite[0][0].attrib["message"] == "resultado do teste: Timeout"


def test_trx_ilegivel_fica_de_fora_e_e_avisado_e_sem_nenhum_legivel_nao_ha_junit():
    raiz, ilegiveis = J.montar([("testes-0", "lixo"), ("testes-1", VERDE)], limpa)
    assert ilegiveis == ["testes-0"] and len(raiz) == 1
    assert J.montar([("testes-0", "lixo")], limpa) == (None, ["testes-0"]) and J.montar([], limpa) == (None, [])


def test_sem_nome_de_modulo_o_testsuite_usa_o_nome_de_reserva():
    sem = '<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"><Results><UnitTestResult testId="9" testName="solto" outcome="Passed" /></Results></TestRun>'
    raiz, _ = J.montar([("testes-3", sem)], limpa)
    assert raiz[0].attrib["name"] == "testes-3" and raiz[0][0].attrib["classname"] == "testes-3"


def test_caractere_que_o_xml_nao_aceita_sai_e_o_arquivo_continua_legivel(tmp_path):
    ruim = trx('<UnitTestResult testId="1" testName="t1" outcome="Failed"><Output><ErrorInfo><Message>antes&#x8;depois</Message>'
               "<StackTrace>pilha</StackTrace></ErrorInfo></Output></UnitTestResult>")
    # o proprio TRX com esse caractere nao e XML valido: o leitor devolve None, e o junit nao inventa
    assert J.ler_trx(ruim) is None
    lido = {"nome": "Loja.Testes", "quando": "", "testes": [{"classe": "C", "nome": "t\x08", "resultado": "falhou", "segundos": 0, "mensagem": "a\x00b", "pilha": "p\x1f"}]}
    no = J.suite(lido, "reserva", limpa)
    assert no[0].attrib["name"] == "t" and no[0][0].attrib["message"] == "ab" and no[0][0].text == "ab\np"
    ET.fromstring(ET.tostring(no))


# ------------------------------------------------------------------ gravar na pasta da corrida
def _respostas(*trxs: str):
    return [("segredos", [B.Bruto("gitleaks.json", "[]", 0)]),
            ("testes", [B.Bruto("build.log", "ok", 0), *[B.Bruto(f"testes-{i}.trx", t, 1) for i, t in enumerate(trxs)]])]


def test_grava_o_junit_xml_na_pasta_da_corrida_e_ele_e_xml_valido(tmp_path):
    destino, ilegiveis = J.gravar(tmp_path / "corrida", _respostas(VERMELHO, VERDE), E.Limpador(None))
    assert destino == tmp_path / "corrida" / "junit.xml" and ilegiveis == []
    bruto = destino.read_bytes()
    assert bruto.startswith(b'<?xml version="1.0" encoding="utf-8"?>\n<testsuites ')
    raiz = ET.fromstring(bruto)
    assert len(raiz) == 2 and raiz.attrib["tests"] == str(sum(int(s.attrib["tests"]) for s in raiz))


def test_sem_trx_nao_grava_arquivo(tmp_path):
    assert J.gravar(tmp_path, [("segredos", [B.Bruto("gitleaks.json", "[]", 0)])], E.Limpador(None)) == (None, [])
    assert J.gravar(tmp_path, [], E.Limpador(None)) == (None, []) and not (tmp_path / "junit.xml").exists()
    # so o TRX dos testes entra: arquivo de outra etapa com nome parecido nao
    assert J.gravar(tmp_path, [("x", [B.Bruto("outra-testes-0.trx", VERDE, 0)])], E.Limpador(None)) == (None, [])


def test_os_projetos_saem_na_ordem_do_perfil_mesmo_com_dez_ou_mais(tmp_path):
    resp = [("testes", [B.Bruto(f"testes-{i}.trx", trx(f'<UnitTestResult testId="1" testName="t{i}" outcome="Passed" />'), 0) for i in (10, 2, 0)])]
    destino, _ = J.gravar(tmp_path, resp, E.Limpador(None))
    assert [s[0].attrib["name"] for s in ET.fromstring(destino.read_bytes())] == ["t0", "t2", "t10"]


def test_o_junit_nao_leva_maquina_usuario_nem_caminho_local(tmp_path):
    """O TRX traz os tres. So entra o que o JUnit pede, e mensagem e pilha passam pelo limpador da corrida."""
    clone = tmp_path / "depsnitch-abc" / "alvo"
    pilha = f"   at Loja.Testes.Pedido.t1() in {clone}\\tests\\Pedido.cs:line 7\n   at X() in C:\\Users\\fulano\\outro\\Y.cs:line 1"
    sujo = trx(f'<UnitTestResult testId="1" testName="Loja.Testes.Pedido.t1" computerName="MAQ-DO-FULANO" outcome="Failed">'
               f"<Output><StdOut>senha=123 de fulano</StdOut><ErrorInfo><Message>falhou em {clone}\\a.txt</Message>"
               f"<StackTrace>{pilha}</StackTrace></ErrorInfo></Output></UnitTestResult>")
    destino, _ = J.gravar(tmp_path / "saida", [("testes", [B.Bruto("testes-0.trx", sujo, 1)])], E.Limpador(clone))
    texto = destino.read_text(encoding="utf-8")
    for proibido in ("fulano", "FULANO", "MAQ", "DOMINIO", "senha=123", str(tmp_path), "depsnitch-abc", "Users"):
        assert proibido not in texto, proibido
    assert "tests\\Pedido.cs:line 7" in texto and 'name="t1"' in texto


def test_o_trx_gravado_de_verdade_nao_vaza_nada_no_junit(tmp_path):
    destino, _ = J.gravar(tmp_path, _respostas(VERMELHO), E.Limpador(None))
    texto = destino.read_text(encoding="utf-8").lower()
    for proibido in ("usuario", "maquina", "desktop-", "appdata", "users\\", "runuser", "computername"):
        assert proibido not in texto, proibido
