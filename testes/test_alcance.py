"""Quanto cada etapa leu, e quanto devia ler (AB#10928, ADR-0038)."""
from __future__ import annotations

from pathlib import Path

import pytest

from depsnitch import alcance as A
from depsnitch import envelope as E
from depsnitch import ferramentas as F
from depsnitch import relatorio as R
from depsnitch.nucleo import Alcance, Estado, Resultado

from .test_envelope import CLONE, VEREDITO, _corrida

SLN = '''
Microsoft Visual Studio Solution File, Format Version 12.00
Project("{9A19103F-16F7-4668-BE54-9A1E7A4F7556}") = "Loja.Api", "src\\Loja.Api\\Loja.Api.csproj", "{30D8984A-BB1A-4D07-9D70-6C8ED532CD99}"
EndProject
Project("{2150E333-8FDC-42A3-9474-1A3956D46DE8}") = "Solution Items", "Solution Items", "{5FD74979-9E5F-4719-B2B5-D6C1FA9F1981}"
EndProject
Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "Dominio", "src\\Loja.Dominio\\Loja.Dominio.csproj", "{F76FA236-47FE-4246-A34A-C2277AB86080}"
EndProject
Project("{F2A71F9B-5D33-465A-A702-920D77279786}") = "Loja.Regras", "src\\Loja.Regras\\Loja.Regras.fsproj", "{1D0792A4-243A-4C09-AF94-260BBCF4FB63}"
EndProject
'''
SLNX = '''<Solution>
  <Folder Name="/src/">
    <Project Path="src/Loja.Api/Loja.Api.csproj" />
    <Project Path="src/Loja.Dominio/Loja.Dominio.csproj" Id="abc" />
  </Folder>
  <Project Path="tests/Loja.Testes/Loja.Testes.csproj" />
</Solution>'''


# ------------------------------------------------------------------ o que a etapa devia ler
def test_le_os_projetos_de_um_sln_pelo_nome_do_arquivo_do_projeto_e_pula_pasta_de_solucao():
    """O nome que vale e o do arquivo (`Loja.Dominio`), nao o rotulo da solution (`Dominio`): e o que o build e o dotnet list citam."""
    assert A.projetos_no_texto(SLN, "Loja.sln") == ["Loja.Api", "Loja.Dominio", "Loja.Regras"]


def test_le_os_projetos_de_um_slnx():
    assert A.projetos_no_texto(SLNX, "Loja.slnx") == ["Loja.Api", "Loja.Dominio", "Loja.Testes"]


@pytest.mark.parametrize("texto, nome", [("", "Loja.sln"), ("isto não é uma solution", "Loja.sln"), ("<Solution />", "Loja.slnx"), (None, "Loja.sln")])
def test_solution_sem_projeto_ou_ilegivel_devolve_none_em_vez_de_zero(texto, nome):
    assert A.projetos_no_texto(texto, nome) is None


def test_projetos_da_solution_le_o_arquivo_e_aceita_um_csproj_no_lugar(tmp_path):
    (tmp_path / "Loja.sln").write_bytes(b"\xef\xbb\xbf" + SLN.encode("utf-8"))
    assert A.projetos_da_solution(tmp_path / "Loja.sln") == ["Loja.Api", "Loja.Dominio", "Loja.Regras"]
    assert A.projetos_da_solution(tmp_path / "src" / "Loja.Api" / "Loja.Api.csproj") == ["Loja.Api"]      # nem precisa existir
    assert A.projetos_da_solution(tmp_path / "nao-existe.sln") is None


def test_le_do_build_os_projetos_que_compilaram_sem_repetir_o_de_dois_alvos():
    saida = ("  Determinando os projetos a serem restaurados...\n"
             "  Loja.Dominio -> C:\\tmp\\alvo\\src\\Loja.Dominio\\bin\\Debug\\net10.0\\Loja.Dominio.dll\n"
             "  Loja.Dominio -> C:\\tmp\\alvo\\src\\Loja.Dominio\\bin\\Debug\\net8.0\\Loja.Dominio.dll\n"
             "  Loja.Api -> /tmp/alvo/src/Loja.Api/bin/Debug/net10.0/Loja.Api.dll\n"
             "  Loja.Console -> C:\\tmp\\alvo\\bin\\Loja.Console.exe\n"
             "Compilação com êxito.\n    0 Erro(s)\n")
    assert A.projetos_compilados(saida) == ["Loja.Dominio", "Loja.Api", "Loja.Console"]
    assert A.projetos_compilados("") == [] and A.projetos_compilados(None) == []


