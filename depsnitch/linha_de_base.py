"""Linha de base: o commit com que a corrida se compara, e o cache do que foi lido dele (ADR-0005 e ADR-0022).

A pergunta que a linha de base responde e "o que esta branch mudou?". Para isso o depsnitch precisa saber como o
produto estava no commit em que a branch saiu da principal. Ele descobre esse commit sozinho, le o produto la
uma vez e guarda o que leu em cache, na maquina. O dev nao mantem arquivo nenhum.

O que fica no cache sao os FATOS do commit base (o `estrutura.json` dele), nao as metricas. As camadas, as
regras e os limiares mudam com o `.depsnitch.yml` da branch; os fatos de um commit nao mudam nunca. Por isso a
chave do cache nao leva o `.depsnitch.yml` inteiro, so o que decide o que e lido: a solution.

Apagar o cache e sempre seguro: a proxima corrida le a base de novo.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from . import nucleo

# Onde procurar a branch principal quando o repositorio nao diz qual e (sem `origin/HEAD`).
CANDIDATAS = ("origin/main", "origin/master", "main", "master")
VARIAVEL_DO_CACHE = "DEPSNITCH_CACHE"
FORMATO = "depsnitch-linha-de-base/1"


@dataclass(frozen=True)
class Base:
    """O commit base da corrida. Sem `commit`, nao ha base, e `motivo` diz por que."""
    commit: str = ""
    ramo: str = ""
    motivo: str = ""

    def __bool__(self) -> bool:
        return bool(self.commit)


def descobrir(repositorio: Path, commit: str) -> Base:
    """O commit em que `commit` saiu da branch principal (`git merge-base`), lido em `repositorio`.

    A branch principal e a que o remoto aponta (`origin/HEAD`); sem isso, a primeira que existir entre
    `origin/main`, `origin/master`, `main` e `master`. Nunca levanta: quando nao da para saber, devolve a
    Base vazia com o motivo, e a corrida sai "sem linha de base".
    """
    candidatas: list[str] = []
    cabeca = nucleo.rodar(["git", "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD"], cwd=repositorio, timeout=30)
    if cabeca.codigo == 0 and cabeca.out.strip():
        candidatas.append(cabeca.out.strip())
    apontada = candidatas[0] if candidatas else ""
    candidatas += [c for c in CANDIDATAS if c not in candidatas]
    existem = [c for c in candidatas
               if nucleo.rodar(["git", "rev-parse", "--verify", "-q", f"{c}^{{commit}}"], cwd=repositorio, timeout=30).codigo == 0]
    if not existem:
        return Base(motivo="nao achei a branch principal do repositorio (origin/HEAD, main ou master)")
    ramo = existem[0]
    primeira = _base_em(repositorio, commit, ramo)
    if primeira.commit or not primeira.ja_esta:
        return primeira.base
    # O commit ja esta na branch que o repositorio aponta como principal. Se essa branch e mesmo a principal (main ou
    # master), nao ha o que comparar. Se nao e, o repositorio foi copiado de uma pasta que estava na propria branch
    # analisada (`origin/HEAD` de um clone local e a branch em que a pasta de origem esta): vale tentar main e master.
    if ramo != apontada or _e_convencional(ramo):
        return primeira.base
    for outra in existem[1:]:
        tentativa = _base_em(repositorio, commit, outra)
        if tentativa.commit:
            return tentativa.base
    return Base(ramo=ramo, motivo=(f"o commit analisado ja esta em {ramo}, que o repositorio aponta como branch principal, e nao achei "
                                   "main nem master de onde ele tenha saido: nao ha com o que comparar. Se a principal tem outro nome, "
                                   "rode a partir de um repositorio em que origin/HEAD aponte para ela"))


@dataclass(frozen=True)
class _Tentativa:
    base: Base
    ja_esta: bool = False            # o commit analisado ja faz parte da branch

    @property
    def commit(self) -> str:
        return self.base.commit


def _base_em(repositorio: Path, commit: str, ramo: str) -> _Tentativa:
    mb = nucleo.rodar(["git", "merge-base", commit, ramo], cwd=repositorio, timeout=60)
    base = mb.out.strip()
    if mb.codigo != 0 or not base:
        return _Tentativa(Base(ramo=ramo, motivo=f"o commit analisado nao tem ancestral em comum com {ramo}"))
    if base == commit:
        return _Tentativa(Base(ramo=ramo, motivo=f"o commit analisado ja esta em {ramo}: nao ha branch para comparar"), ja_esta=True)
    return _Tentativa(Base(commit=base, ramo=ramo))


def _e_convencional(ramo: str) -> bool:
    return ramo.removeprefix("origin/") in ("main", "master")


def pasta_do_cache() -> Path:
    """Onde o cache fica: `DEPSNITCH_CACHE` se definida; senao a pasta de cache do usuario no sistema."""
    definida = os.environ.get(VARIAVEL_DO_CACHE)
    if definida:
        return Path(definida)
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "depsnitch" / "linhas-de-base"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "depsnitch" / "linhas-de-base"


def versao_do_leitor(projeto_do_extrator: Path) -> str:
    """Impressao digital do fonte do extrator. Mudou o extrator, o que ele le de um commit pode mudar, e o
    cache antigo deixa de valer."""
    h = hashlib.sha256()
    arquivos = sorted(p for p in projeto_do_extrator.rglob("*") if p.is_file() and p.suffix in (".cs", ".csproj")
                      and not {"bin", "obj"} & set(p.relative_to(projeto_do_extrator).parts))
    for p in arquivos:
        h.update(p.relative_to(projeto_do_extrator).as_posix().encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))   # o mesmo fonte no Windows e no Linux da a mesma versao
    return h.hexdigest()[:16]


def chave(commit: str, solution: str, leitor: str) -> str:
    """A chave do cache: o commit base, a solution lida e a versao do extrator."""
    return hashlib.sha256(f"{commit}|{solution.replace(chr(92), '/')}|{leitor}".encode()).hexdigest()[:32]


def ler(chave_: str, valido) -> dict | None:
    """O que esta no cache para a chave, ou None. `valido(dados)` devolve o motivo de recusa, ou "".

    Arquivo ilegivel ou recusado e apagado: cache estragado nao pode virar comparacao errada, e apagar e
    sempre seguro.
    """
    arquivo = pasta_do_cache() / f"{chave_}.json"
    if not arquivo.exists():
        return None
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = None
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO or valido(dados):
        try:
            arquivo.unlink()
        except OSError:
            pass
        return None
    return dados


def gravar(chave_: str, dados: dict) -> bool:
    """Guarda no cache. Falhar aqui nao e erro da corrida: a proxima so vai ler a base de novo."""
    try:
        pasta = pasta_do_cache()
        pasta.mkdir(parents=True, exist_ok=True)
        provisorio = pasta / f"{chave_}.json.tmp"
        provisorio.write_text(json.dumps({"formato": FORMATO, **dados}, ensure_ascii=False), encoding="utf-8", newline="\n")
        provisorio.replace(pasta / f"{chave_}.json")   # troca de uma vez: corrida interrompida nao deixa arquivo pela metade
        return True
    except OSError:
        return False
