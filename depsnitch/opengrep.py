"""O Opengrep, o programa que le o front na etapa `sast` (AB#10965, ADR-0063).

O Opengrep e o fork LGPL do Semgrep CE. Ele le as regras do depsnitch (`depsnitch/regras_sast/`, MIT) e segue o dado
de uma funcao para outra no mesmo arquivo (`--taint-intrafile`), o que o semgrep gratuito nao faz.

Nao ha imagem oficial do Opengrep, e o binario dele nao precisa de nada instalado. Por isso ele nao roda em conteiner:
- dentro da imagem do depsnitch, ele e um programa instalado nela (o Dockerfile confere o SHA-256);
- fora dela, o depsnitch baixa o binario oficial da release na primeira vez, confere o SHA-256 abaixo e guarda no
  cache da maquina. Binario que nao bate com o SHA-256 e apagado e a etapa nao roda.

Subir a versao e uma mudanca com teste: troque a VERSAO e os SHA-256 juntos (estao na pagina da release, em `digest`).
"""
from __future__ import annotations

import hashlib
import io
import os
import platform
import shutil
import stat
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from . import nucleo

NOME = "opengrep"
VERSAO = "2.1.0"
URL = "https://github.com/opengrep/opengrep/releases/download/v{versao}/{arquivo}"
# (sistema, maquina) -> (arquivo da release, SHA-256). Conferidos na release v2.1.0 em 08/12/2026.
BINARIOS = {
    ("windows", "x86_64"): ("opengrep_windows_x86.zip", "de250811f7209619e4fdafff55e5f13cb24a70c9cb0ea86435c2c92393ea04ab"),
    ("linux", "x86_64"): ("opengrep_linux_x86", "d6a68a84c01a3d8ee933f60847decf1b4d0fd7791a26833b32b95922baf28974"),
    ("linux", "aarch64"): ("opengrep_linux_aarch64", "3abfc87d66f208efd143a1b408d489af934cea7d9968ab1f37dca001f9886092"),
    ("darwin", "arm64"): ("opengrep_osx_arm64", "0beb60121c3f1702c0aee34c0a7ca02599902f16676f54e4a95f317838f19bdd"),
    ("darwin", "x86_64"): ("opengrep_osx_x86", "4009b6fa5c45e027835b54837eedf7aa5ea7d778c77a9f98f27cfbc463b2a0da"),
}
REGRAS = Path(__file__).resolve().parent / "regras_sast"
VARIAVEL = "DEPSNITCH_PROGRAMAS"
MARCA = "conferido.sha256"          # gravada so depois que o SHA-256 bateu: sem ela, o que esta na pasta nao vale
_MAQUINAS = {"amd64": "x86_64", "x64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "aarch64"}


def plataforma(sistema: str | None = None, maquina: str | None = None) -> tuple[str, str]:
    """(sistema, maquina) no formato de BINARIOS. No Linux o ARM se chama aarch64; no macOS, arm64."""
    s = (sistema or platform.system()).lower()
    m = _MAQUINAS.get((maquina or platform.machine()).lower(), (maquina or platform.machine()).lower())
    if s == "linux" and m == "arm64":
        m = "aarch64"
    if s == "darwin" and m == "aarch64":
        m = "arm64"
    return s, m


def pasta() -> Path:
    """Onde o binario baixado fica: `DEPSNITCH_PROGRAMAS` se definida; senao ao lado do cache da linha de base."""
    definida = os.environ.get(VARIAVEL)
    if definida:
        raiz = Path(definida)
    elif sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        raiz = Path(os.environ["LOCALAPPDATA"]) / "depsnitch" / "programas"
    else:
        raiz = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "depsnitch" / "programas"
    return raiz / f"{NOME}-{VERSAO}"


def executavel(onde: Path) -> Path:
    return onde / ("opengrep.exe" if (onde / "opengrep.exe").exists() or sys.platform == "win32" else "opengrep")


def localizar() -> tuple[Path | None, str]:
    """O binario pronto para rodar, sem rede. (None, motivo) quando ainda nao esta na maquina."""
    if nucleo.ferramentas_como_programa():
        achado = shutil.which(NOME)
        onde = "a imagem do depsnitch" if nucleo.na_imagem() else "o app de desktop"
        return (Path(achado), "") if achado else (None, f"{onde} nao traz o opengrep (versao antiga?)")
    onde = pasta()
    chave = plataforma()
    if chave not in BINARIOS:
        return None, f"o opengrep nao tem binario para {chave[0]} {chave[1]}"
    marca = onde / MARCA
    if marca.exists() and marca.read_text(encoding="utf-8").strip() == BINARIOS[chave][1] and executavel(onde).exists():
        return executavel(onde), ""
    return None, f"o opengrep {VERSAO} ainda nao foi baixado"


def conferir(conteudo: bytes, esperado: str) -> bool:
    return hashlib.sha256(conteudo).hexdigest() == esperado


def instalar(conteudo: bytes, arquivo: str, esperado: str, onde: Path) -> tuple[Path | None, str]:
    """Confere o SHA-256 e poe o binario em `onde`. Nada fica na pasta se o SHA-256 nao bater."""
    if not conferir(conteudo, esperado):
        return None, (f"o {arquivo} baixado nao bate com o SHA-256 esperado: o depsnitch nao roda um binario que "
                      "nao conferiu. Tente de novo; se repetir, leve o caso para a Arquitetura")
    if onde.exists():
        shutil.rmtree(onde)
    onde.mkdir(parents=True)
    if arquivo.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            for item in z.infolist():
                nome = Path(item.filename).name        # a release traz o exe e as DLLs soltos; nada sai da pasta
                if nome and not item.is_dir():
                    (onde / nome).write_bytes(z.read(item))
    else:
        (onde / "opengrep").write_bytes(conteudo)
    exe = executavel(onde)
    if not exe.exists():
        shutil.rmtree(onde, ignore_errors=True)
        return None, f"o {arquivo} nao trouxe o executavel do opengrep"
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    (onde / MARCA).write_text(esperado, encoding="utf-8")
    return exe, ""


def baixar(timeout: int = 300) -> tuple[Path | None, str]:
    """Baixa o binario oficial da release, confere e instala no cache. Usa rede (e o proxy do ambiente, se houver)."""
    chave = plataforma()
    if chave not in BINARIOS:
        return None, f"o opengrep nao tem binario para {chave[0]} {chave[1]}"
    arquivo, esperado = BINARIOS[chave]
    url = URL.format(versao=VERSAO, arquivo=arquivo)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - endereco fixo, https
            conteudo = r.read()
    except OSError as exc:
        return None, f"nao deu para baixar o opengrep {VERSAO} ({exc}). A etapa sast precisa de rede na primeira vez"
    onde = pasta()
    onde.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=onde.parent) as tmp:
        exe, motivo = instalar(conteudo, arquivo, esperado, Path(tmp) / "novo")
        if exe is None:
            return None, motivo
        if onde.exists():
            shutil.rmtree(onde)
        shutil.move(str(Path(tmp) / "novo"), str(onde))
    return executavel(onde), ""


def obter() -> tuple[Path | None, str]:
    """O binario: o que ja esta na maquina, ou o baixado agora."""
    exe, motivo = localizar()
    if exe is not None or nucleo.ferramentas_como_programa():
        return exe, motivo
    return baixar()
