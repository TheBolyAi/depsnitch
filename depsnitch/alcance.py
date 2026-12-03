"""Quanto cada etapa leu, e quanto devia ler (AB#10928, ADR-0038).

"Nenhum achado" so quer dizer alguma coisa se a etapa leu tudo o que devia. Aqui ficam as contas que dizem
isso em numero, e a frase de cada LACUNA: o que devia ter sido lido e nao foi.

Regra decidida pelo arquiteto em 01/12/2026: a lacuna aparece no `envelope.json` e no relatorio, antes dos
numeros. Nao muda o estado da etapa nem gate nenhum.

Regra de quem escreve este modulo: numero so entra se a ferramenta o da. Onde nao da, fica None, e a
documentacao diz. Nada aqui e estimativa. Tudo e funcao pura, menos `projetos_da_solution`, que le um arquivo.
"""
from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath

from .nucleo import Alcance

# `Project("{tipo}") = "Nome", "pasta\\Nome.csproj", "{id}"`. Pasta de solucao tambem e uma linha `Project`,
# mas o "caminho" dela nao termina em proj: fica de fora.
_PROJETO_NO_SLN = re.compile(r'^Project\("\{[^}]+\}"\)\s*=\s*"[^"]*",\s*"([^"]+\.(?:cs|vb|fs)proj)"', re.IGNORECASE | re.MULTILINE)
# `.slnx`, o formato novo em XML: `<Project Path="src/Loja.Api/Loja.Api.csproj" />`
_PROJETO_NO_SLNX = re.compile(r'<Project\b[^>]*\bPath\s*=\s*"([^"]+\.(?:cs|vb|fs)proj)"', re.IGNORECASE)
# `  Loja.Api -> C:\\...\\Loja.Api.dll`: a linha que o build escreve para cada projeto que compilou
_COMPILOU = re.compile(r"^\s*(\S.*?) -> .+\.(?:dll|exe)\s*$", re.IGNORECASE)


def _nome(caminho_do_projeto: str) -> str:
    return PureWindowsPath(caminho_do_projeto.replace("/", "\\")).stem


def projetos_no_texto(texto: str, nome_do_arquivo: str) -> list[str] | None:
    """Os nomes dos projetos de um `.sln` ou `.slnx`, na ordem do arquivo e sem repeticao. None se nao achou nenhum."""
    padrao = _PROJETO_NO_SLNX if nome_do_arquivo.lower().endswith(".slnx") else _PROJETO_NO_SLN
    nomes = list(dict.fromkeys(_nome(c) for c in padrao.findall(texto or "")))
    return nomes or None


def projetos_da_solution(caminho: Path) -> list[str] | None:
    """Os projetos que a etapa devia ler. `dotnet.solution` pode ser um `.csproj`: ai e um projeto so.

    None quando nao da para saber (arquivo ilegivel, solution sem projeto): o depsnitch nao adivinha.
    """
    if re.search(r"\.(?:cs|vb|fs)proj$", caminho.name, re.IGNORECASE):
        return [caminho.stem]
    try:
        texto = caminho.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    return projetos_no_texto(texto, caminho.name)


def projetos_compilados(saida_do_build: str) -> list[str]:
    """Os projetos que o `dotnet build` disse ter compilado, sem repeticao (projeto com dois alvos sai duas vezes)."""
    return list(dict.fromkeys(m[1].strip() for linha in (saida_do_build or "").splitlines() for m in [_COMPILOU.match(linha)] if m))


def de_projetos(lidos: list[str], esperados: list[str] | None) -> Alcance:
    """O alcance de uma etapa que le projetos. Sem a lista do que era esperado, so o que foi lido."""
    if esperados is None:
        return Alcance("projetos", len(lidos), lidos=tuple(lidos))
    return Alcance("projetos", len(lidos), len(esperados), tuple(lidos), tuple(esperados))


# --------------------------------------------------------------------------- as frases
def lacunas(a: Alcance | None) -> list[str]:
    """O que a etapa devia ter lido e nao leu, uma frase por item. Vazio quando leu tudo, ou quando nao da para saber."""
    if a is None:
        return []
    if a.lacunas is not None:              # lido de um envelope: as frases ja vieram escritas
        return list(a.lacunas)
    faltam = a.faltam()
    if faltam:
        singular = {"projetos": "o projeto", "projetos de teste": "o projeto de teste", "assemblies": "o assembly"}.get(a.unidade, "o item")
        motivo = "não executou nenhum teste" if a.unidade == "projetos de teste" else "devia ter sido lido e não foi"
        return [f"{singular} {nome} {motivo}" for nome in faltam]
    if a.elegiveis is not None and a.analisados is not None and a.analisados < a.elegiveis and not a.esperados:
        return [f"{a.elegiveis - a.analisados} de {a.elegiveis} {a.unidade} não foram lidos"]
    return []


def frase(a: Alcance | None) -> str:
    """"leu 5 de 6 projetos", "leu 283 commits". "" quando a etapa nao disse quanto leu."""
    if a is None or a.analisados is None:
        return ""
    texto = f"leu {a.analisados} de {a.elegiveis} {a.unidade}" if a.elegiveis is not None else f"leu {a.analisados} {a.unidade}"
    if a.falhas_parse:
        texto += f", {a.falhas_parse} só em parte"
    return texto
