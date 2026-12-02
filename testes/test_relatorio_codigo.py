"""A aba Codigo enxuta (AB#10948): seguranca separada de qualidade, codigo de teste marcado, grupo grande compactado."""
from __future__ import annotations

import re

from depsnitch import ajuda
from depsnitch import relatorio as R
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade


def _ca(regra: str, arquivo: str, linha: int = 1, sev: Severidade = Severidade.BAIXA) -> Achado:
    return Achado("roslyn", "sast", sev, f"mensagem da {regra}", regra=regra, arquivo=arquivo, linha=linha)


TESTES = Resultado("dotnet-test", "testes", Estado.OK, 1.0, "", [
    Achado("dotnet-test", "testes", Severidade.INFO, "tests/Loja.Testes: verde", regra="teste-verde", arquivo="tests/Loja.Testes"),
    Achado("dotnet-test", "testes", Severidade.INFO, "x: verde", regra="teste-verde", arquivo="tests/Loja.Api.Testes/Loja.Api.Testes.csproj")])
PASTAS = R.pastas_de_teste([TESTES])


# ------------------------------------------------------------------ o que e seguranca
def test_regra_de_seguranca_e_a_familia_que_a_microsoft_publica_e_a_que_o_semgrep_diz_no_nome():
    for regra in ("CA2100", "CA3001", "CA5350", "CA5394"):
        assert ajuda.de_seguranca(regra, "roslyn")
    for regra in ("CA1707", "CA2007", "CA2000", "IDE0051", "", "CA30011"):
        assert not ajuda.de_seguranca(regra, "roslyn")
    assert ajuda.de_seguranca("javascript.express.security.injection.raw-html", "semgrep")
    assert not ajuda.de_seguranca("javascript.lang.best-practice.x", "semgrep")
    assert not ajuda.de_seguranca("javascript.express.security.x", "roslyn")          # so vale para quem escreve assim


# ------------------------------------------------------------------ o que e codigo de teste
def test_as_pastas_de_teste_saem_do_que_a_etapa_de_testes_rodou():
    assert PASTAS == ("tests/Loja.Api.Testes/", "tests/Loja.Testes/")
    assert R.pastas_de_teste([Resultado("roslyn", "sast", Estado.OK, 1.0, "", [_ca("CA1707", "tests/x.cs")])]) == ()
    assert R._em_teste(_ca("CA1707", "tests/Loja.Testes/PedidoTests.cs"), PASTAS)
    assert R._em_teste(_ca("CA1707", "tests\\Loja.Api.Testes\\A.cs"), PASTAS)
    assert not R._em_teste(_ca("CA1707", "tests/Loja.TestesDeCarga/A.cs"), PASTAS)      # nome parecido nao e a mesma pasta
    assert not R._em_teste(_ca("CA1707", "src/Loja/Pedido.cs"), PASTAS) and not R._em_teste(_ca("CA1707", "tests/Loja.Testes/A.cs"), ())


# ------------------------------------------------------------------ o grupo
def test_grupo_de_seguranca_ganha_o_selo_e_o_de_estilo_nao():
    seg = R._grupo_html("CA3001", [_ca("CA3001", "src/Loja/Sql.cs", sev=Severidade.ALTA)], "", "", PASTAS)
    estilo = R._grupo_html("CA1707", [_ca("CA1707", "src/Loja/A.cs")], "", "", PASTAS)
    assert "data-seg='1'" in seg and "<span class='grp-seg'>segurança</span>" in seg
    assert "data-seg" not in estilo and "grp-seg" not in estilo


def test_grupo_diz_quanto_esta_em_codigo_de_teste_e_marca_as_linhas():
    itens = [_ca("CA1707", "tests/Loja.Testes/A.cs", 1), _ca("CA1707", "tests/Loja.Testes/B.cs", 2), _ca("CA1707", "src/Loja/C.cs", 3)]
    g = R._grupo_html("CA1707", itens, "", "", PASTAS)
    assert "3 ocorrências em 3 arquivos · 2 em código de teste" in g and g.count("data-t='1'") == 2 and "data-so-teste" not in g
    so = R._grupo_html("CA1707", itens[:2], "", "", PASTAS)
    assert "todas em código de teste" in so and "data-so-teste='1'" in so
    sem_etapa = R._grupo_html("CA1707", itens, "", "", ())
    assert "código de teste" not in sem_etapa and "data-t=" not in sem_etapa


def test_achado_que_nao_e_de_codigo_nunca_e_marcado_como_teste_nem_como_seguranca():
    seg = Achado("gitleaks", "segredos", Severidade.CRITICA, "Segredo", regra="generic-api-key", arquivo="tests/Loja.Testes/appsettings.json", linha=3)
    g = R._grupo_html("generic-api-key", [seg], "", "", PASTAS)
    assert "data-t=" not in g and "código de teste" not in g and "grp-seg" not in g


