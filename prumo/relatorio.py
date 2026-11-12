"""Relatorio HTML autocontido.

Autocontido de proposito: o destino disto e um anexo de e-mail para quem nao vai clonar repo
nem abrir terminal. Nenhum CSS externo, nenhuma fonte remota, nenhum script.
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from .nucleo import Estado, Resultado, Severidade

CORES = {
    "critica": "#b3261e",
    "alta": "#c25400",
    "media": "#7a5c00",
    "baixa": "#3b5f8a",
    "info": "#5a6472",
}

ROTULO_ESTADO = {
    Estado.OK: ("executou", "#1e6b3a"),
    Estado.FALHOU: ("falhou", "#b3261e"),
    Estado.INDISPONIVEL: ("nao rodou", "#8a6d1f"),
    Estado.TIMEOUT: ("estourou o tempo", "#8a6d1f"),
    Estado.PULADA: ("pulada", "#5a6472"),
}

CSS = """
:root{color-scheme:light dark}
*{box-sizing:border-box}
body{margin:0;padding:32px;font:15px/1.55 -apple-system,Segoe UI,Roboto,sans-serif;
     background:#fbfbfd;color:#1a1c1e;max-width:1100px;margin-inline:auto}
h1{font-size:26px;margin:0 0 4px}
h2{font-size:19px;margin:36px 0 10px;padding-bottom:6px;border-bottom:1px solid #dfe2e6}
.sub{color:#5a6472;font-size:13px;margin-bottom:28px}
.tiles{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0 8px}
.tile{flex:1 1 130px;border:1px solid #dfe2e6;border-radius:10px;padding:12px 14px;background:#fff}
.tile .n{font-size:26px;font-weight:600;line-height:1.1}
.tile .r{font-size:12px;color:#5a6472;text-transform:uppercase;letter-spacing:.4px}
table{width:100%;border-collapse:collapse;margin:10px 0 4px;font-size:13.5px}
th{text-align:left;font-weight:600;color:#5a6472;font-size:12px;text-transform:uppercase;
   letter-spacing:.4px;padding:6px 8px;border-bottom:1px solid #dfe2e6}
td{padding:7px 8px;border-bottom:1px solid #eef0f2;vertical-align:top}
tr:last-child td{border-bottom:none}
.sev{display:inline-block;padding:1px 7px;border-radius:20px;color:#fff;font-size:11px;
     font-weight:600;text-transform:uppercase;letter-spacing:.3px;white-space:nowrap}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:#3b4148;
      word-break:break-all}
.det{color:#5a6472;font-size:12.5px}
.aviso{border-left:3px solid #8a6d1f;background:#fdf8e8;padding:10px 14px;border-radius:0 8px 8px 0;
       margin:10px 0;font-size:13.5px}
.wrap{overflow-x:auto}
.vazio{color:#5a6472;font-style:italic;padding:8px 0}
.gates{border:2px solid #5a6472;border-radius:12px;padding:14px 18px;margin:18px 0 10px}
.gates.cod-0{border-color:#1e6b3a}.gates.cod-1{border-color:#b3261e}.gates.cod-4{border-color:#c25400}
.gates.cod-2{border-color:#8a6d1f}
.gates .frase{font-size:20px;font-weight:700;margin-bottom:8px}
.gates td{padding:4px 8px}
.g-PASSOU{color:#1e6b3a;font-weight:700}.g-REPROVADO{color:#b3261e;font-weight:700}
.g-NAO-EXECUTADO{color:#c25400;font-weight:700}.g-NAO-SE-APLICA{color:#5a6472;font-weight:700}
footer{margin-top:44px;padding-top:14px;border-top:1px solid #dfe2e6;color:#5a6472;font-size:12px}
@media (prefers-color-scheme:dark){
  body{background:#121316;color:#e6e8ea}
  .tile,table{background:transparent}
  .tile{border-color:#2c3034}
  h2{border-color:#2c3034}
  th{border-color:#2c3034}
  td{border-color:#212428}
  .aviso{background:#241f10;border-color:#8a6d1f}
  .mono{color:#c4c9ce}
}
"""


def _e(v) -> str:
    return html.escape(str(v)) if v is not None else ""


def _tabela(achados) -> str:
    if not achados:
        return '<p class="vazio">Nenhum achado.</p>'
    linhas = []
    for a in sorted(achados, key=lambda x: (x.severidade.ordem, x.arquivo)):
        cor = CORES[a.severidade.value]
        linhas.append(
            f"<tr><td><span class='sev' style='background:{cor}'>{_e(a.severidade.value)}</span></td>"
            f"<td>{_e(a.titulo)}"
            + (f"<div class='det'>{_e(a.detalhe)}</div>" if a.detalhe else "")
            + "</td>"
            f"<td class='mono'>{_e(a.local)}</td>"
            f"<td class='mono'>{_e(a.regra)}</td></tr>"
        )
    return (
        "<div class='wrap'><table><thead><tr><th>sev</th><th>achado</th><th>onde</th>"
        "<th>regra</th></tr></thead><tbody>" + "".join(linhas) + "</tbody></table></div>"
    )


def _bloco_gates(veredito, repo: str, ref: str, commit: str) -> str:
    """Topo do relatorio (ADR-0013, decisao 7): o revisor decide o merge lendo so isto."""
    if veredito is None:
        return ""
    linhas = []
    for g in veredito.gates:
        det = "".join(f"<div class='det'>{_e(d)}</div>" for d in g.detalhes)
        linhas.append(
            f"<tr><td><b>{_e(g.nome)}</b></td>"
            f"<td class='g-{_e(g.estado.replace(' ', '-'))}'>{_e(g.estado)}</td>"
            f"<td>{_e(g.motivo)}{det}</td></tr>"
        )
    if not veredito.gates:
        linhas.append("<tr><td colspan='3'>modo relatorio: este perfil nao declara politica de portao "
                      "(sem gates)</td></tr>")
    inc = ""
    if veredito.incompletas:
        inc = ("<div class='det'>Avisos que nao terminaram ok (nao bloqueiam): "
               + _e(", ".join(veredito.incompletas)) + "</div>")
    return (
        f"<div class='gates cod-{veredito.codigo}' data-modo='{_e(veredito.modo)}' "
        f"data-codigo='{veredito.codigo}'>"
        f"<div class='frase'>{_e(veredito.frase)} <span class='det'>(codigo de saida {veredito.codigo})</span></div>"
        f"<table class='gates-tab'><tbody>{''.join(linhas)}</tbody></table>{inc}"
        f"<div class='det'>repositorio <span class='mono'>{_e(repo)}</span> · ref <b>{_e(ref)}</b> · "
        f"commit <span class='mono' data-commit='{_e(commit)}'>{_e(commit)}</span></div>"
        "</div>"
    )


def _duracao(s: float) -> str:
    """Duracao legivel. Arredondar para minuto escondia corrida curta atras de 'execucao de 0 min',
    que se le como 'nao rodou nada' — e o relatorio inteiro so vale pelo que os numeros dizem."""
    if s < 60:
        return f"{s:.0f}s"
    return f"{int(s // 60)} min {int(s % 60):02d}s"


def gerar(
    perfil_nome: str,
    ref: str,
    commit: str,
    resultados: list[Resultado],
    destino: Path,
    duracao_total_s: float,
    veredito=None,
    repo: str = "",
) -> Path:
    todos = [a for r in resultados for a in r.achados]
    por_sev = {s.value: sum(1 for a in todos if a.severidade is s) for s in Severidade}

    tiles = "".join(
        f"<div class='tile'><div class='n' style='color:{CORES[s]}'>{por_sev[s]}</div>"
        f"<div class='r'>{s}</div></div>"
        for s in ("critica", "alta", "media", "baixa", "info")
    )

    nao_rodou = [r for r in resultados if r.estado is not Estado.OK]
    aviso = ""
    if nao_rodou:
        itens = "; ".join(f"<b>{_e(r.ferramenta)}</b> ({_e(r.mensagem or r.estado.value)})" for r in nao_rodou)
        aviso = (
            f"<div class='aviso'>⚠️ <b>Leitura incompleta.</b> Nem toda ferramenta executou: {itens}. "
            "Os numeros acima cobrem apenas o que rodou — ausencia de achado numa categoria que nao "
            "rodou <b>nao</b> e ausencia de problema.</div>"
        )

    linhas_ferr = "".join(
        f"<tr><td><b>{_e(r.ferramenta)}</b></td><td>{_e(r.categoria)}</td>"
        f"<td style='color:{ROTULO_ESTADO[r.estado][1]}'>{ROTULO_ESTADO[r.estado][0]}</td>"
        f"<td>{len(r.achados)}</td><td class='det'>{r.duracao_s:.0f}s</td>"
        f"<td class='det'>{_e(r.mensagem[:160])}</td></tr>"
        for r in resultados
    )

    secoes = []
    for r in resultados:
        secoes.append(
            f"<h2>{_e(r.categoria)} · {_e(r.ferramenta)}</h2>"
            + (f"<p class='det'>{_e(r.mensagem)}</p>" if r.mensagem else "")
            + _tabela(r.achados)
        )

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    corpo = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>prumo · {_e(perfil_nome)} · {_e(commit[:8])}</title><style>{CSS}</style></head><body>
<h1>prumo — {_e(perfil_nome)}</h1>
{_bloco_gates(veredito, repo, ref, commit)}
<p class="sub">clone limpo de <b>{_e(ref)}</b> em <span class="mono">{_e(commit)}</span> ·
gerado em {agora} · execucao de {_duracao(duracao_total_s)}</p>
<div class="tiles">{tiles}</div>
{aviso}
<h2>Ferramentas</h2>
<div class='wrap'><table><thead><tr><th>ferramenta</th><th>categoria</th><th>estado</th>
<th>achados</th><th>duracao</th><th>obs</th></tr></thead><tbody>{linhas_ferr}</tbody></table></div>
{''.join(secoes)}
<footer>Relatorio de diagnostico, sem filtro: mostra tudo que existe hoje, nao so o que mudou.
O portao de merge e a skill de review, que olha o diff.<br>
⚠️ Segredo encontrado nao e resolvido removendo do codigo — a credencial precisa ser rotacionada.
</footer></body></html>"""

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(corpo, encoding="utf-8")
    return destino
