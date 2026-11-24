"""Configuracao do produto: o arquivo `.prumo.yml` na raiz do repositorio analisado (docs/v1, paginas 2 e 4).

O dev na maquina dele e o job da esteira leem o MESMO arquivo, do commit que esta sendo analisado. Mudar a
configuracao e mudar o repositorio do produto, por merge request.

Aqui so ha leitura e validacao, em funcoes puras: recebem o texto do arquivo e devolvem o perfil pronto ou a
lista do que esta errado. Quem le o disco e quem decide o codigo de saida e o `__main__`.

O perfil devolvido tem o mesmo formato dos arquivos de `perfis/` (que continuam valendo com `--perfil`),
para as etapas nao precisarem saber de onde a configuracao veio.
"""
from __future__ import annotations

import yaml

from . import gates

ARQUIVO = ".prumo.yml"

# O que roda quando o `.prumo.yml` nao lista etapas: tudo o que a V1 faz para .NET (docs/v1/01-escopo.md).
ETAPAS_PADRAO = ("segredos", "dependencias", "dependencias-dotnet", "sast-dotnet", "testes", "sbom", "estrutura")

EXEMPLO = """\
dotnet:
  solution: <arquivo>.sln
politica:
  modo: portao        # ou "relatorio": mostra tudo e nao barra
  regras: [G1, G2]
"""


class ErroDeConfiguracao(Exception):
    """O `.prumo.yml` nao existe, nao e YAML ou nao diz o minimo. A mensagem e para o dev ler."""


def ler(texto: str | None, etapas_conhecidas: frozenset[str] | set[str]) -> dict:
    """Do texto do `.prumo.yml` para o perfil, com os padroes aplicados. Levanta ErroDeConfiguracao.

    `texto` e None quando o arquivo nao existe no commit analisado.
    """
    if texto is None:
        raise ErroDeConfiguracao(
            f"o repositorio nao tem {ARQUIVO} na raiz, no commit analisado. Crie o arquivo, faca commit e rode de novo:\n\n{EXEMPLO}")
    try:
        dados = yaml.safe_load(texto)
    except yaml.YAMLError as exc:
        raise ErroDeConfiguracao(f"{ARQUIVO} nao e YAML valido: {str(exc).splitlines()[0]}") from None
    if not isinstance(dados, dict):
        raise ErroDeConfiguracao(f"{ARQUIVO} esta vazio ou nao e um mapa de chaves. Exemplo:\n\n{EXEMPLO}")

    problemas = _problemas(dados, etapas_conhecidas)
    if problemas:
        raise ErroDeConfiguracao(f"{ARQUIVO} invalido: " + "; ".join(problemas))

    perfil = dict(dados)
    perfil.setdefault("etapas", list(ETAPAS_PADRAO))
    return perfil


def _problemas(dados: dict, etapas_conhecidas) -> list[str]:
    problemas = []
    dotnet = dados.get("dotnet")
    if not isinstance(dotnet, dict) or not isinstance(dotnet.get("solution"), str) or not dotnet["solution"].strip():
        problemas.append("falta dotnet.solution (o caminho da solution, a partir da raiz do repositorio)")
    elif "test_projects" in dotnet and not isinstance(dotnet["test_projects"], list):
        problemas.append("dotnet.test_projects, quando existe, tem de ser uma lista")
    etapas = dados.get("etapas")
    if etapas is not None:
        if not isinstance(etapas, list) or not etapas:
            problemas.append("etapas, quando existe, tem de ser uma lista com ao menos uma etapa")
        else:
            desconhecidas = [str(e) for e in etapas if e not in etapas_conhecidas]
            if desconhecidas:
                # Etapa desconhecida ignorada em silencio seria verificacao que nao rodou sem ninguem saber.
                problemas.append(f"etapas desconhecidas: {', '.join(desconhecidas)} (aceitas: {', '.join(sorted(etapas_conhecidas))})")
    if dados.get("politica") is not None and not isinstance(dados["politica"], dict):
        problemas.append("politica tem de ser um mapa com modo e regras")
    else:
        problemas += gates.erros_de_politica(dados)
    return problemas