def test_grupo_grande_mostra_as_primeiras_e_guarda_as_outras_compactadas_sem_perder_nenhuma():
    itens = [_ca("CA2007", f"src/Loja/A{i:04d}.cs", i) for i in range(R.A_VISTA + 170)]
    g = R._grupo_html("CA2007", itens, "", "", PASTAS)
    a_vista = g.split("<p class='grp-resto'")[0]
    assert a_vista.count("<tr") == R.A_VISTA + 1                                        # as primeiras, mais o cabecalho
    assert "mostrar as outras 170 ocorrências" in g and f"Aparecem as {R.A_VISTA} primeiras de {R.A_VISTA + 170}" in g
    resto = R.descompactar(re.search(r"data-z='([^']+)'", g).group(1))
    assert resto.count("<tr") == 170 and "A0199.cs" in resto and "A0029.cs" in a_vista and "A0030.cs" in resto
    assert R._grupo_html("CA2007", itens, "", "", PASTAS) == g                          # o mesmo grupo da o mesmo texto
    assert all(f"A{i:04d}.cs" in a_vista + resto for i in range(R.A_VISTA + 170))


def test_grupo_ate_o_limite_vai_inteiro_como_antes():
    g = R._grupo_html("CA2007", [_ca("CA2007", f"src/A{i}.cs", i) for i in range(R.A_VISTA)], "", "", ())
    assert "grp-resto" not in g and "data-z" not in g and g.count("<tr") == R.A_VISTA + 1


def test_a_busca_do_grupo_continua_enxergando_os_arquivos_que_ficaram_compactados():
    itens = [_ca("CA2007", f"src/Loja/A{i:04d}.cs", i) for i in range(R.A_VISTA + 5)]
    g = R._grupo_html("CA2007", itens, "", "", ())
    assert f"a{R.A_VISTA + 4:04d}.cs" in re.search(r'data-q="([^"]*)"', g).group(1)


# ------------------------------------------------------------------ o cartao e a barra
def _roslyn(achados) -> Resultado:
    return Resultado("roslyn", "sast", Estado.OK, 1.0, "", achados)


def test_o_cartao_do_topo_separa_seguranca_de_qualidade_e_conta_o_que_esta_em_teste():
    achados = ([_ca("CA3001", "src/Loja/Sql.cs", sev=Severidade.ALTA), _ca("CA5350", "tests/Loja.Testes/H.cs", sev=Severidade.ALTA)]
               + [_ca("CA1707", f"tests/Loja.Testes/T{i}.cs") for i in range(60)] + [_ca("CA2007", f"src/Loja/S{i}.cs") for i in range(30)]
               + [_ca(f"CA18{i:02d}", "src/Loja/X.cs") for i in range(10)])
    h = R.resumo_do_codigo([_roslyn(achados)], PASTAS)
    for parte in ("<b>102</b><span>achados de análise de código</span>", "<b>2</b><span>de segurança, em 2 regras</span>",
                  "<b>100</b><span>de qualidade e estilo</span>", "<b>61</b><span>em código de teste</span>", "somam <b>90%</b> do total"):
        assert parte in h, parte
    assert R.resumo_do_codigo([_roslyn([])], PASTAS) == ""
    sem_etapa = R.resumo_do_codigo([_roslyn(achados)], ())
    assert "em código de teste</span>" not in sem_etapa and "não rodou a etapa de testes" in sem_etapa


def test_a_barra_da_aba_codigo_ganha_os_dois_botoes_e_as_outras_abas_nao():
    codigo = R._barra_de_ferramentas("sast", True)
    assert "data-alt='so-seg'" in codigo and "data-alt='sem-teste'" in codigo
    assert codigo.index("data-alt='so-seg'") < codigo.index("data-abrir='1'")
    assert "data-alt='sem-teste'" not in R._barra_de_ferramentas("sast", False) and "data-alt='so-seg'" in R._barra_de_ferramentas("sast", False)
    assert R._barra_de_ferramentas("segredos", True) == R._FERRAMENTAS_BARRA


def test_no_relatorio_inteiro_o_cartao_so_aparece_na_aba_codigo(tmp_path):
    achados = [_ca("CA3001", "src/Loja/Sql.cs", sev=Severidade.ALTA), _ca("CA1707", "tests/Loja.Testes/T.cs")]
    html = R.gerar("loja", "main", "0" * 40, [_roslyn(achados), TESTES], tmp_path / "r.html", 1.0).read_text(encoding="utf-8")
    assert html.count("cartao largo codx") == 1
    aba = html.split("id='aba-sast'")[1].split("</section>")[0]
    assert aba.index("cartao largo codx") < aba.index("ferr-barra") and "1 em código de teste" not in aba.split("ferr-barra")[0]
    assert "<b>1</b><span>em código de teste</span>" in aba and "abrirResto" in html


def test_com_script_a_aba_do_endereco_nao_rola_a_pagina_para_fora_do_cabecalho():
    """AB#10963: o navegador rola ate o elemento do endereco (#aba-...); a margem faz o destino ser o topo.
    A regra so vale com script: sem ele, o link da aba tem de continuar levando a secao."""
    assert ".js .painel{scroll-margin-top:100000px}" in R.CSS
    assert "scroll-margin-top" not in R.CSS.replace(".js .painel{scroll-margin-top:100000px}", "")

