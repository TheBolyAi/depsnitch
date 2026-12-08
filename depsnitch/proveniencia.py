"""Com o que a corrida rodou: versao do depsnitch, do SDK e de cada ferramenta.

Um relatorio so serve de evidencia se disser com que versoes foi produzido. Duas corridas do mesmo commit
que dao numeros diferentes quase sempre diferem aqui: outro SDK, outra imagem por tras da mesma tag.

Este modulo so LE o ambiente. Nada do que ele coleta decide gate ou estado de etapa, e uma versao que nao
pode ser lida vira "nao identificado", nunca um erro. O manifesto completo da corrida (comando, duracao e
codigo de saida por ferramenta) e da Onda 2, junto com o envelope.
"""
from __future__ import annotations

import os
import platform
import re
from pathlib import Path

from . import ferramentas, nucleo, opengrep

NAO_IDENTIFICADO = "nao identificado"

# etapa do perfil -> (rotulo, imagem) das ferramentas que rodam em conteiner
_IMAGENS = {
    "segredos": ("gitleaks", ferramentas.IMG_GITLEAKS),
    "dependencias": ("osv-scanner", ferramentas.IMG_OSV),
}
_ETAPAS_DOTNET = frozenset({"dependencias-dotnet", "sast-dotnet", "testes", "sbom", "estrutura"})


def primeira_linha(saida: nucleo.Saida) -> str:
    """A primeira linha nao vazia do stdout de um comando de versao, ou NAO_IDENTIFICADO."""
    if saida.codigo != 0:
        return NAO_IDENTIFICADO
    return next((l.strip() for l in saida.out.splitlines() if l.strip()), NAO_IDENTIFICADO)


def versao_da_ferramenta_dotnet(listagem: str, pacote: str) -> str:
    """Versao de um pacote na saida de `dotnet tool list -g` (colunas: id, versao, comandos)."""
    for linha in listagem.splitlines():
        campos = linha.split()
        if len(campos) >= 2 and campos[0].lower() == pacote.lower():
            return campos[1]
    return NAO_IDENTIFICADO


def digest_da_imagem(saida: nucleo.Saida) -> str:
    """O `sha256:...` de `docker image inspect --format {{index .RepoDigests 0}}`.

    A tag diz o que foi pedido; o digest diz o que rodou. Tag pode ser regravada no registro, digest nao.
    """
    m = re.search(r"sha256:[0-9a-f]{64}", saida.out if saida.codigo == 0 else "")
    return m[0] if m else NAO_IDENTIFICADO


# programa -> o comando que diz a versao dele (dentro da imagem do depsnitch, onde nao ha digest de imagem a ler)
_COMANDO_DE_VERSAO = {"gitleaks": ["gitleaks", "version"], "osv-scanner": ["osv-scanner", "--version"],
                      "opengrep": ["opengrep", "--version"]}
VARIAVEL_DA_VERSAO_DA_IMAGEM = "DEPSNITCH_IMAGEM"      # o Dockerfile grava aqui o commit com que a imagem foi feita


def versao_do_programa(nome: str) -> str:
    """A versao que o proprio programa diz ter, com o nome na frente: `gitleaks 8.30.1`."""
    if not nucleo.tem_executavel(nome):
        return "nao instalado na imagem" if nucleo.na_imagem() else "nao instalado"
    linha = primeira_linha(nucleo.rodar(_COMANDO_DE_VERSAO[nome], timeout=30))
    m = re.search(r"\d+\.\d+\.\d+", linha)
    return f"{nome} {m[0]}" if m else NAO_IDENTIFICADO


def _versao_do_depsnitch(raiz: Path) -> str:
    if nucleo.na_imagem():           # a imagem leva o codigo, nao o .git: o commit vem de quem a construiu
        return os.environ.get(VARIAVEL_DA_VERSAO_DA_IMAGEM, "").strip() or NAO_IDENTIFICADO
    marca = raiz / nucleo.MARCA_DA_DISTRIBUICAO.name
    if marca.is_file():              # a distribuicao do app tambem nao tem .git (AB#64)
        return marca.read_text(encoding="utf-8").strip() or NAO_IDENTIFICADO
    commit = nucleo.rodar(["git", "rev-parse", "HEAD"], cwd=raiz, timeout=30)
    if commit.codigo != 0 or not commit.out.strip():
        return NAO_IDENTIFICADO
    sujo = nucleo.rodar(["git", "status", "--porcelain"], cwd=raiz, timeout=30)
    marca = " (com alteracoes locais nao commitadas)" if sujo.codigo == 0 and sujo.out.strip() else ""
    return commit.out.strip() + marca


def coletar(raiz_do_depsnitch: Path, alvo: Path, etapas: list[str]) -> list[tuple[str, str]]:
    """Pares (o que, versao) para o bloco de proveniencia do relatorio, na ordem em que aparecem.

    So entram as ferramentas das etapas pedidas. O `dotnet --version` roda DENTRO do clone, porque um
    `global.json` do repositorio analisado muda o SDK que as etapas usam.
    """
    itens = [
        ("depsnitch", _versao_do_depsnitch(raiz_do_depsnitch)),
        ("sistema", f"{platform.system()} {platform.release()} ({platform.machine()})"),
        ("python", platform.python_version()),
        ("git", primeira_linha(nucleo.rodar(["git", "--version"], timeout=30)).removeprefix("git version ")),
    ]
    if _ETAPAS_DOTNET.intersection(etapas):
        itens.append(("SDK do .NET (no clone)", primeira_linha(nucleo.rodar(["dotnet", "--version"], cwd=alvo, timeout=60))))
    if "sbom" in etapas:
        listagem = nucleo.rodar(["dotnet", "tool", "list", "-g"], timeout=60)
        itens.append(("CycloneDX .NET", versao_da_ferramenta_dotnet(listagem.out if listagem.codigo == 0 else "", "cyclonedx")))
    if "cobertura" in etapas:
        listagem = nucleo.rodar(["dotnet", "tool", "list", "-g"], timeout=60)
        itens.append(("coverlet", versao_da_ferramenta_dotnet(listagem.out if listagem.codigo == 0 else "", "coverlet.console")))
    if "sast" in etapas:
        # O Opengrep nao roda em conteiner (ADR-0063). Fora da imagem, a versao e a fixa: o binario so roda se o SHA-256
        # dela bateu. O formato e o de programa ("opengrep 2.1.0"), nao o de imagem: o envelope le "x · sha256:" como
        # imagem de conteiner, e o schema recusa (achado em 08/12/2026, AB#11071).
        if nucleo.ferramentas_como_programa():
            itens.append(("opengrep", versao_do_programa("opengrep")))
        else:
            itens.append(("opengrep", f"opengrep {opengrep.VERSAO}"))
    em_conteiner = [e for e in etapas if e in _IMAGENS]
    if em_conteiner and nucleo.ferramentas_como_programa():
        for etapa in em_conteiner:
            rotulo, _ = _IMAGENS[etapa]
            itens.append((rotulo, versao_do_programa(rotulo)))
    elif em_conteiner:
        itens.append(("docker", primeira_linha(nucleo.rodar(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30))))
        for etapa in em_conteiner:
            rotulo, imagem = _IMAGENS[etapa]
            digest = digest_da_imagem(nucleo.rodar(
                ["docker", "image", "inspect", "--format", "{{index .RepoDigests 0}}", imagem], timeout=30))
            itens.append((rotulo, f"{imagem} · {digest}"))
    return itens
