"""A skill que ensina a criar o `.depsnitch.yml` (skills/configurar-depsnitch) nao pode mentir sobre o formato.

Modelo que o validador recusa, chave que a referencia esquece, padrao que mudou no codigo e nao na pagina: qualquer um
deles faria o agente que segue a skill escrever um arquivo errado.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from depsnitch import configuracao as C
from depsnitch import ferramentas, gates
from depsnitch.arquitetura import divida, metricas

SKILL = Path(__file__).resolve().parents[1] / "skills" / "configurar-depsnitch"
MODELOS = sorted((SKILL / "modelos").glob("*.yml"))
REFERENCIA = (SKILL / "referencia-do-arquivo.md").read_text(encoding="utf-8")
TEXTO_DA_SKILL = (SKILL / "SKILL.md").read_text(encoding="utf-8")
ETAPAS = frozenset(ferramentas.CATALOGO) | {"sbom", "estrutura", "cobertura"}


def test_a_skill_tem_o_cabecalho_que_os_agentes_leem():
    cabeca = yaml.safe_load(TEXTO_DA_SKILL.split("---")[1])
    assert cabeca["name"] == "configurar-depsnitch" and len(cabeca["description"]) > 200


def test_todo_arquivo_citado_pela_skill_existe():
    citados = set(re.findall(r"\]\(([\w./-]+)\)", TEXTO_DA_SKILL)) | set(re.findall(r"`(modelos/[\w.-]+\.yml)`", TEXTO_DA_SKILL))
    assert citados
    for c in citados:
        assert (SKILL / c).exists(), c


@pytest.mark.parametrize("modelo", MODELOS, ids=lambda p: p.name)
def test_todo_modelo_passa_no_validador_do_depsnitch(modelo):
    perfil = C.ler(modelo.read_text(encoding="utf-8"), ETAPAS)
    assert perfil["etapas"]
    # as funcoes que a etapa estrutura chama tambem aceitam o bloco de arquitetura
    C.limiares_de_arquitetura(perfil), C.camadas_de_arquitetura(perfil), C.proibido_de_arquitetura(perfil), C.divida_de_arquitetura(perfil)


def test_os_modelos_cobrem_os_casos_que_a_skill_promete():
    assert {m.name for m in MODELOS} >= {"minimo.yml", "portao.yml", "camadas.yml", "camadas-por-namespace.yml",
                                         "com-front.yml", "so-front.yml", "monorepo-modulo.yml", "monorepo-raiz.yml", "completo.yml"}


def test_o_modelo_completo_tem_todas_as_chaves_e_os_padroes_do_codigo():
    completo = yaml.safe_load((SKILL / "modelos" / "completo.yml").read_text(encoding="utf-8"))
    assert set(completo["etapas"]) == ETAPAS
    assert {C.LIMIARES_DE_ARQUITETURA[k]: v for k, v in completo["arquitetura"]["limiares"].items()} == metricas.LIMIARES_PADRAO
    assert {C.NUMEROS_DA_DIVIDA[k]: v for k, v in completo["arquitetura"]["divida"].items()} == {
        v: divida.CONSTANTES_PADRAO[v] for v in C.NUMEROS_DA_DIVIDA.values()}


def test_a_referencia_cita_toda_chave_que_o_codigo_aceita():
    for chave in [*C.LIMIARES_DE_ARQUITETURA, *C.NUMEROS_DA_DIVIDA, *ETAPAS, *gates.REGRAS_CONHECIDAS, *gates.MODOS]:
        assert f"`{chave}`" in REFERENCIA, chave


def test_os_padroes_da_referencia_sao_os_do_codigo():
    tabela = dict(re.findall(r"^\| `(\w+)` \| ([\d.]+)", REFERENCIA, re.M))
    for chave, nome in C.LIMIARES_DE_ARQUITETURA.items():
        assert float(tabela[chave]) == metricas.LIMIARES_PADRAO[nome], chave
    for chave, nome in C.NUMEROS_DA_DIVIDA.items():
        assert float(tabela[chave]) == divida.CONSTANTES_PADRAO[nome], chave


def test_as_sete_etapas_de_partida_sao_as_do_codigo():
    citadas = re.search(r"Sem `etapas` no arquivo, rodam sete:\*\* (.+?)\.", TEXTO_DA_SKILL)[1]
    assert re.findall(r"`([\w-]+)`", citadas) == list(C.ETAPAS_PADRAO)


def test_a_chave_ambiente_que_a_skill_proibe_e_mesmo_recusada():
    with pytest.raises(C.ErroDeConfiguracao, match="ambiente"):
        C.ler("dotnet:\n  solution: Loja.sln\nambiente:\n  permitir: [X]\n", ETAPAS)


def test_o_readme_das_skills_aponta_para_arquivos_que_existem_e_para_o_repositorio_certo():
    leiame = (SKILL.parent / "README.md").read_text(encoding="utf-8")
    for alvo in re.findall(r"\]\(([^)#]+)\)", leiame):
        assert (SKILL.parent / alvo).resolve().exists(), alvo
    assert "github.com/TheBolyAi/depsnitch.git" in leiame and "TheBolyAi/prumo" not in leiame
