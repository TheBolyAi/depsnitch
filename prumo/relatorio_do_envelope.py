"""O relatorio desenhado a partir do `envelope.json` (AB#10931, ADR-0040).

Ate a 1.3.0 o relatorio e o envelope eram montados lado a lado, dos mesmos dados em memoria: concordavam por
cuidado. Aqui o relatorio passa a ser funcao do envelope: o que nao esta no JSON nao aparece no HTML.

`ler` desfaz o envelope de volta nos objetos que `relatorio.gerar` desenha (etapas, achados, veredito, versoes).
E leitura pura: o mesmo envelope da sempre o mesmo relatorio, numa corrida de agora ou numa guardada.

O que isso tira do relatorio, de proposito: o que o envelope nunca teve. Autor e data do commit de um
segredo, caminho da maquina, e o fim de uma mensagem de teste muito longa.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from . import gates, relatorio
from .nucleo import Achado, Alcance, Estado, Resultado, Severidade

SEM_REGRA = "sem-regra"
_SEVERIDADE = {"critica": Severidade.CRITICA, "alta": Severidade.ALTA, "media": Severidade.MEDIA,
               "baixa": Severidade.BAIXA, "nota": Severidade.INFO}


@dataclass
class Leitura:
    """O que o relatorio precisa, tirado do envelope."""
    perfil: str
    ref: str
    commit: str
    repositorio: str
    duracao_s: float
    resultados: list[Resultado]
    veredito: gates.Veredito
    versoes: list[tuple[str, str]]


def estado(etapa: dict) -> Estado:
    """O estado da etapa. `naoExecutada` volta a ser um dos dois que o relatorio distingue (1.3.0)."""
    e = etapa.get("estado")
    if e == "ok":
        return Estado.OK
    if e == "falhou":
        return Estado.FALHOU
    if e == "timeout":
        return Estado.TIMEOUT
    # envelope 1.2.0 nao tem o campo: sem ele, vale "indisponivel", que e o que nao promete nada
    return Estado.PULADA if etapa.get("naoExecutadaPor") == "pulada" else Estado.INDISPONIVEL


def alcance(etapa: dict) -> Alcance | None:
    a = etapa.get("alcance")
    if not isinstance(a, dict):
        return None
    # Mesmo sem numero (etapa que nao disse quanto leu), o alcance traz o que ela nunca cobre.
    return Alcance(a.get("unidade") or "", a.get("analisados"), a.get("elegiveis"), falhas_parse=a.get("falhasParse"),
                   lacunas=tuple(a.get("lacunas") or ()), nao_cobre=tuple(a.get("naoCobre") or ()))


def dados_da_correcao(c: dict | None) -> dict:
    """De `prumo/correcao` para os campos que o bloco de correcao do relatorio le."""
    if not isinstance(c, dict):
        return {}
    d = {"pacote": c.get("pacote", ""), "versao": c.get("versaoEmUso", ""), "corrige": c.get("corrige", ""),
         "atualizarPara": c.get("atualizarPara", ""), "comando": c.get("comando", "")}
    if c.get("fonte") == "osv":
        d["fonte"] = "osv"
    if c.get("referencia"):
        d["direto"] = c["referencia"] == "direta"
    for campo, chave in (("projeto", "projeto"), ("ondeTrocar", "central"), ("resumo", "resumo")):
        if c.get(campo):
            d[chave] = c[campo]
    return d


def achado(resultado: dict, ferramenta_da_etapa: str) -> Achado:
    p = resultado.get("properties") or {}
    local = ((resultado.get("locations") or [{}])[0].get("physicalLocation") or {})
    regra = resultado.get("ruleId") or ""
    return Achado(
        p.get("prumo/ferramenta") or ferramenta_da_etapa,
        p.get("prumo/categoria", ""),
        _SEVERIDADE.get(p.get("prumo/severidade"), Severidade.MEDIA),
        (resultado.get("message") or {}).get("text", ""),
        arquivo=unquote((local.get("artifactLocation") or {}).get("uri", "")),
        linha=(local.get("region") or {}).get("startLine"),
        regra="" if regra == SEM_REGRA else regra,
        detalhe=p.get("prumo/detalhe", ""),
        dados=dados_da_correcao(p.get("prumo/correcao")),
    )


def ler(envelope: dict) -> Leitura:
    """Do envelope para o que o relatorio desenha. A etapa `i` e dona do `run` `i`: as duas listas saem juntas."""
    etapas = envelope.get("etapas") or []
    runs = (envelope.get("achados") or {}).get("runs") or []
    resultados = []
    for i, etapa in enumerate(etapas):
        run = runs[i] if i < len(runs) else {}
        nome = (etapa.get("ferramenta") or {}).get("nome") or etapa.get("id", "")
        resultados.append(Resultado(
            nome, etapa.get("categoria", ""), estado(etapa), float(etapa.get("duracaoS") or 0.0),
            etapa.get("nota") or etapa.get("motivo") or "",
            [achado(r, nome) for r in run.get("results") or []], alcance=alcance(etapa)))
    pol = envelope.get("politica") or {}
    veredito = gates.Veredito(
        pol.get("modo", "relatorio"),
        [gates.Gate(g["nome"], g["estado"], g.get("motivo", ""), list(g.get("detalhes") or [])) for g in pol.get("gates") or []],
        list(pol.get("incompletas") or []), int(pol.get("codigo", 0)), pol.get("frase", ""))
    corrida = envelope.get("corrida") or {}
    alvo = corrida.get("alvo") or {}
    return Leitura(corrida.get("perfil", ""), alvo.get("ref", ""), alvo.get("commit", ""), alvo.get("repositorio", ""),
                   float(corrida.get("duracaoTotalS") or 0.0), resultados, veredito,
                   [(v["nome"], v["versao"]) for v in envelope.get("versoes") or []])


def gerar(envelope: dict, destino: Path, arquitetura: dict | None = None) -> Path:
    """Grava o relatorio de um envelope. `arquitetura` e o `arquitetura.json` da mesma corrida, se houver."""
    l = ler(envelope)
    return relatorio.gerar(l.perfil, l.ref, l.commit, l.resultados, destino, l.duracao_s, veredito=l.veredito,
                           repo=l.repositorio, proveniencia=l.versoes or None, arquitetura=arquitetura)
