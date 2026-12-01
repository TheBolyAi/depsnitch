"""A aba Dependencias por pacote: uma linha por pacote, com todos os avisos dele.

A lista de achados e por AVISO: o mesmo pacote aparece uma vez para cada aviso, e em cada arquivo de dependencia.
A pergunta de quem vai corrigir e por PACOTE: "o que eu atualizo?". Este cartao junta. Nao consulta nada: usa so
os achados da corrida. A versao para a qual atualizar aparece quando a corrida a conhece (hoje, pacotes .NET).
"""
from __future__ import annotations

import html
import re

from .nucleo import Achado, Resultado, Severidade

SEVS = [Severidade.CRITICA, Severidade.ALTA, Severidade.MEDIA, Severidade.BAIXA, Severidade.INFO]
ROTULO = {"critica": "crítica", "alta": "alta", "media": "média", "baixa": "baixa", "info": "info"}
# O titulo que a etapa do osv-scanner escreve: "<pacote> <versao> — <aviso>". O pacote pode ter "@" e "/".
_TITULO_DO_OSV = re.compile(r"^(?P<pacote>\S+) (?P<versao>\S*) — \S+$")


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _n(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def pacote_de(a: Achado) -> tuple[str, str] | None:
    """(pacote, versao em uso) de um achado de dependencia, ou None quando o achado nao diz de que pacote e."""
    d = a.dados or {}
    if d.get("pacote") and d.get("versao"):
        return str(d["pacote"]), str(d["versao"])
    m = _TITULO_DO_OSV.match(a.titulo or "")
    if m and m["pacote"] != "?":
        return m["pacote"], m["versao"]
    return _da_linha_do_dotnet(a.titulo or "")


_GRAVIDADE_DO_DOTNET = {"low", "moderate", "high", "critical"}


def _da_linha_do_dotnet(linha: str) -> tuple[str, str] | None:
    """Da linha do `dotnet list package --vulnerable`, que e o titulo do achado quando a corrida nao tem a versao
    que corrige: "> Pacote  [pedida]  resolvida  Gravidade  endereco". A versao em uso e a resolvida, a ultima
    antes da gravidade."""
    if not linha.startswith(">"):
        return None
    partes = linha[1:].split()
    corte = next((i for i, p in enumerate(partes) if p.lower() in _GRAVIDADE_DO_DOTNET), None)
    if corte is None or corte < 2:
        return None
    return partes[0], partes[corte - 1]


def por_pacote(resultados: list[Resultado]) -> tuple[list[dict], int]:
    """Os pacotes com aviso, o pior primeiro, e quantos achados ficaram de fora por nao dizerem o pacote.

    Um pacote e (nome, versao em uso): duas versoes do mesmo pacote sao duas linhas, porque a correcao de cada
    uma pode ser outra. `avisos` conta avisos DIFERENTES (o mesmo aviso em dois arquivos conta uma vez).
    """
    grupos: dict[tuple[str, str], dict] = {}
    fora = 0
    for r in resultados:
        for a in r.achados:
            if a.categoria != "dependencias":
                continue
            chave = pacote_de(a)
            if chave is None:
                fora += 1
                continue
            g = grupos.setdefault(chave, {"pacote": chave[0], "versao": chave[1], "avisos": {}, "arquivos": set(),
                                         "ferramentas": set(), "atualizarPara": "", "ondeTrocar": "", "direto": None})
            ident = a.regra if a.regra and a.regra != "sem-regra" else a.titulo
            atual = g["avisos"].get(ident)
            if atual is None or a.severidade.ordem < atual.ordem:
                g["avisos"][ident] = a.severidade
            if a.arquivo:
                g["arquivos"].add(a.arquivo.replace("\\", "/"))
            g["ferramentas"].add(a.ferramenta)
            d = a.dados or {}
            if d.get("atualizarPara"):
                g["atualizarPara"] = str(d["atualizarPara"])        # a etapa ja escolhe a maior entre os avisos do pacote
                g["ondeTrocar"] = str(d.get("central") or "")
            # direto ou transitivo so viaja no envelope junto com a versao que corrige: sem ela, a tela nao afirma
            if isinstance(d.get("direto"), bool) and "corrige" in d:
                g["direto"] = d["direto"] if g["direto"] is None else (g["direto"] or d["direto"])
    linhas = []
    for g in grupos.values():
        pior = min(g["avisos"].values(), key=lambda s: s.ordem)
        linhas.append({**g, "pior": pior, "arquivos": sorted(g["arquivos"]), "ferramentas": sorted(g["ferramentas"]),
                       "porSeveridade": {s.value: sum(1 for x in g["avisos"].values() if x is s) for s in SEVS}})
    linhas.sort(key=lambda l: (l["pior"].ordem, -len(l["avisos"]), l["pacote"].lower(), l["versao"]))
    return linhas, fora


def secao(resultados: list[Resultado]) -> str:
    """O cartao "Por pacote". Vazio quando nenhum achado de dependencia diz o pacote."""
    linhas, fora = por_pacote(resultados)
    if not linhas:
        return ""
    avisos = sum(len(l["avisos"]) for l in linhas)
    com_versao = sum(1 for l in linhas if l["atualizarPara"])
    graves = sum(1 for l in linhas if l["pior"] in (Severidade.CRITICA, Severidade.ALTA))

    def tile(valor: str, rotulo: str, classe: str = "") -> str:
        return f"<div class='dp{' ' + classe if classe else ''}'><b>{valor}</b><span>{rotulo}</span></div>"

    tiles = (tile(_n(len(linhas)), "pacotes com aviso") + tile(_n(avisos), "avisos diferentes")
             + tile(_n(graves), "pacotes com aviso crítico ou alto", "dp-erro" if graves else "")
             + tile(_n(com_versao), "com a versão para atualizar já indicada"))

    def gravidade(l: dict) -> str:
        partes = [f"{_n(n)} {ROTULO[s]}{'s' if n != 1 else ''}" for s, n in l["porSeveridade"].items() if n]
        return f"<span class='chip sev-{l['pior'].value}'>{ROTULO[l['pior'].value]}</span> <span class='dp-sub'>{_e(', '.join(partes))}</span>"

    def atualizar(l: dict) -> str:
        if l["atualizarPara"]:
            onde = f"<br><span class='dp-sub'>em {_e(l['ondeTrocar'])}</span>" if l["ondeTrocar"] else ""
            return f"<b class='mono'>{_e(l['atualizarPara'])}</b>{onde}"
        return "<span class='vazio'>abra os avisos, abaixo</span>"

    def onde(l: dict) -> str:
        tipo = "" if l["direto"] is None else ("direto · " if l["direto"] else "transitivo · ")
        arqs = l["arquivos"]
        if not arqs:
            return f"{tipo}<span class='vazio'>—</span>"
        if len(arqs) == 1:
            return f"{tipo}<span class='mono'>{_e(arqs[0])}</span>"
        return f"{tipo}<span title='{_e(', '.join(arqs))}'>{_n(len(arqs))} arquivos</span>"

    corpo = "".join(
        f"<tr data-dp='{_e((l['pacote'] + ' ' + ' '.join(l['avisos'])).lower())}'><td class='dp-nome'>{_e(l['pacote'])}</td>"
        f"<td class='mono'>{_e(l['versao'])}</td><td class='num'>{_n(len(l['avisos']))}</td><td>{gravidade(l)}</td>"
        f"<td>{atualizar(l)}</td><td class='dp-onde'>{onde(l)}</td></tr>" for l in linhas)
    nota_fora = (f"<p class='dp-nota'>{_n(fora)} achado(s) desta aba não dizem de que pacote são e ficaram fora desta tabela; "
                 "estão na lista abaixo.</p>" if fora else "")
    nota_versao = ("" if com_versao == len(linhas) else
                   "<p class='dp-nota'>A versão para atualizar aparece quando a corrida a conhece: hoje, nos pacotes .NET. "
                   "Nos demais, o aviso (na lista abaixo, com o link) diz a partir de que versão está corrigido.</p>")
    return (
        "<div class='cartao largo dpx'><h3>Por pacote</h3>"
        "<p class='cartao-sub'>A lista abaixo é por aviso; aqui é por pacote, que é como se corrige. Cada linha é um pacote "
        "numa versão, com todos os avisos diferentes que ele tem. O mais grave vem primeiro. Atualizar um pacote costuma "
        "resolver todos os avisos dele de uma vez.</p>"
        f"<div class='dp-tiles'>{tiles}</div>"
        "<div class='dp-ctl' hidden><input type='search' class='dp-busca' placeholder='achar por pacote ou aviso' "
        "aria-label='achar um pacote pelo nome ou pelo identificador do aviso'><span class='dp-conta' aria-live='polite'></span></div>"
        "<div class='dp-caixa'><table class='dp-tab'><thead><tr><th>Pacote</th><th>Em uso</th><th class='num'>Avisos</th>"
        f"<th>Gravidade</th><th>Atualizar para</th><th>Onde está</th></tr></thead><tbody>{corpo}</tbody></table></div>"
        f"{nota_versao}{nota_fora}</div>")


CSS = r"""
.dpx h3{margin:0 0 4px;font-size:1.05rem;font-weight:700}
.dp-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:12px 0 12px}
.dp-tiles .dp{background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);padding:12px 14px;min-width:0}
.dp-tiles .dp b{display:block;font-size:1.6rem;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
.dp-tiles .dp span{display:block;font-size:.8rem;color:var(--texto-sutil);margin-top:2px}.dp-tiles .dp-erro{border-left:4px solid var(--erro)}
.dp-ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px;font-size:.84rem;color:var(--texto-sutil)}
.js [hidden].dp-ctl{display:flex}
.dp-busca{font:inherit;padding:6px 10px;border:1px solid var(--borda);border-radius:var(--r1);background:var(--superficie);color:var(--texto);min-width:240px}
.dp-caixa{max-height:460px;overflow:auto;border:1px solid var(--borda);border-radius:var(--r2)}
.dp-tab{width:100%;border-collapse:collapse;font-size:.86rem}.dp-tab thead th{position:sticky;top:0;background:var(--superficie);z-index:1}
.dp-tab th.num,.dp-tab td.num{white-space:nowrap;width:1%}
.dp-nome{font-weight:600;overflow-wrap:anywhere;min-width:150px}.dp-sub{color:var(--texto-sutil);font-size:.8rem}
.dp-onde{color:var(--texto-sutil);overflow-wrap:anywhere}.dp-nota{font-size:.84rem;color:var(--texto-sutil);margin:10px 0 0;max-width:92ch}
@media print{.dp-caixa{max-height:none}.dp-ctl{display:none}}
"""

JS = r"""
(function(){
[].forEach.call(document.querySelectorAll('.dpx'),function(cx){
  var busca=cx.querySelector('.dp-busca'),conta=cx.querySelector('.dp-conta');
  var linhas=[].slice.call(cx.querySelectorAll('.dp-tab tbody tr'));
  function aplicar(){
    var q=busca.value.trim().toLowerCase(),n=0;
    linhas.forEach(function(l){var ok=!q||l.getAttribute('data-dp').indexOf(q)>=0;l.hidden=!ok;if(ok)n++});
    conta.textContent=n===linhas.length?linhas.length+' pacote(s)':n+' de '+linhas.length;
  }
  busca.addEventListener('input',aplicar);aplicar();
});
})();
"""