# ------------------------------------------------------------------ a conta e as frases
def test_leu_tudo_nao_ha_lacuna():
    a = A.de_projetos(["Loja.Api", "Loja.Dominio"], ["Loja.Api", "Loja.Dominio"])
    assert (a.unidade, a.analisados, a.elegiveis) == ("projetos", 2, 2)
    assert A.lacunas(a) == [] and A.frase(a) == "leu 2 de 2 projetos"


def test_projeto_que_devia_ter_sido_lido_e_nao_foi_vira_lacuna_com_nome():
    a = A.de_projetos(["loja.api"], ["Loja.Api", "Loja.Dominio", "Loja.Regras"])      # o nome nao diferencia maiuscula
    assert A.lacunas(a) == ["o projeto Loja.Dominio devia ter sido lido e não foi", "o projeto Loja.Regras devia ter sido lido e não foi"]
    assert A.frase(a) == "leu 1 de 3 projetos"


def test_sem_saber_o_que_era_esperado_nao_ha_denominador_nem_lacuna():
    a = A.de_projetos(["Loja.Api"], None)
    assert (a.analisados, a.elegiveis) == (1, None) and A.lacunas(a) == [] and A.frase(a) == "leu 1 projetos"


def test_projeto_lido_que_nao_estava_na_lista_nao_e_lacuna():
    """O build compila projeto referenciado de fora da solution: ler a mais nao e defeito."""
    assert A.lacunas(A.de_projetos(["Loja.Api", "Loja.DeFora"], ["Loja.Api"])) == []


def test_projeto_de_teste_que_nao_executou_tem_a_frase_dele():
    a = Alcance("projetos de teste", 1, 2, ("tests/Loja.Testes",), ("tests/Loja.Testes", "tests/Loja.Integracao"))
    assert A.lacunas(a) == ["o projeto de teste tests/Loja.Integracao não executou nenhum teste"]


def test_sem_nomes_a_lacuna_e_a_diferenca_dos_numeros():
    assert A.lacunas(Alcance("assemblies", 5, 6)) == ["1 de 6 assemblies não foram lidos"]
    assert A.lacunas(Alcance("assemblies", 6, 6)) == [] and A.lacunas(Alcance("assemblies", 7, 6)) == []


def test_numero_que_a_ferramenta_nao_da_fica_vazio_e_nao_vira_lacuna():
    so_lidos = Alcance("commits", 283)
    assert A.lacunas(so_lidos) == [] and A.frase(so_lidos) == "leu 283 commits"
    assert A.lacunas(None) == [] and A.frase(None) == "" and A.frase(Alcance("commits")) == ""


def test_a_frase_diz_o_que_foi_lido_so_em_parte():
    assert A.frase(Alcance("arquivos", 40, falhas_parse=3)) == "leu 40 arquivos, 3 só em parte"
    assert A.frase(Alcance("arquivos", 40, falhas_parse=0)) == "leu 40 arquivos"


# ------------------------------------------------------------------ a unidade e a mesma do envelope
@pytest.mark.parametrize("etapa, unidade", [
    ("segredos", "commits"), ("dependencias", "arquivos de dependencia"), ("dependencias-dotnet", "projetos"), ("sast", "arquivos"),
    ("sast-dotnet", "projetos"), ("testes", "projetos de teste"), ("sbom", "componentes"), ("estrutura", "assemblies"),
])
def test_a_unidade_que_as_etapas_usam_e_a_do_descritor_do_envelope(etapa, unidade):
    """As etapas escrevem a unidade no `Alcance`; o envelope usa a do descritor. Se divergirem, o relatorio e o JSON discordam."""
    assert E.DESCRITORES[etapa].unidade == unidade
    fonte = (Path(F.__file__).parent / ("etapa_estrutura.py" if etapa == "estrutura" else "ferramentas.py")).read_text(encoding="utf-8")
    alc = (Path(A.__file__)).read_text(encoding="utf-8")
    assert f'Alcance("{unidade}"' in fonte or f'Alcance("{unidade}"' in alc


