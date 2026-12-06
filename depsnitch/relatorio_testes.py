"""A aba "Build e testes" com os numeros dos testes: quantos, por projeto, os pulados e os mais lentos.

A corrida ja guardava tudo isso no `junit.xml`; o relatorio so dizia "verde". Aqui o `junit.xml` da corrida vira
um resumo (`resumo_do_junit`), que alimenta duas coisas: o bloco `testes` do envelope (`do_envelope`, no formato
que o schema ja previa) e a secao do relatorio (`secao`). Sem `junit.xml` (corrida sem a etapa de testes, ou
corrida antiga), nao ha resumo e a aba sai como antes.
"""
from __future__ import annotations

import html
import xml.etree.ElementTree as ET

QUANTOS_LENTOS = 20
QUANTOS_PULADOS = 200          # no HTML; o `junit.xml` tem todos
LIMITE_DO_NOME = 160           # teste com parametros leva os valores no nome: na tela, so o comeco
LIMITE_DA_MENSAGEM = 1000      # o do schema do envelope


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _n(v: float, casas: int = 0) -> str:
    texto = f"{v:,.{casas}f}"
    return texto.replace(",", "@").replace(".", ",").replace("@", ".")


def _numero(texto: str | None) -> float:
    try:
        return float(texto or 0)
    except ValueError:
        return 0.0


def _nome(texto: str) -> str:
    """O nome do teste para a tela: inteiro na dica, cortado quando e longo demais."""
    if len(texto) <= LIMITE_DO_NOME:
        return _e(texto)
    return f"<span title='{_e(texto)}'>{_e(texto[:LIMITE_DO_NOME - 1])}…</span>"


def tempo(segundos: float) -> str:
    """"1 min 12 s", "4,2 s", "0,05 s": o bastante para comparar um teste com outro."""
    if round(segundos) >= 60:
        minutos, resto = divmod(int(round(segundos)), 60)
        return f"{minutos} min {resto} s"
    return f"{_n(segundos, 1 if segundos >= 1 else 2)} s"


def resumo_do_junit(texto: str) -> dict | None:
    """Do `junit.xml` da corrida para o resumo. None se o texto nao e um JUnit legivel ou nao tem teste.

    `projetos`: um por `<testsuite>`, com total, passaram, falharam (falha ou erro), ignorados, a soma dos tempos
    e as falhas. `lentos`: os testes de maior tempo. `pulados`: cada teste pulado, com o motivo quando o
    executor de testes o escreveu.
    """
    try:
        raiz = ET.fromstring((texto or "").lstrip("﻿").encode("utf-8"))
    except (ET.ParseError, ValueError):
        return None
    suites = [raiz] if raiz.tag == "testsuite" else [s for s in raiz if s.tag == "testsuite"]
    projetos, casos, pulados = [], [], []
    for s in suites:
        nome = s.get("name") or "(sem nome)"
        total = falharam = ignorados = 0
        soma = 0.0
        falhas = []
        for c in s:
            if c.tag != "testcase":
                continue
            total += 1
            segundos = _numero(c.get("time"))
            soma += segundos
            teste = {"projeto": nome, "classe": c.get("classname") or "", "nome": c.get("name") or "", "segundos": segundos}
            casos.append(teste)
            filhos = {f.tag: f for f in c}
            if "skipped" in filhos:
                ignorados += 1
                pulados.append({**teste, "motivo": (filhos["skipped"].get("message") or "").strip()})
            elif "failure" in filhos or "error" in filhos:
                falharam += 1
                f = filhos.get("failure") if "failure" in filhos else filhos["error"]
                falhas.append({"teste": f"{teste['classe']}.{teste['nome']}".strip("."),
                               "mensagem": (f.get("message") or (f.text or "").strip().split("\n", 1)[0])[:LIMITE_DA_MENSAGEM]})
        projetos.append({"projeto": nome, "total": total, "passaram": total - falharam - ignorados, "falharam": falharam,
                         "ignorados": ignorados, "duracaoS": round(soma, 3), "falhas": falhas})
    if not casos:
        return None
    # empate pelo nome: o relatorio da mesma corrida sai sempre igual
    lentos = sorted(casos, key=lambda t: (-t["segundos"], t["projeto"], t["classe"], t["nome"]))[:QUANTOS_LENTOS]
    return {"projetos": projetos, "lentos": [t for t in lentos if t["segundos"] > 0],
            "pulados": sorted(pulados, key=lambda t: (t["projeto"], t["classe"], t["nome"]))}


