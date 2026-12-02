"""Aviso de projeto em versao do .NET sem suporte (AB#10924, ADR-0035)."""
from __future__ import annotations

from datetime import date

import pytest

from depsnitch import ajuda as A
from depsnitch import gates as G
from depsnitch import relatorio as R
from depsnitch import suporte_dotnet as S
from depsnitch.nucleo import Severidade

HOJE = date(2026, 11, 30)


# ------------------------------------------------------------------ a tabela
def test_as_datas_sao_as_da_pagina_da_microsoft_conferidas_em_30_11_2026():
    """Copiadas de dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core. Mudou la? Muda aqui e a data."""
    assert S.CONFERIDA_EM == date(2026, 11, 30)
    assert S.FIM_DO_SUPORTE["net10.0"] == date(2028, 11, 14) and S.FIM_DO_SUPORTE["net11.0"] == date(2028, 11, 14)
    assert S.FIM_DO_SUPORTE["net9.0"] == S.FIM_DO_SUPORTE["net8.0"] == date(2026, 11, 10)
    assert S.FIM_DO_SUPORTE["net7.0"] == date(2024, 5, 14) and S.FIM_DO_SUPORTE["net6.0"] == date(2024, 11, 12)
    assert S.FIM_DO_SUPORTE["net5.0"] == date(2022, 5, 10) and S.FIM_DO_SUPORTE["netcoreapp3.1"] == date(2022, 12, 13)


def test_toda_chave_da_tabela_e_uma_versao_que_o_leitor_reconhece():
    assert all(S.versao(chave) == chave for chave in S.FIM_DO_SUPORTE)


@pytest.mark.parametrize("tfm, chave", [
    ("net8.0", "net8.0"), ("NET8.0", "net8.0"), (" net10.0 ", "net10.0"), ("net8.0-windows10.0.19041.0", "net8.0"),
    ("net7.0-android", "net7.0"), ("netcoreapp3.1", "netcoreapp3.1"), ("net12.0", "net12.0"),
    ("netstandard2.0", None), ("netstandard2.1", None), ("net48", None), ("net472", None), ("net4.8", None), ("net35", None),
    ("", None), (None, None), ("qualquer-coisa", None),
])
def test_a_versao_de_um_target_framework(tfm, chave):
    """A plataforma depois do hifen nao muda a versao; .NET Framework e netstandard tem outra politica e ficam de fora."""
    assert S.versao(tfm) == chave


def test_o_nome_da_versao_para_gente():
    assert [S.nome(c) for c in ("net8.0", "net10.0", "netcoreapp3.1")] == [".NET 8", ".NET 10", ".NET Core 3.1"]


def test_as_versoes_com_suporte_dependem_do_dia():
    assert S.com_suporte(date(2026, 11, 10)) == ["net11.0", "net10.0", "net9.0", "net8.0"]     # o ultimo dia ainda conta
    assert S.com_suporte(HOJE) == ["net11.0", "net10.0"]
    assert S.com_suporte(date(2030, 1, 1)) == []


# ------------------------------------------------------------------ ler o .csproj
def csproj(corpo: str) -> str:
    return f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>{corpo}</PropertyGroup></Project>'


def test_le_uma_versao_e_varias():
    assert S.frameworks(csproj("<TargetFramework>net7.0</TargetFramework>")) == ["net7.0"]
    assert S.frameworks(csproj("<TargetFrameworks>net6.0; net10.0;</TargetFrameworks>")) == ["net6.0", "net10.0"]
    assert S.frameworks(csproj('<TargetFramework Condition="x">net8.0</TargetFramework>')) == ["net8.0"]


def test_sem_declaracao_no_csproj_vale_o_directory_build_props():
    props = "<Project><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup></Project>"
    assert S.frameworks(csproj("<Nullable>enable</Nullable>"), [props]) == ["net8.0"]
    assert S.frameworks(csproj("<TargetFramework>net10.0</TargetFramework>"), [props]) == ["net10.0"]      # o do projeto vence


