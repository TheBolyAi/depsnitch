"""Gate G3 (AB#10909, ADR-0024): dependencia proibida NOVA reprova; a que ja existia no commit base nao.

Um teste por linha da tabela do G3 em docs/referencia.md, mais a regra da renomeacao. Nada aqui roda processo:
o `arquitetura.json` e montado a mao, no formato que a etapa `estrutura` grava.
"""
from __future__ import annotations

from datetime import date

import pytest

from prumo import configuracao as C
from prumo import gates as G
from prumo.arquitetura import comparacao as CP
from prumo.nucleo import Estado, Resultado

HOJE = date(2026, 11, 30)
PERFIL = {"dotnet": {"solution": "App.sln"},
          "arquitetura": {"camadas": {"aplicacao": {"assemblies": ["App"]}, "infra": {"assemblies": ["Infra"]}},
                          "proibido": [{"de": "aplicacao", "para": "infra"}]},
          "politica": {"modo": "portao", "regras": ["G3"]}}
INV = {"tem_dotnet": True, "sln": 1, "csproj": 2}
BASE = {"estado": "comBase", "commit": "b" * 40, "ramo": "origin/main", "origem": "cache"}


def estrutura(estado=Estado.OK, msg="3 de 3 projeto(s) lido(s)"):
    return Resultado("prumo-estrutura", "arquitetura", estado, 1, msg)


def regra(ligacoes, de="aplicacao", para="infra"):
    return {"de": de, "para": para, "violacoes": len(ligacoes), "ligacoesDeGerados": 0, "ligacoesEmExcecao": 0, "excecoes": [],
            "ligacoes": [{"de": a, "para": b, "arquivo": f"src/{a}.cs", "linha": 7} for a, b in ligacoes]}


def arquitetura(agora, antes, linha_de_base=BASE):
    """O documento da corrida, comparado com o da base. `agora` e `antes` sao listas de regras."""
    doc = CP.comparar({"regrasDeCamada": agora, "tipos": []}, {"regrasDeCamada": antes, "tipos": []} if antes is not None else None)
    doc["linhaDeBase"] = linha_de_base
    return doc


def g3(doc, resultados=None, perfil=PERFIL):
    v = G.avaliar(perfil, [estrutura()] if resultados is None else resultados, INV, G.ler_gitleaksignore(None), [], HOJE, doc)
    return v, next(g for g in v.gates if g.nome == "G3")


# ------------------------------------------------------------------ a tabela do G3
def test_branch_que_cria_ligacao_proibida_e_reprovada():
    v, gate = g3(arquitetura([regra([("A.Antigo", "I.Repo"), ("A.Novo", "I.Repo")])], [regra([("A.Antigo", "I.Repo")])]))
    assert gate.estado == G.REPROVADO and v.codigo == G.REPROVA and v.frase == "NAO MERGEAR: reprovado"
    assert gate.motivo == "1 ligacao(oes) proibida(s) nova(s) nesta branch, em relacao ao commit base bbbbbbbbbbbb"
    assert gate.detalhes == ["NOVA: A.Novo usa I.Repo (regra aplicacao -> infra) em src/A.Novo.cs:7"]


def test_branch_que_nao_cria_nenhuma_passa_mesmo_com_violacao_antiga():
    v, gate = g3(arquitetura([regra([("A.Antigo", "I.Repo")])], [regra([("A.Antigo", "I.Repo")])]))
    assert gate.estado == G.PASSOU and v.codigo == G.OK and v.frase == "PODE MERGEAR"
    assert gate.motivo == ("1 regra(s) conferida(s) contra o commit base bbbbbbbbbbbb: nenhuma ligacao proibida nova "
                           "(1 ja existia(m), 0 corrigida(s))")


def test_branch_que_so_corrige_passa_e_o_motivo_conta_as_corrigidas():
    _, gate = g3(arquitetura([regra([])], [regra([("A.Antigo", "I.Repo")])]))
    assert gate.estado == G.PASSOU and "(0 ja existia(m), 1 corrigida(s))" in gate.motivo


