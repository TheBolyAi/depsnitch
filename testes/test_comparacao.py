"""Comparacao com a linha de base (AB#10908, ADR-0023): o que a branch criou, o que ela herdou e o que ela corrigiu,
nas regras de dependencia proibida entre camadas."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from depsnitch import etapa_estrutura as E
from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import analise
from depsnitch.arquitetura import comparacao as CP

FIXTURE = Path(__file__).parent / "fixtures" / "arq"
ESTRUTURA = json.loads((FIXTURE / "estrutura.json").read_text(encoding="utf-8"))


def _regra(de, para, ligacoes):
    return {"de": de, "para": para, "violacoes": len(ligacoes), "ligacoesDeGerados": 0, "ligacoesEmExcecao": 0, "excecoes": [],
            "ligacoes": [{"de": a, "para": b, "arquivo": f"src/{a}.cs", "linha": 1} for a, b in ligacoes]}


def _doc(*regras, gerados=()):
    return {"regrasDeCamada": list(regras), "tipos": [{"nome": g, "gerado": True} for g in gerados]}


# ------------------------------------------------------------------ nova, existente e corrigida
def test_ligacao_que_nao_estava_na_base_e_nova_e_a_que_estava_e_existente():
    base = _doc(_regra("aplicacao", "infra", [("A.Antigo", "I.Repo")]))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.Antigo", "I.Repo"), ("A.Novo", "I.Repo")])), base)
    (regra,) = doc["regrasDeCamada"]
    assert [(l["de"], l["estado"]) for l in regra["ligacoes"]] == [("A.Antigo", "existente"), ("A.Novo", "nova")]
    assert regra["novas"] == 1 and regra["corrigidas"] == []
    assert doc["comparacao"] == {"estado": "comparado", "ligacoesNovas": 1, "ligacoesExistentes": 1, "ligacoesCorrigidas": 0,
                                 "namespacesQueEntraramEmCiclo": [], "namespacesQueSairamDeCiclo": [], "namespacesQueJaEstavamEmCiclo": 0,
                                 "metodosQueCruzaramLimiar": 0, "metodosQuePioraram": 0, "metodosQueSairamDoLimiar": 0,
                                 "tiposQueCruzaramLimiar": 0, "tiposQuePioraram": 0, "tiposQueSairamDoLimiar": 0}
    assert regra["violacoes"] == 2                                   # a comparacao nao mexe no que ja estava contado


def test_ligacao_que_estava_na_base_e_saiu_e_corrigida():
    base = _doc(_regra("aplicacao", "infra", [("A.X", "I.Repo"), ("A.Y", "I.Fila")]))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.Y", "I.Fila")])), base)
    (regra,) = doc["regrasDeCamada"]
    assert regra["corrigidas"] == [{"de": "A.X", "para": "I.Repo"}] and regra["novas"] == 0
    c = doc["comparacao"]
    assert (c["ligacoesNovas"], c["ligacoesExistentes"], c["ligacoesCorrigidas"]) == (0, 1, 1)


def test_o_mesmo_tipo_usando_outro_tipo_da_camada_proibida_e_ligacao_nova():
    """A identidade e o par: A.X ja usava I.Repo; passar a usar tambem I.Fila e uma ligacao a mais."""
    base = _doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")]))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", "I.Fila"), ("A.X", "I.Repo")])), base)
    assert [(l["para"], l["estado"]) for l in doc["regrasDeCamada"][0]["ligacoes"]] == [("I.Fila", "nova"), ("I.Repo", "existente")]


def test_mover_o_tipo_de_arquivo_nao_cria_ligacao_nova():
    base = _doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")]))
    agora = _doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")]))
    agora["regrasDeCamada"][0]["ligacoes"][0].update(arquivo="src/outra/pasta/X.cs", linha=90)
    assert CP.comparar(agora, base)["comparacao"]["ligacoesNovas"] == 0


def test_renomear_o_tipo_da_uma_nova_e_uma_corrigida():
    """Limite conhecido e documentado: para o binario, o tipo renomeado e outro tipo."""
    base = _doc(_regra("aplicacao", "infra", [("A.Antes", "I.Repo")]))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.Depois", "I.Repo")])), base)
    assert (doc["comparacao"]["ligacoesNovas"], doc["comparacao"]["ligacoesCorrigidas"]) == (1, 1)


def test_cada_regra_e_comparada_com_a_mesma_regra_da_base():
    """A mesma ligacao em duas regras nao se mistura: e nova numa e existente na outra."""
    base = _doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")]), _regra("api", "infra", []))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")]), _regra("api", "infra", [("W.C", "I.Repo")])), base)
    assert [r["novas"] for r in doc["regrasDeCamada"]] == [0, 1]


def test_regra_que_a_base_nao_tem_conta_como_regra_sem_ligacao_na_base():
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")])), _doc())
    assert doc["regrasDeCamada"][0]["novas"] == 1 and doc["regrasDeCamada"][0]["corrigidas"] == []


# ------------------------------------------------------------------ sem base
def test_sem_base_nenhuma_ligacao_e_marcada():
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")])), None)
    (regra,) = doc["regrasDeCamada"]
    assert doc["comparacao"] == {"estado": "semBase"}
    assert "estado" not in regra["ligacoes"][0] and "novas" not in regra and "corrigidas" not in regra


def test_comparar_de_novo_sem_base_apaga_a_marca_de_uma_comparacao_anterior():
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")])), _doc(_regra("aplicacao", "infra", [])))
    assert doc["regrasDeCamada"][0]["ligacoes"][0]["estado"] == "nova"
    CP.comparar(doc, None)
    assert "estado" not in doc["regrasDeCamada"][0]["ligacoes"][0] and "novas" not in doc["regrasDeCamada"][0]


# ------------------------------------------------------------------ tipo gerado com nome que muda entre builds
def test_tipo_gerado_com_nome_que_muda_de_um_build_para_o_outro_nao_vira_nova_nem_corrigida():
    """O nome do tipo do [GeneratedRegex] leva um hash que mudou entre dois builds do mesmo commit (medido no
    piloto em 30/11). A base e compilada numa pasta e a branch em outra."""
    la, aqui = "I.<RegexGenerator_g>F486__Limpar_0", "I.<RegexGenerator_g>FA9E__Limpar_0"
    base = _doc(_regra("aplicacao", "infra", [("A.X", la)]), gerados=[la])
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", aqui)]), gerados=[aqui]), base)
    c = doc["comparacao"]
    assert (c["ligacoesNovas"], c["ligacoesExistentes"], c["ligacoesCorrigidas"]) == (0, 1, 0)


def test_uma_ligacao_a_mais_para_tipo_gerado_ainda_e_nova():
    """Sem o nome, a identidade se repete: quem decide e a contagem."""
    la = ["I.<G>AAA__R_0"]
    aqui = ["I.<G>BBB__R_0", "I.<G>BBB__S_1"]
    base = _doc(_regra("aplicacao", "infra", [("A.X", la[0])]), gerados=la)
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", aqui[0]), ("A.X", aqui[1])]), gerados=aqui), base)
    assert (doc["comparacao"]["ligacoesNovas"], doc["comparacao"]["ligacoesExistentes"]) == (1, 1)


# ------------------------------------------------------------------ na fixture, de ponta a ponta
CAMADAS = {"dominio": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]}, "servicos": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]}}
REGRA = [("servicos", "dominio")]


def _sem_uma_ligacao(estrutura):
    """A estrutura da fixture sem a primeira dependencia de um tipo de servicos para um de dominio: e a "base"."""
    doc = analise.analisar(estrutura, camadas=CAMADAS, proibido=REGRA)
    alvo = doc["regrasDeCamada"][0]["ligacoes"][0]
    antes = copy.deepcopy(estrutura)
    for a in antes["assemblies"]:
        for t in a["tipos"]:
            if t["nome"] == alvo["de"]:
                t["dependencias"] = [d for d in t["dependencias"] if d["tipo"] != alvo["para"]]
    return antes, alvo


def test_a_ligacao_que_a_branch_criou_e_a_unica_nova():
    antes, alvo = _sem_uma_ligacao(ESTRUTURA)
    doc = analise.analisar(ESTRUTURA, camadas=CAMADAS, proibido=REGRA)
    CP.comparar(doc, analise.analisar(antes, camadas=CAMADAS, proibido=REGRA))
    regra = doc["regrasDeCamada"][0]
    assert [(l["de"], l["para"]) for l in regra["ligacoes"] if l["estado"] == "nova"] == [(alvo["de"], alvo["para"])]
    assert regra["novas"] == 1 and doc["comparacao"]["ligacoesExistentes"] == regra["violacoes"] - 1


def test_a_ligacao_que_a_branch_tirou_e_a_unica_corrigida():
    depois, alvo = _sem_uma_ligacao(ESTRUTURA)
    doc = analise.analisar(depois, camadas=CAMADAS, proibido=REGRA)
    CP.comparar(doc, analise.analisar(ESTRUTURA, camadas=CAMADAS, proibido=REGRA))
    assert doc["regrasDeCamada"][0]["corrigidas"] == [{"de": alvo["de"], "para": alvo["para"]}]
    assert doc["comparacao"]["ligacoesNovas"] == 0


def test_branch_que_nao_mexeu_em_nada_nao_tem_nova_nem_corrigida():
    doc = analise.analisar(ESTRUTURA, camadas=CAMADAS, proibido=REGRA)
    CP.comparar(doc, analise.analisar(ESTRUTURA, camadas=CAMADAS, proibido=REGRA))
    assert (doc["comparacao"]["ligacoesNovas"], doc["comparacao"]["ligacoesCorrigidas"]) == (0, 0)
    assert all(l["estado"] == "existente" for l in doc["regrasDeCamada"][0]["ligacoes"])


# ------------------------------------------------------------------ achado e relatorio
def test_o_achado_diz_quantas_sao_novas_so_quando_houve_comparacao():
    antes, _ = _sem_uma_ligacao(ESTRUTURA)
    doc = analise.analisar(ESTRUTURA, camadas=CAMADAS, proibido=REGRA)
    n = doc["regrasDeCamada"][0]["violacoes"]
    sem = [a.titulo for a in E.achados_da_analise(doc) if a.regra == "dependencia-proibida"]
    assert sem == [f"Dependencia proibida: a camada servicos usa a camada dominio em {n} ligacao(oes)"]
    CP.comparar(doc, analise.analisar(antes, camadas=CAMADAS, proibido=REGRA))
    com = [a.titulo for a in E.achados_da_analise(doc) if a.regra == "dependencia-proibida"]
    assert com == [f"Dependencia proibida: a camada servicos usa a camada dominio em {n} ligacao(oes), 1 nova(s) nesta branch"]


def test_relatorio_poe_as_novas_primeiro_e_marca_cada_uma():
    base = _doc(_regra("aplicacao", "infra", [("A.Antigo", "I.Repo"), ("A.Saiu", "I.Repo")]))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.Antigo", "I.Repo"), ("A.Novo", "I.Repo")])), base)
    html = RA.regras_de_camada_html(doc)
    assert "<b>Esta branch criou 1 ligação(ões) proibida(s) e corrigiu 1.</b> Outras 1 já existiam no commit base." in html
    assert "<b>1 nova(s) nesta branch</b>, 1 já existia(m)." in html
    assert "<span class='arq-selo arq-erro'>nova</span> <span class='arq-nome'>A.Novo</span>" in html
    assert html.index("A.Novo") < html.index("A.Antigo")                      # a nova vem antes, embora venha depois na lista
    assert "Corrigidas nesta branch: 1" in html and "<span class='arq-nome'>A.Saiu</span> usava <span class='arq-nome'>I.Repo</span>" in html


def test_relatorio_de_regra_quebrada_so_por_ligacao_antiga_diz_que_nenhuma_e_da_branch():
    base = _doc(_regra("aplicacao", "infra", [("A.Antigo", "I.Repo")]))
    html = RA.regras_de_camada_html(CP.comparar(_doc(_regra("aplicacao", "infra", [("A.Antigo", "I.Repo")])), base))
    assert "Nenhuma é desta branch: todas já existiam." in html and "arq-erro'>nova<" not in html
    assert "Esta branch criou 0 ligação(ões) proibida(s) e corrigiu 0." in html


def test_relatorio_de_regra_cumprida_mostra_o_que_foi_corrigido():
    base = _doc(_regra("aplicacao", "infra", [("A.Saiu", "I.Repo")]))
    html = RA.regras_de_camada_html(CP.comparar(_doc(_regra("aplicacao", "infra", [])), base))
    assert "cumprida</span>, nenhuma ligação." in html and "Corrigidas nesta branch: 1" in html


def test_relatorio_sem_base_diz_que_nao_da_para_saber_o_que_e_novo():
    html = RA.regras_de_camada_html(CP.comparar(_doc(_regra("aplicacao", "infra", [("A.X", "I.Repo")])), None))
    assert "Sem linha de base, não dá para dizer quais ligações são desta branch" in html
    assert "nova" not in html.replace("não dá", "") and "Corrigidas" not in html


@pytest.mark.parametrize("quantas", [11, 25])
def test_muitas_corrigidas_mostram_dez_e_contam_o_resto(quantas):
    base = _doc(_regra("aplicacao", "infra", [(f"A.T{i:02}", "I.Repo") for i in range(quantas)]))
    html = RA.regras_de_camada_html(CP.comparar(_doc(_regra("aplicacao", "infra", [])), base))
    assert f"Corrigidas nesta branch: {quantas}" in html and f"e mais {quantas - 10}" in html and "A.T10" not in html


# ------------------------------------------------------------------ ciclo entre namespaces (AB#10910, ADR-0025)
def _com_ciclos(*ciclos):
    return {"regrasDeCamada": [], "tipos": [], "ciclos": {"namespaces": [list(c) for c in ciclos], "tipos": []}}


def _ciclo(doc):
    c = doc["comparacao"]
    return c["namespacesQueEntraramEmCiclo"], c["namespacesQueSairamDeCiclo"], c["namespacesQueJaEstavamEmCiclo"]


def test_namespace_que_nao_estava_em_ciclo_nenhum_e_passa_a_estar_e_novo():
    doc = CP.comparar(_com_ciclos(("Loja.A", "Loja.B")), _com_ciclos())
    assert _ciclo(doc) == (["Loja.A", "Loja.B"], [], 0)


def test_ciclo_que_ja_existia_no_commit_base_nao_tem_namespace_novo():
    doc = CP.comparar(_com_ciclos(("Loja.A", "Loja.B")), _com_ciclos(("Loja.A", "Loja.B")))
    assert _ciclo(doc) == ([], [], 2)


def test_ciclo_que_cresceu_so_acusa_o_namespace_que_entrou():
    """A e B ja estavam em ciclo; a branch pos C no meio. So C e novo: quem herdou o ciclo nao e culpado por ele."""
    doc = CP.comparar(_com_ciclos(("Loja.A", "Loja.B", "Loja.C")), _com_ciclos(("Loja.A", "Loja.B")))
    assert _ciclo(doc) == (["Loja.C"], [], 2)


def test_dois_ciclos_que_viraram_um_nao_tem_namespace_novo():
    """A pergunta e por namespace: todos ja estavam em algum ciclo. Juntar dois ciclos piora, mas nao e "namespace novo"."""
    doc = CP.comparar(_com_ciclos(("A", "B", "C", "D")), _com_ciclos(("A", "B"), ("C", "D")))
    assert _ciclo(doc) == ([], [], 4)


def test_namespace_que_saiu_de_ciclo_aparece_como_saida():
    doc = CP.comparar(_com_ciclos(), _com_ciclos(("Loja.A", "Loja.B")))
    assert _ciclo(doc) == ([], ["Loja.A", "Loja.B"], 0)


def test_namespace_que_trocou_de_ciclo_nao_e_novo():
    doc = CP.comparar(_com_ciclos(("A", "C")), _com_ciclos(("A", "B")))
    assert _ciclo(doc) == (["C"], ["B"], 1)


def test_renomear_um_namespace_em_ciclo_faz_o_novo_entrar_e_o_antigo_sair():
    """Limite conhecido e documentado."""
    doc = CP.comparar(_com_ciclos(("Loja.A", "Loja.Novo")), _com_ciclos(("Loja.A", "Loja.Velho")))
    assert _ciclo(doc) == (["Loja.Novo"], ["Loja.Velho"], 1)


def test_sem_base_a_comparacao_nao_fala_de_ciclo():
    doc = CP.comparar(_com_ciclos(("Loja.A", "Loja.B")), None)
    assert doc["comparacao"] == {"estado": "semBase"}


def test_documento_sem_a_chave_ciclos_e_tratado_como_sem_ciclo():
    doc = CP.comparar({"regrasDeCamada": [], "tipos": []}, {"regrasDeCamada": [], "tipos": []})
    assert _ciclo(doc) == ([], [], 0)


def test_ciclo_entre_tipos_nao_entra_na_comparacao():
    agora = {"regrasDeCamada": [], "tipos": [], "ciclos": {"namespaces": [], "tipos": [["N.A", "N.B"]]}}
    assert _ciclo(CP.comparar(agora, _com_ciclos())) == ([], [], 0)


def test_na_fixture_o_ciclo_que_ja_existe_nao_e_novo_e_tirado_da_base_vira_novo():
    """A fixture tem o ciclo Fx.Nucleo.Ciclo.Ida <-> Fx.Nucleo.Ciclo.Volta."""
    doc = analise.analisar(ESTRUTURA)
    assert _ciclo(CP.comparar(analise.analisar(ESTRUTURA), doc)) == ([], [], 2)
    antes = copy.deepcopy(ESTRUTURA)
    for a in antes["assemblies"]:                                   # a "base": sem a dependencia de Volta para Ida
        for t in a["tipos"]:
            if t["namespace"] == "Fx.Nucleo.Ciclo.Volta":
                t["dependencias"] = [d for d in t["dependencias"] if not d["tipo"].startswith("Fx.Nucleo.Ciclo.Ida.")]
    base = analise.analisar(antes)
    assert base["ciclos"]["namespaces"] == []
    assert _ciclo(CP.comparar(analise.analisar(ESTRUTURA), base)) == (["Fx.Nucleo.Ciclo.Ida", "Fx.Nucleo.Ciclo.Volta"], [], 0)


def test_o_achado_de_ciclo_diz_quantos_entraram_so_quando_houve_comparacao():
    doc = analise.analisar(ESTRUTURA)
    assert [a.titulo for a in E.achados_da_analise(doc) if a.regra == "ciclo-de-namespace"] == [
        "Ciclo entre 2 namespaces: Fx.Nucleo.Ciclo.Ida, Fx.Nucleo.Ciclo.Volta"]
    CP.comparar(doc, _com_ciclos(("Fx.Nucleo.Ciclo.Ida", "Outro")))
    assert [a.titulo for a in E.achados_da_analise(doc) if a.regra == "ciclo-de-namespace"] == [
        "Ciclo entre 2 namespaces: Fx.Nucleo.Ciclo.Ida, Fx.Nucleo.Ciclo.Volta (1 entraram nesta branch)"]


def test_relatorio_marca_o_namespace_que_entrou_e_diz_quem_saiu():
    doc = analise.analisar(ESTRUTURA)
    CP.comparar(doc, _com_ciclos(("Fx.Nucleo.Ciclo.Ida", "Fx.Antigo")))
    html = RA.ciclos_html(doc)
    assert "Fx.Nucleo.Ciclo.Ida, <b>Fx.Nucleo.Ciclo.Volta</b> (entrou nesta branch)" in html
    assert "<b>Esta branch pôs 1 namespace(s) em ciclo:</b> Fx.Nucleo.Ciclo.Volta." in html
    assert "Saíram de ciclo: Fx.Antigo." in html and "1 já estava(m) em ciclo no commit base." in html


def test_relatorio_sem_namespace_novo_diz_que_nenhum_entrou():
    doc = analise.analisar(ESTRUTURA)
    CP.comparar(doc, analise.analisar(ESTRUTURA))
    html = RA.ciclos_html(doc)
    assert "Nenhum namespace entrou em ciclo nesta branch." in html and "entrou nesta branch)" not in html


def test_relatorio_sem_comparacao_mostra_os_ciclos_como_antes():
    doc = analise.analisar(ESTRUTURA)
    antes = RA.ciclos_html(doc)
    assert "nesta branch" not in antes and RA.ciclos_html(CP.comparar(doc, None)) == antes


def test_relatorio_sem_ciclo_nenhum_ainda_diz_quem_saiu():
    doc = CP.comparar(_com_ciclos(), _com_ciclos(("Loja.A", "Loja.B")))
    html = RA.ciclos_html(doc)
    assert "Nenhum ciclo de dependência." in html and "Saíram de ciclo: Loja.A, Loja.B." in html


def test_namespace_global_aparece_com_nome_no_relatorio():
    html = RA.ciclos_html(CP.comparar(_com_ciclos(("", "Loja.A")), _com_ciclos()))
    assert "(namespace global), Loja.A." in html


# ------------------------------------------------------------------ limiar cruzado (AB#10911, ADR-0026)
def _m(nome, acima, tipo="Loja.Pedidos", fonte=4, il=5, linhas=8, parametros=1, gerado=False):
    return {"tipo": tipo, "nome": nome, "assembly": "Loja", "arquivo": "src/P.cs", "linha": 30, "gerado": gerado,
            "complexidadeDeFonte": fonte, "complexidadeIl": il, "linhasLogicas": linhas, "parametros": parametros, "acima": list(acima)}


def _t(nome, acima, ce=10, heranca=1, lcom=0.2, hs=0.3, gerado=False):
    return {"nome": nome, "gerado": gerado, "ce": ce, "profundidadeDeHeranca": heranca, "lcom": lcom, "lcomHs": hs, "acima": list(acima)}


def _lim(metodos=(), tipos=()):
    return {"regrasDeCamada": [], "metodos": [dict(m) for m in metodos], "tipos": [dict(t) for t in tipos]}


def _marcas(doc, lista="metodos"):
    return [(i["nome"], i["cruzou"], i["piorou"]) for i in doc[lista]]


def test_metodo_que_nao_estava_na_lista_da_base_cruzou_todos_os_limiares_em_que_esta_acima():
    """A lista da base so tem quem estava acima de algum limiar: quem nao esta la estava no limiar ou abaixo, ou nao existia."""
    doc = CP.comparar(_lim([_m("Fechar()", ["linhasLogicas", "parametros"], linhas=30, parametros=7)]), _lim())
    assert _marcas(doc) == [("Fechar()", ["linhasLogicas", "parametros"], [])]
    assert doc["comparacao"]["metodosQueCruzaramLimiar"] == 1 and doc["comparacao"]["metodosQuePioraram"] == 0


def test_metodo_que_ja_estava_acima_com_o_mesmo_numero_nao_tem_marca():
    m = _m("Fechar()", ["linhasLogicas"], linhas=30)
    assert _marcas(CP.comparar(_lim([m]), _lim([m]))) == [("Fechar()", [], [])]


def test_metodo_que_ja_estava_acima_e_o_numero_subiu_piorou():
    doc = CP.comparar(_lim([_m("Fechar()", ["linhasLogicas"], linhas=45)]), _lim([_m("Fechar()", ["linhasLogicas"], linhas=30)]))
    assert _marcas(doc) == [("Fechar()", [], ["linhasLogicas"])] and doc["comparacao"]["metodosQuePioraram"] == 1


def test_metodo_que_ja_estava_acima_e_o_numero_desceu_sem_sair_do_limiar_nao_tem_marca():
    doc = CP.comparar(_lim([_m("Fechar()", ["linhasLogicas"], linhas=25)]), _lim([_m("Fechar()", ["linhasLogicas"], linhas=30)]))
    assert _marcas(doc) == [("Fechar()", [], [])]


def test_cada_limiar_e_julgado_sozinho():
    """Ja passava de linhas e piorou nele; passou a passar de parametros; complexidade ja passava e ficou igual."""
    antes = _m("Fechar()", ["complexidadeDeFonte", "linhasLogicas"], fonte=18, linhas=30, parametros=5)
    agora = _m("Fechar()", ["complexidadeDeFonte", "linhasLogicas", "parametros"], fonte=18, linhas=41, parametros=6)
    assert _marcas(CP.comparar(_lim([agora]), _lim([antes]))) == [("Fechar()", ["parametros"], ["linhasLogicas"])]


def test_metodo_que_saiu_da_lista_e_contado_como_saida():
    doc = CP.comparar(_lim(), _lim([_m("Fechar()", ["linhasLogicas"], linhas=30)]))
    assert doc["comparacao"]["metodosQueSairamDoLimiar"] == 1 and doc["comparacao"]["metodosQueCruzaramLimiar"] == 0


def test_mudar_a_assinatura_de_um_metodo_que_ja_era_grande_nao_faz_ele_parecer_novo():
    """Ganhou um parametro: o nome com assinatura muda, o metodo e o mesmo. Cresceu junto: piorou, nao cruzou."""
    antes = _m("Fechar(System.Int32)", ["linhasLogicas"], linhas=30)
    agora = _m("Fechar(System.Int32,System.String)", ["linhasLogicas"], linhas=33, parametros=2)
    doc = CP.comparar(_lim([agora]), _lim([antes]))
    assert _marcas(doc) == [("Fechar(System.Int32,System.String)", [], ["linhasLogicas"])]
    assert doc["comparacao"]["metodosQueSairamDoLimiar"] == 0


def test_sobrecarga_nova_ao_lado_da_antiga_e_metodo_novo():
    """A assinatura antiga continua na branch: a outra assinatura e outro metodo, e ele cruzou."""
    antiga = _m("Fechar(System.Int32)", ["linhasLogicas"], linhas=30)
    nova = _m("Fechar(System.Int32,System.String)", ["linhasLogicas"], linhas=33)
    doc = CP.comparar(_lim([antiga, nova]), _lim([antiga]))
    assert _marcas(doc) == [("Fechar(System.Int32)", [], []), ("Fechar(System.Int32,System.String)", ["linhasLogicas"], [])]


def test_mover_ou_renomear_o_tipo_nao_faz_os_metodos_grandes_dele_parecerem_novos():
    antes = _m("Fechar()", ["linhasLogicas"], tipo="Loja.Velho.Pedidos", linhas=30)
    agora = _m("Fechar()", ["linhasLogicas"], tipo="Loja.Novo.Pedidos", linhas=30)
    doc = CP.comparar({**_lim([agora]), "tipos": [_t("Loja.Novo.Pedidos", [])]}, _lim([antes]))
    assert _marcas(doc) == [("Fechar()", [], [])]


def test_metodo_de_mesmo_nome_em_outro_tipo_que_continua_existindo_e_metodo_novo():
    """Loja.A continua na branch: o Fechar() de Loja.B nao e o de Loja.A mudado de lugar."""
    antes = _m("Fechar()", ["linhasLogicas"], tipo="Loja.A", linhas=30)
    agora = [_m("Fechar()", ["linhasLogicas"], tipo="Loja.A", linhas=30), _m("Fechar()", ["linhasLogicas"], tipo="Loja.B", linhas=30)]
    doc = CP.comparar({**_lim(agora), "tipos": [_t("Loja.A", []), _t("Loja.B", [])]}, _lim([antes]))
    assert [(m["tipo"], m["cruzou"]) for m in doc["metodos"]] == [("Loja.A", []), ("Loja.B", ["linhasLogicas"])]


def test_renomear_o_metodo_faz_ele_parecer_novo():
    """Limite conhecido e documentado: so o nome com outra assinatura e casado, nao o nome trocado."""
    doc = CP.comparar(_lim([_m("FecharPedido()", ["linhasLogicas"], linhas=30)]), _lim([_m("Fechar()", ["linhasLogicas"], linhas=30)]))
    assert _marcas(doc) == [("FecharPedido()", ["linhasLogicas"], [])] and doc["comparacao"]["metodosQueSairamDoLimiar"] == 1


def test_metodo_gerado_nao_e_comparado():
    doc = CP.comparar(_lim([_m("Chamar()", ["parametros"], parametros=9, gerado=True)]), _lim())
    assert _marcas(doc) == [("Chamar()", [], [])] and doc["comparacao"]["metodosQueCruzaramLimiar"] == 0


def test_tipo_que_passou_do_limiar_cruzou_e_o_que_ja_passava_e_subiu_piorou():
    agora = [_t("Loja.Tudo", ["dependenciasDoTipo"], ce=73), _t("Loja.Mais", ["dependenciasDoTipo"], ce=90), _t("Loja.Calmo", [])]
    antes = [_t("Loja.Tudo", [], ce=48), _t("Loja.Mais", ["dependenciasDoTipo"], ce=80), _t("Loja.Calmo", [])]
    doc = CP.comparar(_lim(tipos=agora), _lim(tipos=antes))
    assert _marcas(doc, "tipos") == [("Loja.Tudo", ["dependenciasDoTipo"], []), ("Loja.Mais", [], ["dependenciasDoTipo"]), ("Loja.Calmo", [], [])]
    c = doc["comparacao"]
    assert (c["tiposQueCruzaramLimiar"], c["tiposQuePioraram"], c["tiposQueSairamDoLimiar"]) == (1, 1, 0)


@pytest.mark.parametrize("limiar, campo, antes, agora", [
    ("profundidadeDeHeranca", "heranca", 6, 7), ("dependenciasDoTipo", "ce", 60, 61), ("lcom", "lcom", 0.85, 0.9), ("lcomHs", "hs", 1.1, 1.3)])
def test_piorou_compara_o_campo_certo_de_cada_limiar_de_tipo(limiar, campo, antes, agora):
    doc = CP.comparar(_lim(tipos=[_t("Loja.T", [limiar], **{campo: agora})]), _lim(tipos=[_t("Loja.T", [limiar], **{campo: antes})]))
    assert _marcas(doc, "tipos") == [("Loja.T", [], [limiar])]


def test_tipo_novo_acima_do_limiar_cruzou_e_tipo_que_saiu_e_contado():
    doc = CP.comparar(_lim(tipos=[_t("Loja.Novo", ["dependenciasDoTipo"], ce=70)]), _lim(tipos=[_t("Loja.Saiu", ["lcom"], lcom=0.9)]))
    c = doc["comparacao"]
    assert _marcas(doc, "tipos") == [("Loja.Novo", ["dependenciasDoTipo"], [])]
    assert (c["tiposQueCruzaramLimiar"], c["tiposQueSairamDoLimiar"]) == (1, 1)


def test_tipo_que_mudou_de_namespace_e_o_mesmo_tipo():
    doc = CP.comparar(_lim(tipos=[_t("Loja.Novo.Tudo", ["dependenciasDoTipo"], ce=73)]), _lim(tipos=[_t("Loja.Velho.Tudo", ["dependenciasDoTipo"], ce=73)]))
    assert _marcas(doc, "tipos") == [("Loja.Novo.Tudo", [], [])] and doc["comparacao"]["tiposQueSairamDoLimiar"] == 0


def test_tipo_gerado_nao_e_comparado():
    doc = CP.comparar(_lim(tipos=[_t("Cliente.Canal", ["dependenciasDoTipo"], ce=140, gerado=True)]), _lim())
    assert _marcas(doc, "tipos") == [("Cliente.Canal", [], [])] and doc["comparacao"]["tiposQueCruzaramLimiar"] == 0


def test_sem_base_metodo_e_tipo_nao_ganham_marca():
    doc = CP.comparar(_lim([_m("Fechar()", ["linhasLogicas"], linhas=30)], [_t("Loja.Tudo", ["dependenciasDoTipo"], ce=73)]), None)
    assert "cruzou" not in doc["metodos"][0] and "piorou" not in doc["tipos"][0]
    assert not any(k.startswith(("metodos", "tipos")) for k in doc["comparacao"])


def test_na_fixture_com_limiar_mais_baixo_a_base_sem_um_metodo_faz_ele_cruzar():
    """Com complexidade de fonte acima de 3, a fixture tem metodos na lista. Tirando um deles da base, so ele cruzou."""
    doc = analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3})
    alvo = doc["metodos"][0]
    antes = copy.deepcopy(ESTRUTURA)
    for a in antes["assemblies"]:
        for t in a["tipos"]:
            t["metodos"] = [m for m in t["metodos"] if not (t["nome"] == alvo["tipo"] and m["nome"] == alvo["nome"])]
    CP.comparar(doc, analise.analisar(antes, limiares={"complexidadeDeFonte": 3}))
    assert [(m["tipo"], m["nome"]) for m in doc["metodos"] if m["cruzou"]] == [(alvo["tipo"], alvo["nome"])]
    assert doc["comparacao"]["metodosQueCruzaramLimiar"] == 1 and doc["comparacao"]["metodosQuePioraram"] == 0


def test_limiar_mais_apertado_na_branch_nao_faz_tudo_cruzar():
    """A base e medida com os limiares da branch: o que ja passava do limiar novo no commit base nao cruzou."""
    doc = analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3})
    CP.comparar(doc, analise.analisar(ESTRUTURA, limiares={"complexidadeDeFonte": 3}))
    assert doc["metodos"] and doc["comparacao"]["metodosQueCruzaramLimiar"] == 0


# ------------------------------------------------------------------ o relatorio marca quem cruzou e quem piorou
def _para_o_relatorio(m):
    return {**m, "arquivo": "src/P.cs", "linha": 7}


def test_relatorio_de_metodos_poe_primeiro_quem_cruzou_depois_quem_piorou():
    agora = [_m("Antigo()", ["linhasLogicas"], linhas=30), _m("Piorou()", ["linhasLogicas"], linhas=50), _m("Cruzou()", ["parametros"], parametros=7)]
    antes = [_m("Antigo()", ["linhasLogicas"], linhas=30), _m("Piorou()", ["linhasLogicas"], linhas=40)]
    doc = CP.comparar(_lim(agora), _lim(antes))
    html = RA.metodos_que_merecem_olhar(doc["metodos"])
    assert html.index("Cruzou()") < html.index("Piorou()") < html.index("Antigo()")
    assert "<span class='arq-selo arq-erro'>passou nesta branch</span>" in html and "<span class='arq-selo arq-aviso'>piorou</span>" in html
    assert "<b>Nesta branch, 1 método(s) passaram de um limiar</b> e 1 que já estavam acima pioraram." in html


def test_relatorio_de_metodos_sem_mudanca_diz_que_todos_ja_estavam_assim():
    m = _m("Antigo()", ["linhasLogicas"], linhas=30)
    html = RA.metodos_que_merecem_olhar(CP.comparar(_lim([m]), _lim([m]))["metodos"])
    assert "Nenhum passou do limiar nem piorou nesta branch" in html and "passou nesta branch</span>" not in html


def test_relatorio_de_metodos_sem_comparacao_e_o_de_antes():
    m = _m("Antigo()", ["linhasLogicas"], linhas=30)
    html = RA.metodos_que_merecem_olhar([m])
    assert "nesta branch" not in html and "piorou" not in html


def test_relatorio_de_tipos_marca_quem_cruzou():
    base = {"arquivo": "src/T.cs", "linha": 1, "ca": 1, "ceNoProduto": 1, "rank": 1.0, "gruposDeCoesao": 1, "metodos": 3, "campos": 1}
    agora = [{**base, **_t("Loja.Antigo", ["dependenciasDoTipo"], ce=90)}, {**base, **_t("Loja.Novo", ["dependenciasDoTipo"], ce=60)}]
    antes = [{**base, **_t("Loja.Antigo", ["dependenciasDoTipo"], ce=90)}]
    html = RA.tipos_acima_do_limiar(CP.comparar(_lim(tipos=agora), _lim(tipos=antes))["tipos"])
    assert html.index("Loja.<wbr>Novo") < html.index("Loja.<wbr>Antigo")       # sem a comparacao, o de mais dependencias viria antes
    assert "passou nesta branch</span> Loja.<wbr>Novo" in html
    assert "<b>Nesta branch, 1 tipo(s) passaram de um limiar</b> e 0 que já estavam acima pioraram." in html
