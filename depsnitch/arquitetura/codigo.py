"""O que a branch mudou no codigo: metodos novos, alterados e removidos, e a API publica que quebrou (ADR-0060).

Compara o `estrutura.json` desta corrida com o do commit base, os dois fatos lidos do binario. Nada aqui e metrica:
e a lista do que mudou, para o revisor saber onde olhar e quem usa a biblioteca saber o que deixa de compilar.

- **Metodo** e casado pelo assembly, pelo tipo e pela assinatura (`Nome(TipoDoParametro,...)`). Trocar a assinatura e
  remover um e criar outro; renomear tambem.
- **Alterado** e o metodo cujo corpo mudou: o extrator grava uma impressao digital do IL que nao muda quando o metodo
  so muda de linha, nem quando o compilador renumera o que gera.
- **API publica** e o que outro projeto pode usar: tipo publico (aninhado so se o de fora tambem for) e, dentro dele,
  metodo publico ou protegido. Quebra e o que fazia parte dela e deixou de fazer: tipo removido ou escondido, metodo
  removido, com a assinatura trocada, ou escondido.

Ficam de fora: tipo gerado por ferramenta, metodo que o compilador escreveu inteiro (acessor de propriedade automatica,
membros de record) e assembly de teste.
"""
from __future__ import annotations

MOSTRAR = 200             # por lista, no `arquitetura.json`; os totais contam todos
PUBLICOS = {"public"}
VISIVEIS_DE_FORA = {"public", "protected", "protected internal"}


def _publico(tipo: dict, por_nome: dict[str, dict]) -> bool:
    """Tipo que outro assembly enxerga: publico, e, se aninhado, dentro de tipo que tambem e."""
    if tipo.get("visibilidade") not in PUBLICOS:
        return False
    if "+" in tipo["nome"]:
        de_fora = por_nome.get(tipo["nome"].rsplit("+", 1)[0])
        return de_fora is not None and _publico(de_fora, por_nome)
    return True


def _indice(estrutura: dict, de_teste: frozenset[str]) -> tuple[dict, dict]:
    """(tipos por (assembly, nome), metodos por (assembly, tipo, assinatura)), sem gerado, sintetizado nem teste."""
    tipos, metodos = {}, {}
    for a in estrutura.get("assemblies") or []:
        if a["nome"] in de_teste:
            continue
        por_nome = {t["nome"]: t for t in a["tipos"]}
        for t in a["tipos"]:
            if t.get("gerado"):
                continue
            publico = _publico(t, por_nome)
            tipos[(a["nome"], t["nome"])] = {"publico": publico, "arquivo": t.get("arquivo"), "linha": t.get("linha")}
            for m in t.get("metodos") or []:
                if m.get("sintetizado"):
                    continue
                metodos[(a["nome"], t["nome"], m["nome"])] = {
                    "corpo": m.get("corpo"), "arquivo": m.get("arquivo"), "linha": m.get("linha"),
                    "api": publico and m.get("visibilidade") in VISIVEIS_DE_FORA}
    return tipos, metodos


def _item(chave: tuple, dados: dict | None = None) -> dict:
    item = {"assembly": chave[0], "tipo": chave[1]}
    if len(chave) > 2:
        item["metodo"] = chave[2]
    if dados and dados.get("arquivo"):
        item["arquivo"], item["linha"] = dados["arquivo"], dados.get("linha")
    return item


def comparar(estrutura: dict, base: dict | None, de_teste: frozenset[str] | set[str] = frozenset(),
             de_teste_na_base: frozenset[str] | set[str] = frozenset()) -> dict:
    """O bloco `mudancasDeCodigo` do `arquitetura.json`. Sem base: `{"estado": "semBase"}`."""
    if not base:
        return {"estado": "semBase"}
    tipos, metodos = _indice(estrutura, frozenset(de_teste))
    tipos_base, metodos_base = _indice(base, frozenset(de_teste_na_base))
    sem_corpo = any(v["corpo"] is None for v in metodos_base.values()) and not any(v["corpo"] for v in metodos_base.values())

    novos = sorted(k for k in metodos if k not in metodos_base)
    removidos = sorted(k for k in metodos_base if k not in metodos)
    alterados = [] if sem_corpo else sorted(
        k for k in metodos if k in metodos_base and metodos[k]["corpo"] and metodos_base[k]["corpo"]
        and metodos[k]["corpo"] != metodos_base[k]["corpo"])

    quebras = []
    for k, t in sorted(tipos_base.items()):
        if not t["publico"]:
            continue
        agora = tipos.get(k)
        if agora is None:
            quebras.append({**_item(k), "oQue": "tipo removido"})
        elif not agora["publico"]:
            quebras.append({**_item(k, agora), "oQue": "tipo deixou de ser publico"})
    tipos_quebrados = {(q["assembly"], q["tipo"]) for q in quebras}
    for k, m in sorted(metodos_base.items()):
        if not m["api"] or k[:2] in tipos_quebrados:
            continue                                   # o tipo inteiro ja esta na lista
        agora = metodos.get(k)
        if agora is None:
            quebras.append({**_item(k), "oQue": "metodo removido ou com a assinatura trocada"})
        elif not agora["api"]:
            quebras.append({**_item(k, agora), "oQue": "metodo deixou de ser visivel fora do assembly"})

    return {
        "estado": "comparado" if not sem_corpo else "semCorpoNaBase",
        "totais": {"metodosNovos": len(novos), "metodosAlterados": len(alterados), "metodosRemovidos": len(removidos),
                   "apiPublicaQuebrada": len(quebras), "tiposNovos": sum(1 for k in tipos if k not in tipos_base),
                   "tiposRemovidos": sum(1 for k in tipos_base if k not in tipos)},
        "metodosNovos": [_item(k, metodos[k]) for k in novos[:MOSTRAR]],
        "metodosAlterados": [_item(k, metodos[k]) for k in alterados[:MOSTRAR]],
        "metodosRemovidos": [_item(k) for k in removidos[:MOSTRAR]],
        "apiPublicaQuebrada": quebras[:MOSTRAR],
    }
