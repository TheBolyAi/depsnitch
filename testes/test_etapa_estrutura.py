"""Etapa `estrutura`: as provas de leitura e a leitura das saidas do dotnet, sem rodar processo.

O ultimo teste recompila a fixture e roda o extrator de verdade. Ele so roda a pedido, porque precisa do SDK:

    $env:DEPSNITCH_TESTE_DOTNET = "1"; .venv\\Scripts\\python -m pytest testes/test_etapa_estrutura.py
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

from depsnitch import etapa_estrutura as E
from depsnitch import nucleo
from depsnitch.arquitetura import analise
from depsnitch.nucleo import Estado, Saida

FIXTURE = Path(__file__).parent / "fixtures" / "arq"
ESTRUTURA = json.loads((FIXTURE / "estrutura.json").read_text(encoding="utf-8"))
RESUMO_CERTO = "depsnitch-estrutura: 3 assemblies, 23 tipos, 165 dependencias, 0 avisos\n"


def test_projetos_da_solution_independe_do_idioma():
    ingles = "Project(s)\n----------\nFx.Nucleo\\Fx.Nucleo.csproj\nFx.App\\Fx.App.csproj\n"
    portugues = "Projeto(s)\n----------\nFx.Nucleo\\Fx.Nucleo.csproj\nsrc\\Legado\\Legado.vbproj\n"
    assert E.projetos_da_solution(ingles) == ["Fx.Nucleo\\Fx.Nucleo.csproj", "Fx.App\\Fx.App.csproj"]
    assert E.projetos_da_solution(portugues) == ["Fx.Nucleo\\Fx.Nucleo.csproj", "src\\Legado\\Legado.vbproj"]
    assert E.projetos_da_solution("No projects found in the solution.") == []


def test_ler_propriedades_do_msbuild():
    saida = json.dumps({"Properties": {"TargetPath": "D:/x/Fx.dll", "IsTestProject": "true", "TargetFrameworks": ""}})
    assert E.ler_propriedades(saida) == {"TargetPath": "D:/x/Fx.dll", "IsTestProject": "true", "TargetFrameworks": ""}
    assert E.ler_propriedades("MSBUILD : error MSB1009: Project file does not exist.") == {}
    assert E.ler_propriedades("[]") == {}


def test_o_resumo_gravado_bate_com_a_estrutura_da_fixture():
    assert E.prova_do_extrator(0, RESUMO_CERTO, ESTRUTURA) == ""


@pytest.mark.parametrize("codigo, out, estrutura, esperado", [
    (3, "", None, "o extrator saiu com rc=3"),
    (0, RESUMO_CERTO, None, "sem prova de leitura: o extrator nao gravou um JSON no esquema esperado"),
    (0, RESUMO_CERTO, {"esquema": "outro/1", "assemblies": []}, "sem prova de leitura: o extrator nao gravou"),
    (0, RESUMO_CERTO, {"esquema": "depsnitch-estrutura/1", "assemblies": []}, "sem prova de leitura: 0 assembly(ies) e 0 tipo(s)"),
    (0, RESUMO_CERTO, {"esquema": "depsnitch-estrutura/1", "assemblies": [{"nome": "A", "tipos": []}]}, "sem prova de leitura: 1 assembly(ies) e 0 tipo(s)"),
    (0, "", ESTRUTURA, "sem prova de leitura: o extrator nao imprimiu a linha de resumo"),
    # arquivo velho no lugar do novo: o resumo desta corrida nao bate com o JSON que esta no disco
    (0, "depsnitch-estrutura: 2 assemblies, 99 tipos, 105 dependencias, 0 avisos", ESTRUTURA, "saida incoerente do extrator"),
])
def test_prova_do_extrator(codigo, out, estrutura, esperado):
    assert E.prova_do_extrator(codigo, out, estrutura).startswith(esperado)


def test_achados_trazem_o_resumo_e_um_por_ciclo_de_namespace():
    achados = E.achados_da_analise(analise.analisar(ESTRUTURA))
    assert [a.regra for a in achados] == ["estrutura-lida", "ciclo-de-namespace"]
    assert achados[0].titulo == "3 assembly(ies), 8 namespace(s), 23 tipo(s), 73 metodo(s)"
    assert "Fx.Nucleo.Ciclo.Ida, Fx.Nucleo.Ciclo.Volta" in achados[1].detalhe
    assert achados[1].severidade.value == "media"


def test_sem_solution_no_perfil_a_etapa_e_pulada(monkeypatch, tmp_path):
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    assert E.executar(tmp_path, {"dotnet": {}}, tmp_path / "saida").estado is Estado.PULADA
    assert E.executar(tmp_path, {"dotnet": {"solution": "Nao.Existe.sln"}}, tmp_path / "saida").estado is Estado.PULADA


def test_build_quebrado_falha_com_o_motivo_e_nao_chama_o_extrator(monkeypatch, tmp_path):
    (tmp_path / "Fx.sln").write_text("", encoding="utf-8")
    chamadas = []

    def fake(cmd, cwd=None, timeout=0):
        chamadas.append(cmd[:2])
        return Saida(1, f"{tmp_path}\\a.cs(1,1): error CS1002: ; expected [{tmp_path}\\Fx.csproj]", "", 1.0)
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(nucleo, "rodar", fake)
    r = E.executar(tmp_path, {"dotnet": {"solution": "Fx.sln"}}, tmp_path / "saida")
    assert r.estado is Estado.FALHOU and r.mensagem == "build falhou (rc=1): a.cs(1,1): error CS1002: ; expected"
    assert chamadas == [["dotnet", "build"]]


@pytest.mark.skipif(os.environ.get("DEPSNITCH_TESTE_DOTNET") != "1", reason="precisa do SDK do .NET; rode com DEPSNITCH_TESTE_DOTNET=1")
def test_extrator_de_verdade_reproduz_a_estrutura_gravada():
    """Recompila a fixture numa pasta nova e compara, byte a byte, com o que esta gravado no repositorio."""
    from .gravar_estrutura import extrair

    trabalho = Path(tempfile.mkdtemp(prefix="depsnitch-arq-"))
    try:
        novo = extrair(trabalho)          # ja falha se duas corridas seguidas derem arquivos diferentes
    finally:
        nucleo.apagar_arvore(trabalho)
    gravado = (FIXTURE / "estrutura.json").read_bytes().replace(b"\r\n", b"\n")
    assert novo == gravado, "a estrutura da fixture mudou: rode python -m testes.gravar_estrutura e explique no commit"


# ------------------------------------------------------------------ limiares no perfil (AB#10892, ADR-0018)
def test_limiar_invalido_no_perfil_falha_antes_do_build(monkeypatch, tmp_path):
    (tmp_path / "P.sln").write_text("", encoding="utf-8")
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)

    def nao_pode_rodar(*args, **kwargs):
        raise AssertionError("o build nao pode comecar com o perfil invalido")
    monkeypatch.setattr(nucleo, "rodar", nao_pode_rodar)

    perfil = {"dotnet": {"solution": "P.sln"}, "arquitetura": {"limiares": {"complexidade": 10}}}
    r = E.executar(tmp_path, perfil, tmp_path / "saida")
    assert r.estado is Estado.FALHOU
    assert r.mensagem.startswith("perfil invalido: limiares desconhecidos em arquitetura.limiares: complexidade")


# ------------------------------------------------------------------ camadas no perfil (AB#10904, ADR-0019)
def test_camada_com_formato_errado_no_perfil_falha_antes_do_build(monkeypatch, tmp_path):
    (tmp_path / "P.sln").write_text("", encoding="utf-8")
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)

    def nao_pode_rodar(*args, **kwargs):
        raise AssertionError("o build nao pode comecar com o perfil invalido")
    monkeypatch.setattr(nucleo, "rodar", nao_pode_rodar)

    perfil = {"dotnet": {"solution": "P.sln"}, "arquitetura": {"camadas": {"dominio": {"assemblies": ["Loja.*"]}}}}
    r = E.executar(tmp_path, perfil, tmp_path / "saida")
    assert r.estado is Estado.FALHOU and "Assembly e pelo nome exato" in r.mensagem


# ------------------------------------------------------------------ dependencia proibida (AB#10905, ADR-0020)
def test_regra_quebrada_vira_achado_e_regra_cumprida_nao():
    camadas = {"dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]},
               "servicos": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]}}
    doc = analise.analisar(ESTRUTURA, camadas=camadas, proibido=[("servicos", "dominio"), ("dominio", "servicos")])
    achados = [a for a in E.achados_da_analise(doc) if a.regra == "dependencia-proibida"]
    assert len(achados) == 1 and achados[0].severidade.value == "media"
    n = doc["regrasDeCamada"][0]["violacoes"]
    assert achados[0].titulo == f"Dependencia proibida: a camada servicos usa a camada dominio em {n} ligacao(oes)"
    assert doc["regrasDeCamada"][0]["ligacoes"][0]["de"] in achados[0].detalhe
    assert [a.regra for a in E.achados_da_analise(analise.analisar(ESTRUTURA))] == ["estrutura-lida", "ciclo-de-namespace"]


# ------------------------------------------------------------------ excecao a uma regra (AB#10906, ADR-0021)
def test_regra_com_todas_as_ligacoes_em_excecao_nao_vira_achado():
    camadas = {"dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]},
               "servicos": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]}}
    sem = analise.analisar(ESTRUTURA, camadas=camadas, proibido=[("servicos", "dominio")])
    origens = sorted({l["de"] for l in sem["regrasDeCamada"][0]["ligacoes"]})
    exceto = [{"tipo": o, "motivo": "teste"} for o in origens]
    doc = analise.analisar(ESTRUTURA, camadas=camadas, proibido=[{"de": "servicos", "para": "dominio", "exceto": exceto}])
    assert doc["regrasDeCamada"][0]["violacoes"] == 0 and doc["regrasDeCamada"][0]["ligacoesEmExcecao"] > 0
    assert not [a for a in E.achados_da_analise(doc) if a.regra == "dependencia-proibida"]


# ------------------------------------------------------------------ dotnet.solution com arquivo de projeto (AB#10974)
def test_solution_que_e_um_arquivo_de_projeto_e_lida_como_um_projeto_so_sem_chamar_o_dotnet_sln(monkeypatch, tmp_path):
    projeto = tmp_path / "src" / "Loja" / "Loja.csproj"
    projeto.parent.mkdir(parents=True)
    projeto.write_text("<Project />", encoding="utf-8")
    dll = tmp_path / "Loja.dll"
    dll.write_bytes(b"x")
    rodados = []

    def fake(cmd, cwd=None, timeout=0):
        rodados.append(cmd[:3])
        assert cmd[:2] != ["dotnet", "sln"], "arquivo de projeto nao passa pelo dotnet sln"
        return Saida(0, "", "", 0.1)
    monkeypatch.setattr(E.nucleo, "rodar", fake)
    monkeypatch.setattr(E, "prova_roslyn", lambda codigo, out, alvo: "")          # o build "passou": o que se testa vem depois
    vistos = []
    monkeypatch.setattr(E, "_propriedades_do_projeto", lambda caminho, alvo: (vistos.append(caminho) or {"TargetPath": str(dll)}, 0.0))
    monkeypatch.setattr(E, "compilar_extrator", lambda: (None, "parei aqui de proposito", 0.0))
    r = E.ler_produto(tmp_path, {"dotnet": {"solution": "src/Loja/Loja.csproj"}}, tmp_path / "estrutura.json")
    assert vistos == [projeto.resolve()] and r.projetos == 1 and "parei aqui de proposito" in r.motivo


def test_so_arquivo_de_projeto_do_dotnet_conta_como_projeto():
    assert E.e_arquivo_de_projeto(Path("a/Loja.csproj")) and E.e_arquivo_de_projeto(Path("Loja.FSPROJ"))
    assert not E.e_arquivo_de_projeto(Path("Loja.sln")) and not E.e_arquivo_de_projeto(Path("Loja.slnx"))
