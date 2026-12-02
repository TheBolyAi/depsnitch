"""`envelope.json` 1.3.0: os campos que o relatorio mostra e o JSON nao tinha (AB#10930, ADR-0039)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from depsnitch import correcao as C
from depsnitch import envelope as E
from depsnitch import gates as G
from depsnitch import relatorio as R
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade

from .test_correcao import achado, aviso, osv
from .test_envelope import CLONE, VEREDITO, _corrida

ESQUEMAS = Path(E.__file__).resolve().parent / "schema"


def _marcado(**mais) -> Achado:
    a = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc", csproj="src/Loja.Api/Loja.Api.csproj", **mais)
    C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]))))
    return a


def _env(*achados: Achado, etapas=None, veredito=VEREDITO, artefatos=None) -> dict:
    etapas = etapas or [("dependencias-dotnet", Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, "nota", list(achados)))]
    return E.montar(_corrida(), etapas, veredito, [], artefatos)


def _props(env: dict, i: int = 0) -> dict:
    return env["achados"]["runs"][0]["results"][i]["properties"]


# ------------------------------------------------------------------ a versao
def test_o_envelope_sai_na_versao_atual_e_e_valido_e_continua_valido_no_schema_1_3_0():
    """O formato ja passou da 1.3.0 (ver test_envelope_1_4.py). O que este arquivo confere nasceu na 1.3.0 e continua:
    um envelope sem pacote de outro ecossistema passa tambem no schema antigo."""
    env = _env(_marcado())
    assert env["schemaVersion"] == E.VERSAO_DO_SCHEMA and E.validar(env) == []
    antigo = json.loads((ESQUEMAS / "envelope-1.3.0.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(antigo).iter_errors({**env, "schemaVersion": "1.3.0"})) == []


def test_o_schema_1_2_0_continua_no_repositorio_e_aceita_o_envelope_de_antes():
    """Quem guardou envelope 1.2.0 continua podendo conferi-lo. O exemplo e o mockup que ja servia de fixture."""
    antigo = json.loads((ESQUEMAS / "envelope-1.2.0.schema.json").read_text(encoding="utf-8"))
    exemplo = json.loads((Path(__file__).parent / "fixtures" / "envelope" / "mockup.json").read_text(encoding="utf-8"))
    exemplo["schemaVersion"] = "1.2.0"
    assert list(Draft202012Validator(antigo).iter_errors(exemplo)) == []


def test_a_1_3_0_so_acrescenta_o_envelope_antigo_tambem_passa_no_schema_novo():
    novo = json.loads((ESQUEMAS / "envelope-1.3.0.schema.json").read_text(encoding="utf-8"))
    exemplo = json.loads((Path(__file__).parent / "fixtures" / "envelope" / "mockup.json").read_text(encoding="utf-8"))
    exemplo["schemaVersion"] = "1.2.0"
    assert list(Draft202012Validator(novo).iter_errors(exemplo)) == []


# ------------------------------------------------------------------ a correcao em campos
def test_pacote_com_versao_que_corrige_traz_a_correcao_em_campos():
    p = _props(_env(_marcado()))
    assert p["depsnitch/correcao"] == {
        "pacote": "Loja.Json", "versaoEmUso": "12.0.1", "corrige": "13.0.1", "fonte": "dotnet-list", "atualizarPara": "13.0.1",
        "referencia": "direta", "projeto": "Loja.Api",
        "comando": "dotnet add src/Loja.Api/Loja.Api.csproj package Loja.Json --version 13.0.1"}
    assert p["depsnitch/detalhe"].endswith(p["depsnitch/correcao"]["comando"])        # a frase continua, para quem le so o texto


def test_o_comando_do_envelope_e_o_mesmo_que_o_relatorio_mostra():
    a = _marcado(direto=False)
    c = _props(_env(a))["depsnitch/correcao"]
    assert c["referencia"] == "transitiva" and c["comando"] == C.comando(a.dados)
    assert f"<code>{c['comando']}</code>" in R._linha(a, "", "", False)


def test_com_versoes_centralizadas_vem_onde_trocar_e_nao_vem_comando():
    c = _props(_env(_marcado(central="Directory.Packages.props")))["depsnitch/correcao"]
    assert c["ondeTrocar"] == "Directory.Packages.props" and "comando" not in c


def test_aviso_sem_versao_corrigida_traz_corrige_vazio_e_nenhum_comando():
    a = achado("Loja.Velho", "1.0.0", "GHSA-aaaa-bbbb-cccc")
    C.marcar([a], C.tabela_do_osv(osv(("Loja.Velho", "1.0.0", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Velho", ("0", None))]))))
    env = _env(a)
    c = _props(env)["depsnitch/correcao"]
    assert c["corrige"] == "" and "comando" not in c and "atualizarPara" not in c and E.validar(env) == []


def test_aviso_que_so_o_osv_ve_diz_a_fonte_traz_o_resumo_e_nao_inventa_referencia_nem_projeto():
    so_osv = aviso("GHSA-so-no-osv", "Loja.Json", ("0", "13.0.2"))
    so_osv["summary"] = "Estouro de pilha ao ler JSON"
    novo, = C.so_no_osv([], osv(("Loja.Json", "12.0.1", [so_osv])))
    env = _env(novo)
    p = _props(env)
    assert p["depsnitch/correcao"] == {"pacote": "Loja.Json", "versaoEmUso": "12.0.1", "corrige": "13.0.2", "fonte": "osv", "atualizarPara": "13.0.2",
                                   "comando": "dotnet add <caminho do .csproj> package Loja.Json --version 13.0.2", "resumo": "Estouro de pilha ao ler JSON"}
    assert p["depsnitch/ferramenta"] == "osv-scanner" and E.validar(env) == []      # o achado veio do osv, dentro da etapa do dotnet list


def test_achado_sem_a_consulta_nao_tem_correcao_e_o_da_propria_ferramenta_nao_repete_o_nome():
    p = _props(_env(achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc")))
    assert "depsnitch/correcao" not in p and "depsnitch/ferramenta" not in p


def test_a_correcao_nao_leva_caminho_da_maquina():
    a = _marcado(central=str(CLONE / "Directory.Packages.props"))
    a.dados["projeto"] = f"{CLONE}\\src\\Loja.Api"
    env = _env(a)
    texto = json.dumps(_props(env)["depsnitch/correcao"], ensure_ascii=False)
    assert "fulano" not in texto and "AppData" not in texto and _props(env)["depsnitch/correcao"]["ondeTrocar"] == "Directory.Packages.props"
    assert E.validar(env) == []


def test_o_schema_recusa_correcao_com_campo_que_ele_nao_conhece():
    env = _env(_marcado())
    _props(env)["depsnitch/correcao"]["autor"] = "Fulano"
    assert E.validar(env) != []


# ------------------------------------------------------------------ por que a etapa nao executou
@pytest.mark.parametrize("estado, esperado", [
    (Estado.INDISPONIVEL, "ferramentaIndisponivel"), (Estado.PULADA, "pulada"), (Estado.FALHOU, None), (Estado.TIMEOUT, None), (Estado.OK, None),
])
def test_etapa_nao_executada_diz_se_foi_ferramenta_indisponivel_ou_etapa_pulada(estado, esperado):
    env = _env(etapas=[("sast", Resultado("semgrep", "sast", estado, 1.0, "motivo"))])
    etapa = env["etapas"][0]
    assert etapa.get("naoExecutadaPor") == esperado and E.validar(env) == []
    if esperado:
        assert etapa["estado"] == "naoExecutada"


def test_o_schema_recusa_o_motivo_de_nao_executar_numa_etapa_que_executou():
    env = _env(_marcado())
    env["etapas"][0]["naoExecutadaPor"] = "pulada"
    assert E.validar(env) != []


# ------------------------------------------------------------------ veredito e arquivos
def test_as_etapas_de_aviso_que_nao_terminaram_vao_junto_do_veredito():
    v = G.Veredito("portao", [], ["sbom", "estrutura"], 2, "PODE MERGEAR, com aviso")
    env = _env(_marcado(), veredito=v)
    assert env["politica"]["incompletas"] == ["sbom", "estrutura"] and E.validar(env) == []
    assert _env(_marcado())["politica"]["incompletas"] == []


def test_o_envelope_lista_os_arquivos_da_pasta_da_corrida_menos_ele_mesmo(tmp_path):
    for nome in ("junit.xml", "sbom-dotnet.json", "arquitetura.json", "envelope.json"):
        (tmp_path / nome).write_text("x", encoding="utf-8")
    (tmp_path / "brutos").mkdir()
    nomes = E.artefatos_da_pasta(tmp_path)
    assert nomes == ["arquitetura.json", "brutos/", "junit.xml", "sbom-dotnet.json"]
    env = _env(_marcado(), artefatos=nomes)
    assert env["artefatos"] == [{"arquivo": n} for n in nomes] and E.validar(env) == []
    assert E.artefatos_da_pasta(tmp_path / "nao-existe") == [] and E.artefatos_da_pasta(None) == [] and _env(_marcado())["artefatos"] == []


def test_o_schema_recusa_caminho_no_lugar_do_nome_do_arquivo():
    env = _env(_marcado(), artefatos=["C:\\Users\\fulano\\junit.xml"])
    assert E.validar(env) != []
    assert E.validar(_env(_marcado(), artefatos=["sub/pasta/arquivo.json"])) != []


# ------------------------------------------------------------------ o que ja existia nao muda
def test_a_impressao_digital_do_achado_nao_depende_dos_campos_novos():
    cru = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc")
    marcado = copy.deepcopy(cru)
    C.marcar([marcado], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]))))
    digital = lambda env: env["achados"]["runs"][0]["results"][0]["partialFingerprints"]["depsnitch/v1"]      # noqa: E731
    assert digital(_env(cru)) == digital(_env(marcado))
