"""Nucleo do prumo: modelo de achado, clone limpo e execucao de processo.

Nada aqui sabe o que e gitleaks ou semgrep — isso vive em ferramentas.py. Este modulo cuida do
que toda ferramenta precisa: rodar um comando sem travar a execucao inteira quando ele falha.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

TIMEOUT_PADRAO = 1800  # 30 min por ferramenta; a corrida inteira pode levar horas


class Severidade(str, Enum):
    CRITICA = "critica"
    ALTA = "alta"
    MEDIA = "media"
    BAIXA = "baixa"
    INFO = "info"

    @property
    def ordem(self) -> int:
        return {"critica": 0, "alta": 1, "media": 2, "baixa": 3, "info": 4}[self.value]


class Estado(str, Enum):
    OK = "ok"
    FALHOU = "falhou"
    INDISPONIVEL = "indisponivel"
    TIMEOUT = "timeout"
    PULADA = "pulada"


@dataclass
class Achado:
    ferramenta: str
    categoria: str
    severidade: Severidade
    titulo: str
    arquivo: str = ""
    linha: int | None = None
    regra: str = ""
    detalhe: str = ""

    @property
    def local(self) -> str:
        if not self.arquivo:
            return ""
        return f"{self.arquivo}:{self.linha}" if self.linha else self.arquivo


@dataclass
class Resultado:
    ferramenta: str
    categoria: str
    estado: Estado
    duracao_s: float = 0.0
    mensagem: str = ""
    achados: list[Achado] = field(default_factory=list)
    artefatos: list[Path] = field(default_factory=list)

    @property
    def resumo_severidade(self) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for a in self.achados:
            contagem[a.severidade.value] = contagem.get(a.severidade.value, 0) + 1
        return contagem


def decodificar(b: bytes) -> str:
    """Saida de processo no Windows nao e UTF-8 confiavel.

    Um unico acento numa saida de CLI derruba a leitura com UnicodeDecodeError, e usar
    errors='replace' direto so troca o crash por texto corrompido. A cascata tenta o mais
    provavel primeiro.
    """
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1", errors="replace")


@dataclass
class Saida:
    codigo: int
    out: str
    err: str
    duracao_s: float
    expirou: bool = False


def rodar(cmd: list[str], cwd: Path | None = None, timeout: int = TIMEOUT_PADRAO) -> Saida:
    """Roda um comando capturando bytes. NUNCA levanta por codigo de saida.

    Ferramenta de analise costuma sair com codigo != 0 justamente quando ACHA alguma coisa —
    tratar isso como erro inverteria o significado.
    """
    inicio = time.monotonic()
    try:
        p = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            timeout=timeout,
        )
        return Saida(p.returncode, decodificar(p.stdout), decodificar(p.stderr), time.monotonic() - inicio)
    except subprocess.TimeoutExpired:
        return Saida(-1, "", f"timeout apos {timeout}s", time.monotonic() - inicio, expirou=True)
    except FileNotFoundError as exc:
        return Saida(-2, "", f"executavel nao encontrado: {exc}", time.monotonic() - inicio)


def tem_executavel(nome: str) -> bool:
    return shutil.which(nome) is not None


def docker_disponivel() -> tuple[bool, str]:
    """Docker CLI instalado E daemon respondendo. Sao duas coisas diferentes.

    O Docker Desktop fechado deixa o CLI funcionando e o daemon morto, e o erro que sai dai
    ('cannot find the file specified' no named pipe) nao parece com 'o Docker esta fechado'.
    """
    if not tem_executavel("docker"):
        return False, "docker nao esta no PATH"
    s = rodar(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
    if s.codigo != 0:
        return False, "daemon do Docker nao respondeu (Docker Desktop fechado?)"
    return True, s.out.strip()


def rodar_container(
    imagem: str,
    args: list[str],
    montagem: Path,
    ponto_montagem: str = "/alvo",
    timeout: int = TIMEOUT_PADRAO,
    entrypoint: str | None = None,
) -> Saida:
    """Roda uma imagem com o clone montado somente-leitura.

    Somente-leitura de proposito: ferramenta de analise nao tem por que escrever no alvo, e um
    scan que altera o que esta medindo nao e um scan.
    """
    cmd = ["docker", "run", "--rm", "-v", f"{montagem.as_posix()}:{ponto_montagem}:ro", "-w", ponto_montagem]
    if entrypoint:
        cmd += ["--entrypoint", entrypoint]
    cmd += [imagem] + args
    return rodar(cmd, timeout=timeout)


def _url_com_token(url: str) -> tuple[str, bool]:
    """Injeta PRUMO_GIT_TOKEN na URL, se houver. Devolve (url, tem_token).

    O token NUNCA e logado nem gravado em arquivo: vive so na variavel de ambiente e no argv
    deste processo. Mesmo padrao usado nos deploys — e a mesma divida: token que passa por linha
    de comando precisa ser revogado depois.
    """
    token = os.environ.get("PRUMO_GIT_TOKEN", "").strip()
    if not token or not url.startswith("https://"):
        return url, False
    return url.replace("https://", f"https://oauth2:{token}@", 1), True


def _mascarar(texto: str) -> str:
    """Tira o token de qualquer mensagem antes de ela chegar em log ou excecao."""
    token = os.environ.get("PRUMO_GIT_TOKEN", "").strip()
    return texto.replace(token, "***") if token else texto


def clonar_limpo(url: str, ref: str, destino_pai: Path | None = None) -> tuple[Path, str]:
    """Clona a ref num diretorio temporario e devolve (caminho, hash completo do HEAD).

    Aceita URL https ou caminho local. Com PRUMO_GIT_TOKEN definida, autentica sem prompt.

    Clone COMPLETO, nao raso: o gitleaks precisa do historico para achar segredo que foi
    'removido' num commit posterior e continua vivo no objeto anterior — e continua valido,
    porque remover do codigo nao revoga a credencial.
    """
    base = Path(destino_pai or tempfile.mkdtemp(prefix="prumo-"))
    alvo = base / "alvo"
    if alvo.exists():
        shutil.rmtree(alvo, ignore_errors=True)

    origem, _ = _url_com_token(url)
    ambiente_sem_prompt = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    inicio = time.monotonic()
    try:
        p = subprocess.run(
            ["git", "clone", "--branch", ref, origem, str(alvo)],
            capture_output=True, timeout=1800, env=ambiente_sem_prompt,
        )
        s = Saida(p.returncode, decodificar(p.stdout), decodificar(p.stderr), time.monotonic() - inicio)
    except subprocess.TimeoutExpired:
        raise RuntimeError("clone estourou o tempo (1800s)") from None

    if s.codigo != 0:
        erro = _mascarar(s.err.strip())[:400]
        if "could not read Username" in erro or "Authentication failed" in erro:
            raise RuntimeError(
                f"clone falhou por autenticacao. Defina PRUMO_GIT_TOKEN com um PAT de leitura, "
                f"ou aponte repo.url para um caminho local no perfil.\n  {erro}"
            )
        raise RuntimeError(f"clone falhou: {erro}")

    # Hash COMPLETO (ADR-0013): o revisor confere com o ultimo commit do MR, e hash curto pode colidir.
    h = rodar(["git", "rev-parse", "HEAD"], cwd=alvo)
    return alvo, h.out.strip()


def ler_json(texto: str) -> dict | list | None:
    try:
        return json.loads(texto)
    except (json.JSONDecodeError, TypeError):
        return None