def test_variavel_e_trocada_quando_a_propriedade_esta_no_repositorio():
    props = "<Project><PropertyGroup><VersaoDaLoja>net7.0</VersaoDaLoja></PropertyGroup></Project>"
    assert S.frameworks(csproj("<TargetFramework>$(VersaoDaLoja)</TargetFramework>"), [props]) == ["net7.0"]
    assert S.frameworks(csproj("<Base>net9.0</Base><TargetFrameworks>$(Base);net10.0</TargetFrameworks>")) == ["net9.0", "net10.0"]


@pytest.mark.parametrize("corpo", [
    "<Nullable>enable</Nullable>",                                      # nao declara
    "<TargetFramework>$(DefinidaForaDoRepositorio)</TargetFramework>",   # variavel que nao se resolve
    "<TargetFramework></TargetFramework>",
    "<A>$(B)</A><B>$(A)</B><TargetFramework>$(A)</TargetFramework>",     # variavel em circulo
])
def test_o_que_nao_da_para_ler_devolve_none_em_vez_de_adivinhar(corpo):
    assert S.frameworks(csproj(corpo)) is None


# ------------------------------------------------------------------ o aviso
def test_versao_sem_suporte_vira_achado_com_a_data_e_as_versoes_que_tem_suporte():
    a = S.achado("Loja.Api", "src/Loja.Api/Loja.Api.csproj", "net7.0", HOJE)
    assert a.titulo == "Loja.Api: .NET 7 sem suporte desde 14/05/2024"
    assert (a.regra, a.categoria, a.severidade, a.arquivo) == ("dotnet-sem-suporte", "dependencias", Severidade.MEDIA, "src/Loja.Api/Loja.Api.csproj")
    assert a.detalhe == ("O projeto usa `net7.0`. Desde 14/05/2024 essa versão não recebe correção de segurança. "
                         "Versões com suporte hoje: .NET 11 (até 14/11/2028), .NET 10 (até 14/11/2028).")
    assert a.dados == {"projeto": "Loja.Api", "versao": "net7.0", "fimDoSuporte": "2024-05-14"}


def test_o_suporte_vale_ate_o_ultimo_dia_inclusive():
    assert S.achado("Loja.Api", "a.csproj", "net8.0", date(2026, 11, 10)) is None
    assert S.achado("Loja.Api", "a.csproj", "net8.0", date(2026, 11, 11)).titulo == "Loja.Api: .NET 8 sem suporte desde 10/11/2026"


def test_versao_com_suporte_ou_fora_da_tabela_nao_vira_achado():
    assert S.achado("Loja.Api", "a.csproj", "net10.0", HOJE) is None and S.achado("Loja.Api", "a.csproj", "net12.0", HOJE) is None


def test_sem_nenhuma_versao_viva_na_tabela_o_achado_diz_que_a_tabela_envelheceu():
    assert "A tabela do depsnitch não tem versão com suporte hoje" in S.achado("Loja.Api", "a.csproj", "net10.0", date(2030, 1, 1)).detalhe


# ------------------------------------------------------------------ conferir o clone
def _projeto(raiz, caminho: str, corpo: str):
    arquivo = raiz / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(csproj(corpo), encoding="utf-8")
    return arquivo


