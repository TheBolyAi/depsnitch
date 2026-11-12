"""Le um HTML do prumo e devolve um JSON estruturado, sem data, hora nem duracao.

Golden estruturado e nao HTML cru: o HTML tem carimbo de data e duracoes, que mudam a cada corrida.
Este extrator e o `ler_relatorio.py` da Fase 1, guardando so o que precisa ficar igual:
- a faixa "Leitura incompleta" (quais ferramentas ela cita);
- a tabela de ferramentas (estado, numero de achados, observacao);
- por secao, cada achado (severidade, titulo, local, regra) e a contagem por severidade x regra.

`modo="contagens"` guarda so as contagens. E o modo para repositorio real: nada de arquivo:linha de
segredo num arquivo versionado.

Na Onda 3 o HTML muda de proposito; este extrator e atualizado uma vez, e a atualizacao e revisada a parte.
"""
from __future__ import annotations

import html
import re
from collections import Counter


def _texto(fragmento: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragmento))).strip()


def extrair(conteudo: str, trocas: dict[str, str] | None = None, modo: str = "linhas") -> dict:
    """`trocas`: texto real -> marcador (caminhos temporarios desta execucao)."""
    for real, marca in sorted((trocas or {}).items(), key=lambda t: -len(t[0])):
        conteudo = conteudo.replace(html.escape(real, quote=False), marca).replace(real, marca)

    aviso = re.search(r"<div class='aviso'>(.*?)</div>", conteudo, re.S)
    citadas = re.findall(r"<b>(.*?)</b> \(", aviso.group(1)) if aviso else []

    tabela = re.search(r"<h2>Ferramentas</h2>(.*?)</table>", conteudo, re.S).group(1)
    ferramentas = []
    for linha in re.findall(r"<tr>(.*?)</tr>", tabela, re.S)[1:]:
        c = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
        # colunas: ferramenta, categoria, estado, achados, duracao (fora), obs
        ferramentas.append({"ferramenta": c[0], "categoria": c[1], "estado": c[2], "achados": int(c[3]), "obs": c[5]})

    secoes = []
    for bloco in re.split(r"<h2>", conteudo)[2:]:
        titulo = _texto(bloco.split("</h2>")[0])
        achados = []
        for linha in re.findall(r"<tr><td>(.*?)</tr>", bloco, re.S):
            c = re.findall(r"<td[^>]*>(.*?)</td>", "<td>" + linha, re.S)
            sev = _texto(c[0])
            tit = _texto(re.sub(r"<div class='det'>.*?</div>", "", c[1], flags=re.S))
            achados.append({"sev": sev, "titulo": tit, "local": _texto(c[2]), "regra": _texto(c[3])})
        contagem = Counter(f"{a['sev']}|{a['regra']}" for a in achados)
        s = {"secao": titulo, "total": len(achados), "contagem": dict(sorted(contagem.items()))}
        if modo == "linhas":
            s["achados"] = sorted(achados, key=lambda a: (a["sev"], a["regra"], a["local"], a["titulo"]))
        secoes.append(s)

    return {"gates": _gates(conteudo), "leituraIncompleta": citadas, "ferramentas": ferramentas, "secoes": secoes}


def _gates(conteudo: str) -> dict | None:
    """Topo do relatorio (gates, ADR-0013): modo, codigo, frase e o estado de cada gate.

    Guarda o motivo, mas nao os detalhes (fingerprint e linha do .gitleaksignore mudam a cada fixture).
    """
    m = re.search(r"<div class='gates cod-\d+' data-modo='(\w+)' data-codigo='(\d+)'>(.*?)<p class=\"sub\">",
                  conteudo, re.S)
    if not m:
        return None
    frase = _texto(re.search(r"<div class='frase'>(.*?)<span", m.group(3), re.S).group(1))
    gates = []
    for nome, estado, motivo in re.findall(
            r"<tr><td><b>(G\d)</b></td><td class='g-[^']*'>(.*?)</td><td>(.*?)(?:<div class='det'>|</td>)",
            m.group(3), re.S):
        gates.append({"gate": nome, "estado": _texto(estado), "motivo": _texto(motivo)})
    return {"modo": m.group(1), "codigo": int(m.group(2)), "frase": frase, "gates": gates}
