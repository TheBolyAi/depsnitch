"""Golden dos cenarios da fixture: a interpretacao do depsnitch, reproduzida sem Docker, SDK nem rede.

Se este teste quebrar, alguma mudanca alterou o que o depsnitch conclui a partir da MESMA resposta das
ferramentas. Isso so pode acontecer de proposito, com a diferenca listada antes (ver CONHECIDOS.md).
"""
from __future__ import annotations

import json
import os
import platform
import re
from pathlib import Path

import pytest

from .cenarios import CENARIOS, apagar, executar
from .golden.extrair import extrair
from .gravacao import _TOKEN
from .gravar import trocas

GOLDEN = Path(__file__).resolve().parent / "golden"


@pytest.fixture
def trabalho(tmp_path):
    yield tmp_path
    apagar(tmp_path)


@pytest.mark.parametrize("cenario", CENARIOS)
def test_golden(cenario, trabalho):
    html, g = executar(cenario, trabalho, "reproduzir")
    obtido = extrair(html.read_text(encoding="utf-8"), trocas(trabalho))
    esperado = json.loads((GOLDEN / f"{cenario}.json").read_text(encoding="utf-8"))
    if os.sep == "/":
        # os golden foram gravados no Windows: la o caminho vem com barra invertida, aqui com barra (AB#78)
        esperado = json.loads(json.dumps(esperado, ensure_ascii=False).replace("\\\\", "/"))
    assert obtido == esperado
    # toda chamada gravada foi usada: gravacao que sobra e sinal de que o cenario mudou sem regravar
    assert g.usadas == set(g.entradas), sorted(set(g.entradas) - g.usadas)


def test_env_vaza_observado_na_gravacao(trabalho):
    """SEG-002 corrigido na Onda 1: o build do repositorio analisado NAO ve o DEPSNITCH_GIT_TOKEN de quem chamou.
    Era token_visivel=24. O valor vem da gravacao, refeita em 24/11/2026 numa corrida real do build."""
    _, g = executar("fx-env-vaza", trabalho, "reproduzir")
    assert g.observacoes["espiao"] == "token_visivel=0"


@pytest.mark.parametrize("cenario", CENARIOS)
def test_gravacao_sem_segredo_nem_dado_pessoal(cenario):
    texto = (Path(__file__).resolve().parent / "gravacoes" / f"{cenario}.json").read_text(encoding="utf-8")
    assert str(Path.home()) not in texto and Path.home().as_posix() not in texto
    # Sem diferenciar maiuscula: o TRX guarda o caminho do .dll em minusculas, e passou por aqui ate 30/11/2026.
    # No JSON a barra invertida vem dobrada, por isso a comparacao e feita com o texto ja lido.
    lido = json.dumps(json.loads(texto), ensure_ascii=False).replace("\\\\", "\\").lower()
    assert str(Path.home()).lower() not in lido and Path.home().as_posix().lower() not in lido
    maquina = platform.node().lower()
    assert not maquina or maquina not in lido, "a gravação tem o nome desta máquina"
    assert not re.search(r"desktop-[a-z0-9]{7}(?![a-z0-9])", lido), "a gravação tem um nome de máquina do Windows"
    assert not _TOKEN.search(texto)
