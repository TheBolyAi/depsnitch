"""Quais achados a branch trouxe e o gate G4 (AB#155, pedido P-003 do agente do runner).

A base e o envelope da corrida da principal (`--comparar-com`). Os envelopes daqui sao montados pelo proprio
`envelope.montar`, como na corrida, e conferidos contra o schema."""
from __future__ import annotations

import copy
import json

import pytest

from depsnitch import achados_novos as AN, configuracao as C, envelope, gates
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade
from testes.test_envelope import VEREDITO, _corrida, _segredo

PORTAO = {"politica": {"modo": "portao", "regras": ["G4"]}}


def _sql(arquivo="src/Repo.cs", linha=7, sev=Severidade.ALTA, regra="CA2100"):
    return Achado("roslyn", "sast", sev, "SQL montado com entrada do usuario", arquivo=arquivo, linha=linha, regra=regra)


def _env(*codigo: Achado, segredos=(), estado_do_codigo=Estado.OK) -> dict:
    etapas = [("segredos", Resultado("gitleaks", "segredos", Estado.OK, 1.0, "leu 42 commits", list(segredos))),
              ("sast-dotnet", Resultado("roslyn", "sast", estado_do_codigo, 3.0, "1 projeto", list(codigo)))]
    e = envelope.montar(_corrida(), etapas, VEREDITO)
    assert envelope.validar(e) == []
    return e


def _estados(e: dict) -> list[str | None]:
    return [r.get("baselineState") for run in e["achados"]["runs"] for r in run["results"]]


# ------------------------------------------------------------------ a comparacao
def test_sem_mudanca_tudo_ja_existia_e_o_envelope_passa_no_schema():
    base = _env(_sql(), segredos=[_segredo()])
    e = _env(_sql(linha=30), segredos=[_segredo()])          # a linha mudou: a impressao nao usa a linha
    AN.comparar(e, base)
    assert e["corrida"]["linhaDeBase"]["estado"] == "comparada" and e["corrida"]["linhaDeBase"]["origem"] == "envelope"
    assert _estados(e) == ["unchanged", "unchanged"]
    assert sum(e["resumo"]["porEstadoDeBase"]["novos"].values()) == 0
    assert envelope.validar(e) == []


def test_o_que_a_branch_trouxe_e_novo_e_o_que_sumiu_foi_corrigido():
    base = _env(_sql(), _sql(arquivo="src/Velho.cs", sev=Severidade.MEDIA))
    e = _env(_sql(), _sql(arquivo="src/Novo.cs"))
    AN.comparar(e, base)
    estado = {r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]: r["baselineState"]
              for run in e["achados"]["runs"] for r in run["results"]}
    assert estado == {"src/Repo.cs": "unchanged", "src/Novo.cs": "new"}
    conta = e["resumo"]["porEstadoDeBase"]
    assert conta["novos"]["alta"] == 1 and conta["existentes"]["alta"] == 1 and conta["corrigidos"] == 1
    assert envelope.validar(e) == []


def test_o_mesmo_achado_repetido_conta_pela_quantidade():
    """Duas vezes o mesmo achado no mesmo arquivo tem a mesma impressao: na principal 2, na branch 3, um e novo."""
    base = _env(_sql(linha=1), _sql(linha=2))
    e = _env(_sql(linha=1), _sql(linha=2), _sql(linha=3))
    AN.comparar(e, base)
    assert sorted(_estados(e)) == ["new", "unchanged", "unchanged"]


def test_etapa_que_nao_rodou_ok_na_principal_deixa_a_comparacao_incompleta():
    base = _env(_sql(), estado_do_codigo=Estado.FALHOU)
    e = _env(_sql())
    AN.comparar(e, base)
    linha = e["corrida"]["linhaDeBase"]
    assert linha["estado"] == "baseIncompleta" and linha["etapasSemBase"] == ["sast-dotnet"]
    assert "sast-dotnet" in linha["motivo"]
    assert e["achados"]["runs"][1]["results"][0].get("baselineState") is None     # sem base, sem estado
    assert envelope.validar(e) == []


def test_envelope_de_outro_repositorio_nao_e_comparado():
    base = _env(_sql())
    base["corrida"]["alvo"]["repositorio"] = "outro/projeto"
    e = _env(_sql())
    AN.comparar(e, base)
    assert e["corrida"]["linhaDeBase"]["estado"] == "semBase" and "outro repositorio" in e["corrida"]["linhaDeBase"]["motivo"]
    assert e["resumo"]["porEstadoDeBase"] is None and _estados(e) == [None]
    assert envelope.validar(e) == []


def test_ler_a_base_pelo_arquivo_ou_pela_pasta_e_dizer_por_que_nao(tmp_path):
    base = _env(_sql())
    (tmp_path / "envelope.json").write_text(json.dumps(base), encoding="utf-8")
    assert AN.ler_base(tmp_path)[0] == base and AN.ler_base(tmp_path / "envelope.json")[0] == base
    assert "nao existe" in AN.ler_base(tmp_path / "nada")[1]
    (tmp_path / "x.json").write_text("{ quebrado", encoding="utf-8")
    assert "nao deu para ler" in AN.ler_base(tmp_path / "x.json")[1]
    (tmp_path / "y.json").write_text('{"a": 1}', encoding="utf-8")
    assert "nao e o envelope" in AN.ler_base(tmp_path / "y.json")[1]
    velho = copy.deepcopy(base)
    velho["schemaVersion"] = "1.2.0"
    (tmp_path / "v.json").write_text(json.dumps(velho), encoding="utf-8")
    assert "anterior a impressao" in AN.ler_base(tmp_path / "v.json")[1]


