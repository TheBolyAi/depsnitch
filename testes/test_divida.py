"""Divida tecnica de arquitetura (AB#10912, ADR-0027). Cada formula tem um caso calculado a mao, com a conta no
comentario, e as faixas da nota sao testadas nas bordas."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from prumo import relatorio_arquitetura as RA
from prumo.arquitetura import analise
from prumo.arquitetura import divida as D

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ a reta presa nos extremos
@pytest.mark.parametrize("x, esperado", [
    (0, 20), (30, 20),            # ate o primeiro ponto, vale o primeiro valor
    (215, 100),                   # no meio: 20 + 160 * (215 - 30) / 370 = 100
    (400, 180), (9999, 180),      # do segundo ponto em diante, vale o segundo valor
])
def test_linear_e_presa_nos_dois_extremos(x, esperado):
    assert D.linear(x, 30, 20, 400, 180) == pytest.approx(esperado)


# ------------------------------------------------------------------ cada formula, com a conta a mao
def test_metodo_grande_ou_complexo():
    # nota = 40/2 + 18 + 21/3 = 20 + 18 + 7 = 45; 20 + 160 * (45 - 30) / 370 = 26,486 min
    assert D.do_metodo_grande(40, 18, 21) == pytest.approx(26.486, abs=0.001)
    # metodo pequeno que so passou num limiar: nota abaixo de 30 fica nos 20 minutos
    assert D.do_metodo_grande(21, 3, 6) == 20
    # nota = 600/2 + 90 + 120/3 = 430: acima de 400 fica nas 3 horas
    assert D.do_metodo_grande(600, 90, 120) == 180
    # complexidade de fonte nao registrada conta zero: nota = 80/2 + 0 + 60/3 = 60; 20 + 160 * 30 / 370 = 32,973
    assert D.do_metodo_grande(80, None, 60) == pytest.approx(32.973, abs=0.001)


def test_parametros_demais():
    assert D.dos_parametros(6) == 60 and D.dos_parametros(8) == 60      # o prumo marca com 6; a formula comeca em 8
    assert D.dos_parametros(24) == pytest.approx(210)                   # 60 + 300 * (24 - 8) / 32 = 210 min
    assert D.dos_parametros(40) == 360 and D.dos_parametros(70) == 360


def test_baixa_coesao():
    # LCOM 0,81: nota = 1/(1,01 - 0,81) = 5 -> 5 min
    assert D.da_coesao(0.81) == pytest.approx(5)
    # LCOM 0,91: nota = 1/0,10 = 10 -> 5 + 235 * (10 - 5) / 45 = 31,111 min
    assert D.da_coesao(0.91) == pytest.approx(31.111, abs=0.001)
    # LCOM 1,0: nota = 1/0,01 = 100, acima de 50 -> 4 h
    assert D.da_coesao(1.0) == pytest.approx(240)
    assert D.da_coesao(None) == 0


def test_heranca_funda():
    assert D.da_heranca(6) == 12 and D.da_heranca(9) == 21              # (6 - 2) * 3 e (9 - 2) * 3
    assert D.da_heranca(2) == 0 and D.da_heranca(None) == 0


@pytest.mark.parametrize("razao, nota", [
    (0.0, "A"), (0.0499, "A"), (0.05, "B"), (0.0999, "B"), (0.10, "C"), (0.1999, "C"),
    (0.20, "D"), (0.4999, "D"), (0.50, "E"), (3.0, "E"), (None, None)])
def test_nota_nas_bordas_das_faixas(razao, nota):
    assert D.nota_da_razao(razao) == nota


# ------------------------------------------------------------------ o documento inteiro
def _metodo(nome, acima, linhas=8, fonte=4, il=5, parametros=1, gerado=False):
    return {"tipo": "Loja.P", "nome": nome, "gerado": gerado, "arquivo": "src/P.cs", "linha": 9, "complexidadeDeFonte": fonte,
            "complexidadeIl": il, "linhasLogicas": linhas, "parametros": parametros, "acima": acima}


def _tipo(nome, acima, linhas=1000, lcom=0.2, heranca=1, gerado=False):
    return {"nome": nome, "gerado": gerado, "arquivo": "src/T.cs", "linha": 1, "pontosDeSequencia": linhas, "lcom": lcom,
            "profundidadeDeHeranca": heranca, "ce": 9, "acima": acima}


def test_documento_soma_as_parcelas_e_da_a_nota():
    """A conta inteira, a mao:

    metodos: Grande (so linhas)                      nota 40/2+18+21/3 = 45        -> 26,486 min
             Tudo (linhas e 24 parametros)           20 (nota 15,5) + 210          -> 230 min
    tipos:   Coeso (LCOM 0,91)                                                     -> 31,111 min
             Fundo (6 classes base, e dependencias demais)   12 + 60               -> 72 min
    ciclos:  2 x 120                                                               -> 240 min
    regras:  3 ligacoes x 30                                                       -> 90 min
    total: 26,486 + 230 + 31,111 + 72 + 240 + 90 = 689,597 -> 690 min

    custo: 3.000 linhas (tres tipos de 1.000; o gerado nao conta) x 18 dias x 8 h x 60 = 25.920 min
    razao: 689,597 / 25.920 = 0,0266 -> nota A
    """
    doc = D.calcular({
        "metodos": [_metodo("Grande()", ["linhasLogicas"], linhas=40, fonte=18, il=21),
                    _metodo("Tudo()", ["linhasLogicas", "parametros"], linhas=21, fonte=3, il=6, parametros=24),
                    _metodo("Gerado()", ["parametros"], parametros=30, gerado=True)],
        "tipos": [_tipo("Loja.Coeso", ["lcom", "lcomHs"], lcom=0.91), _tipo("Loja.Fundo", ["profundidadeDeHeranca", "dependenciasDoTipo"], heranca=6),
                  _tipo("Loja.Normal", []), _tipo("Loja.Cliente", ["dependenciasDoTipo"], gerado=True)],
        "ciclos": {"namespaces": [["A", "B"], ["C", "D", "E"]], "tipos": []},
        "regrasDeCamada": [{"de": "a", "para": "b", "violacoes": 2}, {"de": "a", "para": "c", "violacoes": 1}, {"de": "b", "para": "c", "violacoes": 0}],
    })
    d = doc["divida"]
    assert (d["minutos"], d["linhasLogicas"], d["custoDeReescreverMinutos"]) == (690, 3000, 25920)
    assert d["razao"] == 0.0266 and d["nota"] == "A"
    assert {p["problema"]: (p["itens"], p["minutos"]) for p in d["porProblema"]} == {
        "metodoGrandeOuComplexo": (2, 46), "metodoComParametrosDemais": (1, 210), "tipoComBaixaCoesao": (1, 31),
        "herancaFunda": (1, 12), "tipoComDependenciasDemais": (1, 60), "cicloEntreNamespaces": (2, 240), "ligacaoProibida": (3, 90)}
    assert [m["dividaMinutos"] for m in doc["metodos"]] == [26.5, 230.0, 0.0]          # o gerado nao deve nada
    assert [t["dividaMinutos"] for t in doc["tipos"]] == [31.1, 72.0, 0.0, 0.0]
    assert d["constantes"] == {"diasPorMilLinhas": 18, "horasPorDia": 8, "minutosPorLigacaoProibida": 30,
                               "minutosPorTipoComDependenciasDemais": 60, "minutosPorCiclo": 120, "minutosPorClasseBaseAlemDeDuas": 3}


def test_as_parcelas_dos_itens_somam_a_divida_dos_metodos_e_dos_tipos():
    doc = D.calcular({"metodos": [_metodo(f"M{i}()", ["linhasLogicas", "parametros"], linhas=30 + 9 * i, fonte=10 + i, il=12, parametros=6 + i)
                                  for i in range(12)],
                      "tipos": [_tipo(f"T{i}", ["lcom", "profundidadeDeHeranca"], lcom=0.8 + i / 100, heranca=6 + i) for i in range(12)]})
    por = {p["problema"]: p["minutos"] for p in doc["divida"]["porProblema"]}
    soma = sum(m["dividaMinutos"] for m in doc["metodos"]) + sum(t["dividaMinutos"] for t in doc["tipos"])
    assert soma == pytest.approx(sum(por.values()), abs=6)             # cada linha e arredondada; a diferenca e so essa
    assert doc["divida"]["minutos"] == pytest.approx(soma, abs=1.5)


def test_sem_codigo_nao_ha_razao_nem_nota():
    d = D.calcular({"metodos": [], "tipos": []})["divida"]
    assert (d["minutos"], d["custoDeReescreverMinutos"], d["razao"], d["nota"]) == (0, 0, None, None)


def test_produto_sem_problema_nenhum_tem_nota_a_e_divida_zero():
    d = D.calcular({"metodos": [], "tipos": [_tipo("Loja.Limpo", [])]})["divida"]
    assert (d["minutos"], d["razao"], d["nota"]) == (0, 0.0, "A") and all(p["itens"] == 0 for p in d["porProblema"])


def test_ligacao_em_excecao_nao_deve():
    """`violacoes` ja vem sem as ligacoes em excecao e sem as de codigo gerado."""
    regra = {"de": "api", "para": "infra", "violacoes": 0, "ligacoesEmExcecao": 28, "ligacoesDeGerados": 3}
    d = D.calcular({"metodos": [], "tipos": [_tipo("Loja.X", [])], "regrasDeCamada": [regra]})["divida"]
    assert d["minutos"] == 0


def test_a_fixture_deve_um_ciclo():
    """138 linhas logicas escritas a mao; um ciclo entre dois namespaces; nada acima de limiar.
    custo = 138 / 1000 * 18 * 8 * 60 = 1.192,32 min; razao = 120 / 1.192,32 = 0,1006 -> C."""
    doc = analise.analisar(ESTRUTURA)
    d = doc["divida"]
    assert d["linhasLogicas"] == sum(t["pontosDeSequencia"] for t in doc["tipos"] if not t["gerado"])
    assert (d["minutos"], d["custoDeReescreverMinutos"], d["razao"], d["nota"]) == (120, round(d["linhasLogicas"] * 8.64), 0.1006, "C")
    assert [p["problema"] for p in d["porProblema"] if p["itens"]] == ["cicloEntreNamespaces"]
    assert all(t["dividaMinutos"] == 0 for t in doc["tipos"])


def test_limiar_mais_apertado_aumenta_a_divida_e_o_custo_fica_igual():
    solto, apertado = analise.analisar(ESTRUTURA), analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3})
    assert apertado["divida"]["minutos"] > solto["divida"]["minutos"]
    assert apertado["divida"]["custoDeReescreverMinutos"] == solto["divida"]["custoDeReescreverMinutos"]
    assert sum(1 for m in apertado["metodos"] if m["dividaMinutos"] == 20.0) == len(apertado["metodos"])   # todos pequenos: 20 min cada


# ------------------------------------------------------------------ o relatorio
@pytest.mark.parametrize("minutos, texto", [
    (0, "0 min"), (45, "45 min"), (60, "1 h"), (200, "3 h 20 min"), (480, "1 dia"), (540, "1 dia e 1 h"),
    (6000, "12 dias e 4 h"), (25920, "54 dias")])
def test_tempo_escrito_em_dias_de_trabalho(minutos, texto):
    assert RA.tempo(minutos) == texto


def test_cartao_mostra_a_nota_a_razao_o_total_e_a_divisao_por_problema():
    doc = D.calcular({
        "metodos": [_metodo("Tudo()", ["linhasLogicas", "parametros"], linhas=21, fonte=3, il=6, parametros=24)],
        "tipos": [_tipo("Loja.Fundo", ["dependenciasDoTipo"]), _tipo("Loja.Normal", [])],
        "ciclos": {"namespaces": [["A", "B"]], "tipos": []}, "regrasDeCamada": []})
    html = RA.divida_html(doc)
    # 230 + 60 + 120 = 410 min; custo 2.000 linhas = 17.280 min; razao 2,4%
    assert "<b>A</b><span>nota, de A a E</span>" in html and "<b>2,4%</b><span>razão de dívida</span>" in html
    assert "<b>6 h 50 min</b><span>para corrigir tudo</span>" in html and "<b>36 dias</b><span>para reescrever o produto</span>" in html
    assert html.index("Método com parâmetros demais") < html.index("Ciclo entre namespaces") < html.index("Tipo com dependências demais")
    assert "Herança funda" not in html                                   # problema sem nenhum item nao ocupa linha
    assert "os 2 que mais devem, de 2" in html and html.index("Loja.P.Tudo()") < html.index("Loja.Fundo")
    assert "Esta não é a nota que o NDepend daria" in html and "18 dias de trabalho por mil linhas, com dia de 8 horas" in html


def test_cartao_de_produto_sem_divida_diz_isso():
    html = RA.divida_html(D.calcular({"metodos": [], "tipos": [_tipo("Loja.Limpo", [])]}))
    assert "<b>A</b>" in html and "Nenhum problema com dívida" in html and "Onde está a maior parte" not in html


def test_cartao_sem_codigo_nao_inventa_nota():
    assert "Sem linhas lógicas para medir" in RA.divida_html(D.calcular({"metodos": [], "tipos": []}))


def test_documento_gravado_antes_da_divida_nao_ganha_o_cartao():
    doc = analise.analisar(ESTRUTURA)
    assert "<h3>Dívida técnica</h3>" in RA.secao(doc)
    antigo = {k: v for k, v in doc.items() if k != "divida"}
    assert RA.divida_html(antigo) == "" and "<h3>Dívida técnica</h3>" not in RA.secao(antigo)