def do_envelope(resumo: dict | None, cobertura: dict | None = None) -> dict | None:
    """O bloco `testes` do envelope: os projetos e, se a corrida mediu, a cobertura (`cobertura.para_o_envelope`).

    None quando nao ha nem um nem outro.
    """
    if not resumo and not cobertura:
        return None
    bloco: dict = {"projetos": [dict(p) for p in resumo["projetos"]]} if resumo else {}
    if cobertura:
        bloco["coberturaCodigo"] = cobertura
    return bloco


def secao(resumo: dict | None) -> str:
    """O cartao dos testes. Vazio sem resumo, ou quando o resumo so traz a cobertura (corrida sem a etapa de testes)."""
    if not resumo or not resumo.get("projetos"):
        return ""
    ps = resumo["projetos"]
    total, passaram = sum(p["total"] for p in ps), sum(p["passaram"] for p in ps)
    falharam, ignorados = sum(p["falharam"] for p in ps), sum(p["ignorados"] for p in ps)
    soma = sum(p["duracaoS"] or 0 for p in ps)

    def tile(valor: str, rotulo: str, classe: str = "") -> str:
        return f"<div class='tt{' ' + classe if classe else ''}'><b>{valor}</b><span>{rotulo}</span></div>"

    tiles = (tile(_n(total), "testes") + tile(_n(passaram), "passaram", "tt-ok" if passaram else "")
             + tile(_n(falharam), "falharam", "tt-erro" if falharam else "")
             + tile(_n(ignorados), "pulados", "tt-aviso" if ignorados else "") + tile(tempo(soma), "soma dos tempos"))
    maior = max((p["total"] for p in ps), default=1) or 1
    linhas = "".join(
        f"<tr><td class='tt-nome'>{_e(p['projeto'])}</td><td class='num'>{_n(p['total'])}</td>"
        f"<td class='tt-barra'><span class='rk-trilho'><span class='rk-barra f-dado-teste' style='width:{100 * p['total'] / maior:.1f}%'></span></span></td>"
        f"<td class='num'>{_n(p['passaram'])}</td>"
        f"<td class='num{' tt-v-erro' if p['falharam'] else ''}'>{_n(p['falharam'])}</td>"
        f"<td class='num{' tt-v-aviso' if p['ignorados'] else ''}'>{_n(p['ignorados'])}</td>"
        f"<td class='num'>{tempo(p['duracaoS'] or 0)}</td></tr>" for p in ps)
    tabela = ("<table class='tt-tab'><thead><tr><th>Projeto de teste</th><th class='num'>Testes</th><th></th><th class='num'>Passaram</th>"
              "<th class='num'>Falharam</th><th class='num'>Pulados</th><th class='num'>Soma dos tempos</th></tr></thead>"
              f"<tbody>{linhas}</tbody></table>")

    falhas = [(p["projeto"], f) for p in ps for f in p["falhas"]]
    bloco_falhas = ""
    if falhas:
        itens = "".join(f"<tr><td class='tt-nome'>{_e(f['teste'])}<br><span class='tt-sub'>{_e(proj)}</span></td>"
                        f"<td class='det'>{_e(f['mensagem'])}</td></tr>" for proj, f in falhas)
        bloco_falhas = (f"<h4>Falharam ({_n(len(falhas))})</h4><table class='tt-tab'><thead><tr><th>Teste</th><th>Mensagem</th></tr></thead>"
                        f"<tbody>{itens}</tbody></table>")

    lentos = resumo["lentos"]
    bloco_lentos = ""
    if lentos:
        itens = "".join(f"<tr><td class='tt-nome'>{_nome(t['nome'])}<br><span class='tt-sub'>{_e(t['classe'])}</span></td>"
                        f"<td class='tt-sub tt-proj'>{_e(t['projeto'])}</td><td class='num'>{tempo(t['segundos'])}</td></tr>" for t in lentos)
        parte = 100 * sum(t["segundos"] for t in lentos) / soma if soma else 0
        bloco_lentos = (f"<details class='tt-det'><summary>Os {_n(len(lentos))} testes mais lentos ({_n(parte)}% da soma dos tempos)</summary>"
                        "<table class='tt-tab'><thead><tr><th>Teste</th><th>Projeto</th><th class='num'>Tempo</th></tr></thead>"
                        f"<tbody>{itens}</tbody></table></details>")

    pulados = resumo["pulados"]
    bloco_pulados = ""
    if pulados:
        por_motivo: dict[str, list[dict]] = {}
        for t in pulados[:QUANTOS_PULADOS]:
            por_motivo.setdefault(t["motivo"] or "", []).append(t)
        grupos = ""
        for motivo, ts in sorted(por_motivo.items(), key=lambda par: (-len(par[1]), par[0])):
            nomes = "".join(f"<li>{_e(t['classe'] + '.' if t['classe'] else '')}{_nome(t['nome'])} <span class='tt-sub'>· {_e(t['projeto'])}</span></li>" for t in ts)
            titulo = _e(motivo) if motivo else "<span class='vazio'>sem motivo escrito no resultado</span>"
            grupos += f"<li><b>{_n(len(ts))}</b> · {titulo}<ul>{nomes}</ul></li>"
        resto = (f"<p class='tt-nota'>Aparecem os {_n(QUANTOS_PULADOS)} primeiros; a lista inteira está no <code>junit.xml</code> da corrida.</p>"
                 if len(pulados) > QUANTOS_PULADOS else "")
        bloco_pulados = (f"<details class='tt-det'><summary>Os {_n(len(pulados))} testes pulados, por motivo</summary>"
                         f"<ul class='tt-motivos'>{grupos}</ul>{resto}</details>")

    return (
        "<div class='cartao largo tt'><h3>Testes</h3>"
        "<p class='cartao-sub'>O que os projetos de teste rodaram nesta corrida. A soma dos tempos é a de cada teste; "
        "com testes em paralelo, o relógio marca menos. Teste pulado não reprova, mas é teste que não protege ninguém: "
        "vale saber quantos são e por quê.</p>"
        f"<div class='tt-tiles'>{tiles}</div>{tabela}{bloco_falhas}{bloco_lentos}{bloco_pulados}</div>")


