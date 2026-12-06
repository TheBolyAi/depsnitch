"""Ajuda para o dev em cada achado (AB#10919, ADR-0030): o catalogo e o bloco que o relatorio mostra."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from depsnitch import ajuda as A
from depsnitch import gates as G
from depsnitch import relatorio as R
from depsnitch.nucleo import Achado, Severidade

RAIZ = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ o catalogo cobre o que decide gate
@pytest.mark.parametrize("regra", sorted(G.G1_REPROVA | G.G1_NAO_EXECUTOU))
def test_toda_regra_que_decide_o_g1_tem_ajuda_propria(regra):
    """Regra nova de gate sem ajuda falha aqui: quem e barrado tem de saber o que fazer."""
    assert regra in A.POR_REGRA, f"falta a ajuda da regra {regra} em depsnitch/ajuda.py"


@pytest.mark.parametrize("regra", ["dependencia-proibida", "ciclo-de-namespace"])
def test_as_regras_de_arquitetura_que_viram_achado_tem_ajuda(regra):
    assert regra in A.POR_REGRA


def test_toda_regra_escrita_no_codigo_do_depsnitch_tem_ajuda_ou_e_so_informativa():
    """Varre o `regra="..."` do codigo: o que nao tem ajuda tem de estar nesta lista, de proposito."""
    so_informam = {"build-ok", "teste-verde", "estrutura-lida", "cobertura-medida"}        # dizem que deu certo: nao ha o que corrigir
    no_codigo = set()
    for arquivo in (RAIZ / "depsnitch").glob("*.py"):
        no_codigo |= set(re.findall(r'regra="([a-z0-9-]+)"', arquivo.read_text(encoding="utf-8")))
    sem_ajuda = no_codigo - set(A.POR_REGRA) - so_informam
    assert not sem_ajuda, f"regras sem ajuda em depsnitch/ajuda.py: {sorted(sem_ajuda)}"
    assert not (so_informam & set(A.POR_REGRA))


def test_toda_entrada_diz_o_que_e_por_que_e_ao_menos_um_passo():
    todas = [*A.POR_REGRA.values(), A.SEGREDO, A.PACOTE_VULNERAVEL, A.ROSLYN, A.ROSLYN_SEGURANCA, A.SEMGREP]
    for a in todas:
        assert a.o_que.strip() and a.por_que.strip() and a.como and all(p.strip() for p in a.como)
        assert a.o_que.endswith(".") and all(p.rstrip().endswith((".", ":", "`")) for p in a.como)


def test_as_referencias_a_documentacao_apontam_para_arquivo_e_secao_que_existem():
    """`docs/arquivo.md, "Titulo"`: o arquivo existe, e o titulo esta nele. `secao N` e conferido pelo numero."""
    todas = [*A.POR_REGRA.values(), A.SEGREDO, A.PACOTE_VULNERAVEL, A.ROSLYN, A.ROSLYN_SEGURANCA, A.SEMGREP]
    conferidas = 0
    for a in todas:
        for ref in a.ler:
            caminho = ref.split(",", 1)[0]
            texto = (RAIZ / caminho).read_text(encoding="utf-8")
            secao = re.search(r"seção (\d+)", ref)
            if secao:
                assert re.search(rf"^## {secao.group(1)}\. ", texto, re.M), f"{ref}: não achei a seção {secao.group(1)}"
                conferidas += 1
            for titulo in re.findall(r'"([^"]+)"', ref):
                assert titulo.replace(".gitleaksignore", "`.gitleaksignore`") in texto or titulo in texto, f"{ref}: não achei o título {titulo!r}"
                conferidas += 1
    assert conferidas >= 10


# ------------------------------------------------------------------ a consulta, do mais especifico para o mais geral
@pytest.mark.parametrize("categoria, regra, ferramenta, esperado", [
    ("testes", "teste-vermelho", "dotnet-test", "POR_REGRA"),
    ("segredos", "gitlab-pat", "gitleaks", "SEGREDO"),
    ("segredos", "", "gitleaks", "SEGREDO"),
    ("dependencias", "GHSA-5crp-9r3c-p9vr", "osv-scanner", "PACOTE_VULNERAVEL"),
    ("dependencias", "", "dotnet-vulnerable", "PACOTE_VULNERAVEL"),         # o dotnet list nao da regra
    ("sast", "CVE-2024-0001", "outra", "PACOTE_VULNERAVEL"),
    ("sast", "CA1822", "roslyn", "ROSLYN"),
    ("sast", "CA3001", "roslyn", "ROSLYN_SEGURANCA"),                       # injecao de SQL
    ("sast", "CA5351", "roslyn", "ROSLYN_SEGURANCA"),                       # criptografia fraca
    ("sast", "CA2100", "roslyn", "ROSLYN_SEGURANCA"),
    ("sast", "typescript.react.security.audit.react-dangerouslysetinnerhtml", "semgrep", "SEMGREP"),
])
def test_cada_achado_cai_na_ajuda_certa(categoria, regra, ferramenta, esperado):
    achada = A.para(categoria, regra, ferramenta)
    assert achada is (A.POR_REGRA[regra] if esperado == "POR_REGRA" else getattr(A, esperado))


@pytest.mark.parametrize("categoria, regra, ferramenta", [
    ("arquitetura", "estrutura-lida", "depsnitch-estrutura"), ("testes", "build-ok", "dotnet-test"), ("sbom", "", "cyclonedx-dotnet"),
    ("sast", "regra-que-ninguem-conhece", "outra"),
])
def test_sem_entrada_no_catalogo_nao_ha_ajuda(categoria, regra, ferramenta):
    assert A.para(categoria, regra, ferramenta) is None


# ------------------------------------------------------------------ o bloco no relatorio
def _achado(regra, categoria="testes", ferramenta="dotnet-test", titulo="titulo"):
    return Achado(ferramenta, categoria, Severidade.ALTA, titulo, arquivo="src/A.cs", linha=3, regra=regra)


def test_o_grupo_aberto_mostra_a_ajuda_antes_da_tabela():
    html = R._grupo_html("teste-vermelho", [_achado("teste-vermelho")], "", "")
    assert "<b>O que é.</b> Ao menos um teste automatizado falhou." in html
    assert "<b>Por que importa.</b>" in html and "<b>Como corrigir.</b></p><ol><li>" in html
    assert html.index("class='ajuda'") < html.index("<table>")
    assert html.count("<li>") == len(A.POR_REGRA["teste-vermelho"].como)
    assert "Para ler mais, na documentação do depsnitch: docs/referencia.md, seção 5" in html


def test_codigo_e_negrito_do_catalogo_viram_html_e_o_resto_e_escapado():
    assert R._rico("rode `dotnet test` **agora** <b>") == "rode <code>dotnet test</code> <b>agora</b> &lt;b&gt;"
    html = R._ajuda_html(_achado("teste-vermelho"))
    assert "<code>dotnet test</code>" in html and "`" not in html
    assert "<b>Apagar do código não resolve:</b>" in R._ajuda_html(_achado("gitlab-pat", "segredos", "gitleaks"))


def test_achado_sem_ajuda_nao_ganha_bloco_vazio():
    html = R._grupo_html("build-ok", [_achado("build-ok")], "", "")
    assert "class='ajuda'" not in html and "<div class='grp-corpo'><table>" in html


def test_a_ajuda_nao_tem_nada_que_o_extrator_dos_golden_leia():
    """O extrator separa os grupos por `<details class='grp'`, le o `grp-tit` e as linhas `<tr>` da tabela."""
    bloco = R._ajuda_html(_achado("dependencia-proibida", "arquitetura", "depsnitch-estrutura"))
    assert bloco and "<tr" not in bloco and "grp-tit" not in bloco and "<details" not in bloco


def test_a_ajuda_nao_carrega_recurso_externo():
    """ADR-0014: um arquivo so. O bloco nao tem link, imagem nem script; as referencias sao texto."""
    for regra, cat, ferr in [("teste-vermelho", "testes", "dotnet-test"), ("x", "segredos", "gitleaks"), ("CA3001", "sast", "roslyn"),
                             ("GHSA-aaaa-bbbb-cccc", "dependencias", "osv-scanner")]:
        bloco = R._ajuda_html(_achado(regra, cat, ferr))
        assert "http" not in bloco and "<img" not in bloco and "<script" not in bloco and "<a " not in bloco