# ------------------------------------------------------------------ no envelope
def _etapas(*pares):
    return [(etapa, Resultado(ferramenta, categoria, estado, 1.0, "nota", alcance=alc)) for etapa, ferramenta, categoria, estado, alc in pares]


COM_LACUNA = A.de_projetos(["Loja.Api"], ["Loja.Api", "Loja.Dominio"])


def test_o_envelope_traz_os_numeros_e_a_lacuna_e_continua_valido_no_schema():
    env = E.montar(_corrida(), _etapas(
        ("segredos", "gitleaks", "segredos", Estado.OK, Alcance("commits", 283)),
        ("dependencias-dotnet", "dotnet-vulnerable", "dependencias", Estado.OK, COM_LACUNA),
        ("sast", "semgrep", "sast", Estado.OK, Alcance("arquivos", 40, falhas_parse=3)),
        ("sbom", "cyclonedx-dotnet", "sbom", Estado.OK, None)), VEREDITO, [])
    assert E.validar(env) == []
    por_id = {e["id"]: e["alcance"] for e in env["etapas"]}
    assert (por_id["segredos"]["elegiveis"], por_id["segredos"]["analisados"]) == (None, 283) and "lacunas" not in por_id["segredos"]
    assert por_id["dependencias-dotnet"] == {"unidade": "projetos", "elegiveis": 2, "analisados": 1,
                                             "naoCobre": list(E.DESCRITORES["dependencias-dotnet"].nao_cobre),
                                             "lacunas": ["o projeto Loja.Dominio devia ter sido lido e não foi"]}
    assert por_id["sast"]["falhasParse"] == 3
    assert (por_id["sbom"]["elegiveis"], por_id["sbom"]["analisados"]) == (None, None)        # etapa que nao disse: null, nunca zero
    assert env["resumo"]["lacunasDeAlcance"] == [{"etapa": "dependencias-dotnet", "texto": "o projeto Loja.Dominio devia ter sido lido e não foi"}]


def test_a_lacuna_nao_muda_o_estado_da_etapa_nem_o_resumo_de_etapas(tmp_path):
    """Decisao de 01/12/2026: a lacuna aparece; nao reprova e nao torna a corrida incompleta."""
    sem = E.montar(_corrida(), _etapas(("dependencias-dotnet", "dotnet-vulnerable", "dependencias", Estado.OK, A.de_projetos(["a", "b"], ["a", "b"]))), VEREDITO, [])
    com = E.montar(_corrida(), _etapas(("dependencias-dotnet", "dotnet-vulnerable", "dependencias", Estado.OK, COM_LACUNA)), VEREDITO, [])
    assert com["etapas"][0]["estado"] == sem["etapas"][0]["estado"] == "ok"
    for campo in ("completo", "etapasOk", "etapasIncompletas"):
        assert com["resumo"][campo] == sem["resumo"][campo]
    assert com["politica"] == sem["politica"]


def test_etapa_que_nao_executou_nao_tem_alcance_mesmo_que_a_etapa_o_tenha_calculado():
    env = E.montar(_corrida(), _etapas(("testes", "dotnet-test", "testes", Estado.FALHOU, Alcance("projetos de teste", 0, 2, (), ("a", "b")))), VEREDITO, [])
    assert env["etapas"][0]["alcance"] is None and env["resumo"]["lacunasDeAlcance"] == [] and E.validar(env) == []


def test_o_texto_da_lacuna_passa_pelo_limpador():
    # o caminho na forma do sistema em que a corrida roda (no Windows, com barra invertida; no Linux, com barra)
    sujo = Alcance("projetos de teste", 0, 1, (), (str(CLONE / "tests" / "Loja.Testes"),))
    env = E.montar(_corrida(), _etapas(("testes", "dotnet-test", "testes", Estado.OK, sujo)), VEREDITO, [])
    texto = env["etapas"][0]["alcance"]["lacunas"][0]
    assert "fulano" not in texto and "AppData" not in texto and E.validar(env) == []
    assert texto.startswith("o projeto de teste " + str(Path("tests") / "Loja.Testes"))


