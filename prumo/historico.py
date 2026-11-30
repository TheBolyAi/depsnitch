"""Historico da arquitetura: um ponto por commit, guardado num arquivo do repositorio do produto (ADR-0028).

A tendencia responde "estamos pagando a divida ou fazendo mais?". Para isso e preciso guardar, de tempos em
tempos, como o produto estava. O historico mora num arquivo commitado no proprio repositorio do produto,
`prumo-historico.json`: viaja com o codigo, e o mesmo para todo mundo, e nao depende de servidor nenhum.

Cada ponto guarda tambem a REGUA com que foi medido (os limiares e os numeros da conta da divida). Sem isso,
apertar um limiar no `.prumo.yml` apareceria no grafico como se o codigo tivesse piorado.

O ponto nao tem usuario, maquina nem caminho: so o commit, a data do commit e numeros.

Tudo aqui e funcao pura. Quem le e grava o arquivo e o `__main__` (para registrar) e a etapa `estrutura` (para ler).
"""
from __future__ import annotations

import json

ARQUIVO = "prumo-historico.json"
FORMATO = "prumo-historico/1"

# Os numeros que a serie acompanha, na ordem em que aparecem na tabela do relatorio.
NUMEROS = ("razao", "dividaMinutos", "custoDeReescreverMinutos", "linhasLogicas", "tipos", "ciclosDeNamespace",
           "namespacesEmCiclo", "metodosAcimaDoLimiar", "tiposAcimaDoLimiar", "ligacoesProibidas")


def ponto(doc: dict, commit: str, data: str) -> dict:
    """O ponto de um documento de arquitetura. `data` e a do COMMIT (ISO 8601), e nao a da corrida: rodar o prumo
    hoje num commit de marco da um ponto de marco, e rodar duas vezes da o mesmo ponto."""
    divida, resumo = doc["divida"], doc["resumo"]
    return {
        "data": data,
        "commit": commit,
        "nota": divida["nota"],
        "razao": divida["razao"],
        "dividaMinutos": divida["minutos"],
        "custoDeReescreverMinutos": divida["custoDeReescreverMinutos"],
        "linhasLogicas": divida["linhasLogicas"],
        "tipos": resumo["tipos"],
        "ciclosDeNamespace": resumo["ciclosDeNamespace"],
        "namespacesEmCiclo": resumo["namespacesEmCiclo"],
        "metodosAcimaDoLimiar": resumo["metodosAcimaDoLimiar"],
        "tiposAcimaDoLimiar": resumo["tiposAcimaDoLimiar"],
        "ligacoesProibidas": resumo["ligacoesProibidas"],
        "regua": {"limiares": dict(doc["limiares"]), "divida": dict(divida["constantes"]),
                  # as regras de camada tambem sao regua: com mais regras, ha mais ligacao proibida para contar
                  "regrasDeCamada": resumo["regrasDeCamada"]},
    }


def ler(texto: str | None) -> tuple[list[dict], str]:
    """Os pontos do arquivo, do mais antigo para o mais novo, e o motivo de nao ter lido ("" quando leu).

    `texto` e None quando o arquivo nao existe: nao e erro, e so um repositorio que ainda nao comecou a serie.
    Arquivo que existe e nao serve devolve o motivo: o relatorio diz, em vez de desenhar uma serie pela metade.
    """
    if texto is None:
        return [], ""
    try:
        dados = json.loads(texto)
    except ValueError:
        return [], f"{ARQUIVO} nao e JSON valido"
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO:
        return [], f"{ARQUIVO} nao esta no formato {FORMATO}"
    pontos = dados.get("pontos")
    if not isinstance(pontos, list):
        return [], f"{ARQUIVO} nao tem a lista de pontos"
    for i, p in enumerate(pontos, 1):
        if not isinstance(p, dict) or not isinstance(p.get("commit"), str) or not isinstance(p.get("data"), str) \
                or not p["commit"] or not p["data"]:
            return [], f"{ARQUIVO}: o ponto {i} nao tem commit e data"
        if any(p.get(n) is not None and (isinstance(p.get(n), bool) or not isinstance(p.get(n), (int, float))) for n in NUMEROS):
            return [], f"{ARQUIVO}: o ponto {i} tem numero que nao e numero"
    return sorted(pontos, key=lambda p: (p["data"], p["commit"])), ""


def registrar(texto: str | None, novo: dict) -> str:
    """O texto do arquivo com o ponto `novo`. Ponto do mesmo commit e trocado, nao repetido.

    Levanta ValueError se o arquivo que ja existe nao serve: gravar por cima apagaria a serie de alguem.
    """
    pontos, problema = ler(texto)
    if problema:
        raise ValueError(problema)
    pontos = [p for p in pontos if p["commit"] != novo["commit"]] + [novo]
    pontos.sort(key=lambda p: (p["data"], p["commit"]))
    return json.dumps({"formato": FORMATO, "pontos": pontos}, ensure_ascii=False, indent=1) + "\n"


def mesma_regua(a: dict, b: dict) -> bool:
    """Os dois pontos foram medidos com os mesmos limiares, os mesmos numeros da divida e o mesmo numero de regras?"""
    return a.get("regua") == b.get("regua")


def tendencia(texto: str | None, doc: dict, commit: str, data: str) -> dict:
    """O que o relatorio precisa para desenhar a serie: os pontos do arquivo e o ponto desta corrida.

    Cada ponto do arquivo sai com `outraRegua`: verdadeiro quando foi medido com regua diferente da desta
    corrida, e por isso nao pode ser comparado com ela sem aviso.
    """
    atual = ponto(doc, commit, data)
    pontos, problema = ler(texto)
    if problema:
        return {"estado": "ilegivel", "arquivo": ARQUIVO, "motivo": problema, "pontos": [], "atual": atual}
    return {
        "estado": "comHistorico" if pontos else "semHistorico",
        "arquivo": ARQUIVO,
        "pontos": [{**p, "outraRegua": not mesma_regua(p, atual)} for p in pontos],
        "atual": atual,
    }
