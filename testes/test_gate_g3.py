"""Gate G3 (AB#10909, ADR-0024): dependencia proibida NOVA reprova; a que ja existia no commit base nao.

Um teste por linha da tabela do G3 em docs/referencia.md, mais a regra da renomeacao. Nada aqui roda processo:
o `arquitetura.json` e montado a mao, no formato que a etapa `estrutura` grava.
"""
from __future__ import annotations

from datetime import date

import pytest

from depsnitch import configuracao as C
from depsnitch import gates as G
from depsnitch.arquitetura import comparacao as CP
from depsnitch.nucleo import Estado, Resultado

HOJE = date(2026, 11, 30)
PERFIL = {"dotnet": {"solution": "App.sln"},
          "arquitetura": {"camadas": {"aplicacao": {"assemblies": ["App"]}, "infra": {"assemblies": ["Infra"]}},
                          "proibido": [{"de": "aplicacao", "para": "infra"}]},
          "politica": {"modo": "portao", "regras": ["G3"]}}
INV = {"tem_dotnet": True, "sln": 1, "csproj": 2}
BASE = {"estado": "comBase", "commit": "b" * 40, "ramo": "origin/main", "origem": "cache"}


def estrutura(estado=Estado.OK, msg="3 de 3 projeto(s) lido(s)"):
    return Resultado("depsnitch-estrutura", "arquitetura", estado, 1, msg)


def regra(ligacoes, de="aplicacao", para="infra"):
    return {"de": de, "para": para, "violacoes": len(ligacoes), "ligacoesDeGerados": 0, "ligacoesEmExcecao": 0, "excecoes": [],
            "ligacoes": [{"de": a, "para": b, "arquivo": f"src/{a}.cs", "linha": 7} for a, b in ligacoes]}


LIMIARES = {"complexidadeDeFonte": 15, "complexidadeIl": 20, "linhasLogicas": 20, "parametros": 5, "distancia": 0.7,
            "profundidadeDeHeranca": 6, "dependenciasDoTipo": 50, "lcom": 0.8, "lcomHs": 1.0}


def arquitetura(agora, antes, linha_de_base=BASE, ciclos=(), ciclos_antes=(), metodos=(), metodos_antes=(), tipos=(), tipos_antes=()):
    """O documento da corrida, comparado com o da base. `agora` e `antes` sao listas de regras; `ciclos` e
    `ciclos_antes`, os ciclos entre namespaces de cada lado; `metodos` e `tipos`, os de cada lado."""
    def doc_de(regras, cs, ms, ts):
        return {"limiares": LIMIARES, "regrasDeCamada": regras, "tipos": [dict(t) for t in ts], "metodos": [dict(m) for m in ms],
                "ciclos": {"namespaces": [list(c) for c in cs], "tipos": []}}
    doc = CP.comparar(doc_de(agora, ciclos, metodos, tipos),
                      doc_de(antes, ciclos_antes, metodos_antes, tipos_antes) if antes is not None else None)
    doc["linhaDeBase"] = linha_de_base
    return doc


def metodo(nome, acima, tipo="Loja.Pedidos", fonte=4, il=5, linhas=8, parametros=1, gerado=False):
    return {"tipo": tipo, "nome": nome, "assembly": "Loja", "arquivo": "src/Pedidos.cs", "linha": 30, "gerado": gerado,
            "complexidadeDeFonte": fonte, "complexidadeIl": il, "linhasLogicas": linhas, "parametros": parametros, "acima": list(acima)}


def tipo(nome, acima, ce=10, heranca=1, lcom=0.2, hs=0.3, gerado=False):
    return {"nome": nome, "gerado": gerado, "arquivo": "src/T.cs", "linha": 3, "ce": ce, "profundidadeDeHeranca": heranca,
            "lcom": lcom, "lcomHs": hs, "acima": list(acima)}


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
    assert gate.motivo == ("1 regra(s) e os ciclos conferidos contra o commit base bbbbbbbbbbbb: nenhuma ligacao proibida nova "
                           "(1 ja existia(m), 0 corrigida(s)) e nenhum namespace entrou em ciclo (0 ja estava(m), 0 saiu(iram)); "
                           "nenhum metodo ou tipo passou de limiar (0 que ja estava(m) acima piorou(aram), 0 saiu(iram))")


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
    for doc in (None, {}, {"tipos": []}, {"regrasDeCamada": []}):
        assert g3(doc)[1].estado == G.NAO_EXECUTADO


def test_documento_comparado_antes_de_o_depsnitch_olhar_ciclo_nao_passa():
    """Um arquitetura.json com a comparacao so de ligacoes (formato de antes do ADR-0025) nao prova nada sobre ciclo."""
    doc = arquitetura([regra([])], [regra([])])
    for chave in ("namespacesQueEntraramEmCiclo", "namespacesQueSairamDeCiclo", "namespacesQueJaEstavamEmCiclo"):
        doc["comparacao"].pop(chave)
    _, gate = g3(doc)
    assert gate.estado == G.NAO_EXECUTADO and "nao olhou os ciclos" in gate.motivo