# ------------------------------------------------------------------ no relatorio
def test_a_secao_da_ferramenta_diz_quanto_ela_leu():
    html = R._secao_ferramenta(Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=A.de_projetos(["a", "b"], ["a", "b"])), "", "")
    assert "<p class='ferr-alc'><b>Alcance:</b> leu 2 de 2 projetos.</p>" in html and "com lacuna" not in html and "ferr-lac" not in html


def test_com_lacuna_a_secao_marca_e_lista_o_que_ficou_de_fora():
    html = R._secao_ferramenta(Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=COM_LACUNA), "", "")
    assert "leu 1 de 2 projetos. <span class='selo e-aviso'>com lacuna</span>" in html
    assert "<ul class='ferr-lac'><li>o projeto Loja.Dominio devia ter sido lido e não foi</li></ul>" in html


def test_sem_alcance_ou_sem_ter_executado_a_secao_nao_ganha_a_linha():
    assert "ferr-alc" not in R._secao_ferramenta(Resultado("roslyn", "sast", Estado.OK, 1.0), "", "")
    assert "ferr-alc" not in R._secao_ferramenta(Resultado("roslyn", "sast", Estado.FALHOU, 1.0, "build falhou", alcance=COM_LACUNA), "", "")


def test_a_faixa_de_lacunas_vem_antes_dos_numeros_e_so_existe_quando_ha_lacuna(tmp_path):
    limpa = [Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=A.de_projetos(["a"], ["a"]))]
    assert R._lacunas_html(limpa) == ""
    faixa = R._lacunas_html([Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=COM_LACUNA),
                             Resultado("dotnet-test", "testes", Estado.FALHOU, 1.0, alcance=COM_LACUNA)])      # a que falhou ja esta na outra faixa
    assert faixa.count("<li>") == 1 and "<b>Leitura com lacuna.</b>" in faixa and "<li><b>roslyn:</b> o projeto Loja.Dominio" in faixa
    destino = R.gerar("loja", "main", "0" * 40, [Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=COM_LACUNA)], tmp_path / "r.html", 1.0)
    pagina = destino.read_text(encoding="utf-8")
    assert pagina.index("Leitura com lacuna.") < pagina.index("class='painel'")


def test_o_que_vem_da_ferramenta_e_escapado():
    html = R._secao_ferramenta(Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=A.de_projetos([], ["<script>x</script>"])), "", "")
    assert "<script>x" not in html and "&lt;script&gt;x&lt;/script&gt;" in html


# ------------------------------------------------------------------ as etapas preenchem
def test_a_etapa_de_testes_conta_quem_executou_entre_os_projetos_de_teste():
    """Verde e vermelho executaram; "nao executou" e "zero testes" nao."""
    from depsnitch.nucleo import Achado, Severidade

    achados = [Achado("dotnet-test", "testes", Severidade.INFO, "a: verde", arquivo="tests/A", regra="teste-verde"),
               Achado("dotnet-test", "testes", Severidade.CRITICA, "b: VERMELHO", arquivo="tests/B", regra="teste-vermelho"),
               Achado("dotnet-test", "testes", Severidade.MEDIA, "c: 0 testes", arquivo="tests/C", regra="zero-testes")]
    executaram = [a.arquivo for a in achados if a.regra in ("teste-verde", "teste-vermelho")]
    a = Alcance("projetos de teste", len(executaram), 3, tuple(executaram), ("tests/A", "tests/B", "tests/C"))
    assert A.frase(a) == "leu 2 de 3 projetos de teste" and A.lacunas(a) == ["o projeto de teste tests/C não executou nenhum teste"]
    fonte = Path(F.__file__).read_text(encoding="utf-8")
    assert 'if a.regra in ("teste-verde", "teste-vermelho")]' in fonte      # a etapa usa a mesma regra