CSS = r"""
.tt h3{margin:0 0 4px;font-size:1.05rem;font-weight:700}.tt h4{margin:18px 0 6px;font-size:.84rem;color:var(--texto-sutil);font-weight:600}
.tt-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:12px 0 14px}
.tt-tiles .tt{background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);padding:12px 14px;min-width:0}
.tt-tiles .tt b{display:block;font-size:1.6rem;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
.tt-tiles .tt span{display:block;font-size:.8rem;color:var(--texto-sutil);margin-top:2px}
.tt-tiles .tt-ok{border-left:4px solid var(--ok)}.tt-tiles .tt-erro{border-left:4px solid var(--erro)}.tt-tiles .tt-aviso{border-left:4px solid var(--aviso)}
.tt-tab{width:100%;border-collapse:collapse;font-size:.86rem}.tt-tab th.num,.tt-tab td.num{white-space:nowrap;width:1%}
.tt-nome{overflow-wrap:anywhere;min-width:160px}.tt-sub{color:var(--texto-sutil);font-size:.8rem;overflow-wrap:anywhere}.tt-tab td.tt-proj{white-space:nowrap;overflow-wrap:normal;width:1%}
.tt-barra{min-width:120px;vertical-align:middle}.tt-barra .rk-trilho{display:block}.f-dado-teste{background:var(--primaria)}
.tt-v-erro{color:var(--erro);font-weight:700}.tt-v-aviso{color:var(--aviso);font-weight:700}
.tt-det{margin-top:14px}.tt-det summary{cursor:pointer;font-size:.88rem;font-weight:600;color:var(--primaria)}.tt-det[open]>summary{margin-bottom:8px}
.tt-motivos{margin:0;padding-left:18px;font-size:.86rem}.tt-motivos>li{margin:8px 0;overflow-wrap:anywhere}
.tt-motivos ul{margin:4px 0 0;padding-left:18px;max-height:260px;overflow:auto;color:var(--texto)}.tt-motivos ul li{margin:2px 0;font-size:.82rem}
.tt-nota{font-size:.84rem;color:var(--texto-sutil);margin:10px 0 0}
@media (max-width:700px){.tt-barra{display:none}}
"""