def test_sem_nenhuma_regra_declarada_o_gate_confere_os_ciclos():
    """O ciclo nao depende de configuracao: G3 ligado sem `arquitetura.proibido` tem o que conferir."""
    _, limpo = g3(arquitetura([], []))
    assert limpo.estado == G.PASSOU and limpo.motivo.startswith("0 regra(s) e os ciclos conferidos")
    v, novo = g3(arquitetura([], [], ciclos=[("Loja.A", "Loja.B")]))
    assert novo.estado == G.REPROVADO and v.codigo == G.REPROVA


# ------------------------------------------------------------------ ciclo entre namespaces (ADR-0025)
def test_namespace_que_entra_em_ciclo_reprova_e_o_cartao_diz_com_quem():
    v, gate = g3(arquitetura([regra([])], [regra([])], ciclos=[("Loja.A", "Loja.B", "Loja.C")], ciclos_antes=[("Loja.A", "Loja.B")]))
    assert gate.estado == G.REPROVADO and v.codigo == G.REPROVA
    assert gate.motivo == "1 namespace(s) que entraram em ciclo nesta branch, em relacao ao commit base bbbbbbbbbbbb"
    assert gate.detalhes == ["CICLO NOVO: o namespace Loja.C entrou em ciclo com Loja.A, Loja.B"]


def test_ciclo_que_ja_existia_nao_reprova():
    _, gate = g3(arquitetura([regra([])], [regra([])], ciclos=[("Loja.A", "Loja.B")], ciclos_antes=[("Loja.A", "Loja.B")]))
    assert gate.estado == G.PASSOU and "nenhum namespace entrou em ciclo (2 ja estava(m), 0 saiu(iram))" in gate.motivo


def test_desfazer_um_ciclo_passa_e_o_motivo_conta_quem_saiu():
    _, gate = g3(arquitetura([regra([])], [regra([])], ciclos_antes=[("Loja.A", "Loja.B")]))
    assert gate.estado == G.PASSOU and "(0 ja estava(m), 2 saiu(iram))" in gate.motivo


def test_ligacao_nova_e_ciclo_novo_juntos_aparecem_os_dois_no_motivo():
    _, gate = g3(arquitetura([regra([("A.Novo", "I.Repo")])], [regra([])], ciclos=[("Loja.A", "Loja.B")]))
    assert gate.motivo == ("1 ligacao(oes) proibida(s) nova(s), 2 namespace(s) que entraram em ciclo nesta branch, "
                           "em relacao ao commit base bbbbbbbbbbbb")
    assert [d.split(":")[0] for d in gate.detalhes] == ["CICLO NOVO", "CICLO NOVO", "NOVA"]


def test_ciclo_grande_o_cartao_mostra_quatro_vizinhos_e_conta_o_resto():
    grande = tuple(f"Loja.N{i}" for i in range(8))
    _, gate = g3(arquitetura([regra([])], [regra([])], ciclos=[grande], ciclos_antes=[grande[1:]]))
    assert gate.detalhes == ["CICLO NOVO: o namespace Loja.N0 entrou em ciclo com Loja.N1, Loja.N2, Loja.N3, Loja.N4 e mais 3"]


def test_renomeacao_de_tipo_nao_desconta_ciclo_novo():
    """A regra da renomeacao e das ligacoes proibidas. Ciclo novo reprova de qualquer jeito."""
    _, gate = g3(arquitetura([regra([("A.NomeNovo", "I.Repo")])], [regra([("A.NomeVelho", "I.Repo")])], ciclos=[("Loja.A", "Loja.B")]))
    assert gate.estado == G.REPROVADO and gate.motivo.startswith("2 namespace(s) que entraram em ciclo")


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


def test_g3_sem_nenhuma_regra_declarada_e_aceito():
    """Era erro de configuracao ate o ADR-0025. Com o ciclo no gate, o G3 tem o que conferir sem regra nenhuma."""
    sem_regra = {**PERFIL, "arquitetura": {"camadas": PERFIL["arquitetura"]["camadas"]}}
    assert G.erros_de_politica(sem_regra) == [] and G.erros_de_politica({**PERFIL, "arquitetura": None}) == []
    assert G.erros_de_politica(PERFIL) == []


def test_o_depsnitch_yml_so_com_g3_na_politica_e_valido():
    texto = "dotnet:\n  solution: P.sln\npolitica:\n  modo: portao\n  regras: [G1, G3]\n"
    assert C.ler(texto, frozenset(C.ETAPAS_PADRAO))["politica"]["regras"] == ["G1", "G3"]
    with pytest.raises(C.ErroDeConfiguracao, match="regras desconhecidas"):
        C.ler(texto.replace("G3", "G9"), frozenset(C.ETAPAS_PADRAO))     # o G4 existe desde AB#155