def test_sem_linha_de_base_o_gate_nao_executa_e_diz_o_motivo():
    sem = {"estado": "semBase", "motivo": "o commit analisado ja esta em origin/main: nao ha branch para comparar"}
    v, gate = g3(arquitetura([regra([("A.X", "I.Repo")])], None, sem))
    assert gate.estado == G.NAO_EXECUTADO and v.codigo == G.GATE_NAO_EXECUTADO
    assert gate.motivo == "sem linha de base: o commit analisado ja esta em origin/main: nao ha branch para comparar"
    assert v.frase.startswith("NAO MERGEAR: verificacao incompleta")


def test_sem_a_etapa_estrutura_o_gate_nao_executa():
    v, gate = g3(None, resultados=[])
    assert (gate.estado, gate.motivo, v.codigo) == (G.NAO_EXECUTADO, "a etapa estrutura nao rodou nesta corrida", G.GATE_NAO_EXECUTADO)


@pytest.mark.parametrize("estado", [Estado.FALHOU, Estado.TIMEOUT, Estado.INDISPONIVEL, Estado.PULADA])
def test_etapa_estrutura_que_nao_terminou_ok_deixa_o_gate_nao_executado(estado):
    doc = arquitetura([regra([])], [regra([])])
    v, gate = g3(doc, resultados=[estrutura(estado, "o build estourou o tempo")])
    assert gate.estado == G.NAO_EXECUTADO and gate.motivo == f"estrutura {estado.value}: o build estourou o tempo"
    assert v.codigo == G.GATE_NAO_EXECUTADO and v.incompletas == []     # e etapa de gate: nao vira "aviso incompleto"


def test_etapa_ok_sem_o_documento_nao_passa():
    """Gate que nao rodou nunca passa: sem o arquitetura.json nao ha prova de que as regras foram conferidas."""
    for doc in (None, {}, {"tipos": []}):
        assert g3(doc)[1].estado == G.NAO_EXECUTADO


def test_documento_sem_nenhuma_regra_nao_passa():
    _, gate = g3(arquitetura([], []))
    assert gate.estado == G.NAO_EXECUTADO and "o G3 nao teve o que conferir" in gate.motivo


def test_muitas_novas_o_cartao_lista_dez_e_conta_o_resto():
    novas = [(f"A.T{i:02}", "I.Repo") for i in range(13)]
    _, gate = g3(arquitetura([regra(novas)], [regra([])]))
    assert gate.motivo.startswith("13 ligacao(oes) proibida(s) nova(s)")
    assert len(gate.detalhes) == 11 and gate.detalhes[-1].startswith("e mais 3 ligacao(oes) nova(s)")


def test_cada_regra_conta_as_suas_novas():
    agora = [regra([("A.X", "I.Repo")]), regra([("W.C", "I.Repo")], de="api")]
    antes = [regra([("A.X", "I.Repo")]), regra([], de="api")]
    _, gate = g3(arquitetura(agora, antes))
    assert gate.estado == G.REPROVADO and gate.detalhes == ["NOVA: W.C usa I.Repo (regra api -> infra) em src/W.C.cs:7"]


# ------------------------------------------------------------------ renomeacao
def test_renomear_o_tipo_que_ja_quebrava_a_regra_nao_reprova_e_o_gate_avisa():
    v, gate = g3(arquitetura([regra([("A.NomeNovo", "I.Repo")])], [regra([("A.NomeVelho", "I.Repo")])]))
    assert gate.estado == G.PASSOU and v.codigo == G.OK
    assert gate.detalhes == ["tratada como renomeacao, nao reprova: A.NomeVelho virou A.NomeNovo (os dois usam I.Repo)"]


def test_uma_corrigida_cobre_uma_nova_so():
    """Tres novas e uma corrigida para o mesmo tipo usado: uma renomeacao e duas novas de verdade."""
    agora = [regra([("A.N1", "I.Repo"), ("A.N2", "I.Repo"), ("A.N3", "I.Repo")])]
    _, gate = g3(arquitetura(agora, [regra([("A.Velho", "I.Repo")])]))
    assert gate.estado == G.REPROVADO and gate.motivo.startswith("2 ligacao(oes) proibida(s) nova(s)")
    assert sum(d.startswith("NOVA:") for d in gate.detalhes) == 2 and sum("renomeacao" in d for d in gate.detalhes) == 1


