"""`depsnitch relatorio <pasta>`: refaz o relatorio de uma corrida guardada (AB#10933, ADR-0042)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import __main__ as M
from depsnitch import correcao as C
from depsnitch import envelope as E
from depsnitch import relatorio_do_envelope as RE
from depsnitch.nucleo import Estado, Resultado

from .test_correcao import achado, aviso, osv
from .test_envelope import VEREDITO, _corrida, _resultados
from .test_relatorio_arquitetura import DOC


def _sem_hora(texto: str) -> str:
    return re.sub(r"gerado em [^<·]+", "", texto)


def _envelope() -> dict:
    a = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc", csproj="src/Loja.Api/Loja.Api.csproj")
    C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]))))
    etapas = [*_resultados()[:2], ("dependencias-dotnet", Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 2.0, "1 projeto", [a])),
              ("estrutura", Resultado("depsnitch-estrutura", "arquitetura", Estado.OK, 3.0, "3 de 3 projeto(s) lido(s)"))]
    return E.montar(_corrida(), etapas, VEREDITO, [("depsnitch", "0" * 40)])


def _pasta(tmp_path: Path, env: dict | None = None, arquitetura=DOC) -> Path:
    pasta = tmp_path / "pedidos-20261126-101500"
    pasta.mkdir()
    (pasta / "envelope.json").write_text(json.dumps(env or _envelope(), ensure_ascii=False, indent=2), encoding="utf-8")
    if arquitetura is not None:
        (pasta / "arquitetura.json").write_text(json.dumps(arquitetura, ensure_ascii=False), encoding="utf-8")
    return pasta


def _rodar(pasta: Path, saida: Path | None = None) -> int:
    return M.cmd_relatorio(SimpleNamespace(pasta=str(pasta), saida=str(saida) if saida else None))


# ------------------------------------------------------------------ o caminho feliz
def test_refaz_o_relatorio_dentro_da_pasta_da_corrida_e_diz_onde(tmp_path, capsys):
    pasta = _pasta(tmp_path)
    assert _rodar(pasta) == 0
    destino = pasta / "relatorio.html"
    saida = capsys.readouterr().out
    assert destino.is_file() and f"[depsnitch] relatorio: {destino}" in saida
    assert "corrida  : pedidos-20261126-101500 · commit 0123456789ab · formato 1.4.0" in saida
    assert "veredito da corrida: modo relatorio, sem gates: leitura completa (codigo 0)" in saida


def test_o_relatorio_refeito_e_igual_ao_desenhado_na_hora_da_corrida(tmp_path):
    """E o ponto da decisao: o relatorio e funcao do envelope. Guardado em disco e lido de volta, da o mesmo."""
    env = _envelope()
    na_hora = RE.gerar(env, tmp_path / "na-hora.html", DOC).read_text(encoding="utf-8")
    pasta = _pasta(tmp_path, env)
    assert _rodar(pasta) == 0
    refeito = (pasta / "relatorio.html").read_text(encoding="utf-8")
    assert _sem_hora(refeito) == _sem_hora(na_hora)
    assert "<div class='corr'>" in refeito and "data-aba='arquitetura'" in refeito and "<details class='limites'>" in refeito


def test_o_relatorio_original_ao_lado_da_pasta_nao_e_tocado(tmp_path):
    pasta = _pasta(tmp_path)
    original = tmp_path / "pedidos-20261126-101500.html"
    original.write_text("o relatorio que a corrida gravou", encoding="utf-8")
    assert _rodar(pasta) == 0 and original.read_text(encoding="utf-8") == "o relatorio que a corrida gravou"


def test_saida_escolhe_outro_arquivo_e_ai_nada_e_gravado_na_pasta(tmp_path):
    pasta = _pasta(tmp_path)
    destino = tmp_path / "outro" / "lugar.html"
    destino.parent.mkdir()
    assert _rodar(pasta, destino) == 0 and destino.is_file() and not (pasta / "relatorio.html").exists()


def test_sem_o_arquivo_de_arquitetura_o_relatorio_sai_sem_os_desenhos(tmp_path):
    pasta = _pasta(tmp_path, arquitetura=None)
    assert _rodar(pasta) == 0
    assert "class='arq'" not in (pasta / "relatorio.html").read_text(encoding="utf-8")


def test_arquitetura_ilegivel_avisa_e_ainda_refaz(tmp_path, capsys):
    pasta = _pasta(tmp_path, arquitetura=None)
    (pasta / "arquitetura.json").write_text("{ isto não fecha", encoding="utf-8")
    assert _rodar(pasta) == 0 and (pasta / "relatorio.html").is_file()
    assert "arquitetura.json da pasta não é legível" in capsys.readouterr().err


# ------------------------------------------------------------------ o que ele recusa
def _recusa(pasta: Path, capsys, trecho: str) -> None:
    assert _rodar(pasta) == M.ERRO_DEPSNITCH == 3
    assert trecho in capsys.readouterr().err
    assert not (pasta / "relatorio.html").exists() if pasta.is_dir() else True


def test_pasta_que_nao_existe_ou_sem_envelope_nao_grava_nada_e_sai_com_3(tmp_path, capsys):
    _recusa(tmp_path / "nao-existe", capsys, "não é uma pasta")
    (tmp_path / "vazia").mkdir()
    _recusa(tmp_path / "vazia", capsys, "não há envelope.json")


def test_envelope_que_nao_e_json_e_recusado(tmp_path, capsys):
    pasta = _pasta(tmp_path)
    (pasta / "envelope.json").write_text("<html>isto não é json</html>", encoding="utf-8")
    _recusa(pasta, capsys, "não é um JSON legível")


@pytest.mark.parametrize("versao", ["9.9.0", "1.5.0", "abc", None, "1.0.0"])
def test_versao_que_este_depsnitch_nao_conhece_e_recusada(tmp_path, capsys, versao):
    env = _envelope()
    env["schemaVersion"] = versao
    _recusa(_pasta(tmp_path, env), capsys, "que este depsnitch não conhece")


def test_envelope_alterado_que_nao_passa_no_schema_e_recusado_sem_repetir_o_valor(tmp_path, capsys):
    """Relatorio com cara de oficial desenhado de um arquivo mexido a mao seria pior do que nenhum relatorio."""
    env = _envelope()
    env["corrida"]["alvo"]["commit"] = "SEGREDO-QUE-NAO-PODE-APARECER"
    pasta = _pasta(tmp_path, env)
    assert _rodar(pasta) == 3
    erro = capsys.readouterr().err
    assert "não passa no schema da versão 1.4.0" in erro and "corrida/alvo/commit" in erro and "SEGREDO-QUE-NAO-PODE-APARECER" not in erro
    assert not (pasta / "relatorio.html").exists()


# ------------------------------------------------------------------ arquivo antigo
def test_envelope_1_2_0_guardado_tambem_vira_relatorio_conferido_pelo_schema_dele(tmp_path):
    """O 1.2.0 nao tem a correcao em campos: o relatorio sai com a frase, sem o bloco. Nao inventa o que nao esta la."""
    env = _envelope()
    env["schemaVersion"] = "1.2.0"
    del env["artefatos"]
    del env["politica"]["incompletas"]
    for run in env["achados"]["runs"]:
        for r in run["results"]:
            r["properties"].pop("depsnitch/correcao", None)
    pasta = _pasta(tmp_path, env)
    assert E.validar(env, E.schema_da_versao("1.2.0")) == []
    assert _rodar(pasta) == 0
    pagina = (pasta / "relatorio.html").read_text(encoding="utf-8")
    assert "<div class='corr'>" not in pagina and "Corrige na 13.0.1." in pagina


def test_o_schema_e_escolhido_pela_versao_do_arquivo():
    assert E.schema_da_versao("1.3.0").name == E.schema_da_versao("1.3.7").name == "envelope-1.3.0.schema.json"
    assert E.schema_da_versao("1.2.0").name == "envelope-1.2.0.schema.json"
    assert E.schema_da_versao("2.0.0") is None and E.schema_da_versao("") is None and E.schema_da_versao(None) is None


# ------------------------------------------------------------------ o que o comando nao faz
def test_refazer_nao_roda_ferramenta_nenhuma(tmp_path, monkeypatch):
    from depsnitch import nucleo

    monkeypatch.setattr(nucleo, "rodar", lambda *a, **kw: pytest.fail(f"o depsnitch relatorio rodou um comando: {a}"))
    monkeypatch.setattr(nucleo, "rodar_container", lambda *a, **kw: pytest.fail("o depsnitch relatorio subiu um contêiner"))
    assert _rodar(_pasta(tmp_path)) == 0


def test_o_codigo_de_saida_e_do_comando_e_nao_o_veredito_da_corrida(tmp_path, capsys):
    """Refazer o relatorio de uma corrida reprovada deu certo: sai 0, e o veredito dela aparece na tela e no relatorio."""
    from depsnitch import gates as G

    env = E.montar(_corrida(), _resultados(), G.Veredito("portao", [G.Gate("G1", G.REPROVADO, "testes vermelhos")], [], 1, "NAO MERGEAR: reprovado"), [])
    assert _rodar(_pasta(tmp_path, env)) == 0
    assert "veredito da corrida: NAO MERGEAR: reprovado (codigo 1)" in capsys.readouterr().out
