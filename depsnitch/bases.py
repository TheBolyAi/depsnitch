"""A base de avisos do OSV guardada na maquina, e o `depsnitch atualizar` que a baixa (AB#10926, ADR-0037).

A conferencia dos pacotes no OSV (ADR-0032) consulta a rede a cada corrida. Com a base numa pasta local ela
roda sem rede e da o mesmo resultado. E a base que a esteira vai usar, onde nao ha rede (docs/v1).

A base fica numa PASTA, nao num volume do Docker: da para ler a idade sem subir conteiner, e na imagem do
depsnitch (item 5 da V1) e o caminho onde o volume `depsnitch-bases` sera montado.

Regra de hoje, decidida com o arquiteto em 30/11/2026: base com menos de 24 h e usada sem rede; base velha ou
ausente, a conferencia consulta pela rede e avisa. O "nao sai ok com a base velha" fica para a imagem.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ferramentas, nucleo

VARIAVEL = "DEPSNITCH_BASES"
MARCA = "atualizada.json"                    # quem diz a idade: gravada pelo depsnitch quando o download prova que deu certo
VALIDADE = timedelta(hours=24)
ECOSSISTEMAS = ("NuGet",)                    # o depsnitch so atende .NET
VARIAVEL_DO_OSV = "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"
# O osv-scanner so baixa a base do ecossistema que ele ve no que esta lendo. Este SBOM minimo existe para isso:
# um pacote de NuGet qualquer, so para ele saber qual base buscar.
SBOM_DE_ISCA = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1, "components": [
    {"type": "library", "name": "Newtonsoft.Json", "version": "13.0.3", "purl": "pkg:nuget/Newtonsoft.Json@13.0.3"}]}


def pasta() -> Path:
    """Onde a base fica: `DEPSNITCH_BASES` se definida; senao ao lado do cache da linha de base."""
    definida = os.environ.get(VARIAVEL)
    if definida:
        return Path(definida)
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "depsnitch" / "bases"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "depsnitch" / "bases"


def arquivo(onde: Path, ecossistema: str = "NuGet") -> Path:
    """O arquivo em que o osv-scanner guarda a base de um ecossistema."""
    return onde / "osv-scanner" / ecossistema / "all.zip"


@dataclass(frozen=True)
class Estado:
    existe: bool
    quando: datetime | None = None           # a ultima atualizacao que deu certo

    def idade(self, agora: datetime | None = None) -> timedelta | None:
        if self.quando is None:
            return None
        return (agora or datetime.now(timezone.utc)) - self.quando

    def fresca(self, agora: datetime | None = None) -> bool:
        idade = self.idade(agora)
        return self.existe and idade is not None and timedelta(0) <= idade < VALIDADE


def estado(onde: Path | None = None) -> Estado:
    """A base existe, e de quando e. Marca ilegivel ou arquivo ausente: nao existe (o depsnitch nao confia no que nao le)."""
    onde = onde or pasta()
    if not all(arquivo(onde, e).is_file() and arquivo(onde, e).stat().st_size > 0 for e in ECOSSISTEMAS):
        return Estado(False)
    try:
        dados = json.loads((onde / MARCA).read_text(encoding="utf-8"))
        quando = datetime.fromisoformat(dados["quando"])
    except (OSError, ValueError, KeyError, TypeError):
        return Estado(False)
    if quando.tzinfo is None or not set(ECOSSISTEMAS) <= set(dados.get("ecossistemas") or []):
        return Estado(False)
    return Estado(True, quando)


def dia_e_hora(quando: datetime) -> str:
    return quando.astimezone().strftime("%d/%m/%Y %H:%M")


def descricao(e: Estado, agora: datetime | None = None) -> str:
    """Em uma frase, para a observacao da etapa e para o `depsnitch doutor`."""
    if not e.existe:
        return "a base local não existe"
    if e.fresca(agora):
        return f"base local de {dia_e_hora(e.quando)}"
    return f"a base local é de {dia_e_hora(e.quando)}, com mais de {int(VALIDADE.total_seconds() // 3600)} h"


# --------------------------------------------------------------------------- os comandos do docker
def comando_de_baixar(onde: Path, isca: Path) -> list[str]:
    return ["docker", "run", "--rm", "-e", f"{VARIAVEL_DO_OSV}=/bases", "-v", f"{onde.as_posix()}:/bases",
            "-v", f"{isca.as_posix()}:/alvo:ro", ferramentas.IMG_OSV,
            "--experimental-offline", "--experimental-download-offline-databases", "--format", "json", "--sbom", "/alvo/isca.json"]


def comando_sem_rede(onde: Path, pasta_do_sbom: Path, sbom: str) -> list[str]:
    """A conferencia com a base local. `--network none`: se a base faltar, falha; nunca consulta a rede escondido."""
    return ["docker", "run", "--rm", "--network", "none", "-e", f"{VARIAVEL_DO_OSV}=/bases", "-v", f"{onde.as_posix()}:/bases:ro",
            "-v", f"{pasta_do_sbom.as_posix()}:/alvo:ro", "-w", "/alvo", ferramentas.IMG_OSV,
            "--experimental-offline", "--format", "json", "--sbom", f"/alvo/{sbom}"]


def baixar(onde: Path, isca: Path, timeout: int = 900) -> nucleo.Saida:
    """Baixa a base. Na imagem do depsnitch, o osv-scanner e um programa e a pasta da base vai pela variavel dele."""
    if nucleo.ferramentas_como_programa():
        return nucleo.rodar(["osv-scanner", "--experimental-offline", "--experimental-download-offline-databases",
                             "--format", "json", "--sbom", (isca / "isca.json").as_posix()],
                            timeout=timeout, ambiente={VARIAVEL_DO_OSV: onde.as_posix()})
    return nucleo.rodar(comando_de_baixar(onde, isca), timeout=timeout)


def conferir_sem_rede(onde: Path, pasta_do_sbom: Path, sbom: str, timeout: int = 600) -> nucleo.Saida:
    """A conferencia com a base local. Na imagem nao ha como desligar a rede so deste comando: quem garante que ele
    nao consulta nada e a opcao `--experimental-offline` do proprio osv-scanner."""
    if nucleo.ferramentas_como_programa():
        return nucleo.rodar(["osv-scanner", "--experimental-offline", "--format", "json", "--sbom", (pasta_do_sbom / sbom).as_posix()],
                            cwd=pasta_do_sbom, timeout=timeout, ambiente={VARIAVEL_DO_OSV: onde.as_posix()})
    return nucleo.rodar(comando_sem_rede(onde, pasta_do_sbom, sbom), timeout=timeout)


def carregou(err: str) -> list[str]:
    """Os ecossistemas que o osv-scanner disse ter carregado da base local ("Loaded NuGet local db from ...")."""
    return re.findall(r"Loaded (\S+) local db from", err or "")


# --------------------------------------------------------------------------- depsnitch atualizar
def atualizar(onde: Path | None = None, agora: datetime | None = None) -> tuple[bool, str]:
    """Baixa a base para a pasta. Devolve (deu certo, o que dizer). Usa rede; e o unico ponto do depsnitch que escreve aqui."""
    onde = onde or pasta()
    ok, motivo = nucleo.docker_disponivel()
    if not ok:
        return False, f"não atualizei: o Docker não está disponível ({motivo}). A base é baixada pelo osv-scanner, que roda em contêiner."
    onde.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="depsnitch-isca-") as tmp:
        isca = Path(tmp)
        (isca / "isca.json").write_text(json.dumps(SBOM_DE_ISCA), encoding="utf-8")
        s = baixar(onde, isca)
    faltam = [e for e in ECOSSISTEMAS if e not in carregou(s.err) or not arquivo(onde, e).is_file() or not arquivo(onde, e).stat().st_size]
    if s.expirou or faltam:
        linhas = [l.strip() for l in (s.err or "").splitlines() if l.strip()]
        return False, (f"não atualizei: o osv-scanner não baixou a base de {', '.join(faltam) or 'avisos'} "
                       f"(rc={s.codigo}). {linhas[-1] if linhas else ''}".strip()[:400] + " A base que já existia continua como estava.")
    quando = agora or datetime.now(timezone.utc)
    (onde / MARCA).write_text(json.dumps({"quando": quando.isoformat(), "ecossistemas": list(ECOSSISTEMAS),
                                          "ferramenta": ferramentas.IMG_OSV}, indent=1) + "\n", encoding="utf-8")
    tamanho = sum(arquivo(onde, e).stat().st_size for e in ECOSSISTEMAS) / (1024 * 1024)
    return True, (f"base de avisos atualizada em {dia_e_hora(quando)}: {', '.join(ECOSSISTEMAS)}, {tamanho:.1f} MB, em {onde}. "
                  f"Vale por {int(VALIDADE.total_seconds() // 3600)} h.")
