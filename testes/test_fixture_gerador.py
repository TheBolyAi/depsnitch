"""Fixture `gerador` (testes/fixtures/gerador): codigo que um gerador de fonte completa no build. Le o
`estrutura.json` gravado por `python -m testes.gravar_estrutura gerador`; nao precisa de SDK."""
from __future__ import annotations

import json
from pathlib import Path

from depsnitch.arquitetura import analise

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "gerador" / "estrutura.json").read_text(encoding="utf-8"))
TIPOS = {t["nome"]: t for a in ESTRUTURA["assemblies"] for t in a["tipos"]}


def test_tipo_parcial_com_parte_gerada_aponta_para_o_arquivo_escrito():
    """AB#87: o [GeneratedRegex] escreve a outra parte de `Formatos` em obj/, numa linha menor que a do primeiro metodo
    do arquivo escrito. O tipo, e a lista de divida que mostra onde ele mora, apontam para o arquivo escrito."""
    t = TIPOS["Fx.Gerador.Formatos"]
    assert (t["arquivo"], t["gerado"]) == ("Fx.Gerador/Formatos.cs", False)
    assert any("/obj/" in (m.get("arquivo") or "") for m in t["metodos"])   # o metodo gerado guarda o arquivo dele


def test_os_tipos_que_o_gerador_escreve_ficam_marcados_como_gerados():
    gerados = [n for n, t in TIPOS.items() if t["gerado"]]
    assert gerados and all("RegexGenerator" in n for n in gerados)
    assert all("/obj/" in TIPOS[n]["arquivo"] for n in gerados)


def test_a_divida_do_tipo_escrito_nao_aponta_para_o_obj():
    doc = analise.analisar(ESTRUTURA)
    escrito = next(t for t in doc["tipos"] if t["nome"] == "Fx.Gerador.Formatos")
    assert "/obj/" not in (escrito.get("arquivo") or "")
