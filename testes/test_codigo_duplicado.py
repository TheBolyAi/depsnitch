"""Codigo duplicado (AB#76): metodos com a mesma forma de corpo. Le a fixture `duplicado`, gravada por
`python -m testes.gravar_estrutura duplicado`; nao precisa de SDK."""
from __future__ import annotations

import json
from pathlib import Path

from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import analise

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "duplicado" / "estrutura.json").read_text(encoding="utf-8"))
DOC = analise.analisar(ESTRUTURA)


def test_a_copia_com_nomes_e_valores_trocados_e_achada_com_arquivo_e_linha_dos_dois():
    """O criterio do card: dois metodos iguais em arquivos diferentes viram um par, com arquivo e linha dos dois."""
    assert [[(m["arquivo"], m["linha"], m["metodo"].split("(")[0]) for m in g["metodos"]] for g in DOC["codigoDuplicado"]] == [
        [("Fx.Duplicado/Estoque/Reserva.cs", 8, "Prazo"), ("Fx.Duplicado/Pedidos/Frete.cs", 8, "Calcular")]]
    assert DOC["codigoDuplicado"][0]["linhasLogicas"] == 14
    assert (DOC["resumo"]["gruposDeCodigoDuplicado"], DOC["resumo"]["metodosDuplicados"]) == (1, 2)


def test_copia_curta_e_copia_com_uma_linha_a_mais_ficam_de_fora():
    formas = {m["nome"].split("(")[0]: m["formaDoCorpo"] for a in ESTRUTURA["assemblies"] for t in a["tipos"] for m in t["metodos"]
              if t["nome"].endswith("Reserva")}
    outras = {m["nome"].split("(")[0]: m["formaDoCorpo"] for a in ESTRUTURA["assemblies"] for t in a["tipos"] for m in t["metodos"]
              if t["nome"].endswith("Frete")}
    assert formas["Arredondar"] == outras["Arredondar"]          # a mesma forma, mas com 1 linha logica: nao conta
    assert formas["Parecido"] != formas["Prazo"]                  # uma linha a mais muda a forma
    nomes = {m["metodo"].split("(")[0] for g in DOC["codigoDuplicado"] for m in g["metodos"]}
    assert "Arredondar" not in nomes and "Parecido" not in nomes


def test_metodo_de_tipo_gerado_sintetizado_ou_sem_forma_nao_entra():
    m = {"nome": "Calcular()", "formaDoCorpo": "abc", "pontosDeSequencia": 20, "arquivo": "a.cs", "linha": 1}
    tipos = {"A": {"assembly": "X", "metodos": [m]}, "B": {"assembly": "X", "metodos": [{**m, "arquivo": "b.cs"}]},
             "G": {"assembly": "X", "gerado": True, "metodos": [{**m, "arquivo": "g.cs"}]},
             "S": {"assembly": "X", "metodos": [{**m, "arquivo": "s.cs", "sintetizado": True}, {**m, "arquivo": "n.cs", "formaDoCorpo": None}]}}
    grupos = analise.codigo_duplicado(tipos)
    assert [[x["arquivo"] for x in g["metodos"]] for g in grupos] == [["a.cs", "b.cs"]]


def test_o_cartao_lista_o_grupo_e_documento_antigo_fica_sem_cartao():
    html = RA.codigo_duplicado_html(DOC)
    assert "Código duplicado" in html and "Fx.Duplicado/Estoque/Reserva.cs:8" in html and "Fx.Duplicado/Pedidos/Frete.cs:8" in html
    assert "<b>Prazo</b>" in html and "<b>Calcular</b>" in html
    assert "Nenhum método duplicado" in RA.codigo_duplicado_html({"codigoDuplicado": []})
    assert RA.codigo_duplicado_html({}) == ""


def test_sobrecargas_async_com_o_mesmo_nome_ficam_cada_uma_com_a_sua_maquina_de_estados():
    """Achado num produto real: duas sobrecargas async com o mesmo nome levavam as duas maquinas de estados (o codigo
    gerado era ligado pelo nome), e saiam com a mesma linha e o mesmo corpo, "duplicadas" de si mesmas. Agora a maquina
    e ligada pelo atributo do metodo (Fx.Duplicado/Pedidos/Aviso.cs)."""
    aviso = next(t for a in ESTRUTURA["assemblies"] for t in a["tipos"] if t["nome"].endswith(".Aviso"))
    enviar = {m["nome"]: m for m in aviso["metodos"] if m["nome"].startswith("Enviar(")}
    com_texto, sem_texto = enviar["Enviar(System.String,System.Threading.CancellationToken)"], enviar["Enviar(System.Threading.CancellationToken)"]
    assert (com_texto["linha"], sem_texto["linha"]) == (11, 20)
    assert com_texto["formaDoCorpo"] != sem_texto["formaDoCorpo"]
    assert (com_texto["complexidadeDeFonte"], sem_texto["complexidadeDeFonte"]) == (2, 3)
    assert not any(m["tipo"].endswith(".Aviso") for g in DOC["codigoDuplicado"] for m in g["metodos"])
