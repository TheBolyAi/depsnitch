"""O que a esteira da TP le do envelope (AB#153, pedido P-002 do agente do runner): o cartao do Google Chat e o Code Quality
do GitLab. Esses campos sao contrato: mudar qualquer um so com versao nova do envelope e aviso em
`prumo-notas-ci-local/16-runner-oracle-linux/pedidos-ao-depsnitch.md`. Se um teste daqui falhar, e isso que esta faltando."""
from __future__ import annotations

import copy

import pytest

from depsnitch import envelope
from testes.test_envelope import VEREDITO, _corrida, _resultados

NOTAS = [{"assunto": "seguranca", "nome": "Segurança", "nota": "A", "motivo": "nenhum segredo"}]


@pytest.fixture
def env() -> dict:
    e = envelope.montar(_corrida(), _resultados(), VEREDITO, [], notas=NOTAS)
    assert envelope.validar(e) == []
    return e


def _resultado_com_local(e: dict) -> dict:
    return next(r for run in e["achados"]["runs"] for r in run["results"] if r.get("locations"))


# o caminho de cada campo do contrato, e como tira-lo do envelope
CAMPOS = {
    # cartao do Google Chat (scripts/depsnitch_aviso.py do ci-templates)
    "notas[].assunto": lambda e: e["notas"][0].pop("assunto"),
    "notas[].nome": lambda e: e["notas"][0].pop("nome"),
    "notas[].nota": lambda e: e["notas"][0].pop("nota"),
    "notas[].motivo": lambda e: e["notas"][0].pop("motivo"),
    "resumo.porCategoria": lambda e: e["resumo"].pop("porCategoria"),
    "resumo.etapasIncompletas": lambda e: e["resumo"].pop("etapasIncompletas"),
    "politica.modo": lambda e: e["politica"].pop("modo"),
    "politica.frase": lambda e: e["politica"].pop("frase"),
    # Code Quality do GitLab (achados em SARIF 2.1.0)
    "results[].ruleId": lambda e: _resultado_com_local(e).pop("ruleId"),
    "results[].level": lambda e: _resultado_com_local(e).pop("level"),
    "results[].message.text": lambda e: _resultado_com_local(e)["message"].pop("text"),
    "results[].locations[0].physicalLocation.artifactLocation.uri":
        lambda e: _resultado_com_local(e)["locations"][0]["physicalLocation"]["artifactLocation"].pop("uri"),
    "results[].partialFingerprints.depsnitch/v1": lambda e: _resultado_com_local(e)["partialFingerprints"].pop("depsnitch/v1"),
    "results[].properties.depsnitch/severidade": lambda e: _resultado_com_local(e)["properties"].pop("depsnitch/severidade"),
}


@pytest.mark.parametrize("campo", sorted(CAMPOS))
def test_o_schema_exige_cada_campo_que_a_esteira_le(env, campo):
    """Sem o campo, o envelope nao passa no schema: tira-lo exige versao nova do schema, e nao passa em silencio."""
    sem = copy.deepcopy(env)
    CAMPOS[campo](sem)
    assert envelope.validar(sem), f"o schema aceitou o envelope sem {campo}"


def test_os_valores_tem_o_formato_que_a_esteira_espera(env):
    assert set(env["resumo"]["porCategoria"]) and all(
        set(c) == {"critica", "alta", "media", "baixa", "nota"} for c in env["resumo"]["porCategoria"].values())
    assert isinstance(env["resumo"]["etapasIncompletas"], list)
    assert env["politica"]["modo"] in ("relatorio", "portao") and isinstance(env["politica"]["frase"], str)
    r = _resultado_com_local(env)
    assert r["level"] in ("error", "warning", "note", "none")
    assert r["properties"]["depsnitch/severidade"] in ("critica", "alta", "media", "baixa", "nota")
    assert isinstance(r["locations"][0]["physicalLocation"]["region"]["startLine"], int)


def test_a_impressao_digital_nao_muda_de_calculo():
    """O Code Quality do GitLab diz o que o MR trouxe de novo comparando esta impressao entre corridas. Mudar o calculo
    faria todos os achados de todos os projetos parecerem novos de uma vez."""
    assert envelope.impressao_digital("sast-dotnet", "CA2100", "src/Users/Repo.cs", "SQL montado com entrada do usuario") \
        == "12855b76da228894"
    assert envelope.impressao_digital("segredos", "generic-api-key", "src/Config.cs", "Segredo detectado", "0123456789") \
        == "4eea64e2bce0f7c5"
