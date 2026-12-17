"""Quais achados a branch trouxe (AB#155, ADR-0079): a comparacao com o envelope da corrida da branch principal.

A esteira guarda o envelope de cada corrida da principal e passa o ultimo com `--comparar-com`. Cada achado desta
corrida e procurado la pela impressao `depsnitch/v1` (que nao usa a linha): achou, e `unchanged`; nao achou, e `new`.
O que estava la e sumiu foi corrigido pela branch, e so entra na contagem (`resumo.porEstadoDeBase.corrigidos`).

A conta e por quantidade: o mesmo achado duas vezes no mesmo arquivo tem a mesma impressao. Se a principal tem duas e
a branch tres, uma e nova.

So se compara etapa que terminou `ok` nas duas corridas. Etapa que terminou ok aqui e nao tem com o que comparar la
deixa a comparacao incompleta (`baseIncompleta`), e os achados dela saem sem estado: o G4 nao passa sem saber.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

SEVERIDADES = ("critica", "alta", "media", "baixa", "nota")


def _impressao(resultado: dict) -> str:
    return (resultado.get("partialFingerprints") or {}).get("depsnitch/v1", "")


def _severidade(resultado: dict) -> str:
    sev = (resultado.get("properties") or {}).get("depsnitch/severidade")
    return sev if sev in SEVERIDADES else "media"


def _zeros() -> dict[str, int]:
    return {s: 0 for s in SEVERIDADES}


def ler_base(caminho: str | Path) -> tuple[dict | None, str]:
    """O envelope da principal: o arquivo, ou a pasta da corrida que o tem. Devolve (envelope, motivo de nao ter)."""
    p = Path(caminho)
    if p.is_dir():
        p = p / "envelope.json"
    if not p.is_file():
        return None, f"o envelope da principal nao existe: {p.name} nao foi achado no caminho dado em --comparar-com"
    try:
        env = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"o envelope da principal nao deu para ler: {type(exc).__name__}"
    if not isinstance(env, dict) or not isinstance((env.get("achados") or {}).get("runs"), list) or not env.get("etapas"):
        return None, "o arquivo dado em --comparar-com nao e o envelope de uma corrida do depsnitch"
    versao = str(env.get("schemaVersion") or "")
    if not versao or tuple(int(x) for x in versao.split(".")[:2] if x.isdigit()) < (1, 3):
        return None, f"o envelope da principal e da versao {versao or '?'}, anterior a impressao dos achados (1.3.0): rode a principal de novo"
    return env, ""


def _por_etapa(env: dict) -> dict[str, tuple[str, list[dict]]]:
    """etapa -> (estado, resultados). A etapa `i` e dona do `run` `i`."""
    runs = env["achados"]["runs"]
    saida = {}
    for i, etapa in enumerate(env.get("etapas") or []):
        run = runs[i] if i < len(runs) else {}
        saida[etapa.get("id", "")] = (etapa.get("estado", ""), run.get("results") or [])
    return saida


def _mesmo_projeto(env: dict, base: dict) -> str:
    """Vazio se a base e do mesmo projeto; o motivo, se nao e."""
    a, b = env.get("corrida") or {}, base.get("corrida") or {}
    repo_a, repo_b = (a.get("alvo") or {}).get("repositorio"), (b.get("alvo") or {}).get("repositorio")
    if repo_a and repo_b and repo_a != repo_b:
        return f"o envelope da principal e de outro repositorio ({repo_b})"
    if a.get("perfil") and b.get("perfil") and a["perfil"] != b["perfil"]:
        return f"o envelope da principal e de outro projeto ou modulo ({b['perfil']})"
    return ""


def comparar(env: dict, base: dict | None, motivo: str = "") -> None:
    """Marca os achados de `env` em relacao a `base` e preenche `corrida.linhaDeBase` e `resumo.porEstadoDeBase`.

    Sem base (ou base que nao serve), `env` fica como estava: `semBase`, com o motivo.
    """
    linha = env["corrida"]["linhaDeBase"] = {"origem": "envelope" if base is not None or motivo else "nenhuma",
                                             "estado": "semBase"}
    if base is None:
        linha["motivo"] = motivo or "sem envelope da principal para comparar (--comparar-com)"
        env["resumo"]["porEstadoDeBase"] = None
        return
    outro = _mesmo_projeto(env, base)
    if outro:
        linha["motivo"] = outro
        env["resumo"]["porEstadoDeBase"] = None
        return
    alvo_base = (base.get("corrida") or {}).get("alvo") or {}
    if alvo_base.get("commit"):
        linha["commit"] = alvo_base["commit"]
    if alvo_base.get("ref"):
        linha["ref"] = alvo_base["ref"]

    daqui, de_la = _por_etapa(env), _por_etapa(base)
    novos, existentes, corrigidos = _zeros(), _zeros(), 0
    sem_comparacao = []
    for etapa, (estado, resultados) in daqui.items():
        if estado != "ok":
            continue                                   # ja e etapa incompleta: o veredito diz
        estado_la, resultados_la = de_la.get(etapa, ("", []))
        if estado_la != "ok":
            sem_comparacao.append(etapa)
            continue
        disponiveis = Counter(_impressao(r) for r in resultados_la)
        for r in resultados:
            imp = _impressao(r)
            if imp and disponiveis[imp] > 0:
                disponiveis[imp] -= 1
                r["baselineState"] = "unchanged"
                existentes[_severidade(r)] += 1
            else:
                r["baselineState"] = "new"
                novos[_severidade(r)] += 1
        sobrou = Counter(disponiveis)
        for r in resultados_la:
            imp = _impressao(r)
            if sobrou[imp] > 0:
                sobrou[imp] -= 1
                corrigidos += 1

    # resultado de etapa que nao terminou ok nesta corrida tambem precisa de estado quando a comparacao esta completa:
    # o schema exige estado em todo achado de corrida `comparada`. Sem base para ele, fica a comparacao incompleta.
    sem_estado = [e for e, (estado, rs) in daqui.items() if estado != "ok" and rs]
    if sem_comparacao or sem_estado:
        linha["estado"] = "baseIncompleta"
        linha["etapasSemBase"] = sorted(set(sem_comparacao) | set(sem_estado))
        partes = []
        if sem_comparacao:
            partes.append(f"sem com o que comparar na principal: {', '.join(sorted(sem_comparacao))}")
        if sem_estado:
            partes.append(f"etapa(s) que nao terminaram ok aqui: {', '.join(sorted(sem_estado))}")
        linha["motivo"] = "; ".join(partes)
    else:
        linha["estado"] = "comparada"
    env["resumo"]["porEstadoDeBase"] = {"novos": novos, "existentes": existentes, "corrigidos": corrigidos}


def novos_a_partir_de(env: dict, minimo: str) -> list[dict]:
    """Os achados novos de severidade `minimo` ou pior, na ordem do envelope."""
    corte = SEVERIDADES.index(minimo)
    return [r for run in env["achados"]["runs"] for r in run.get("results") or []
            if r.get("baselineState") == "new" and SEVERIDADES.index(_severidade(r)) <= corte]
