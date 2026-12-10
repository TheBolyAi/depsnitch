"""Monorepo: uma corrida por modulo, cada um com o seu `.depsnitch.yml` (AB#10935, ADR-0044).

Num repositorio com varios produtos lado a lado, cada um com a sua solution e as suas regras, o depsnitch roda uma
vez por MODULO: a pasta que tem um `.depsnitch.yml`. Decisao do arquiteto em 01/12/2026, depois do primeiro teste num
monorepo (sete solutions, um `global.json` por modulo).

O modulo e a pasta do `.depsnitch.yml` mais perto de onde o dev chamou o depsnitch, subindo ate a raiz do repositorio.
Na raiz, o modulo e "" e nada muda: repositorio de um produto so continua como sempre foi.

Dentro de uma corrida de modulo:
- os caminhos do `.depsnitch.yml` (solution, projetos de teste, pasta do front) sao relativos a pasta do modulo;
- so entram os arquivos de dependencia e os segredos de dentro da pasta do modulo;
- os projetos de teste sao os de dentro da pasta, ou os que `dotnet.test_projects` lista, mesmo fora dela
  (`../tests/isolamento/X`): num monorepo, os testes de um modulo podem morar em outra pasta (decisao do arquiteto em
  09/12/2026, AB#88). Caminho que sai do repositorio e recusado.

Tudo aqui e funcao pura, menos `achar` e `outros`, que olham pastas.
"""
from __future__ import annotations

import copy
import posixpath
from pathlib import Path, PurePosixPath

from . import configuracao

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


def _na_pasta(modulo: str, caminho: str, chave: str = "") -> str:
    """`caminho` (relativo a pasta do modulo) relativo a raiz do repositorio, sem `..` no meio. Levanta se ele sai do
    repositorio: o clone e o repositorio inteiro, e nada fora dele e lido."""
    bruto = str(caminho).replace("\\", "/")
    junto = posixpath.normpath(posixpath.join(modulo, bruto)) if modulo else posixpath.normpath(bruto)
    if bruto.startswith("/") or junto == ".." or junto.startswith("../") or (len(bruto) > 1 and bruto[1] == ":"):
        onde = f"{chave}: " if chave else ""
        raise configuracao.ErroDeConfiguracao(
            f"{onde}'{caminho}' sai do repositorio. Os caminhos do {ARQUIVO} sao relativos a pasta dele e tem de ficar"
            " dentro do repositorio")
    return "." if junto == "." else junto


def aplicar(perfil: dict, modulo: str) -> dict:
    """O perfil com os caminhos do `.depsnitch.yml` do modulo levados para a raiz do repositorio, e a chave `modulo`.

    As etapas continuam trabalhando com caminho relativo a raiz do clone; quem escreve o `.depsnitch.yml` do modulo
    escreve caminho relativo a pasta dele. Na raiz, devolve o perfil igual, com `modulo` vazio.
    """
    novo = copy.deepcopy(perfil)
    novo["modulo"] = modulo
    dotnet = novo.get("dotnet")
    if isinstance(dotnet, dict):
        if dotnet.get("solution"):
            dotnet["solution"] = _na_pasta(modulo, dotnet["solution"], "dotnet.solution")
        if isinstance(dotnet.get("test_projects"), list):
            dotnet["test_projects"] = [_na_pasta(modulo, p, "dotnet.test_projects") for p in dotnet["test_projects"]]
    sast = novo.get("sast")
    if isinstance(sast, dict) and (modulo or "caminho" in sast):
        sast["caminho"] = _na_pasta(modulo, sast.get("caminho", "."), "sast.caminho")
    return novo


def do_perfil(perfil: dict) -> str:
    return str((perfil or {}).get("modulo") or "")


def rotulo(nome_do_repositorio: str, modulo: str) -> str:
    """O nome da corrida de um modulo: `<repositorio>-<modulo>`, com a barra trocada por hifen."""
    return f"{nome_do_repositorio}-{modulo.replace('/', '-')}" if modulo else nome_do_repositorio
