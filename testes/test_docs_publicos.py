"""Os documentos publicos do depsnitch nao citam produto, repositorio nem endereco interno (AB#10927).

O repositorio vai ser aberto. O README e a pasta `docs/` sao o que o dev de fora le primeiro: exemplo ali e
sempre ficticio ("Loja"). Este teste falha se um nome interno voltar.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
PUBLICOS = [RAIZ / "README.md", *sorted((RAIZ / "docs").rglob("*.md")), *sorted((RAIZ / "skills").rglob("*.md"))]
# Montado em pedacos para este arquivo nao ser, ele mesmo, um lugar onde os nomes aparecem inteiros.
INTERNO = re.compile("|".join(["tele" "performance", "text" "analyzer", "tp" "text", "agent" "flow", "amo" "rim"]), re.IGNORECASE)
# caminho de usuario do Windows com um nome de verdade (C:\Users\voce e o exemplo aceito)
CAMINHO_DE_USUARIO = re.compile(r"[A-Za-z]:\\Users\\(?!voce\b|<)[^\\\s`]+", re.IGNORECASE)


@pytest.mark.parametrize("arquivo", PUBLICOS, ids=lambda p: p.relative_to(RAIZ).as_posix())
def test_documento_publico_nao_cita_nome_interno(arquivo):
    achados = [f"{n}: {linha.strip()[:100]}" for n, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1)
               if INTERNO.search(linha) or CAMINHO_DE_USUARIO.search(linha)]
    assert not achados, "nome interno ou caminho de usuário em documento público:\n" + "\n".join(achados)


def test_a_lista_cobre_o_readme_e_todos_os_guias():
    nomes = {p.relative_to(RAIZ).as_posix() for p in PUBLICOS}
    assert "README.md" in nomes and "docs/guia-rapido.md" in nomes and "docs/v1/07-o-que-falta-construir.md" in nomes
    assert len(PUBLICOS) >= 15


def test_o_padrao_pega_os_nomes_que_ja_estiveram_nos_documentos():
    """Prova que o teste de cima nao passa por acaso."""
    for exemplo in ("--perfil " + "text" + "analyzer", "https://gitlab." + "tele" + "performance.com.br/x", "contra o " + "Agent" + "Flow", "TP" + "Text" + "Analyzer.sln"):
        assert INTERNO.search(exemplo), exemplo
    assert CAMINHO_DE_USUARIO.search(r"C:\Users\fulano\AppData") and not CAMINHO_DE_USUARIO.search(r"C:\Users\voce\AppData")
