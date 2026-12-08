"""Projeto de teste no executor novo do .NET, o Microsoft.Testing.Platform (AB#10934, ADR-0043)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import ferramentas as F

NOVO = '{ "test": { "runner": "Microsoft.Testing.Platform" } }'
XUNIT_V3 = '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup><PackageReference Include="xunit.v3" Version="4.0.2" /></ItemGroup></Project>'
MSTEST = '<Project Sdk="MSTest.Sdk/3.6.0"><ItemGroup><PackageReference Include="MSTest" /></ItemGroup></Project>'
# o TRX minimo que o depsnitch aceita como prova: os contadores
TRX = ('<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"><ResultSummary outcome="Completed">'
       '<Counters total="3" executed="3" passed="3" failed="0" /></ResultSummary></TestRun>')


def projeto(raiz: Path, caminho: str, csproj: str = XUNIT_V3) -> Path:
    pasta = raiz / caminho
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{pasta.name}.csproj").write_text(csproj, encoding="utf-8")
    return pasta


def saida(codigo=0, out="", err="", expirou=False):
    return SimpleNamespace(codigo=codigo, out=out, err=err, expirou=expirou, duracao_s=1.5)


# ------------------------------------------------------------------ qual executor o projeto usa
def test_sem_global_json_o_projeto_usa_o_executor_antigo(tmp_path):
    assert F.pasta_do_executor_novo(tmp_path, projeto(tmp_path, "tests/Loja.Testes")) is None


def test_global_json_do_modulo_pede_o_executor_novo_e_o_comando_roda_da_pasta_dele(tmp_path):
    p = projeto(tmp_path, "pedidos/tests/Loja.Pedidos.Testes")
    (tmp_path / "pedidos" / "global.json").write_text(NOVO, encoding="utf-8")
    assert F.pasta_do_executor_novo(tmp_path, p) == tmp_path / "pedidos"
    assert F.pasta_do_executor_novo(tmp_path, p / "Loja.Pedidos.Testes.csproj") == tmp_path / "pedidos"      # pasta ou arquivo
    assert F.pasta_do_executor_novo(tmp_path, projeto(tmp_path, "estoque/tests/Loja.Estoque.Testes")) is None  # outro modulo, sem global.json


def test_so_o_global_json_mais_perto_vale_como_no_sdk(tmp_path):
    (tmp_path / "global.json").write_text(NOVO, encoding="utf-8")
    perto = projeto(tmp_path, "legado/tests/Loja.Legado.Testes")
    (tmp_path / "legado" / "global.json").write_text('{ "sdk": { "version": "10.0.100" } }', encoding="utf-8")
    assert F.pasta_do_executor_novo(tmp_path, perto) is None                       # o de perto nao pede o novo
    assert F.pasta_do_executor_novo(tmp_path, projeto(tmp_path, "tests/Loja.Testes")) == tmp_path      # o da raiz vale para os outros


def test_global_json_fora_do_clone_nao_e_lido(tmp_path):
    (tmp_path / "global.json").write_text(NOVO, encoding="utf-8")
    alvo = tmp_path / "alvo"
    assert F.pasta_do_executor_novo(alvo, projeto(alvo, "tests/Loja.Testes")) is None


@pytest.mark.parametrize("conteudo", ["", "isto não é json", "[]", '{"test": "texto"}', '{"test": {"runner": "VSTest"}}', '{"test": {}}'])
def test_global_json_ilegivel_ou_com_outro_executor_e_o_antigo(tmp_path, conteudo):
    p = projeto(tmp_path, "tests/Loja.Testes")
    (tmp_path / "global.json").write_text(conteudo, encoding="utf-8")
    assert F.pasta_do_executor_novo(tmp_path, p) is None


# ------------------------------------------------------------------ a opcao de TRX
def test_projeto_xunit_v3_comeca_pela_opcao_do_xunit_e_os_outros_pela_da_extensao(tmp_path):
    assert F.opcoes_de_trx(projeto(tmp_path, "a/Loja.Testes")) == [F.TRX_DO_XUNIT, F.TRX_DA_EXTENSAO]
    assert F.opcoes_de_trx(projeto(tmp_path, "b/Loja.Testes", MSTEST)) == [F.TRX_DA_EXTENSAO, F.TRX_DO_XUNIT]
    assert F.opcoes_de_trx(projeto(tmp_path, "c/Loja.Testes", XUNIT_V3.replace("xunit.v3", "xunit.v3.core"))) == [F.TRX_DO_XUNIT, F.TRX_DA_EXTENSAO]
    assert F.opcoes_de_trx(projeto(tmp_path, "d/Loja.Testes", XUNIT_V3.replace("xunit.v3", "xunit"))) == [F.TRX_DA_EXTENSAO, F.TRX_DO_XUNIT]      # xUnit v2
    assert F.opcoes_de_trx(tmp_path / "nao-existe") == [F.TRX_DA_EXTENSAO, F.TRX_DO_XUNIT]


def test_o_comando_do_executor_novo(tmp_path):
    cmd = F.comando_do_executor_novo(tmp_path / "p", tmp_path / "trx", "depsnitch-0.trx", F.TRX_DO_XUNIT)
    assert cmd == ["dotnet", "test", "--project", str(tmp_path / "p"), "--results-directory", str(tmp_path / "trx"), "--no-progress",
                   "--report-xunit-trx", "--report-xunit-trx-filename", "depsnitch-0.trx"]
    assert "--logger" not in cmd                                              # a opcao do executor antigo, que o novo recusa


# ------------------------------------------------------------------ rodar
def _maquina(monkeypatch, responde):
    rodados = []

    def rodar(cmd, cwd=None, timeout=0):
        rodados.append((cmd, cwd))
        return responde(cmd)

    monkeypatch.setattr(F, "rodar", rodar)
    return rodados


def test_roda_da_pasta_do_global_json_e_para_na_primeira_opcao_que_grava_o_trx(tmp_path, monkeypatch):
    p, trx_dir = projeto(tmp_path, "pedidos/tests/Loja.Testes"), tmp_path / "trx"
    trx_dir.mkdir()

    def responde(cmd):
        (trx_dir / "depsnitch-0.trx").write_text(TRX, encoding="utf-8")
        return saida(0)

    rodados = _maquina(monkeypatch, responde)
    t, gasto = F.rodar_no_executor_novo(p, tmp_path / "pedidos", trx_dir, "depsnitch-0.trx")
    assert len(rodados) == 1 and rodados[0][1] == tmp_path / "pedidos" and "--report-xunit-trx" in rodados[0][0]
    assert t.codigo == 0 and gasto == 1.5


def test_opcao_que_o_projeto_nao_conhece_faz_tentar_a_outra_uma_vez(tmp_path, monkeypatch):
    p, trx_dir = projeto(tmp_path, "tests/Loja.Testes", MSTEST.replace("MSTest", "Outro")), tmp_path / "trx"
    trx_dir.mkdir()

    def responde(cmd):
        if "--report-trx" in cmd:
            return saida(F.CODIGO_DE_OPCAO_INVALIDA, "Exit code: 5")
        (trx_dir / "depsnitch-0.trx").write_text(TRX, encoding="utf-8")
        return saida(0)

    rodados = _maquina(monkeypatch, responde)
    t, gasto = F.rodar_no_executor_novo(p, tmp_path, trx_dir, "depsnitch-0.trx")
    assert [c[0][7] for c in rodados] == ["--report-trx", "--report-xunit-trx"] and t.codigo == 0 and gasto == 3.0


def test_teste_vermelho_nao_e_confundido_com_opcao_invalida_e_nao_roda_duas_vezes(tmp_path, monkeypatch):
    """Codigo diferente de 5 e resposta de verdade (teste falhou, build quebrou): nao ha por que tentar outra opcao."""
    p, trx_dir = projeto(tmp_path, "tests/Loja.Testes"), tmp_path / "trx"
    trx_dir.mkdir()
    rodados = _maquina(monkeypatch, lambda cmd: saida(2, "Test run summary: Failed!"))
    t, _ = F.rodar_no_executor_novo(p, tmp_path, trx_dir, "depsnitch-0.trx")
    assert len(rodados) == 1 and t.codigo == 2


def test_sem_nenhuma_opcao_que_grave_o_trx_ha_duas_tentativas_e_nao_mais(tmp_path, monkeypatch):
    p, trx_dir = projeto(tmp_path, "tests/Loja.Testes"), tmp_path / "trx"
    trx_dir.mkdir()
    rodados = _maquina(monkeypatch, lambda cmd: saida(F.CODIGO_DE_OPCAO_INVALIDA, "Exit code: 5"))
    t, _ = F.rodar_no_executor_novo(p, tmp_path, trx_dir, "depsnitch-0.trx")
    assert len(rodados) == 2 and t.codigo == 5 and not (trx_dir / "depsnitch-0.trx").exists()


def test_tempo_esgotado_nao_tenta_de_novo(tmp_path, monkeypatch):
    p, trx_dir = projeto(tmp_path, "tests/Loja.Testes"), tmp_path / "trx"
    trx_dir.mkdir()
    rodados = _maquina(monkeypatch, lambda cmd: saida(F.CODIGO_DE_OPCAO_INVALIDA, expirou=True))
    F.rodar_no_executor_novo(p, tmp_path, trx_dir, "depsnitch-0.trx")
    assert len(rodados) == 1


# ------------------------------------------------------------------ o achado
def test_com_o_trx_o_projeto_do_executor_novo_da_o_mesmo_achado_que_o_do_antigo(tmp_path):
    trx = tmp_path / "depsnitch-0.trx"
    trx.write_text(TRX, encoding="utf-8")
    a = F._achado_teste("tests/Loja.Testes", saida(0), trx)
    assert (a.regra, a.titulo, a.detalhe) == ("teste-verde", "tests/Loja.Testes: verde", "3/3 passaram, 0 falharam, 3 executados (TRX)")


def test_a_mensagem_de_quem_nao_gravou_trx_diz_o_que_falta():
    assert "Microsoft.Testing.Platform" in F.SEM_TRX_NO_EXECUTOR_NOVO and "Microsoft.Testing.Extensions.TrxReport" in F.SEM_TRX_NO_EXECUTOR_NOVO
    fonte = Path(F.__file__).read_text(encoding="utf-8")
    assert 'achado.detalhe = (SEM_TRX_NO_EXECUTOR_NOVO + " " + achado.detalhe)' in fonte


def test_o_projeto_do_executor_antigo_continua_com_o_comando_de_sempre():
    """A linha do VSTest nao mudou: e ela que as gravacoes dos golden conhecem."""
    fonte = Path(F.__file__).read_text(encoding="utf-8")
    assert 't = rodar(["dotnet", "test", str(caminho), "--nologo", "--logger", f"trx;LogFileName={nome_trx}",' in fonte


# ------------------------------------------------------------------ AB#10976: teste que nao termina
SAIDA_ABORTADA = """form.Voice.Tests.dll (net10.0|x64) failed (17m 48s 631ms)
Exit code: 1

Test run summary: Failed!
  error: 1

  total: 110
  failed: 0
  succeeded: 110
  skipped: 0
  duration: 17m 49s 028ms
Test run completed with non-success exit code: 1 (see: https://aka.ms/testingplatform/exitcodes)
"""


def test_o_resumo_do_executor_que_abortou_diz_quantos_testes_nao_terminaram():
    from depsnitch import ferramentas as Fe
    assert Fe.testes_que_nao_terminaram(SAIDA_ABORTADA) == {"total": 110, "passaram": 110, "falharam": 0, "erro": 1, "duracao": "17m 49s 028ms"}
    assert Fe.testes_que_nao_terminaram(SAIDA_ABORTADA.replace("error: 1", "error: 0")) is None
    assert Fe.testes_que_nao_terminaram("Build succeeded.") is None and Fe.testes_que_nao_terminaram("") is None

