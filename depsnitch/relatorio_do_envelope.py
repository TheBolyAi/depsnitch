"""O relatorio desenhado a partir do `envelope.json` (AB#10931, ADR-0040).

Ate a 1.3.0 o relatorio e o envelope eram montados lado a lado, dos mesmos dados em memoria: concordavam por
cuidado. Aqui o relatorio passa a ser funcao do envelope: o que nao esta no JSON nao aparece no HTML.

`ler` desfaz o envelope de volta nos objetos que `relatorio.gerar` desenha (etapas, achados, veredito, versoes).
E leitura pura: o mesmo envelope da sempre o mesmo relatorio, numa corrida de agora ou numa guardada.

O que isso tira do relatorio, de proposito: o que o envelope nunca teve. Autor e data do commit de um
segredo, caminho da maquina, e o fim de uma mensagem de teste muito longa.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from . import cobertura as cobertura_da_corrida
from . import gates, relatorio, relatorio_painel, relatorio_sbom, relatorio_testes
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
    """De `depsnitch/correcao` para os campos que o bloco de correcao do relatorio le."""
    if not isinstance(c, dict):
        return {}
    d = {"pacote": c.get("pacote", ""), "versao": c.get("versaoEmUso", ""), "corrige": c.get("corrige", ""),
         "atualizarPara": c.get("atualizarPara", ""), "comando": c.get("comando", "")}
    if c.get("fonte") == "osv":
        d["fonte"] = "osv"
    if c.get("ecossistema"):
        d["ecossistema"] = c["ecossistema"]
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
        p.get("depsnitch/ferramenta") or ferramenta_da_etapa,
        p.get("depsnitch/categoria", ""),
        _SEVERIDADE.get(p.get("depsnitch/severidade"), Severidade.MEDIA),
        (resultado.get("message") or {}).get("text", ""),
        arquivo=unquote((local.get("artifactLocation") or {}).get("uri", "")),
        linha=(local.get("region") or {}).get("startLine"),
        regra="" if regra == SEM_REGRA else regra,
        detalhe=p.get("depsnitch/detalhe", ""),
        # o estado em relacao a principal (AB#155) vai junto: o relatorio marca o que a branch trouxe
        dados={**dados_da_correcao(p.get("depsnitch/correcao")),
               **({"estadoDeBase": resultado["baselineState"]} if resultado.get("baselineState") else {})},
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


def cobertura_do_envelope(envelope: dict) -> dict | None:
    """O resumo da cobertura so com o que o envelope traz: os totais e por assembly, sem a lista de arquivos."""
    c = (envelope.get("testes") or {}).get("coberturaCodigo")
    if not c:
        return None
    return {"linhas": c["linhas"], "ramos": c.get("ramos"), "arquivos": [], "metodos": [],
            "projetos": [{"projeto": p["projeto"], "linhas": p["linhas"], "ramos": None} for p in c.get("porProjeto") or []]}


def gerar(envelope: dict, destino: Path, arquitetura: dict | None = None, testes: dict | None = None,
          sbom: dict | None = None, cobertura: dict | None = None) -> Path:
    """Grava o relatorio de um envelope. `arquitetura` e o `arquitetura.json` da mesma corrida, se houver.

    `testes` e o resumo do `junit.xml` da corrida. Sem ele, o que o envelope traz no bloco `testes` (os totais
    por projeto) e o que aparece: sem os mais lentos nem os pulados, que so o `junit.xml` tem.

    `sbom` e o resumo do `sbom-dotnet.json` da corrida (`relatorio_sbom.resumo_do_sbom`), se houver.
    """
    l = ler(envelope)
    if testes is None and (envelope.get("testes") or {}).get("projetos"):
        testes = {"projetos": envelope["testes"]["projetos"], "lentos": [], "pulados": []}
    # `cobertura` e o resumo do `cobertura.xml` da corrida; sem o arquivo, vale o que o envelope traz (so os totais)
    cobertura = cobertura or cobertura_do_envelope(envelope)
    if cobertura:
        testes = {**(testes or {"projetos": [], "lentos": [], "pulados": []}), "cobertura": cobertura}
    comparacao = {"linhaDeBase": (envelope.get("corrida") or {}).get("linhaDeBase") or {},
                  "contagem": (envelope.get("resumo") or {}).get("porEstadoDeBase")}
    return relatorio.gerar(l.perfil, l.ref, l.commit, l.resultados, destino, l.duracao_s, veredito=l.veredito, comparacao=comparacao,
                           repo=l.repositorio, proveniencia=l.versoes or None, arquitetura=arquitetura, testes=testes, sbom=sbom,
                           notas=relatorio_painel.do_envelope(envelope.get("notas"), {r.categoria for r in l.resultados}))


ARQUIVO_DOS_TESTES = "junit.xml"
ARQUIVO_DO_SBOM = "sbom-dotnet.json"


def sbom_da_pasta(pasta: Path) -> dict | None:
    """O resumo do inventario de uma corrida guardada, do SBOM dela. None se nao ha, ou se nao e legivel."""
    arq = pasta / ARQUIVO_DO_SBOM
    if not arq.is_file():
        return None
    try:
        return relatorio_sbom.resumo_do_sbom(json.loads(arq.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError):
        return None


def testes_da_pasta(pasta: Path) -> dict | None:
    """O resumo dos testes de uma corrida guardada, do `junit.xml` dela. None se nao ha, ou se nao e legivel."""
    arq = pasta / ARQUIVO_DOS_TESTES
    if not arq.is_file():
        return None
    try:
        return relatorio_testes.resumo_do_junit(arq.read_text(encoding="utf-8-sig"))
    except OSError:
        return None


# --------------------------------------------------------------------------- de uma corrida guardada
ARQUIVO_DO_RELATORIO = "relatorio.html"
ARQUIVO_DE_ARQUITETURA = "arquitetura.json"


class CorridaIlegivel(Exception):
    """A pasta nao tem um envelope que este depsnitch consiga ler. A mensagem e para o dev."""


def ler_pasta(pasta: Path) -> tuple[dict, dict | None, str]:
    """O envelope e a arquitetura de uma corrida guardada, mais um aviso ("" se nao ha). Levanta CorridaIlegivel.

    O envelope e conferido contra o schema DA VERSAO DELE antes de virar relatorio: relatorio desenhado de um
    arquivo que nao e um envelope valido seria um documento com cara de oficial e conteudo de procedencia duvidosa.
    """
    from . import envelope as E      # aqui, e nao no topo: o envelope nao pode depender do relatorio

    arquivo = pasta / E.ARQUIVO
    if not pasta.is_dir():
        raise CorridaIlegivel(f"{pasta} não é uma pasta. Passe a pasta da corrida, a que tem o {E.ARQUIVO} dentro.")
    if not arquivo.is_file():
        raise CorridaIlegivel(f"não há {E.ARQUIVO} em {pasta}. Corrida de antes de 26/11/2026 não gravava o arquivo, "
                              "e sem ele não há de onde refazer o relatório.")
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise CorridaIlegivel(f"o {E.ARQUIVO} de {pasta} não é um JSON legível ({type(exc).__name__}).") from exc
    versao = dados.get("schemaVersion") if isinstance(dados, dict) else None
    schema = E.schema_da_versao(versao)
    if schema is None:
        raise CorridaIlegivel(f"o {E.ARQUIVO} diz ser da versão {versao!r}, que este depsnitch não conhece. "
                              f"Ele lê até a {E.VERSAO_DO_SCHEMA}: atualize o depsnitch, ou confira se o arquivo é mesmo de uma corrida.")
    problemas = E.validar(dados, schema)
    if problemas:
        raise CorridaIlegivel(f"o {E.ARQUIVO} não passa no schema da versão {versao} ({len(problemas)} problema(s); o primeiro: "
                              f"{problemas[0]}). O relatório não foi refeito: o arquivo foi alterado ou não é de uma corrida.")
    arquitetura, aviso = None, ""
    arq = pasta / ARQUIVO_DE_ARQUITETURA
    if arq.is_file():
        try:
            arquitetura = json.loads(arq.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            aviso = f"o {ARQUIVO_DE_ARQUITETURA} da pasta não é legível: o relatório saiu sem os desenhos de arquitetura."
    return dados, arquitetura, aviso


def refazer(pasta: Path, destino: Path | None = None) -> tuple[Path, dict, str]:
    """Refaz o relatorio de uma corrida guardada. Devolve (arquivo gravado, envelope, aviso). Levanta CorridaIlegivel.

    Por padrao grava `relatorio.html` DENTRO da pasta da corrida: o relatorio original, que fica ao lado da pasta,
    nao e tocado.
    """
    dados, arquitetura, aviso = ler_pasta(pasta)
    return gerar(dados, destino or pasta / ARQUIVO_DO_RELATORIO, arquitetura, testes_da_pasta(pasta), sbom_da_pasta(pasta),
                 cobertura_da_corrida.da_pasta(pasta)), dados, aviso
