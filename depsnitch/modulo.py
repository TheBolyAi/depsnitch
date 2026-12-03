"""Monorepo: uma corrida por modulo, cada um com o seu `.depsnitch.yml` (AB#10935, ADR-0044).

Num repositorio com varios produtos lado a lado, cada um com a sua solution e as suas regras, o depsnitch roda uma
vez por MODULO: a pasta que tem um `.depsnitch.yml`. Decisao do arquiteto em 01/12/2026, depois do primeiro teste num
monorepo (sete solutions, um `global.json` por modulo).

O modulo e a pasta do `.depsnitch.yml` mais perto de onde o dev chamou o depsnitch, subindo ate a raiz do repositorio.
Na raiz, o modulo e "" e nada muda: repositorio de um produto so continua como sempre foi.

Dentro de uma corrida de modulo:
- os caminhos do `.depsnitch.yml` (solution, projetos de teste, pasta do front) sao relativos a pasta do modulo;
- so entram os projetos de teste, os arquivos de dependencia e os segredos de dentro da pasta do modulo.

Tudo aqui e funcao pura, menos `achar` e `outros`, que olham pastas.
"""
from __future__ import annotations

import copy
from pathlib import Path, PurePosixPath

ARQUIVO = ".depsnitch.yml"
_PASTAS_QUE_NAO_SAO_MODULO = {".git", "bin", "obj", "node_modules", ".depsnitch", ".venv", "venv"}


def achar(raiz: Path, pasta: Path) -> str:
    """O modulo de onde o depsnitch foi chamado: a pasta do `.depsnitch.yml` mais perto de `pasta`, relativa a `raiz`.

    "" quando e a raiz, quando nao ha `.depsnitch.yml` nenhum no caminho, ou quando `pasta` esta fora de `raiz`.
    """
    try:
        relativa = pasta.resolve().relative_to(raiz.resolve())
    except ValueError:
        return ""
    for candidata in [relativa, *relativa.parents]:
        if (raiz / candidata / ARQUIVO).is_file():
            return "" if str(candidata) == "." else candidata.as_posix()
    return ""


def outros(raiz: Path) -> list[str]:
    """As pastas, abaixo da raiz, que tem um `.depsnitch.yml`: os modulos do repositorio. Em ordem."""
    achados = []
    for arquivo in raiz.rglob(ARQUIVO):
        partes = arquivo.relative_to(raiz).parts[:-1]
        if partes and not _PASTAS_QUE_NAO_SAO_MODULO.intersection(partes):
            achados.append(PurePosixPath(*partes).as_posix())
    return sorted(achados)


def dentro(modulo: str, caminho: str) -> bool:
    """`caminho` (relativo a raiz do repositorio) esta dentro do modulo? Na raiz (modulo ""), tudo esta."""
    if not modulo:
        return True
    limpo = (caminho or "").replace("\\", "/").lstrip("/")
    return limpo == modulo or limpo.startswith(modulo + "/")


def _na_pasta(modulo: str, caminho: str) -> str:
    return (PurePosixPath(modulo) / str(caminho).replace("\\", "/")).as_posix()


def aplicar(perfil: dict, modulo: str) -> dict:
    """O perfil com os caminhos do `.depsnitch.yml` do modulo levados para a raiz do repositorio, e a chave `modulo`.

    As etapas continuam trabalhando com caminho relativo a raiz do clone; quem escreve o `.depsnitch.yml` do modulo
    escreve caminho relativo a pasta dele. Na raiz, devolve o perfil igual, com `modulo` vazio.
    """
    novo = copy.deepcopy(perfil)
    novo["modulo"] = modulo
    if not modulo:
        return novo
    dotnet = novo.get("dotnet")
    if isinstance(dotnet, dict):
        if dotnet.get("solution"):
            dotnet["solution"] = _na_pasta(modulo, dotnet["solution"])
        if isinstance(dotnet.get("test_projects"), list):
            dotnet["test_projects"] = [_na_pasta(modulo, p) for p in dotnet["test_projects"]]
    sast = novo.get("sast")
    if isinstance(sast, dict):
        sast["caminho"] = _na_pasta(modulo, sast.get("caminho", "."))
    return novo


def do_perfil(perfil: dict) -> str:
    return str((perfil or {}).get("modulo") or "")


def rotulo(nome_do_repositorio: str, modulo: str) -> str:
    """O nome da corrida de um modulo: `<repositorio>-<modulo>`, com a barra trocada por hifen."""
    return f"{nome_do_repositorio}-{modulo.replace('/', '-')}" if modulo else nome_do_repositorio
