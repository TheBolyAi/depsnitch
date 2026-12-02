"""Com o que a corrida rodou: versao do depsnitch, do SDK e de cada ferramenta.

Um relatorio so serve de evidencia se disser com que versoes foi produzido. Duas corridas do mesmo commit
que dao numeros diferentes quase sempre diferem aqui: outro SDK, outra imagem por tras da mesma tag.

Este modulo so LE o ambiente. Nada do que ele coleta decide gate ou estado de etapa, e uma versao que nao
pode ser lida vira "nao identificado", nunca um erro. O manifesto completo da corrida (comando, duracao e
codigo de saida por ferramenta) e da Onda 2, junto com o envelope.
"""
from __future__ import annotations

import platform
import re
from pathlib import Path

from . import ferramentas, nucleo

NAO_IDENTIFICADO = "nao identificado"

# etapa do perfil -> (rotulo, imagem) das ferramentas que rodam em conteiner
_IMAGENS = {
    "segredos": ("gitleaks", ferramentas.IMG_GITLEAKS),
    "dependencias": ("osv-scanner", ferramentas.IMG_OSV),
    "sast": ("semgrep", ferramentas.IMG_SEMGREP),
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


def _versao_do_depsnitch(raiz: Path) -> str:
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
    em_conteiner = [e for e in etapas if e in _IMAGENS]
    if em_conteiner:
        itens.append(("docker", primeira_linha(nucleo.rodar(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30))))
        for etapa in em_conteiner:
            rotulo, imagem = _IMAGENS[etapa]
            digest = digest_da_imagem(nucleo.rodar(
                ["docker", "image", "inspect", "--format", "{{index .RepoDigests 0}}", imagem], timeout=30))
            itens.append((rotulo, f"{imagem} · {digest}"))
    return itens
