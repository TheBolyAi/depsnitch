"""O que a branch mudou: a arquitetura do commit analisado comparada com a do commit base (ADR-0023).

Entram os dois documentos de arquitetura, calculados com as MESMAS regras (as da branch). Sai o primeiro
documento com cada ligacao proibida marcada:

- "nova": quebra uma regra e nao estava na base. Foi esta branch que criou;
- "existente": ja estava na base. A branch herdou.

E, por regra, as "corrigidas": estavam na base e nao estao mais.

Sai tambem quem entrou e quem saiu de ciclo entre namespaces (`_ciclos`).

A identidade de uma ligacao e o par (tipo que usa, tipo usado). Nao entra arquivo nem linha: mover o tipo de
arquivo nao cria ligacao nova. Renomear o tipo cria, porque para o binario e outro tipo: aparece uma nova e
uma corrigida. E um limite conhecido, e visivel.

Tudo aqui e funcao pura.
"""
from __future__ import annotations

from collections import Counter

NOVA, EXISTENTE = "nova", "existente"
GERADO = "(tipo gerado por ferramenta)"


def _identidade(ligacao: dict, gerados: set[str]) -> tuple[str, str]:
    """O par que identifica a ligacao. O nome de um tipo gerado por ferramenta pode mudar de um build para o
    outro (o do `[GeneratedRegex]` leva um hash que muda com a pasta do build), e a base e compilada em outra
    pasta. Por isso o tipo USADO, quando e gerado, entra sem o nome. O tipo que usa nunca e gerado: ligacao
    que sai de tipo gerado nem chega a ser violacao.
    """
    return ligacao["de"], GERADO if ligacao["para"] in gerados else ligacao["para"]


def _gerados(doc: dict) -> set[str]:
    return {t["nome"] for t in doc.get("tipos", []) if t.get("gerado")}


def comparar(doc: dict, base: dict | None) -> dict:
    """Marca em `doc` o que e novo em relacao a `base`, e devolve `doc`.

    Sem `base`, nada e marcado: nenhuma ligacao ganha `estado`, e `comparacao.estado` sai "semBase". Dizer
    "tudo e novo" culparia a branch pelo que ela herdou; dizer "nada e novo" esconderia o que ela criou.

    As regras sao casadas por (de, para). Regra que a base nao tem (nao deveria acontecer: as duas saem das
    mesmas regras) e tratada como regra sem ligacao na base.
    """
    regras = doc.get("regrasDeCamada", [])
    if base is None:
        for r in regras:
            for l in r["ligacoes"]:
                l.pop("estado", None)
            r.pop("novas", None)
            r.pop("corrigidas", None)
        doc["comparacao"] = {"estado": "semBase"}
        return doc

    gerados_aqui, gerados_la = _gerados(doc), _gerados(base)
    da_base = {(r["de"], r["para"]): r for r in base.get("regrasDeCamada", [])}
    novas = existentes = corrigidas = 0
    for r in regras:
        la = da_base.get((r["de"], r["para"]), {"ligacoes": []})
        # Contagem, e nao conjunto: duas ligacoes para tipos gerados diferentes tem a mesma identidade.
        resta = Counter(_identidade(l, gerados_la) for l in la["ligacoes"])
        r["novas"] = 0
        for l in r["ligacoes"]:
            ident = _identidade(l, gerados_aqui)
            if resta[ident] > 0:
                resta[ident] -= 1
                l["estado"] = EXISTENTE
            else:
                l["estado"] = NOVA
                r["novas"] += 1
        # O que sobrou na conta da base nao esta mais na branch: foi corrigido (ou o tipo saiu do produto).
        r["corrigidas"] = []
        for l in la["ligacoes"]:
            ident = _identidade(l, gerados_la)
            if resta[ident] > 0:
                resta[ident] -= 1
                r["corrigidas"].append({"de": l["de"], "para": l["para"]})
        novas += r["novas"]
        existentes += len(r["ligacoes"]) - r["novas"]
        corrigidas += len(r["corrigidas"])
    doc["comparacao"] = {"estado": "comparado", "ligacoesNovas": novas, "ligacoesExistentes": existentes,
                         "ligacoesCorrigidas": corrigidas, **_ciclos(doc, base)}
    return doc


def _em_ciclo(doc: dict) -> set[str]:
    return {ns for ciclo in (doc.get("ciclos") or {}).get("namespaces", []) for ns in ciclo}


def _ciclos(doc: dict, base: dict) -> dict:
    """Quem entrou e quem saiu de ciclo entre namespaces (ADR-0025).

    A pergunta e por NAMESPACE, e nao por ciclo: "este namespace estava em algum ciclo no commit base?". Se
    estava e continua, nao e novo, mesmo que o ciclo dele tenha ganhado ou perdido vizinhos. Assim quem herdou
    um novelo nao e culpado por ele, e quem poe um namespace limpo dentro do novelo e.

    Ciclo entre tipos fica de fora: dentro de um namespace ele e comum e muitas vezes aceitavel.
    """
    aqui, la = _em_ciclo(doc), _em_ciclo(base)
    return {"namespacesQueEntraramEmCiclo": sorted(aqui - la),
            "namespacesQueSairamDeCiclo": sorted(la - aqui),
            "namespacesQueJaEstavamEmCiclo": len(aqui & la)}