def test_sem_base_fica_sem_base_com_o_motivo():
    e = _env(_sql())
    AN.comparar(e, None, "o envelope da principal nao existe")
    assert e["corrida"]["linhaDeBase"] == {"origem": "envelope", "estado": "semBase", "motivo": "o envelope da principal nao existe"}
    assert envelope.validar(e) == []


# ------------------------------------------------------------------ o G4
def _comparado(*novos_e_velhos):
    base = _env(_sql())
    e = _env(_sql(), *novos_e_velhos)
    AN.comparar(e, base)
    return e


def test_g4_passa_sem_achado_novo_grave():
    e = _comparado(_sql(arquivo="src/Leve.cs", sev=Severidade.BAIXA))         # novo, mas baixo
    g = gates.avaliar_g4(e, "alta")
    assert g.estado == gates.PASSOU and "nenhum achado novo de severidade alta" in g.motivo


def test_g4_reprova_pelo_achado_novo_grave_e_lista_onde():
    e = _comparado(_sql(arquivo="src/Novo.cs", linha=12))
    g = gates.avaliar_g4(e, "alta")
    assert g.estado == gates.REPROVADO and g.motivo.startswith("1 achado(s) novo(s) de severidade alta ou pior")
    assert g.detalhes == ["[alta] CA2100: SQL montado com entrada do usuario (src/Novo.cs:12)"]


def test_g4_com_minimo_baixa_pega_o_leve():
    e = _comparado(_sql(arquivo="src/Leve.cs", sev=Severidade.BAIXA))
    assert gates.avaliar_g4(e, "baixa").estado == gates.REPROVADO


@pytest.mark.parametrize("como", ["sem comparacao", "incompleta"])
def test_g4_sem_comparacao_completa_nao_executa(como):
    e = _env(_sql())
    if como == "incompleta":
        AN.comparar(e, _env(_sql(), estado_do_codigo=Estado.FALHOU))
    g = gates.avaliar_g4(e, "alta")
    assert g.estado == gates.NAO_EXECUTADO and "sem comparacao completa com a principal" in g.motivo


def test_o_g4_entra_no_veredito_e_refaz_o_codigo():
    v = gates.avaliar(PORTAO, [], {}, gates.ler_gitleaksignore(None), [], __import__("datetime").date(2026, 12, 17))
    assert v.gates == [] and v.codigo == 0
    v4 = gates.com_gate(v, gates.Gate("G4", gates.REPROVADO, "1 achado novo"))
    assert v4.codigo == 1 and v4.frase == "NAO MERGEAR: reprovado"


# ------------------------------------------------------------------ a configuracao
def test_o_depsnitch_yml_aceita_o_g4_e_o_minimo():
    texto = "dotnet:\n  solution: P.sln\npolitica:\n  modo: portao\n  regras: [G2, G4]\n  g4:\n    severidade_minima: media\n"
    perfil = C.ler(texto, frozenset(C.ETAPAS_PADRAO))
    assert gates.minimo_do_g4(perfil) == "media"
    assert gates.minimo_do_g4({"politica": {"modo": "portao", "regras": ["G4"]}}) == "alta"


@pytest.mark.parametrize("g4,erro", [("{severidade_minima: grave}", "severidade_minima desconhecida"),
                                     ("{minimo: alta}", "aceita so severidade_minima")])
def test_g4_mal_escrito_e_erro_de_configuracao(g4, erro):
    texto = f"dotnet:\n  solution: P.sln\npolitica:\n  modo: portao\n  regras: [G4]\n  g4: {g4}\n"
    with pytest.raises(C.ErroDeConfiguracao, match=erro):
        C.ler(texto, frozenset(C.ETAPAS_PADRAO))


# ------------------------------------------------------------------ o relatorio
def test_o_relatorio_marca_o_novo_e_diz_com_o_que_comparou(tmp_path):
    from depsnitch import relatorio_do_envelope as RE
    e = _comparado(_sql(arquivo="src/Novo.cs"))
    html = RE.gerar(e, tmp_path / "r.html").read_text(encoding="utf-8")
    assert html.count("class='selo-novo'") >= 2                              # na linha do achado e na explicacao
    assert "1 nova nesta branch" in html
    assert "Comparado com a principal (commit" in html and "achado(s) novo(s) nesta branch" in html


def test_sem_comparacao_o_relatorio_fica_como_era(tmp_path):
    from depsnitch import relatorio_do_envelope as RE
    html = RE.gerar(_env(_sql()), tmp_path / "r.html").read_text(encoding="utf-8")
    assert "selo-novo'" not in html.replace(".selo-novo{", "") and "Comparado com a principal" not in html
