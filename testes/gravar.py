"""(Re)grava as respostas das ferramentas para os cenarios da fixture e atualiza os golden.

    python -m testes.gravar                      # todos os cenarios
    python -m testes.gravar fx-main fx-falhas    # so estes
    python -m testes.gravar --sem-golden ...     # grava, mas nao toca nos golden

Precisa de Docker, do SDK .NET e de rede (NuGet, download do opengrep na primeira vez, base do osv). E a UNICA parte da
Onda 0 que precisa disso: o pytest so reproduz.

O golden e gerado a partir da REPRODUCAO, nao da gravacao, numa pasta diferente: assim o golden
prova que a reproducao chega no mesmo HTML com outros caminhos temporarios.
Toda atualizacao de golden e uma diferenca a explicar no commit.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .cenarios import CENARIOS, apagar, executar
from .golden.extrair import extrair

GOLDEN = Path(__file__).resolve().parent / "golden"


def trocas(trabalho: Path) -> dict[str, str]:
    return {str(trabalho): "<TRABALHO>", trabalho.as_posix(): "<TRABALHO_POSIX>", str(Path.home()): "<HOME>"}


def golden_de(cenario: str) -> dict:
    trabalho = Path(tempfile.mkdtemp(prefix="depsnitch-onda0-"))
    try:
        html, _ = executar(cenario, trabalho, "reproduzir")
        return extrair(html.read_text(encoding="utf-8"), trocas(trabalho))
    finally:
        apagar(trabalho)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cenarios", nargs="*", default=list(CENARIOS))
    ap.add_argument("--sem-golden", action="store_true")
    a = ap.parse_args()
    for c in a.cenarios:
        trabalho = Path(tempfile.mkdtemp(prefix="depsnitch-onda0-"))
        try:
            print(f"[gravar] {c}...", flush=True)
            executar(c, trabalho, "gravar")
        finally:
            apagar(trabalho)
        if not a.sem_golden:
            g = golden_de(c)
            (GOLDEN / f"{c}.json").write_text(json.dumps(g, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8", newline="\n")
            print(f"[gravar] {c}: golden com {len(g['ferramentas'])} ferramentas, "
                  f"{sum(s['total'] for s in g['secoes'])} achados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
