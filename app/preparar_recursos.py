"""Prepara app/recursos/: o Python portatil e o depsnitch que vao dentro do app (AB#64, ADR-0066).

Uso, da pasta app/, antes do build de distribuicao (o `tauri build` com tauri.distribuicao.json chama sozinho):

    python preparar_recursos.py

Monta, para o sistema em que roda:
- recursos/python/     o CPython portatil do python-build-standalone, conferido pelo SHA-256, com o requirements.txt;
- recursos/depsnitch/  o pacote, o extrator em C# ja compilado, os ganchos, a licenca e depsnitch-versao.txt
                       (o commit de onde a distribuicao saiu; com ela, o depsnitch nao compila nem le o git);
- recursos/depsnitch/programas/  o gitleaks, o osv-scanner e o Opengrep, conferidos pelo SHA-256 (AB#65). O app poe
                       a pasta no PATH, e o depsnitch os roda como programa, sem Docker, como dentro da imagem.

Precisa de rede (o Python e os pacotes) e do SDK do .NET (compilar o extrator). O download fica em recursos-cache/.
"""
from __future__ import annotations

import hashlib
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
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

# As mesmas versoes da imagem (imagem/Dockerfile) e da linha de comando (as tags das imagens em ferramentas.py).
# sistema -> programa -> (url, sha256, nome do arquivo dentro do pacote, ou None quando o download ja e o executavel)
PROGRAMAS = {
    "windows": {
        "gitleaks": ("https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_windows_x64.zip",
                     "d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e", "gitleaks.exe"),
        "osv-scanner": ("https://github.com/google/osv-scanner/releases/download/v1.9.1/osv-scanner_windows_amd64.exe",
                        "47ff39efded3613a680f0ed2b6b6f93338117a65767c4c4bc5b80a292da6d482", None),
    },
    "linux": {
        "gitleaks": ("https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz",
                     "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb", "gitleaks"),
        "osv-scanner": ("https://github.com/google/osv-scanner/releases/download/v1.9.1/osv-scanner_linux_amd64",
                        "c52d68f857d9aa6d6a2e98fcf0fda9e75307d59ee1fe1db26ffc588f1c5fda33", None),
    },
}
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


def baixar_conferido(url: str, esperado: str) -> bytes:
    CACHE.mkdir(exist_ok=True)
    destino = CACHE / url.rsplit("/", 1)[1]
    if not destino.is_file() or hashlib.sha256(destino.read_bytes()).hexdigest() != esperado:
        print(f"[preparar] baixando {destino.name}")
        with urllib.request.urlopen(url, timeout=600) as r:  # noqa: S310 - endereco fixo, https
            destino.write_bytes(r.read())
    conteudo = destino.read_bytes()
    if hashlib.sha256(conteudo).hexdigest() != esperado:
        destino.unlink()
        raise SystemExit(f"{destino.name}: SHA-256 nao confere")
    return conteudo


def montar_programas(s: str, destino: Path) -> None:
    """O gitleaks, o osv-scanner e o Opengrep em destino/, com o nome que o depsnitch procura no PATH."""
    destino.mkdir(parents=True)
    sufixo = ".exe" if s == "windows" else ""
    for nome, (url, sha, dentro) in PROGRAMAS[s].items():
        conteudo = baixar_conferido(url, sha)
        alvo = destino / f"{nome}{sufixo}"
        if dentro is None:
            alvo.write_bytes(conteudo)
        elif url.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
                alvo.write_bytes(z.read(dentro))
        else:
            with tarfile.open(fileobj=io.BytesIO(conteudo)) as t:
                alvo.write_bytes(t.extractfile(dentro).read())
        alvo.chmod(0o755)
    # o Opengrep: as versoes e os SHA-256 sao os do proprio depsnitch (depsnitch/opengrep.py)
    sys.path.insert(0, str(RAIZ))
    from depsnitch import opengrep
    arquivo, sha = opengrep.BINARIOS[opengrep.plataforma()]
    exe, motivo = opengrep.instalar(baixar_conferido(opengrep.URL.format(versao=opengrep.VERSAO, arquivo=arquivo), sha),
                                    arquivo, sha, destino / "opengrep-tmp")
    if exe is None:
        raise SystemExit(motivo)
    for f in (destino / "opengrep-tmp").iterdir():
        if f.name != opengrep.MARCA:
            shutil.move(str(f), destino / f.name)
    shutil.rmtree(destino / "opengrep-tmp")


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
    montar_programas(sistema(), destino / "programas")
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
    sufixo = ".exe" if sistema() == "windows" else ""
    for nome, versao in (("gitleaks", "version"), ("osv-scanner", "--version"), ("opengrep", "--version")):
        r = subprocess.run([str(pasta / "programas" / f"{nome}{sufixo}"), versao], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"o {nome} da distribuicao nao rodou: {r.stderr[-200:]}")
        print(f"[preparar] {nome}: {(r.stdout or r.stderr).strip().splitlines()[0]}")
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
