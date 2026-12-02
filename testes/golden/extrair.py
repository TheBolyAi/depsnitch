"""Le um HTML do depsnitch (o painel) e devolve um JSON estruturado, sem data, hora nem duracao.

Golden estruturado e nao HTML cru: o HTML tem carimbo de data e duracoes, que mudam a cada corrida.
Guarda so o que precisa ficar igual:
- os gates do topo (modo, codigo, frase, estado e motivo de cada gate);
- a faixa "Leitura incompleta" (quais ferramentas ela cita);
- cada ferramenta (categoria, estado, numero de achados, observacao);
- por secao, cada achado (severidade, titulo, local, regra) e a contagem por severidade x regra.

O painel agrupa os achados por regra. O extrator desfaz o agrupamento: a linha herda a regra, a
severidade e o titulo do grupo, a menos que ela mesma diga outra coisa (`data-sev` na linha; titulo
proprio quando o grupo tem mensagens diferentes).

`modo="contagens"` guarda so as contagens. E o modo para repositorio real: nada de arquivo:linha de
segredo num arquivo versionado.

Historico: ate 12/11/2026 este extrator lia o relatorio plano (uma tabela por secao). A troca para o
painel esta registrada em CONHECIDOS.md, com a conferencia de que o conteudo nao mudou.
"""
from __future__ import annotations

import html
import re
from collections import Counter


def _texto(fragmento: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragmento))).strip()


def _attr(tag: str, nome: str) -> str:
    m = re.search(rf"{nome}=(['\"])(.*?)\1", tag)
    return html.unescape(m.group(2)) if m else ""


def extrair(conteudo: str, trocas: dict[str, str] | None = None, modo: str = "linhas") -> dict:
    """`trocas`: texto real -> marcador (caminhos temporarios desta execucao)."""
    for real, marca in sorted((trocas or {}).items(), key=lambda t: -len(t[0])):
        for forma in (real, real.replace("\\", "/")):
            conteudo = conteudo.replace(html.escape(forma, quote=False), marca).replace(forma, marca)

    aviso = re.search(r"<div class='aviso'>(.*?)</div>", conteudo, re.S)
    citadas = [_texto(x) for x in re.findall(r"<b>([^<]*)</b> \(", aviso.group(1))] if aviso else []

    ferramentas, secoes = [], []
    for bloco in re.split(r"(?=<section class='ferr')", conteudo)[1:]:
        bloco = bloco.split("<section class='painel'")[0]
        abre = bloco[:bloco.index(">") + 1]
        nome, cat = _attr(abre, "data-ferr"), _attr(abre, "data-cat")
        estado = _texto(re.search(r"<span class='selo e-[^']*'>(.*?)</span>", bloco, re.S).group(1))
        obs = re.search(r"<p class='ferr-obs'>(.*?)</p>", bloco, re.S)
        achados = []
        for g in re.split(r"(?=<details class='grp')", bloco)[1:]:
            g_abre = g[:g.index(">") + 1]
            sev_g = _attr(g_abre, "data-sev")
            regra = re.search(r"<(?:a|span) class='regra'[^>]*>(.*?)</(?:a|span)>", g, re.S)
            regra = _texto(regra.group(1)) if regra else ""
            tit_g = _texto(re.search(r"<span class='grp-tit'>(.*?)</span>", g, re.S).group(1))
            tit_g = re.sub(r"\s*\(\+\d+ variações da mensagem\)$", "", tit_g)
            for tr, onde, celula in re.findall(r"<tr([^>]*)><td class='mono onde'>(.*?)</td><td>(.*?)</td></tr>", g, re.S):
                proprio = _texto(re.sub(r"<div class='det'>.*?</div>", "", celula, flags=re.S))
                local = _texto(onde)
                achados.append({"sev": _attr(tr, "data-sev") or sev_g, "titulo": proprio or tit_g,
                                "local": "" if local == "—" else local, "regra": regra})
        ferramentas.append({"ferramenta": nome, "categoria": cat, "estado": estado, "achados": len(achados),
                            "obs": _texto(obs.group(1)) if obs else ""})
        contagem = Counter(f"{a['sev']}|{a['regra']}" for a in achados)
        s = {"secao": f"{cat} · {nome}", "total": len(achados), "contagem": dict(sorted(contagem.items()))}
        if modo == "linhas":
            s["achados"] = sorted(achados, key=lambda a: (a["sev"], a["regra"], a["local"], a["titulo"]))
        secoes.append(s)

    return {"gates": _gates(conteudo), "leituraIncompleta": citadas, "ferramentas": ferramentas, "secoes": secoes}


def _gates(conteudo: str) -> dict | None:
    """Topo do relatorio (gates, ADR-0013): modo, codigo, frase e o estado de cada gate.

    Guarda o motivo, mas nao os detalhes (fingerprint e linha do .gitleaksignore mudam a cada fixture).
    """
    m = re.search(r"<section class='veredito cod-\d+' data-modo='(\w+)' data-codigo='(\d+)'>(.*?)</section>", conteudo, re.S)
    if not m:
        return None
    frase = _texto(re.search(r"<div class='ver-titulo'>(.*?)</div>", m.group(3), re.S).group(1))
    gates = []
    for nome, estado, motivo in re.findall(
            r"<span class='gate-nome'>(G\d)[^<]*</span><span class='selo s-[^']*'>(.*?)</span></div>"
            r"<p class='gate-motivo'>(.*?)</p>", m.group(3), re.S):
        gates.append({"gate": nome, "estado": _texto(estado), "motivo": _texto(motivo)})
    return {"modo": m.group(1), "codigo": int(m.group(2)), "frase": frase, "gates": gates}
