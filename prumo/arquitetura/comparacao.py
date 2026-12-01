"""O que a branch mudou: a arquitetura do commit analisado comparada com a do commit base (ADR-0023).

Entram os dois documentos de arquitetura, calculados com as MESMAS regras (as da branch). Sai o primeiro
documento com cada ligacao proibida marcada:

- "nova": quebra uma regra e nao estava na base. Foi esta branch que criou;
- "existente": ja estava na base. A branch herdou.

E, por regra, as "corrigidas": estavam na base e nao estao mais.

Sai tambem quem entrou e quem saiu de ciclo entre namespaces (`_ciclos`), e que metodo ou tipo cruzou um
limiar nesta branch ou ja estava acima e piorou (`_limiares`).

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
        for item in [*doc.get("metodos", []), *doc.get("tipos", [])]:
            item.pop("cruzou", None)
            item.pop("piorou", None)
            item.pop("novo", None)
            item.pop("usaNovo", None)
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
                         "ligacoesCorrigidas": corrigidas, **_ciclos(doc, base), **_limiares(doc, base),
                         **_estrutura(doc, base)}
    return doc


def _estrutura(doc: dict, base: dict) -> dict:
    """Marca os tipos e as ligacoes entre tipos que a branch criou, e devolve os totais (ADR-0046, fatia 3).

    - `novo`: o tipo nao existe no commit base, pelo nome completo. Tipo que mudou de namespace aparece como
      novo (e conta como removido no lugar antigo): para quem depende dele, e outro endereco;
    - `usaNovo`: dos tipos que ele usa (`usa`), os que ele nao usava no commit base. Num tipo novo, todos.

    Tipo gerado por ferramenta fica de fora dos dois lados, como nos limiares: o nome dele pode mudar de um
    build para o outro, e a marca seria ruido. So informa: nenhum gate le estes campos.

    Commit base calculado antes de o documento ter `usa` nao da para comparar: nada e marcado, e os totais
    nao saem.
    """
    tipos, tipos_la = doc.get("tipos", []), base.get("tipos", [])
    if not tipos or not all("usa" in t for t in tipos) or not all("usa" in t for t in tipos_la):
        for t in tipos:
            t.pop("novo", None)
            t.pop("usaNovo", None)
        return {}
    gerados_aqui, gerados_la = _gerados(doc), _gerados(base)
    usa_la = {t["nome"]: {u for u in t["usa"] if u not in gerados_la} for t in tipos_la if not t.get("gerado")}
    novos = ligacoes_novas = ligacoes_aqui = 0
    for t in tipos:
        if t.get("gerado"):
            t["novo"], t["usaNovo"] = False, []
            continue
        antes = usa_la.get(t["nome"])
        t["novo"] = antes is None
        usa = [u for u in t["usa"] if u not in gerados_aqui]
        t["usaNovo"] = [u for u in usa if antes is None or u not in antes]
        novos += t["novo"]
        ligacoes_novas += len(t["usaNovo"])
        ligacoes_aqui += len(usa)
    nomes_aqui = {t["nome"] for t in tipos if not t.get("gerado")}
    ligacoes_la = sum(len(u) for u in usa_la.values())
    return {"tiposNovos": novos,
            "tiposRemovidos": sum(1 for n in usa_la if n not in nomes_aqui),
            "ligacoesEntreTiposNovas": ligacoes_novas,
            # o que havia, menos o que continua: (o que ha agora) - (o que e novo) e o que continua
            "ligacoesEntreTiposRemovidas": ligacoes_la - (ligacoes_aqui - ligacoes_novas)}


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


# ------------------------------------------------------------------ limiares (ADR-0026)
# Para cada limiar de tipo, o campo do tipo em que esta o numero comparado.
CAMPO_DO_TIPO = {"profundidadeDeHeranca": "profundidadeDeHeranca", "dependenciasDoTipo": "ce", "lcom": "lcom", "lcomHs": "lcomHs"}


def _simples(nome_do_metodo: str) -> str:
    """O nome do metodo sem a assinatura: "Fechar(System.Int32)" -> "Fechar"."""
    return nome_do_metodo.split("(", 1)[0]


def _sem_namespace(nome_do_tipo: str) -> str:
    """O nome do tipo sem o namespace, e sem o assembly que desempata nome repetido: "A.B.C (Asm)" -> "C"."""
    return nome_do_tipo.split(" (", 1)[0].rsplit(".", 1)[-1]


def _marcar(item: dict, antes: dict | None, valor) -> None:
    """Preenche `cruzou` e `piorou` de um metodo ou tipo, dado o mesmo item no commit base (ou None).

    - cruzou: esta acima do limiar agora e nao estava no commit base (estava no limiar ou abaixo, ou nao existia);
    - piorou: ja estava acima, e o numero subiu. Igual ou menor nao e nada.

    `valor(item, limiar)` devolve o numero daquele limiar no item.
    """
    la = set(antes["acima"]) if antes else set()
    item["cruzou"] = [l for l in item["acima"] if l not in la]
    item["piorou"] = [l for l in item["acima"] if l in la and valor(item, l) is not None and valor(antes, l) is not None
                      and valor(item, l) > valor(antes, l)]


def _casar_metodos(aqui: list[dict], la: list[dict], tipos_daqui: set[str]) -> dict[int, dict]:
    """Para cada metodo da branch (pelo indice), o mesmo metodo no commit base, se houver.

    Tres tentativas, da mais certa para a menos:

    1. mesmo tipo e mesmo nome com assinatura;
    2. mesmo tipo e mesmo nome, com outra assinatura: o metodo ganhou ou perdeu um parametro. So vale se o
       metodo da base nao existe mais na branch com a assinatura antiga;
    3. mesmo nome com assinatura, num tipo que nao existe mais na branch: o tipo foi movido ou renomeado.

    Sem isso, mexer na assinatura de um metodo que ja era grande faria ele parecer um metodo novo que nasceu
    acima do limiar. Cada metodo da base casa com um so da branch.
    """
    por_identidade = {(m["tipo"], m["nome"]): m for m in la}
    presentes = {(m["tipo"], m["nome"]) for m in aqui}
    casados: dict[int, dict] = {}
    usados: set[tuple[str, str]] = set()
    for i, m in enumerate(aqui):
        chave = (m["tipo"], m["nome"])
        if chave in por_identidade:
            casados[i] = por_identidade[chave]
            usados.add(chave)
    livres = [m for m in la if (m["tipo"], m["nome"]) not in usados and (m["tipo"], m["nome"]) not in presentes]
    for mesmo in (lambda a, b: a["tipo"] == b["tipo"] and _simples(a["nome"]) == _simples(b["nome"]),
                  lambda a, b: a["nome"] == b["nome"] and b["tipo"] not in tipos_daqui):
        for i, m in enumerate(aqui):
            if i in casados:
                continue
            achado = next((b for b in livres if mesmo(m, b)), None)
            if achado is not None:
                casados[i] = achado
                livres.remove(achado)
    return casados


def _limiares(doc: dict, base: dict) -> dict:
    """Marca cada metodo e cada tipo de `doc` com o que mudou em relacao aos limiares, e devolve os totais.

    Os dois documentos foram calculados com os MESMOS limiares, os da branch. Metodo e tipo gerados por
    ferramenta nao sao comparados: ninguem os escreveu, e o nome deles pode mudar de um build para o outro.
    """
    # ---- metodos: a lista so tem quem esta acima de algum limiar
    aqui = [m for m in doc.get("metodos", []) if not m.get("gerado")]
    la = [m for m in base.get("metodos", []) if not m.get("gerado")]
    tipos_daqui = {t["nome"] for t in doc.get("tipos", [])}
    casados = _casar_metodos(aqui, la, tipos_daqui)
    for i, m in enumerate(aqui):
        _marcar(m, casados.get(i), lambda item, limiar: item.get(limiar))
    for m in doc.get("metodos", []):
        if m.get("gerado"):
            m["cruzou"], m["piorou"] = [], []
    casados_da_base = {id(b) for b in casados.values()}

    # ---- tipos: todos estao no documento, com `acima` vazio quando nao passam de nada
    tipos_la = {t["nome"]: t for t in base.get("tipos", []) if not t.get("gerado")}
    sem_par = [t for t in tipos_la.values() if t["nome"] not in tipos_daqui]
    par_na_branch: dict[str, dict] = {}     # nome do tipo na base -> o mesmo tipo na branch
    for t in doc.get("tipos", []):
        if t.get("gerado") or "acima" not in t:
            t["cruzou"], t["piorou"] = [], []
            continue
        antes = tipos_la.get(t["nome"])
        if antes is None:
            # o tipo pode ter mudado de namespace: procura, entre os que sumiram, um de mesmo nome
            antes = next((b for b in sem_par if _sem_namespace(b["nome"]) == _sem_namespace(t["nome"])), None)
            if antes is not None:
                sem_par.remove(antes)
        if antes is not None:
            par_na_branch[antes["nome"]] = t
        _marcar(t, antes if antes and "acima" in antes else None, lambda item, limiar: item.get(CAMPO_DO_TIPO[limiar]))

    tipos_aqui = [t for t in doc.get("tipos", []) if not t.get("gerado")]
    return {
        "metodosQueCruzaramLimiar": sum(1 for m in aqui if m["cruzou"]),
        "metodosQuePioraram": sum(1 for m in aqui if m["piorou"]),
        # estava acima no commit base e nao esta mais na lista: melhorou, ou foi apagado
        "metodosQueSairamDoLimiar": sum(1 for b in la if id(b) not in casados_da_base),
        "tiposQueCruzaramLimiar": sum(1 for t in tipos_aqui if t["cruzou"]),
        "tiposQuePioraram": sum(1 for t in tipos_aqui if t["piorou"]),
        # estava acima no commit base, e o mesmo tipo na branch nao esta mais (ou o tipo nao existe mais)
        "tiposQueSairamDoLimiar": sum(1 for b in tipos_la.values()
                                      if b.get("acima") and not (par_na_branch.get(b["nome"]) or {}).get("acima")),
    }
