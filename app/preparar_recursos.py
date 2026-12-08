"""Prepara app/recursos/: o Python portatil e o depsnitch que vao dentro do app (AB#64, ADR-0066).

Uso, da pasta app/, antes do build de distribuicao (o `tauri build` com tauri.distribuicao.json chama sozinho):

    python preparar_recursos.py

Monta, para o sistema em que roda:
- recursos/python/     o CPython portatil do python-build-standalone, conferido pelo SHA-256, com o requirements.txt;
- recursos/depsnitch/  o pacote, o extrator em C# ja compilado, os ganchos, a licenca e depsnitch-versao.txt
                       (o commit de onde a distribuicao saiu; com ela, o depsnitch nao compila nem le o git).

Precisa de rede (o Python e os pacotes) e do SDK do .NET (compilar o extrator). O download fica em recursos-cache/.
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
RAIZ = APP.parent
RECURSOS = APP / "recursos"
CACHE = APP / "recursos-cache"

# Versao fixa, com o SHA-256 que o GitHub publica para cada arquivo da versao. Subir e uma mudanca com teste.
PYTHON = "3.13.18"
VERSAO_DO_PBS = "20261110"
URL = "https://github.com/astral-sh/python-build-standalone/releases/download/{versao}/{arquivo}"
ARQUIVOS = {
    "windows": ("cpython-3.13.18+20261110-x86_64-pc-windows-msvc-install_only_stripped.tar.gz",
                "2e0fed09d48989f64c9305da9ff2d37a41c0d13ab2aa6283405b2b620dfbf805"),
    "linux": ("cpython-3.13.18+20261110-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz",
              "f2d2199eb25880e07863b391cf7124e7ffa1338b0d65600dfcec117c4223a7fb"),
}
EXTRATOR = RAIZ / "estrutura" / "Depsnitch.Estrutura"
IGNORAR = shutil.ignore_patterns("__pycache__", "*.pyc", "obj", "Debug")


def sistema() -> str:
    s = platform.system().lower()
    if s not in ARQUIVOS:
        raise SystemExit(f"o app ainda nao tem distribuicao para {platform.system()}")
    return s


def executavel_do_python(pasta: Path, s: str) -> Path:
    return pasta / ("python.exe" if s == "windows" else "bin/python3")


def baixar_python(s: str) -> Path:
    arquivo, esperado = ARQUIVOS[s]
    CACHE.mkdir(exist_ok=True)
    destino = CACHE / arquivo
    if not destino.is_file() or hashlib.sha256(destino.read_bytes()).hexdigest() != esperado:
        print(f"[preparar] baixando {arquivo}")
        with urllib.request.urlopen(URL.format(versao=VERSAO_DO_PBS, arquivo=arquivo), timeout=600) as r:  # noqa: S310
            destino.write_bytes(r.read())
    obtido = hashlib.sha256(destino.read_bytes()).hexdigest()
    if obtido != esperado:
        destino.unlink()
        raise SystemExit(f"{arquivo}: SHA-256 nao confere (esperado {esperado}, obtido {obtido})")
    return destino


def montar_python(s: str) -> Path:
    pacote = baixar_python(s)
    pasta = RECURSOS / "python"
    with tarfile.open(pacote) as t:
        t.extractall(RECURSOS, filter="data")          # o pacote traz a pasta python/ na raiz
    exe = executavel_do_python(pasta, s)
    # -s e PYTHONNOUSERSITE: sem isso o pip ve os pacotes do Python do usuario da maquina de build, diz "ja instalado"
    # e nao copia nada para o Python embutido. Na maquina de quem instala o app, faltaria o yaml (medido em 08/12/2026).
    subprocess.run([str(exe), "-s", "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-warn-script-location",
                    "-r", str(RAIZ / "requirements.txt")], check=True, env={**os.environ, "PYTHONNOUSERSITE": "1"})
    return exe


def compilar_extrator() -> None:
    subprocess.run(["dotnet", "build", str(EXTRATOR), "-c", "Release", "--nologo", "-v", "q"], check=True)


def montar_depsnitch() -> Path:
    destino = RECURSOS / "depsnitch"
    shutil.copytree(RAIZ / "depsnitch", destino / "depsnitch", ignore=IGNORAR)
    shutil.copytree(EXTRATOR, destino / "estrutura" / "Depsnitch.Estrutura", ignore=IGNORAR)
    shutil.copytree(RAIZ / "ganchos", destino / "ganchos", ignore=IGNORAR)
    for arquivo in ("LICENSE", "requirements.txt"):
        shutil.copy2(RAIZ / arquivo, destino / arquivo)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.strip()
    sujo = subprocess.run(["git", "status", "--porcelain", "--", "depsnitch", "estrutura"], cwd=RAIZ,
                          capture_output=True, text=True).stdout.strip()
    (destino / "depsnitch-versao.txt").write_text(
        commit + (" (com alteracoes locais nao commitadas)" if sujo else "") + " · app de desktop\n", encoding="utf-8")
    return destino


def conferir(exe: Path, pasta: Path) -> None:
    """O Python embutido roda o depsnitch embutido, e o depsnitch se reconhece como distribuicao pronta."""
    s = subprocess.run([str(exe), "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import yaml, jsonschema; "
                        "from depsnitch import __main__, nucleo; print(nucleo.distribuicao_pronta())", str(pasta)],
                       capture_output=True, text=True)
    if s.stdout.strip() != "True":
        raise SystemExit(f"a distribuicao nao se reconheceu: {s.stdout} {s.stderr}")
    dll = pasta / "estrutura" / "Depsnitch.Estrutura" / "bin" / "Release" / "net8.0" / "depsnitch-estrutura.dll"
    if not dll.is_file():
        raise SystemExit(f"o extrator compilado nao foi junto: falta {dll}")


def main() -> None:
    s = sistema()
    if RECURSOS.exists():
        shutil.rmtree(RECURSOS)
    RECURSOS.mkdir()
    exe = montar_python(s)
    compilar_extrator()
    pasta = montar_depsnitch()
    conferir(exe, pasta)
    print(f"[preparar] pronto: Python {PYTHON} e o depsnitch em {RECURSOS.relative_to(APP)}/")


if __name__ == "__main__":
    main()
