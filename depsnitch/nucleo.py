"""Nucleo do depsnitch: modelo de achado, clone limpo e execucao de processo.

Nada aqui sabe o que e gitleaks ou opengrep — isso vive em ferramentas.py. Este modulo cuida do
que toda ferramenta precisa: rodar um comando sem travar a execucao inteira quando ele falha.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from urllib.parse import urlsplit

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
    dados: dict = field(default_factory=dict)   # fatos da ferramenta que nao cabem no titulo (pacote, versao...)

    @property
    def local(self) -> str:
        if not self.arquivo:
            return ""
        return f"{self.arquivo}:{self.linha}" if self.linha else self.arquivo


@dataclass
class Alcance:
    """Quanto a etapa leu, e quanto devia ler, na unidade dela (ADR-0038). None = a ferramenta nao da o numero.

    `esperados` e `lidos` sao os nomes, quando a etapa os tem: e deles que sai a lacuna com nome.
    """
    unidade: str
    analisados: int | None = None
    elegiveis: int | None = None
    lidos: tuple[str, ...] = ()
    esperados: tuple[str, ...] = ()
    falhas_parse: int | None = None
    lacunas: tuple[str, ...] | None = None      # as frases ja prontas, quando o alcance foi lido de um envelope
    nao_cobre: tuple[str, ...] = ()             # o que a etapa nunca cobre, por desenho (lido do envelope)

    def faltam(self) -> list[str]:
        """Os esperados que nao foram lidos, na ordem em que eram esperados. Nome de projeto nao diferencia maiuscula."""
        lidos = {n.casefold() for n in self.lidos}
        return [n for n in self.esperados if n.casefold() not in lidos]


@dataclass
class Resultado:
    ferramenta: str
    categoria: str
    estado: Estado
    duracao_s: float = 0.0
    mensagem: str = ""
    achados: list[Achado] = field(default_factory=list)
    artefatos: list[Path] = field(default_factory=list)
    alcance: Alcance | None = None


# Ferramentas que MEDEM e nao verificam: o resultado delas nao decide gate nem nota, mesmo estando numa categoria
# que decide (a cobertura fica na categoria dos testes, que e onde o envelope e o relatorio a mostram).
MEDIDAS = frozenset({"coverlet"})


def e_medida(r: "Resultado") -> bool:
    return r.ferramenta in MEDIDAS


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


# Variaveis que um processo filho pode herdar (SEG-002). Tudo que roda build, teste ou analisador do
# repositorio analisado executa codigo desse repositorio: o que estiver no ambiente, ele le. A lista e o
# que git, dotnet, MSBuild, NuGet e docker precisam para funcionar; o resto (DEPSNITCH_GIT_TOKEN, credenciais
# de nuvem, tokens de outras ferramentas) nao passa. Comparacao sem diferenciar maiusculas, como no Windows.
_AMBIENTE_NOMES = frozenset({
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "OS",
    "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "USERNAME", "USER", "LOGNAME",
    "USERDOMAIN", "COMPUTERNAME", "HOSTNAME", "SHELL",
    "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "PUBLIC",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432",
    "NUMBER_OF_PROCESSORS", "LANG", "LANGUAGE", "TZ", "PSMODULEPATH",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
})
_AMBIENTE_PREFIXOS = ("PROCESSOR_", "LC_", "DOTNET_", "NUGET_", "MSBUILD", "DOCKER_", "VS", "VCTOOLS")
_ambiente_extra: set[str] = set()


def permitir_no_ambiente(nomes) -> None:
    """Acrescenta variaveis a lista permitida (`--permitir-ambiente`, ou o bloco `ambiente.permitir` do perfil).

    `DEPSNITCH_*` nunca entra, nem a pedido: e onde vive o token do depsnitch.
    """
    _ambiente_extra.update(str(n).upper() for n in (nomes or []) if not str(n).upper().startswith("DEPSNITCH_"))


def ambiente_dos_filhos(base: dict | None = None) -> dict[str, str]:
    """O ambiente que todo processo filho recebe: so o que esta na lista permitida (SEG-002)."""
    origem = os.environ if base is None else base
    return {
        k: v for k, v in origem.items()
        if not k.upper().startswith("DEPSNITCH_")
        and (k.upper() in _AMBIENTE_NOMES or k.upper() in _ambiente_extra or k.upper().startswith(_AMBIENTE_PREFIXOS))
    }


# No Windows, programa de console chamado por um processo sem console (o app de desktop, AB#11071) abre uma janela
# preta por chamada. Sem janela, a saida continua vindo pelo pipe. Fora do Windows a constante nao existe e vale 0.
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def rodar(cmd: list[str], cwd: Path | None = None, timeout: int = TIMEOUT_PADRAO,
          ambiente: dict[str, str] | None = None) -> Saida:
    """Roda um comando capturando bytes. NUNCA levanta por codigo de saida.

    Ferramenta de analise costuma sair com codigo != 0 justamente quando ACHA alguma coisa —
    tratar isso como erro inverteria o significado.

    `ambiente` acrescenta variaveis que o proprio depsnitch escolheu para aquele comando (nunca o que veio de fora).
    """
    inicio = time.monotonic()
    try:
        p = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            timeout=timeout,
            env={**ambiente_dos_filhos(), **(ambiente or {})},
            creationflags=SEM_JANELA,
        )
        return Saida(p.returncode, decodificar(p.stdout), decodificar(p.stderr), time.monotonic() - inicio)
    except subprocess.TimeoutExpired:
        return Saida(-1, "", f"timeout apos {timeout}s", time.monotonic() - inicio, expirou=True)
    except FileNotFoundError as exc:
        return Saida(-2, "", f"executavel nao encontrado: {exc}", time.monotonic() - inicio)


def tem_executavel(nome: str) -> bool:
    return shutil.which(nome) is not None


# Dentro da imagem do depsnitch (ADR-0057) as ferramentas sao programas instalados nela: nao ha docker la dentro,
# e nem deve haver. Quem liga o modo e o Dockerfile; fora da imagem a variavel nao existe.
VARIAVEL_DA_IMAGEM = "DEPSNITCH_NA_IMAGEM"
DENTRO_DA_IMAGEM = "ferramentas instaladas na imagem do depsnitch"


def na_imagem() -> bool:
    return os.environ.get(VARIAVEL_DA_IMAGEM) == "1"


# A distribuicao que vai dentro do app de desktop (AB#64, ADR-0066): o pacote, o extrator ja compilado e este arquivo,
# com o commit de onde ela saiu. Sem .git e sem NuGet: nada e compilado nem lido do git na maquina de quem usa.
MARCA_DA_DISTRIBUICAO = Path(__file__).resolve().parent.parent / "depsnitch-versao.txt"


def distribuicao_pronta() -> bool:
    return MARCA_DA_DISTRIBUICAO.is_file()


DENTRO_DO_APP = "ferramentas que vieram no app de desktop"


def ferramentas_como_programa() -> bool:
    """O gitleaks, o osv-scanner e o Opengrep rodam como programa, sem conteiner: dentro da imagem, ou na distribuicao do
    app, que os leva na pasta `programas/` e a poe no PATH (AB#65, ADR-0067). Na linha de comando, continua o Docker."""
    return na_imagem() or distribuicao_pronta()


def programa_da_imagem(imagem: str) -> str:
    """O programa que uma imagem de ferramenta roda: `ghcr.io/google/osv-scanner:v1.9.1` -> `osv-scanner`."""
    return imagem.rsplit("/", 1)[-1].split("@")[0].split(":")[0]


def comando_na_imagem(imagem: str, args: list[str], montagem: Path, ponto_montagem: str = "/alvo",
                      entrypoint: str | None = None) -> list[str]:
    """O mesmo comando de `rodar_container`, como programa: o ponto de montagem vira o caminho de verdade."""
    onde = montagem.as_posix()
    reais = [onde + a[len(ponto_montagem):] if a == ponto_montagem or a.startswith(ponto_montagem + "/") else a for a in args]
    if entrypoint is None:
        return [programa_da_imagem(imagem), *reais]
    return [entrypoint, *reais] if entrypoint else reais


def docker_disponivel() -> tuple[bool, str]:
    """Docker CLI instalado E daemon respondendo. Sao duas coisas diferentes.

    O Docker Desktop fechado deixa o CLI funcionando e o daemon morto, e o erro que sai dai
    ('cannot find the file specified' no named pipe) nao parece com 'o Docker esta fechado'.

    O codigo de saida sozinho nao serve: com o daemon parado, o `docker info --format` do CLI 27.4.0 sai
    com codigo 0, saida vazia e o erro no stderr (medido em 26/11/2026). Sem a versao do servidor na
    saida, o daemon nao respondeu.
    """
    if na_imagem():
        return True, DENTRO_DA_IMAGEM
    if distribuicao_pronta():
        return True, DENTRO_DO_APP
    if not tem_executavel("docker"):
        return False, "docker nao esta no PATH"
    s = rodar(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
    if s.codigo != 0 or not s.out.strip():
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

    Dentro da imagem do depsnitch nao ha conteiner dentro de conteiner: roda o programa, na pasta do clone. O clone
    ali e uma copia descartavel, que morre com o conteiner.
    """
    if ferramentas_como_programa():
        return rodar(comando_na_imagem(imagem, args, montagem, ponto_montagem, entrypoint), cwd=montagem, timeout=timeout)
    cmd = ["docker", "run", "--rm", "-v", f"{montagem.as_posix()}:{ponto_montagem}:ro", "-w", ponto_montagem]
    if entrypoint:
        cmd += ["--entrypoint", entrypoint]
    cmd += [imagem] + args
    return rodar(cmd, timeout=timeout)


def _ambiente_do_clone(url: str) -> dict[str, str]:
    """Ambiente do `git clone`: o minimo, sem prompt e, se houver DEPSNITCH_GIT_TOKEN, com a credencial.

    O token NAO vai na URL (SEG-001 d). Na URL ele aparecia na linha de comando do git e era gravado em
    `.git/config` (`remote.origin.url`) do clone. Aqui ele vai como configuracao passada por variavel de
    ambiente (`GIT_CONFIG_COUNT`/`KEY`/`VALUE`), que o git le e nao grava em lugar nenhum:

    - `http.<origem>.extraHeader`: cabecalho `Authorization: Basic` so para o servidor do repositorio;
    - `credential.helper` vazio: o gerenciador de credenciais nao e consultado nem guarda o token.
    """
    env = ambiente_dos_filhos()
    env["GIT_TERMINAL_PROMPT"] = "0"
    token = os.environ.get("DEPSNITCH_GIT_TOKEN", "").strip()
    partes = urlsplit(url)
    if not token or partes.scheme != "https" or not partes.hostname:
        return env
    origem = f"https://{partes.hostname}" + (f":{partes.port}" if partes.port else "") + "/"
    env.update({
        "GIT_CONFIG_COUNT": "2",
        "GIT_CONFIG_KEY_0": f"http.{origem}.extraHeader",
        "GIT_CONFIG_VALUE_0": "Authorization: Basic " + _basic(token),
        "GIT_CONFIG_KEY_1": "credential.helper",
        "GIT_CONFIG_VALUE_1": "",
    })
    return env


def _basic(token: str) -> str:
    return base64.b64encode(f"oauth2:{token}".encode()).decode()


def _mascarar(texto: str) -> str:
    """Tira o token (puro e na forma do cabecalho) de qualquer mensagem antes de ela chegar em log ou excecao."""
    token = os.environ.get("DEPSNITCH_GIT_TOKEN", "").strip()
    if not token:
        return texto
    return texto.replace(token, "***").replace(_basic(token), "***")


def apagar_arvore(caminho: Path) -> bool:
    """Apaga a pasta de verdade e devolve se ela sumiu (SEG-001 a).

    No Windows os objetos do git sao somente-leitura: o `rmtree` falha neles, e com `ignore_errors=True` o
    historico do clone (com os segredos dele) ficava no %TEMP% sem ninguem saber. Aqui o atributo e tirado e
    a remocao e tentada de novo; quem chama confere o retorno e avisa.
    """
    def _tirar_somente_leitura(funcao, alvo, _exc):
        os.chmod(alvo, stat.S_IWRITE)
        funcao(alvo)

    if caminho.exists():
        # o Python 3.12 trocou `onerror` por `onexc`; o 3.11, que o depsnitch aceita, so conhece o primeiro
        tratar = {"onexc": _tirar_somente_leitura} if sys.version_info >= (3, 12) else {"onerror": _tirar_somente_leitura}
        try:
            shutil.rmtree(caminho, **tratar)
        except OSError:
            pass
    return not caminho.exists()


def clonar_limpo(url: str, ref: str, destino_pai: Path | None = None) -> tuple[Path, str]:
    """Clona a ref num diretorio temporario e devolve (caminho, hash completo do HEAD).

    Aceita URL https ou caminho local. Com DEPSNITCH_GIT_TOKEN definida, autentica sem prompt.

    Clone COMPLETO, nao raso: o gitleaks precisa do historico para achar segredo que foi
    'removido' num commit posterior e continua vivo no objeto anterior — e continua valido,
    porque remover do codigo nao revoga a credencial.

    `--no-hardlinks`: num clone de caminho local no mesmo disco, os objetos seriam o MESMO arquivo do
    repositorio de origem, e apagar o clone mexeria no atributo somente-leitura da origem.
    """
    base = Path(destino_pai or tempfile.mkdtemp(prefix="depsnitch-"))
    alvo = base / "alvo"
    if not apagar_arvore(alvo):
        raise RuntimeError(f"nao consegui limpar a pasta do clone anterior: {alvo}")

    inicio = time.monotonic()
    try:
        p = subprocess.run(
            ["git", "clone", "--no-hardlinks", "--branch", ref, url, str(alvo)],
            capture_output=True, timeout=1800, env=_ambiente_do_clone(url), creationflags=SEM_JANELA,
        )
        s = Saida(p.returncode, decodificar(p.stdout), decodificar(p.stderr), time.monotonic() - inicio)
    except subprocess.TimeoutExpired:
        raise RuntimeError("clone estourou o tempo (1800s)") from None

    if s.codigo != 0:
        erro = _mascarar(s.err.strip())[:400]
        if "could not read Username" in erro or "Authentication failed" in erro:
            raise RuntimeError(
                f"clone falhou por autenticacao. Defina DEPSNITCH_GIT_TOKEN com um PAT de leitura, "
                f"ou aponte repo.url para um caminho local no perfil.\n  {erro}"
            )
        raise RuntimeError(f"clone falhou: {erro}")

    # Hash COMPLETO (ADR-0013): o revisor confere com o ultimo commit do MR, e hash curto pode colidir.
    h = rodar(["git", "rev-parse", "HEAD"], cwd=alvo)
    return alvo, h.out.strip()


@dataclass
class RepositorioLocal:
    """O repositorio da pasta em que o dev chamou o depsnitch, no estado em que esta."""
    raiz: Path
    commit: str               # hash completo do HEAD
    branch: str               # "" quando o HEAD esta solto (detached)
    origem: str               # URL do remoto `origin`, sem credencial; "" se nao houver
    nao_commitados: int       # arquivos com alteracao que NAO entra na analise


def repositorio_local(pasta: Path) -> RepositorioLocal:
    """Le o repositorio git que contem `pasta`. Levanta RuntimeError se nao houver, ou se nao houver commit."""
    topo = rodar(["git", "rev-parse", "--show-toplevel"], cwd=pasta, timeout=30)
    if topo.codigo != 0 or not topo.out.strip():
        raise RuntimeError(f"{pasta} nao esta dentro de um repositorio git. Entre na pasta do repositorio, ou passe --repo.")
    raiz = Path(topo.out.strip())
    commit = rodar(["git", "rev-parse", "HEAD"], cwd=raiz, timeout=30)
    if commit.codigo != 0 or not commit.out.strip():
        raise RuntimeError(f"o repositorio em {raiz} ainda nao tem nenhum commit; o depsnitch analisa o que esta commitado.")
    branch = rodar(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=raiz, timeout=30)
    remoto = rodar(["git", "remote", "get-url", "origin"], cwd=raiz, timeout=30)
    # Na imagem o repositorio vem montado de outra maquina, e a configuracao de fim de linha de la (a do usuario, no
    # Windows) nao vem junto: sem ela, todo arquivo baixado com CRLF pareceria alterado. Medido em 02/12/2026.
    fim_de_linha = ["-c", "core.autocrlf=true"] if na_imagem() else []
    sujo = rodar(["git", *fim_de_linha, "status", "--porcelain"], cwd=raiz, timeout=120)
    return RepositorioLocal(
        raiz=raiz,
        commit=commit.out.strip(),
        branch=branch.out.strip() if branch.codigo == 0 else "",
        origem=remoto.out.strip() if remoto.codigo == 0 else "",
        nao_commitados=len([l for l in sujo.out.splitlines() if l.strip()]) if sujo.codigo == 0 else 0,
    )


def clonar_commit(origem: Path, commit: str, destino_pai: Path | None = None) -> Path:
    """Copia limpa de um commit de um repositorio LOCAL, num diretorio temporario. Devolve o caminho.

    E o que o depsnitch analisa quando roda de dentro do repositorio do produto: so o que esta commitado, com o
    historico completo (o gitleaks precisa dele). Alteracao nao commitada e arquivo ignorado nao vem junto,
    entao o resultado e o mesmo que o revisor e a esteira vao ver.
    """
    base = Path(destino_pai or tempfile.mkdtemp(prefix="depsnitch-"))
    alvo = base / "alvo"
    if not apagar_arvore(alvo):
        raise RuntimeError(f"nao consegui limpar a pasta do clone anterior: {alvo}")
    c = rodar(["git", "clone", "--no-hardlinks", "--no-checkout", str(origem), str(alvo)], timeout=1800)
    if c.codigo != 0:
        raise RuntimeError(f"clone local falhou: {c.err.strip()[:400]}")
    s = rodar(["git", "checkout", "--detach", commit], cwd=alvo, timeout=600)
    if s.codigo != 0:
        raise RuntimeError(f"nao consegui posicionar a copia no commit {commit}: {s.err.strip()[:300]}")
    return alvo


def ler_json(texto: str) -> dict | list | None:
    try:
        return json.loads(texto)
    except (json.JSONDecodeError, TypeError):
        return None
