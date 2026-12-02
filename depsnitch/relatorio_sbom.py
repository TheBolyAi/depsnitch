"""A aba "SBOM e licencas" com o inventario: licencas, componentes, e por onde cada transitivo entrou.

A corrida ja guardava tudo isso no `sbom-dotnet.json` (CycloneDX); o relatorio so apontava os componentes sem
licenca. Aqui o arquivo vira um resumo (`resumo_do_sbom`) e o resumo vira a secao (`secao`). Nada e baixado nem
consultado: e so o que o SBOM da corrida diz. Sem o arquivo (corrida sem a etapa, ou corrida antiga sem ele),
nao ha resumo e a aba sai como antes.
"""
from __future__ import annotations

import html
from collections import Counter, deque

SEM_LICENCA = "(sem licença no SBOM)"
QUANTOS_VIA = 3              # de quantos pacotes diretos a tela diz o nome; o resto vira "e mais N"
# O gerador escreve este texto quando o pacote so aponta um endereco: nao e uma licenca conhecida (ver ferramentas.py).
DESCONHECIDAS = {"unknown", "unknown - see url", "see url", "noassertion", ""}


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _n(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def _licencas(componente: dict) -> list[str]:
    nomes = []
    for item in componente.get("licenses") or []:
        lic = item.get("license") or {}
        nome = lic.get("id") or lic.get("name") or item.get("expression") or ""
        if nome and nome not in nomes:
            nomes.append(nome)
    return nomes


def conhecida(licenca: str) -> bool:
    return licenca.strip().lower() not in DESCONHECIDAS and licenca != SEM_LICENCA


def resumo_do_sbom(sbom: dict) -> dict | None:
    """Do CycloneDX da corrida para o resumo. None se nao e um SBOM com componentes.

    Cada componente sai com: `nome`, `versao`, `licencas` (lista; vazia = o SBOM nao traz), `desenvolvimento`
    (o gerador marcou `scope: excluded`: pacote de build ou de teste, que nao vai junto com o produto), `direto`
    (o produto o referencia) e `via` (para o transitivo: os pacotes diretos por onde ele entra). `direto` e `via`
    saem do grafo `dependencies` do SBOM; sem o grafo, ficam `None` e a tela nao inventa.
    """
    if not isinstance(sbom, dict) or not isinstance(sbom.get("components"), list) or not sbom["components"]:
        return None
    comps = [c for c in sbom["components"] if isinstance(c, dict) and c.get("name")]
    ref_de = {c.get("bom-ref") or f"{c['name']}@{c.get('version', '')}": c for c in comps}
    grafo = {d.get("ref"): [r for r in d.get("dependsOn") or [] if r in ref_de]
             for d in sbom.get("dependencies") or [] if isinstance(d, dict)}
    raiz = ((sbom.get("metadata") or {}).get("component") or {}).get("bom-ref")
    diretos = None
    if raiz in grafo:
        diretos = list(dict.fromkeys(grafo[raiz]))
    elif grafo:
        # Sem componente raiz declarado. Entrada do grafo que nao e um componente e o proprio produto (ou um projeto
        # dele): o que ela usa e direto. Sem nenhuma assim, direto e quem ninguem do SBOM usa.
        de_fora = [r for r in grafo if r not in ref_de]
        if de_fora:
            diretos = list(dict.fromkeys(alvo for r in de_fora for alvo in grafo[r]))
        else:
            usados = {r for alvos in grafo.values() for r in alvos}
            diretos = [r for r in ref_de if r not in usados]
    via: dict[str, list[str]] = {}
    if diretos is not None:
        for d in diretos:                                   # por onde cada um entra: caminha a partir de cada direto
            visto, fila = {d}, deque(grafo.get(d, []))
            while fila:
                r = fila.popleft()
                if r in visto:
                    continue
                visto.add(r)
                via.setdefault(r, []).append(ref_de[d]["name"])
                fila.extend(grafo.get(r, []))
    conjunto_direto = set(diretos or [])
    linhas = []
    for ref, c in ref_de.items():
        linhas.append({"nome": c["name"], "versao": str(c.get("version") or ""), "licencas": _licencas(c),
                       "desenvolvimento": c.get("scope") == "excluded",
                       "direto": (ref in conjunto_direto) if diretos is not None else None,
                       "via": (sorted(via.get(ref, [])) if ref not in conjunto_direto else []) if diretos is not None else None})
    linhas.sort(key=lambda l: (l["nome"].lower(), l["versao"]))
    conta = Counter()
    for l in linhas:
        for lic in l["licencas"] or [SEM_LICENCA]:
            conta[lic] += 1
    return {"componentes": linhas, "licencas": sorted(conta.items(), key=lambda par: (-par[1], par[0].lower())),
            "temGrafo": diretos is not None, "formato": f"CycloneDX {sbom.get('specVersion') or ''}".strip()}


def secao(resumo: dict | None) -> str:
    """O cartao do inventario. Vazio sem resumo."""
    if not resumo:
        return ""
    cs = resumo["componentes"]
    tem_grafo = resumo["temGrafo"]
    diretos = sum(1 for c in cs if c["direto"])
    desenvolvimento = sum(1 for c in cs if c["desenvolvimento"])
    sem = sum(1 for c in cs if not any(conhecida(l) for l in c["licencas"]))
    distintas = sum(1 for nome, _ in resumo["licencas"] if conhecida(nome))

    def tile(valor: str, rotulo: str, classe: str = "") -> str:
        return f"<div class='sb{' ' + classe if classe else ''}'><b>{valor}</b><span>{rotulo}</span></div>"

    tiles = tile(_n(len(cs)), "componentes")
    if tem_grafo:
        tiles += tile(_n(diretos), "diretos: o produto referencia") + tile(_n(len(cs) - diretos), "transitivos: vieram junto")
    tiles += (tile(_n(desenvolvimento), "só de build ou teste") + tile(_n(distintas), "licenças diferentes")
              + tile(_n(sem), "sem licença conhecida", "sb-aviso" if sem else ""))

    maior = max((n for _, n in resumo["licencas"]), default=1)
    barras = "".join(
        f"<div class='rk'><span class='rk-rot sb-lic'>{_e(nome)}</span>"
        f"<span class='rk-trilho'><span class='rk-barra {'sb-b' if conhecida(nome) else 'sb-b-aviso'}' style='width:{100 * n / maior:.1f}%'></span></span>"
        f"<span class='rk-val'>{_n(n)}</span></div>" for nome, n in resumo["licencas"])

    def de_onde(c: dict) -> str:
        if c["direto"] is None:
            return "<span class='vazio'>o SBOM não diz</span>"
        if c["direto"]:
            return "direto"
        via = c["via"] or []
        if not via:
            # nao esta entre os diretos, e nenhum direto chega nele pelo grafo do SBOM: o arquivo nao diz por onde entra
            return "<span title='o SBOM não liga este componente a nenhum pacote direto'>transitivo, sem caminho no SBOM</span>"
        resto = f" e mais {_n(len(via) - QUANTOS_VIA)}" if len(via) > QUANTOS_VIA else ""
        return f"<span title='{_e(', '.join(via))}'>via {_e(', '.join(via[:QUANTOS_VIA]))}{resto}</span>"

    linhas = "".join(
        f"<tr data-sb='{_e((c['nome'] + ' ' + ' '.join(c['licencas'])).lower())}' "
        f"data-sb-tipo='{'direto' if c['direto'] else 'transitivo'}{' sem' if not any(conhecida(l) for l in c['licencas']) else ''}"
        f"{' dev' if c['desenvolvimento'] else ''}'>"
        f"<td class='sb-nome'>{_e(c['nome'])}</td><td class='mono'>{_e(c['versao'])}</td>"
        f"<td>{_e(', '.join(c['licencas'])) if c['licencas'] else '<span class=vazio>não traz</span>'}"
        f"{'' if any(conhecida(l) for l in c['licencas']) else ' <span class=sb-selo>conferir</span>'}</td>"
        f"<td class='sb-via'>{de_onde(c)}{' <span class=sb-selo-n>build ou teste</span>' if c['desenvolvimento'] else ''}</td></tr>"
        for c in cs)
    filtros = ("<button type='button' class='acao sb-f ativo' data-sb-f=''>todos</button>"
               + ("<button type='button' class='acao sb-f' data-sb-f='direto'>diretos</button>"
                  "<button type='button' class='acao sb-f' data-sb-f='transitivo'>transitivos</button>" if tem_grafo else "")
               + "<button type='button' class='acao sb-f' data-sb-f='sem'>sem licença conhecida</button>"
               + "<button type='button' class='acao sb-f' data-sb-f='dev'>só de build ou teste</button>")
    nota_grafo = "" if tem_grafo else ("<p class='sb-nota'>Este SBOM não traz quem depende de quem: não dá para separar o que o produto "
                                       "referencia do que veio junto.</p>")
    return (
        "<div class='cartao largo sbx'><h3>Inventário de componentes</h3>"
        f"<p class='cartao-sub'>Tudo o que o build traz de fora, como está no SBOM desta corrida ({_e(resumo['formato'])}). "
        "<b>Direto</b> é o pacote que um projeto do produto referencia; <b>transitivo</b> é o que veio junto com ele. "
        "A licença é a que o pacote declara: o depsnitch não lê o texto da licença nem julga se ela serve ao seu caso.</p>"
        f"<div class='sb-tiles'>{tiles}</div>{nota_grafo}"
        f"<h4>Licenças declaradas</h4><div class='sb-barras'>{barras}</div>"
        f"<h4>Componentes</h4><div class='sb-ctl' hidden><input type='search' class='sb-busca' placeholder='achar por nome ou licença' "
        f"aria-label='achar um componente por nome ou licença'>{filtros}<span class='sb-conta' aria-live='polite'></span></div>"
        "<div class='sb-caixa'><table class='sb-tab'><thead><tr><th>Componente</th><th>Versão</th><th>Licença declarada</th>"
        f"<th>De onde vem</th></tr></thead><tbody>{linhas}</tbody></table></div></div>")


CSS = r"""
.sbx h3{margin:0 0 4px;font-size:1.05rem;font-weight:700}.sbx h4{margin:18px 0 6px;font-size:.84rem;color:var(--texto-sutil);font-weight:600}
.sb-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:12px 0 4px}
.sb-tiles .sb{background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);padding:12px 14px;min-width:0}
.sb-tiles .sb b{display:block;font-size:1.6rem;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
.sb-tiles .sb span{display:block;font-size:.8rem;color:var(--texto-sutil);margin-top:2px}
.sb-tiles .sb-aviso{border-left:4px solid var(--aviso)}
.sb-barras{max-width:720px}.sb-lic{direction:ltr}.sb-b{background:var(--primaria)}.sb-b-aviso{background:var(--aviso)}
.sb-ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0 10px;font-size:.84rem;color:var(--texto-sutil)}
.js [hidden].sb-ctl{display:flex}
.sb-busca{font:inherit;padding:6px 10px;border:1px solid var(--borda);border-radius:var(--r1);background:var(--superficie);color:var(--texto);min-width:240px}
.sb-f.ativo{border-color:var(--texto);font-weight:700}
.sb-caixa{max-height:520px;overflow:auto;border:1px solid var(--borda);border-radius:var(--r2)}
.sb-tab{width:100%;border-collapse:collapse;font-size:.86rem}
.sb-tab thead th{position:sticky;top:0;background:var(--superficie);z-index:1}
.sb-nome{overflow-wrap:anywhere;min-width:180px;font-weight:600}.sb-via{color:var(--texto-sutil);overflow-wrap:anywhere}
.sb-selo,.sb-selo-n{display:inline-block;border-radius:999px;padding:1px 8px;font-size:.72rem;font-weight:700;white-space:nowrap}
.sb-selo{background:var(--chip-aviso-fundo);color:var(--chip-aviso-texto)}.sb-selo-n{background:var(--chip-neutro-fundo);color:var(--chip-neutro-texto)}
.sb-nota{font-size:.84rem;color:var(--texto-sutil);margin:10px 0 0}
@media print{.sb-caixa{max-height:none}.sb-ctl{display:none}}
"""

# Busca e filtro da tabela de componentes. Sem script, a tabela aparece inteira.
JS = r"""
(function(){
[].forEach.call(document.querySelectorAll('.sbx'),function(cx){
  var busca=cx.querySelector('.sb-busca'),conta=cx.querySelector('.sb-conta'),tipo='';
  var linhas=[].slice.call(cx.querySelectorAll('.sb-tab tbody tr'));
  function aplicar(){
    var q=busca.value.trim().toLowerCase(),n=0;
    linhas.forEach(function(l){
      var ok=(!q||l.getAttribute('data-sb').indexOf(q)>=0)&&(!tipo||(' '+l.getAttribute('data-sb-tipo')+' ').indexOf(' '+tipo+' ')>=0);
      l.hidden=!ok;if(ok)n++;
    });
    conta.textContent=n===linhas.length?linhas.length+' componente(s)':n+' de '+linhas.length;
  }
  busca.addEventListener('input',aplicar);
  cx.addEventListener('click',function(ev){
    var b=ev.target.closest('.sb-f');if(!b)return;
    tipo=b.getAttribute('data-sb-f');
    [].forEach.call(cx.querySelectorAll('.sb-f'),function(x){x.classList.toggle('ativo',x===b);x.setAttribute('aria-pressed',x===b)});
    aplicar();
  });
  aplicar();
});
})();
"""