def test_corrigir_uma_e_criar_outra_para_outro_tipo_usado_nao_e_renomeacao():
    """Tirar a ligacao com I.Repo nao compra o direito de criar uma com I.Fila."""
    _, gate = g3(arquitetura([regra([("A.X", "I.Fila")])], [regra([("A.X", "I.Repo")])]))
    assert gate.estado == G.REPROVADO and gate.detalhes == ["NOVA: A.X usa I.Fila (regra aplicacao -> infra) em src/A.X.cs:7"]


def test_corrigida_de_outra_regra_nao_cobre_a_nova():
    agora = [regra([]), regra([("W.C", "I.Repo")], de="api")]
    antes = [regra([("A.X", "I.Repo")]), regra([], de="api")]
    assert g3(arquitetura(agora, antes))[1].estado == G.REPROVADO


def test_renomeacoes_separa_as_duas_listas():
    r = arquitetura([regra([("A.Antigo", "I.Repo"), ("A.Novo", "I.Fila"), ("A.Renomeado", "I.Repo")])],
                    [regra([("A.Antigo", "I.Repo"), ("A.Original", "I.Repo")])])["regrasDeCamada"][0]
    de_verdade, pares = G.renomeacoes(r)
    assert [l["de"] for l in de_verdade] == ["A.Novo"]
    assert [(antes["de"], agora["de"]) for antes, agora in pares] == [("A.Original", "A.Renomeado")]


# ------------------------------------------------------------------ politica
def test_sem_g3_na_politica_o_veredito_e_o_de_antes():
    """A regra quebrada, mesmo nova, nao muda o veredito de quem nao ligou o gate."""
    doc = arquitetura([regra([("A.Novo", "I.Repo")])], [regra([])])
    relatorio = G.avaliar({**PERFIL, "politica": {"modo": "relatorio"}}, [estrutura()], INV, G.ler_gitleaksignore(None), [], HOJE, doc)
    assert relatorio.gates == [] and relatorio.codigo == G.OK
    sem = G.avaliar({**PERFIL, "politica": {"modo": "portao", "regras": ["G2"]}}, [estrutura()], INV, G.ler_gitleaksignore(None), [], HOJE, doc)
    assert [g.nome for g in sem.gates] == ["G2"]
    # e sem o gate a etapa continua sendo de aviso: falhada, vira "aviso incompleto"
    falhou = G.avaliar({**PERFIL, "politica": {"modo": "relatorio"}}, [estrutura(Estado.FALHOU)], INV, G.ler_gitleaksignore(None), [], HOJE, doc)
    assert falhou.codigo == G.AVISO_INCOMPLETO


def test_quem_chama_sem_o_documento_continua_funcionando():
    """`avaliar` sem o parametro novo (codigo e testes antigos): G1 e G2 nao dependem dele."""
    v = G.avaliar({**PERFIL, "politica": {"modo": "portao", "regras": ["G2"]}}, [], INV, G.ler_gitleaksignore(None), [], HOJE)
    assert [g.nome for g in v.gates] == ["G2"]


def test_g3_sem_nenhuma_regra_declarada_e_erro_de_configuracao():
    sem_regra = {**PERFIL, "arquitetura": {"camadas": PERFIL["arquitetura"]["camadas"]}}
    assert any("politica.regras tem G3, mas arquitetura.proibido nao declara" in e for e in G.erros_de_politica(sem_regra))
    assert any("tem G3" in e for e in G.erros_de_politica({**PERFIL, "arquitetura": None}))
    assert G.erros_de_politica(PERFIL) == []


def test_o_prumo_yml_com_g3_e_sem_regra_nem_comeca_a_corrida():
    texto = "dotnet:\n  solution: P.sln\npolitica:\n  modo: portao\n  regras: [G1, G3]\n"
    with pytest.raises(C.ErroDeConfiguracao, match="politica.regras tem G3, mas arquitetura.proibido"):
        C.ler(texto, frozenset(C.ETAPAS_PADRAO))
    completo = (texto + "arquitetura:\n  camadas:\n    a:\n      assemblies: [A]\n    b:\n      assemblies: [B]\n"
                "  proibido:\n    - de: a\n      para: b\n")
    assert C.ler(completo, frozenset(C.ETAPAS_PADRAO))["politica"]["regras"] == ["G1", "G3"]
