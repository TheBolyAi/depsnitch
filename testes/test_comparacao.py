"""Comparacao com a linha de base (AB#10908, ADR-0023): o que a branch criou, o que ela herdou e o que ela corrigiu,
nas regras de dependencia proibida entre camadas."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from prumo import etapa_estrutura as E
from prumo import relatorio_arquitetura as RA
from prumo.arquitetura import analise
from prumo.arquitetura import comparacao as CP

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
    assert doc["comparacao"] == {"estado": "comparado", "ligacoesNovas": 1, "ligacoesExistentes": 1, "ligacoesCorrigidas": 0}
    assert regra["violacoes"] == 2                                   # a comparacao nao mexe no que ja estava contado


def test_ligacao_que_estava_na_base_e_saiu_e_corrigida():
    base = _doc(_regra("aplicacao", "infra", [("A.X", "I.Repo"), ("A.Y", "I.Fila")]))
    doc = CP.comparar(_doc(_regra("aplicacao", "infra", [("A.Y", "I.Fila")])), base)
    (regra,) = doc["regrasDeCamada"]
    assert regra["corrigidas"] == [{"de": "A.X", "para": "I.Repo"}] and regra["novas"] == 0
    assert doc["comparacao"] == {"estado": "comparado", "ligacoesNovas": 0, "ligacoesExistentes": 1, "ligacoesCorrigidas": 1}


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
    assert doc["comparacao"] == {"estado": "comparado", "ligacoesNovas": 0, "ligacoesExistentes": 1, "ligacoesCorrigidas": 0}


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