def test_confere_cada_projeto_do_clone(tmp_path):
    projetos = [
        _projeto(tmp_path, "src/Loja.Api/Loja.Api.csproj", "<TargetFramework>net7.0</TargetFramework>"),
        _projeto(tmp_path, "src/Loja.Dominio/Loja.Dominio.csproj", "<TargetFramework>net10.0</TargetFramework>"),
        _projeto(tmp_path, "src/Loja.Multi/Loja.Multi.csproj", "<TargetFrameworks>net6.0;net10.0;netstandard2.0</TargetFrameworks>"),
        _projeto(tmp_path, "src/Loja.Legado/Loja.Legado.csproj", "<TargetFramework>net48</TargetFramework>"),
        _projeto(tmp_path, "src/Loja.Futuro/Loja.Futuro.csproj", "<TargetFramework>net12.0</TargetFramework>"),
        _projeto(tmp_path, "src/Loja.Misterio/Loja.Misterio.csproj", "<TargetFramework>$(DeFora)</TargetFramework>"),
    ]
    avisos, ilegiveis, desconhecidas = S.conferir(tmp_path, projetos, HOJE)
    assert [a.titulo for a in avisos] == ["Loja.Api: .NET 7 sem suporte desde 14/05/2024", "Loja.Multi: .NET 6 sem suporte desde 12/11/2024"]
    assert avisos[0].arquivo == "src/Loja.Api/Loja.Api.csproj"
    assert ilegiveis == ["src/Loja.Misterio/Loja.Misterio.csproj"] and desconhecidas == ["net12.0"]


def test_o_directory_build_props_vale_da_pasta_do_projeto_ate_a_raiz_do_clone_e_o_mais_perto_vence(tmp_path):
    (tmp_path / "Directory.Build.props").write_text("<Project><PropertyGroup><TargetFramework>net7.0</TargetFramework></PropertyGroup></Project>", encoding="utf-8")
    perto = _projeto(tmp_path, "novo/Loja.Nova/Loja.Nova.csproj", "<Nullable>enable</Nullable>")
    (tmp_path / "novo" / "Directory.Build.props").write_text("<Project><PropertyGroup><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>", encoding="utf-8")
    longe = _projeto(tmp_path, "velho/Loja.Velha/Loja.Velha.csproj", "<Nullable>enable</Nullable>")
    avisos, ilegiveis, _ = S.conferir(tmp_path, [perto, longe], HOJE)
    assert [a.dados["projeto"] for a in avisos] == ["Loja.Velha"] and ilegiveis == []


def test_arquivo_com_bom_e_lido(tmp_path):
    p = tmp_path / "Loja.Api.csproj"
    p.write_bytes(b"\xef\xbb\xbf" + csproj("<TargetFramework>net5.0</TargetFramework>").encode("utf-8"))
    assert [a.titulo for a in S.conferir(tmp_path, [p], HOJE)[0]] == ["Loja.Api: .NET 5 sem suporte desde 10/05/2022"]


def test_a_observacao_so_existe_quando_faltou_conferir_algo():
    assert S.observacao([], []) == ""
    assert S.observacao(["a/A.csproj"], []) == ("Versão do .NET: não deu para ler em 1 projeto(s) (a/A.csproj); "
                                               "esses ficaram sem a conferência de suporte.")
    muitos = S.observacao([f"p{i}.csproj" for i in range(7)], ["net12.0"])
    assert "p4.csproj e mais 2)" in muitos and "não conhece: net12.0. A tabela foi conferida em 30/11/2026" in muitos


# ------------------------------------------------------------------ gate, ajuda e relatorio
def test_o_aviso_nao_decide_gate_nenhum():
    assert S.REGRA not in G.G1_REPROVA and S.REGRA not in G.G1_NAO_EXECUTOU


def test_o_aviso_tem_ajuda_propria_e_nao_a_de_pacote_vulneravel():
    achada = A.para("dependencias", S.REGRA, "depsnitch-suporte")
    assert achada is A.POR_REGRA[S.REGRA] and achada is not A.PACOTE_VULNERAVEL
    assert any("TargetFramework" in passo for passo in achada.como)


def test_no_relatorio_o_grupo_mostra_a_ajuda_e_a_linha_mostra_o_detalhe():
    a = S.achado("Loja.Api", "src/Loja.Api/Loja.Api.csproj", "net7.0", HOJE)
    html = R._grupo_html(S.REGRA, [a], "", "")
    assert "Loja.Api: .NET 7 sem suporte desde 14/05/2024" in html and "class='ajuda'" in html
    assert "Versões com suporte hoje: .NET 11 (até 14/11/2028)" in html and "class='corr'" not in html
