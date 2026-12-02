"""Regrava a estrutura esperada da fixture de arquitetura.

    python -m testes.gravar_estrutura

Copia `testes/fixtures/arq` para uma pasta temporaria (com espaco e acento no nome, de proposito), compila,
roda o extrator DUAS vezes e so grava se as duas saidas forem identicas byte a byte. O resultado vai para
`testes/fixtures/arq/estrutura.json`, que os testes leem sem precisar de SDK.

Precisa do SDK do .NET (8 ou mais novo). Toda regravacao e uma diferenca a explicar no commit.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from depsnitch import etapa_estrutura, nucleo

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "arq"
ESPERADA = FIXTURE / "estrutura.json"
PROJETOS = ("Fx.Nucleo", "Fx.App", "Fx.Exe")


def extrair(trabalho: Path) -> bytes:
    """Compila a copia da fixture em `trabalho` e devolve o JSON do extrator. Levanta se algo falhar."""
    alvo = trabalho / "repositório de teste"
    shutil.copytree(FIXTURE, alvo, ignore=shutil.ignore_patterns("bin", "obj", "estrutura.json"))
    b = nucleo.rodar(["dotnet", "build", str(alvo / "Fx.sln"), "--nologo", "-v", "q"], cwd=alvo, timeout=600)
    if b.codigo != 0:
        raise RuntimeError("a fixture nao compilou:\n" + b.out[-1500:])
    extrator, motivo, _ = etapa_estrutura.compilar_extrator()
    if extrator is None:
        raise RuntimeError(motivo)
    dlls = [str(alvo / p / "bin" / "Debug" / "net8.0" / f"{p}.dll") for p in PROJETOS]
    saidas = []
    for i in (1, 2):
        destino = trabalho / f"estrutura-{i}.json"
        x = nucleo.rodar(["dotnet", str(extrator), "--raiz", str(alvo), "--saida", str(destino), *dlls], cwd=alvo, timeout=300)
        if x.codigo != 0:
            raise RuntimeError(f"o extrator saiu com rc={x.codigo}: {x.err}")
        saidas.append(destino.read_bytes())
    if saidas[0] != saidas[1]:
        raise RuntimeError("duas corridas do extrator deram arquivos diferentes: a saida nao e deterministica")
    return saidas[0]


def main() -> int:
    trabalho = Path(tempfile.mkdtemp(prefix="depsnitch-arq-"))
    try:
        novo = extrair(trabalho)
    finally:
        nucleo.apagar_arvore(trabalho)
    igual = ESPERADA.exists() and ESPERADA.read_bytes() == novo
    ESPERADA.write_bytes(novo)
    print(f"[gravar_estrutura] {ESPERADA.name}: {len(novo)} bytes, {'sem diferenca' if igual else 'ATUALIZADO'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
