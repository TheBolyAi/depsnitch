"""Camadas: em qual parte do produto cada tipo esta, pela declaracao do `.depsnitch.yml` (ADR-0019).

O depsnitch mede "niveis" sozinho (`grafo.niveis`), mas nivel e o que o codigo E. Camada e o que o time DIZ que
ele deveria ser: "isto e dominio, isto e infraestrutura". So com essa declaracao da para dizer que uma
dependencia esta no sentido errado.

Uma camada se declara por assemblies, por namespaces, ou pelos dois:

    dominio:
      assemblies: [Core]
    api:
      namespaces: ["Loja.Api.*"]

- assembly: o nome exato;
- namespace: o nome exato, ou com `.*` no fim para pegar o namespace e tudo o que esta abaixo dele.

Tudo aqui e funcao pura. Quem le o arquivo e valida o formato e `depsnitch.configuracao`.
"""
from __future__ import annotations

from collections.abc import Mapping

SUFIXO = ".*"
MOSTRAR = 5   # quantos nomes cabem numa mensagem de erro antes do "e mais N"


class ErroDeCamadas(ValueError):
    """A declaracao de camadas nao bate com o produto: tipo em duas camadas, ou camada sem tipo nenhum.

    So da para saber depois de ler o produto, por isso nao e pego na leitura do `.depsnitch.yml`.
    A mensagem e para o dev ler e corrigir o arquivo.
    """


def casa(namespace: str, padrao: str) -> bool:
    """O namespace esta dentro do padrao? `A.B.*` pega `A.B` e `A.B.C`, e nao pega `A.Bx`. Sem `.*`, so o exato."""
    if padrao.endswith(SUFIXO):
        raiz = padrao[:-len(SUFIXO)]
        return namespace == raiz or namespace.startswith(raiz + ".")
    return namespace == padrao


def _lista(nomes: list[str]) -> str:
    resto = len(nomes) - MOSTRAR
    return ", ".join(nomes[:MOSTRAR]) + (f" e mais {resto}" if resto > 0 else "")


def classificar(tipos: Mapping[str, Mapping], declaradas: Mapping[str, Mapping], exigir: bool = True) -> dict[str, str | None]:
    """A camada de cada tipo, ou `None` para o que nenhuma camada pegou.

    `tipos` e `nome -> {"assembly": ..., "namespace": ...}`; `declaradas` e `camada -> {"assemblies": [...],
    "namespaces": [...]}`, ja validado. Levanta ErroDeCamadas quando:

    - um tipo cai em duas camadas: a regra sobre ele ficaria dependendo da ordem do arquivo;
    - uma camada nao pega tipo nenhum: quase sempre e nome digitado errado, e uma regra sobre camada vazia
      passaria sempre, sem proteger nada.

    Com `exigir=False` nada disso e erro: o tipo em duas camadas fica na primeira, e a camada vazia fica vazia.
    E para o commit BASE, lido com as camadas da branch: la o projeto de uma camada pode ainda nao existir, e a
    declaracao ja foi conferida contra o commit analisado.
    """
    camada_de: dict[str, str | None] = {}
    em_duas: dict[tuple[str, str], list[str]] = {}
    contagem = {nome: 0 for nome in declaradas}
    for tipo, t in tipos.items():
        achadas = [nome for nome, c in declaradas.items()
                   if t["assembly"] in c.get("assemblies", ())
                   or any(casa(t["namespace"], p) for p in c.get("namespaces", ()))]
        if len(achadas) > 1:
            em_duas.setdefault((achadas[0], achadas[1]), []).append(tipo)
        camada_de[tipo] = achadas[0] if achadas else None
        for nome in achadas:
            contagem[nome] += 1

    problemas = [f"{len(nomes)} tipo(s) estao nas camadas '{a}' e '{b}' ao mesmo tempo: {_lista(sorted(nomes))}"
                 for (a, b), nomes in sorted(em_duas.items())]
    vazias = [nome for nome, n in contagem.items() if n == 0]
    if vazias:
        assemblies = sorted({t["assembly"] for t in tipos.values()})
        problemas.append(f"camada(s) sem nenhum tipo: {', '.join(vazias)}. Confira os nomes; "
                         f"os assemblies do produto sao {_lista(assemblies)}")
    if problemas and exigir:
        raise ErroDeCamadas("camadas do .depsnitch.yml nao batem com o produto: " + "; ".join(problemas))
    return camada_de


def regra(r) -> dict:
    """Uma regra na forma que `conferir` usa. Aceita o par (de, para), para quem nao tem excecao a declarar."""
    if isinstance(r, Mapping):
        return {"de": r["de"], "para": r["para"], "exceto": [dict(e) for e in r.get("exceto", ())]}
    de, para = r
    return {"de": de, "para": para, "exceto": []}


def conferir(proibido, camada_de: Mapping[str, str | None], usa: Mapping[str, set[str]], tipos: Mapping[str, Mapping]) -> list[dict]:
    """Confere cada regra de dependencia proibida e devolve uma linha por regra, na ordem do arquivo.

    `proibido` e a lista de regras, ja validada: `{"de", "para", "exceto": [{"tipo", "motivo"}]}`, ou so o par
    (de, para). A linha de uma regra cumprida sai com zero violacoes: regra conferida nao some.

    Violacao e uma ligacao entre tipos: um tipo da camada `de` que usa um tipo da camada `para`. Duas
    ligacoes ficam de fora da conta, e sao contadas a parte para o numero nao sumir:

    - a que sai de tipo gerado por ferramenta (`ligacoesDeGerados`): ninguem escreveu aquele codigo;
    - a que sai de um tipo em excecao (`excecoes`, `ligacoesEmExcecao`): o time disse, com motivo, que aquele
      tipo pode. A excecao que nao cobre ligacao nenhuma sai com zero, para o relatorio dizer que esta sem uso.
    """
    linhas = []
    for r in map(regra, proibido):
        de, para = r["de"], r["para"]
        cobertas = {e["tipo"]: 0 for e in r["exceto"]}
        ligacoes, de_gerados = [], 0
        for origem in sorted(usa):
            if camada_de.get(origem) != de:
                continue
            for destino in sorted(usa[origem]):
                if camada_de.get(destino) != para:
                    continue
                if tipos[origem].get("gerado"):
                    de_gerados += 1
                elif origem in cobertas:
                    cobertas[origem] += 1
                else:
                    ligacoes.append({"de": origem, "para": destino,
                                     "arquivo": tipos[origem].get("arquivo"), "linha": tipos[origem].get("linha")})
        linhas.append({
            "de": de, "para": para, "violacoes": len(ligacoes), "ligacoesDeGerados": de_gerados,
            "ligacoesEmExcecao": sum(cobertas.values()),
            "excecoes": [{"tipo": e["tipo"], "motivo": e["motivo"], "ligacoes": cobertas[e["tipo"]]} for e in r["exceto"]],
            "ligacoes": ligacoes,
        })
    return linhas