# ------------------------------------------------------------------ limiar cruzado (ADR-0026)
def test_metodo_que_passou_do_limiar_nesta_branch_reprova_e_o_cartao_diz_o_numero_e_o_limiar():
    v, gate = g3(arquitetura([regra([])], [regra([])], metodos=[metodo("Fechar()", ["linhasLogicas"], linhas=34)]))
    assert gate.estado == G.REPROVADO and v.codigo == G.REPROVA
    assert gate.motivo == "1 metodo(s) ou tipo(s) que passaram de um limiar nesta branch, em relacao ao commit base bbbbbbbbbbbb"
    assert gate.detalhes == ["LIMIAR: o metodo Loja.Pedidos.Fechar() passou de linhasLogicas 34 (limiar 20) em src/Pedidos.cs:30"]


def test_metodo_que_ja_estava_acima_e_cresceu_nao_reprova():
    """Aprovado pelo Daniel em 30/11: quem ja estava acima e piorou aparece marcado, e nao reprova."""
    _, gate = g3(arquitetura([regra([])], [regra([])], metodos=[metodo("Fechar()", ["linhasLogicas"], linhas=60)],
                             metodos_antes=[metodo("Fechar()", ["linhasLogicas"], linhas=34)]))
    assert gate.estado == G.PASSOU and "(1 que ja estava(m) acima piorou(aram), 0 saiu(iram))" in gate.motivo


def test_metodo_ja_acima_que_passa_de_OUTRO_limiar_reprova_por_esse():
    _, gate = g3(arquitetura([regra([])], [regra([])],
                             metodos=[metodo("Fechar()", ["linhasLogicas", "parametros"], linhas=34, parametros=7)],
                             metodos_antes=[metodo("Fechar()", ["linhasLogicas"], linhas=34, parametros=5)]))
    assert gate.estado == G.REPROVADO
    assert gate.detalhes == ["LIMIAR: o metodo Loja.Pedidos.Fechar() passou de parametros 7 (limiar 5) em src/Pedidos.cs:30"]


def test_tipo_que_passou_do_limiar_reprova_com_o_numero_do_campo_certo():
    _, gate = g3(arquitetura([regra([])], [regra([])], tipos=[tipo("Loja.Tudo", ["dependenciasDoTipo"], ce=73)],
                             tipos_antes=[tipo("Loja.Tudo", [], ce=48)]))
    assert gate.estado == G.REPROVADO
    assert gate.detalhes == ["LIMIAR: o tipo Loja.Tudo passou de dependenciasDoTipo 73 (limiar 50) em src/T.cs:3"]


def test_metodo_e_tipo_gerados_acima_do_limiar_nao_reprovam():
    _, gate = g3(arquitetura([regra([])], [regra([])], metodos=[metodo("Chamar()", ["parametros"], parametros=9, gerado=True)],
                             tipos=[tipo("Cliente.Canal", ["dependenciasDoTipo"], ce=140, gerado=True)]))
    assert gate.estado == G.PASSOU


def test_metodo_que_saiu_do_limiar_passa_e_o_motivo_conta():
    _, gate = g3(arquitetura([regra([])], [regra([])], metodos_antes=[metodo("Fechar()", ["linhasLogicas"], linhas=34)]))
    assert gate.estado == G.PASSOU and "(0 que ja estava(m) acima piorou(aram), 1 saiu(iram))" in gate.motivo


def test_os_tres_motivos_juntos_aparecem_no_gate():
    _, gate = g3(arquitetura([regra([("A.Novo", "I.Repo")])], [regra([])], ciclos=[("Loja.A", "Loja.B")],
                             metodos=[metodo("Fechar()", ["parametros"], parametros=8)]))
    assert gate.motivo == ("1 ligacao(oes) proibida(s) nova(s), 2 namespace(s) que entraram em ciclo, "
                           "1 metodo(s) ou tipo(s) que passaram de um limiar nesta branch, em relacao ao commit base bbbbbbbbbbbb")
    assert [d.split(":")[0] for d in gate.detalhes] == ["CICLO NOVO", "CICLO NOVO", "NOVA", "LIMIAR"]


def test_muitos_que_cruzaram_o_cartao_lista_dez_e_conta_o_resto():
    ms = [metodo(f"M{i:02}()", ["parametros"], parametros=6) for i in range(14)]
    _, gate = g3(arquitetura([regra([])], [regra([])], metodos=ms))
    assert sum(d.startswith("LIMIAR:") for d in gate.detalhes) == 10
    assert gate.detalhes[-1].startswith("e mais 4 metodo(s) ou tipo(s) que passaram de um limiar")


def test_documento_comparado_antes_de_o_depsnitch_olhar_limiar_nao_passa():
    doc = arquitetura([regra([])], [regra([])])
    for chave in [k for k in doc["comparacao"] if k.startswith(("metodos", "tipos"))]:
        doc["comparacao"].pop(chave)
    _, gate = g3(doc)
    assert gate.estado == G.NAO_EXECUTADO and "nao olhou os limiares" in gate.motivo
