"""O mapa de dependencia da aba Arquitetura: um grafo so, navegavel, de caixas aninhadas.

Assembly por fora, namespace dentro dele, classe dentro do namespace. Abre e fecha com clique, tem zoom, arrastar e busca. Selecionar um bloco
pinta o que ele usa e quem o usa. E a vista que o arquiteto conhece do NDepend, feita com o que a corrida ja
guarda: as ligacoes entre tipos do `arquitetura.json` (campo `usa` de cada tipo).

O Python so prepara o dado (`dados`) e a moldura (`html`). O desenho e feito no navegador (`JS`), porque muda a
cada clique. A conta do desenho (`DepsnitchMapa`) nao toca na pagina: e funcao pura, e os testes a rodam no Node.
Sem JavaScript o mapa nao aparece, e o relatorio mostra o grafo fixo e a matriz.
"""
from __future__ import annotations

import base64
import gzip
import html
import json


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def tem_dado(doc: dict) -> bool:
    """O documento traz as ligacoes entre tipos? Corrida gravada antes do campo `usa` nao traz: fica sem mapa."""
    tipos = doc.get("tipos") or []
    return bool(tipos) and all("usa" in t for t in tipos)


ESPECIE = {"classe": "c", "interface": "i", "enum": "e", "struct": "s", "delegate": "d"}


def nome_curto(tipo: dict) -> str:
    """O nome do tipo sem o namespace na frente: dentro da caixa do namespace, repetir o namespace so ocupa espaco."""
    nome, ns = tipo["nome"], tipo["namespace"]
    return nome[len(ns) + 1:] if ns and nome.startswith(ns + ".") else nome


def dados(doc: dict) -> dict:
    """O que o navegador precisa para desenhar, o mais enxuto possivel.

    - `nos`: os blocos, em tres niveis. Primeiro os assemblies, depois cada namespace dentro do seu assembly (o
      mesmo namespace em dois assemblies sao dois blocos: e assim que o codigo esta dividido), depois cada tipo
      dentro do seu namespace. `p` e o indice do pai (-1 na raiz); `e` a especie (`a` assembly, `n` namespace,
      `t` tipo); `t` o numero de tipos do bloco. No tipo, `n` e o nome sem o namespace, `k` diz o que ele e
      (`c` classe, `i` interface, `e` enum, `s` struct, `d` delegate) e `g` marca o que uma ferramenta gerou.
    - `tipos`: um item por tipo, `[bloco do tipo, [indices dos tipos que ele usa]]`, na mesma ordem dos blocos de
      tipo. As ligacoes entre blocos sao contadas no navegador a partir daqui, e por isso o numero bate em
      qualquer nivel aberto ou fechado.
    - `comp` (so quando a corrida foi comparada com o commit base e os dois lados tem as ligacoes entre tipos):
      os totais do que a branch mudou. Com ele, o tipo novo leva `v`, o tipo que passou de um limiar ou piorou
      (ele ou um metodo dele) leva `l` com a quantidade, o namespace que entrou em ciclo leva `c`, e cada item
      de `tipos` ganha um terceiro elemento: os indices, dentre os que ele usa, que sao ligacao nova.

    A ordem e sempre a mesma (nome), para o desenho nao depender da ordem da entrada.
    """
    tipos = sorted(doc["tipos"], key=lambda t: t["nome"])
    assemblies = sorted({t["assembly"] for t in tipos})
    grupos = sorted({(t["assembly"], t["namespace"]) for t in tipos})
    indice_asm = {a: i for i, a in enumerate(assemblies)}
    indice_grupo = {g: len(assemblies) + i for i, g in enumerate(grupos)}
    conta_asm = {a: 0 for a in assemblies}
    conta_grupo = {g: 0 for g in grupos}
    for t in tipos:
        conta_asm[t["assembly"]] += 1
        conta_grupo[(t["assembly"], t["namespace"])] += 1
    nos = [{"n": a, "p": -1, "e": "a", "t": conta_asm[a]} for a in assemblies] \
        + [{"n": ns, "p": indice_asm[a], "e": "n", "t": conta_grupo[(a, ns)]} for a, ns in grupos]
    comp = doc.get("comparacao") or {}
    comparado = comp.get("estado") == "comparado" and "tiposNovos" in comp and all("usaNovo" in t for t in tipos)
    if comparado:
        entrou = set(comp.get("namespacesQueEntraramEmCiclo") or [])
        for no in nos:
            if no["e"] == "n" and no["n"] in entrou:
                no["c"] = 1
    acima = _metodos_que_mudaram(doc, tipos) if comparado else {}
    primeiro_tipo = len(nos)
    camadas = sorted({t["camada"] for t in tipos if t.get("camada")})
    for t in tipos:
        no = {"n": nome_curto(t), "p": indice_grupo[(t["assembly"], t["namespace"])], "e": "t", "t": 1,
              "k": ESPECIE.get(t.get("especie"), "c"), "x": medidas_do_tipo(t)}
        if t.get("camada"):
            no["y"] = camadas.index(t["camada"])
        if t.get("gerado"):
            no["g"] = 1
        if comparado:
            if t.get("novo"):
                no["v"] = 1
            limiar = (1 if t.get("cruzou") or t.get("piorou") else 0) + acima.get(t["nome"], 0)
            if limiar:
                no["l"] = limiar
        nos.append(no)
    indice_tipo = {t["nome"]: i for i, t in enumerate(tipos)}
    pares = []
    for i, t in enumerate(tipos):
        par = [primeiro_tipo + i, sorted(indice_tipo[u] for u in t["usa"] if u in indice_tipo)]
        if comparado and t["usaNovo"]:
            par.append(sorted(indice_tipo[u] for u in t["usaNovo"] if u in indice_tipo))
        pares.append(par)
    saida = {"nos": nos, "tipos": pares}
    if camadas:
        saida["camadas"] = camadas
    _metodos_no_mapa(doc, tipos, primeiro_tipo, saida)
    if comparado:
        saida["comp"] = {"tiposNovos": comp["tiposNovos"], "tiposRemovidos": comp["tiposRemovidos"],
                         "ligacoesNovas": comp["ligacoesEntreTiposNovas"], "ligacoesRemovidas": comp["ligacoesEntreTiposRemovidas"],
                         "entraramEmCiclo": len(comp.get("namespacesQueEntraramEmCiclo") or [])}
    return saida


def medidas_do_tipo(t: dict) -> list:
    """As metricas do tipo na selecao do modo explorar (AB#67): linhas logicas, metodos, quem o usa (Ca), quantos
    ele usa (Ce) e a divida em minutos. A instabilidade sai das duas do meio, no navegador."""
    return [t.get("pontosDeSequencia", 0), t.get("metodos", 0), t.get("ca", 0), t.get("ce", 0), round(t.get("dividaMinutos") or 0, 1)]


def _metodos_que_mudaram(doc: dict, tipos: list[dict]) -> dict[str, int]:
    """Por tipo, quantos metodos dele passaram de um limiar ou pioraram nesta branch.

    A lista de metodos traz o tipo so pelo nome simples e o assembly. O metodo so e atribuido quando esse par
    aponta para UM tipo; com dois tipos de mesmo nome no assembly, fica de fora do mapa (continua na lista
    "Metodos que merecem olhar", que e a fonte).
    """
    donos: dict[tuple[str, str], list[str]] = {}
    for t in tipos:
        simples = nome_curto(t).split(" (", 1)[0].rsplit(".", 1)[-1].rsplit("+", 1)[-1]
        donos.setdefault((t["assembly"], simples), []).append(t["nome"])
    conta: dict[str, int] = {}
    for m in doc.get("metodos", []):
        if not (m.get("cruzou") or m.get("piorou")):
            continue
        candidatos = donos.get((m.get("assembly"), str(m.get("tipo", "")).rsplit(".", 1)[-1].rsplit("+", 1)[-1]), [])
        if len(candidatos) == 1:
            conta[candidatos[0]] = conta.get(candidatos[0], 0) + 1
    return conta


LIMITE_DE_METODOS = 15000      # acima disto o mapa para na classe: o desenho e a pagina ficariam pesados demais


def nome_curto_do_metodo(assinatura: str) -> str:
    """`CriarAsync(System.Collections.Generic.IEnumerable`1<Loja.Item>,System.Decimal)` vira `CriarAsync(IEnumerable, Decimal)`;
    o construtor vira `construtor(...)`."""
    nome, _, resto = assinatura.partition("(")
    parametros = []
    nivel, atual = 0, ""
    for ch in resto.rstrip(")"):
        if ch == "<":
            nivel += 1
        elif ch == ">":
            nivel -= 1
        elif ch == "," and nivel == 0:
            parametros.append(atual)
            atual = ""
            continue
        if nivel == 0 and ch not in "<>":
            atual += ch
    if atual:
        parametros.append(atual)
    curtos = [x.split(".")[-1].split("`")[0] for x in parametros]
    return ("construtor" if nome in (".ctor", ".cctor") else nome) + "(" + ", ".join(curtos) + ")"


def _metodos_no_mapa(doc: dict, tipos: list[dict], primeiro_tipo: int, saida: dict) -> None:
    """O quarto nivel do mapa (AB#75): os metodos de cada tipo, como blocos dentro dele (`e` = `m`), e `metodos`, um item
    por metodo, `[bloco do metodo, [indices dos metodos que ele chama]]`. Vem de `chamadas` do arquitetura.json;
    documento antigo, sem o campo, fica sem o nivel. Produto com metodos demais tambem: `metodosDemais` diz quantos."""
    chamadas = doc.get("chamadas")
    if not chamadas:
        return
    total = sum(len(chamadas.get(t["nome"]) or {}) for t in tipos)
    if total > LIMITE_DE_METODOS:
        saida["metodosDemais"] = total
        return
    nos, onde, lista = saida["nos"], {}, []
    # as metricas de cada metodo (AB#67): linhas, complexidade de fonte e de IL, parametros, aninhamento e divida.
    # Documento sem `medidasDosMetodos` (gravado antes de 11/12/2026) sai sem elas; a divida so existe para quem passou de um limiar
    medidas = doc.get("medidasDosMetodos") or {}
    divida = {(m.get("tipo"), m.get("nome")): round(m.get("dividaMinutos") or 0, 1) for m in doc.get("metodos") or []}
    for i, t in enumerate(tipos):
        for assinatura in sorted(chamadas.get(t["nome"]) or {}):
            onde[(t["nome"], assinatura)] = len(lista)
            lista.append((t["nome"], assinatura, len(nos)))
            no = {"n": nome_curto_do_metodo(assinatura), "p": primeiro_tipo + i, "e": "m", "t": 0}
            x = (medidas.get(t["nome"]) or {}).get(assinatura)
            if x:
                no["x"] = list(x) + [divida.get((t["nome"], assinatura), 0)]
            nos.append(no)
    if lista:
        saida["metodos"] = [[no, sorted({onde[tuple(a)] for a in chamadas[tipo][assinatura] if tuple(a) in onde})]
                            for tipo, assinatura, no in lista]


def compactar(d: dict) -> str:
    """gzip + base64, sem o `=` do fim: o atributo fica so com letras, numeros, `+` e `/`, sem nada a escapar."""
    bruto = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(bruto, compresslevel=9, mtime=0)).decode("ascii").rstrip("=")


def descompactar(texto: str) -> dict:
    return json.loads(gzip.decompress(base64.b64decode(texto + "=" * (-len(texto) % 4))).decode("utf-8"))


def html_do_mapa(doc: dict) -> str:
    """A moldura do mapa. Escondida ate o script ligar; sem dado (corrida antiga), nada."""
    if not tem_dado(doc):
        return ""
    d = dados(doc)
    if len(d["nos"]) < 2:
        return ""
    # O dado vai num atributo, compactado (gzip + base64, como o mapa de calor): com os metodos (AB#75) ele passa de
    # 100 KB num produto medio, e compactado cai para cerca de um quinto. A aba nao tem bloco <script> proprio.
    bruto = compactar(d)
    return (
        f"<div class='arq-mapa' hidden data-mapa-dados='{bruto}'>"
        "<div class='arq-mapa-ctl'>"
        "<input type='search' class='arq-mapa-busca' placeholder='achar um bloco pelo nome' aria-label='achar um bloco do mapa pelo nome'>"
        "<button type='button' class='acao' data-mapa='abrir'>abrir os assemblies</button>"
        "<button type='button' class='acao' data-mapa='fechar'>fechar tudo</button>"
        "<span class='arq-mapa-zoom'><button type='button' class='acao' data-mapa='menos' aria-label='afastar'>−</button>"
        "<button type='button' class='acao' data-mapa='mais' aria-label='aproximar'>+</button>"
        "<button type='button' class='acao' data-mapa='ajustar'>ajustar à tela</button></span>"
        "<label><input type='checkbox' class='arq-mapa-atalhos'> mostrar atalhos</label>"
        "<label class='arq-mapa-so-comp' hidden><input type='checkbox' class='arq-mapa-mudou'> destacar o que a branch mudou</label>"
        "<button type='button' class='acao' data-mapa='explorar' aria-pressed='false'>explorar</button>"
        "<button type='button' class='acao' data-mapa='buscar' aria-pressed='false'>buscar no código</button>"
        "<button type='button' class='acao' data-mapa='cheia'>tela cheia</button>"
        "</div>"
        "<p class='arq-legenda arq-mapa-legenda'><span class='arq-chave arq-mapa-c-sel'></span>selecionado"
        "<span class='arq-chave arq-mapa-c-usa'></span>o que ele usa"
        "<span class='arq-chave arq-mapa-c-usado'></span>quem o usa"
        "<span class='arq-chave arq-mapa-c-ciclo'></span>os dois (ciclo) "
        "· <b>↺</b> ligação que fecha um ciclo · a seta aponta para quem é usado</p>"
        "<p class='arq-legenda arq-mapa-legenda arq-mapa-so-comp' hidden><b>Nesta branch:</b> "
        "<span class='arq-chave arq-mapa-c-novo'></span>bloco ou ligação com novidade · "
        "<b>＋</b> tipo novo · <b>▲</b> passou de um limiar ou piorou · <b>↺!</b> entrou em ciclo</p>"
        "<div class='arq-consulta' hidden></div>"
        "<div class='arq-mapa-corpo'><div class='arq-mapa-palco'><svg class='arq-mapa-svg' role='group' "
        "aria-label='Mapa de dependência. As mesmas ligações estão na matriz.'></svg></div>"
        "<div class='arq-mapa-lado'><div class='arq-mapa-matriz' hidden></div><div class='arq-mapa-metricas' hidden></div>"
        "<div class='arq-mapa-ficha' hidden></div></div></div>"
        "<p class='arq-nota arq-mapa-estado' aria-live='polite'></p>"
        "<p class='arq-nota'>Clique num bloco para selecionar. Dois cliques (ou o sinal <b>▸</b>) abrem o bloco: o assembly "
        "mostra os namespaces, o namespace mostra as classes, e a classe mostra os métodos. Com a classe aberta, as ligações dela "
        "são as chamadas entre métodos; uso por campo, herança ou assinatura aparece com a classe fechada. Arraste para mover; <b>Ctrl + rolagem</b> para o zoom. No teclado: Enter seleciona, "
        "espaço abre e fecha, Esc solta. <b>Explorar</b> põe ao lado do mapa a matriz do que está na tela: clicar numa linha "
        "seleciona o bloco, e clicar numa célula mostra os tipos (ou métodos) que formam aquela ligação. Com um bloco selecionado, "
        "as <b>métricas</b> listam os tipos dele (ou os métodos, numa classe); clicar no nome leva até ele no mapa.</p>"
        "</div>")


CSS = r"""
.js [hidden].arq-mapa{display:block}.js .arq-sem-mapa-js{display:none}
.arq-mapa-ctl{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center;margin:8px 0 8px;font-size:.84rem;color:var(--texto-sutil)}
.arq-mapa-busca{font:inherit;padding:6px 10px;border:1px solid var(--borda);border-radius:var(--r1);background:var(--superficie);
color:var(--texto);min-width:230px}
.arq-mapa-ctl label{display:flex;align-items:center;gap:6px;cursor:pointer}
.arq-mapa-zoom{display:inline-flex;gap:4px}.arq-mapa-zoom [data-mapa='menos'],.arq-mapa-zoom [data-mapa='mais']{min-width:32px;font-weight:700}
.arq-mapa-palco{border:1px solid var(--borda);border-radius:var(--r2);background:var(--fundo);height:600px;overflow:hidden;touch-action:none}
.arq-mapa-svg{display:block;width:100%;height:100%;font-family:var(--fonte);cursor:grab;user-select:none}
.arq-mapa-svg.arrastando{cursor:grabbing}
.arq-mapa:fullscreen{background:var(--superficie);padding:12px 16px;overflow:auto}
.arq-mapa:fullscreen .arq-mapa-palco{height:calc(100vh - 190px)}
.mp-no{cursor:pointer}.mp-no:focus{outline:none}
.mp-no rect{fill:var(--superficie);stroke:var(--texto-sutil);stroke-width:1.2}
.mp-no.mp-a rect{stroke:var(--primaria);stroke-width:1.6}
.mp-no.mp-aberto>rect{fill:color-mix(in srgb,var(--texto-sutil) 6%,var(--fundo));stroke-dasharray:none}
.mp-no text{fill:var(--texto);font-size:12px}.mp-no.mp-a>text,.mp-no.mp-aberto>text{font-weight:700}
.mp-no.mp-t rect{stroke-dasharray:none;stroke-width:1;rx:3}.mp-no.mp-t text{font-size:11.5px}
.mp-no.mp-k-i text,.mp-no.mp-k-e text{font-style:italic}.mp-no.mp-gerado{opacity:.55}
.mp-no .mp-marca{fill:var(--aviso);font-size:10.5px;font-weight:700}
.mp-no.mp-mudou>rect{stroke:var(--aviso);stroke-width:2.2}
.mp-ar.mp-nova{stroke:var(--aviso);opacity:.9}.mp-seta.mp-nova path{fill:var(--aviso)}
.arq-mapa-svg.mudou:not(.foco) .mp-ar:not(.mp-nova){opacity:.07}
.arq-mapa-svg.mudou:not(.foco) .mp-no:not(.mp-mudou):not(.mp-aberto){opacity:.32}
.arq-mapa-c-novo{background:var(--superficie);box-shadow:inset 0 0 0 2.5px var(--aviso)}
.js .arq-mapa.comp [hidden].arq-mapa-so-comp{display:flex}.js .arq-mapa.comp p[hidden].arq-mapa-so-comp{display:block}
.mp-no .mp-abre{fill:var(--texto-sutil);font-size:14px}.mp-no .mp-qt{fill:var(--texto-sutil);font-size:10px}
.mp-no:focus-visible>rect{stroke-width:3;stroke:var(--texto)}
.mp-ar{fill:none;stroke:var(--texto-sutil);opacity:.42}.mp-ar.mp-ciclo{stroke:var(--erro);opacity:.8}
.mp-ar.mp-atalho{stroke-dasharray:5 4}
.arq-mapa-svg:not(.atalhos) .mp-ar.mp-atalho:not(.mp-liga){display:none}
.mp-seta path{fill:var(--texto-sutil)}.mp-seta.mp-ciclo path{fill:var(--erro)}
.mp-seta.mp-usa path{fill:var(--primaria)}.mp-seta.mp-usado path{fill:var(--marca)}
.arq-mapa-svg.foco .mp-ar{opacity:.06}.arq-mapa-svg.foco .mp-no:not(.mp-aberto){opacity:.3}
.arq-mapa-svg.foco .mp-no.mp-sel,.arq-mapa-svg.foco .mp-no.mp-usa,.arq-mapa-svg.foco .mp-no.mp-usado,.arq-mapa-svg.foco .mp-no.mp-dentro{opacity:1}
.arq-mapa-svg.foco .mp-ar.mp-liga{opacity:.95;stroke:var(--primaria)}
.arq-mapa-svg.foco .mp-ar.mp-liga.mp-vem{stroke:var(--marca)}
.arq-mapa-svg.foco .mp-ar.mp-liga.mp-ciclo{stroke:var(--erro)}
.mp-no.mp-sel>rect{stroke:var(--texto);stroke-width:3}
.mp-no.mp-usa>rect{fill:color-mix(in srgb,var(--primaria) 20%,var(--superficie));stroke:var(--primaria);stroke-width:2}
.mp-no.mp-usado>rect{fill:color-mix(in srgb,var(--marca) 22%,var(--superficie));stroke:var(--marca);stroke-width:2}
.mp-no.mp-usa.mp-usado>rect{fill:color-mix(in srgb,var(--erro) 18%,var(--superficie));stroke:var(--erro);stroke-width:2}
.arq-mapa-svg.busca .mp-no:not(.mp-achou):not(.mp-aberto){opacity:.22}
.mp-no.mp-achou>rect{stroke:var(--aviso);stroke-width:3}
.arq-mapa-c-sel{background:var(--superficie);box-shadow:inset 0 0 0 3px var(--texto)}
.arq-mapa-c-usa{background:color-mix(in srgb,var(--primaria) 20%,var(--superficie));box-shadow:inset 0 0 0 2px var(--primaria)}
.arq-mapa-c-usado{background:color-mix(in srgb,var(--marca) 22%,var(--superficie));box-shadow:inset 0 0 0 2px var(--marca)}
.arq-mapa-c-ciclo{background:color-mix(in srgb,var(--erro) 18%,var(--superficie));box-shadow:inset 0 0 0 2px var(--erro)}
.arq-mapa-legenda .arq-chave:first-child{margin-left:0}
.arq-mapa-ficha{border:1px solid var(--borda);border-left:4px solid var(--texto);border-radius:var(--r2);background:var(--fundo);
padding:12px 16px;margin-top:12px}
.arq-mapa-ficha .arq-ficha-cols button{font:inherit;color:var(--texto);background:none;border:none;padding:0;cursor:pointer;text-align:left;
overflow-wrap:anywhere}
.arq-mapa-ficha .arq-ficha-cols button:hover,.arq-mapa-ficha .arq-ficha-cols button:focus-visible{text-decoration:underline}
.arq-mapa-ficha ul{margin:0;padding:0;list-style:none;max-height:260px;overflow:auto}
.arq-mapa-ficha li{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--borda);font-size:.85rem}
.arq-mapa-ficha li:last-child{border-bottom:none}.arq-mapa-ficha li .num{color:var(--texto-sutil);white-space:nowrap}
.arq-mapa.explorar .arq-mapa-corpo{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(320px,1fr);gap:12px;align-items:start}
.arq-mapa.explorar .arq-mapa-palco{height:680px}
.arq-mapa.explorar:fullscreen .arq-mapa-palco{height:calc(100vh - 190px)}
.arq-mapa.explorar .arq-mapa-ficha{margin-top:12px}
.arq-mapa-lado>:first-child{margin-top:0}
.arq-mapa-matriz{border:1px solid var(--borda);border-radius:var(--r2);background:var(--fundo);padding:12px 14px}
.arq-mapa-matriz .arq-dsm-caixa{max-height:380px}
.arq-mapa-matriz .arq-nota{margin:4px 0 8px}
.arq-mapa-matriz td button{font:inherit;color:inherit;background:none;border:none;padding:0;width:100%;height:100%;cursor:pointer}
.arq-mapa-matriz th button{font:inherit;color:var(--texto);background:none;border:none;padding:0;cursor:pointer;text-align:left}
.arq-mapa-matriz th button:hover,.arq-mapa-matriz th button:focus-visible{text-decoration:underline}
.arq-mapa-matriz th.mx-sel,.arq-mapa-matriz th.mx-sel button{color:var(--primaria);font-weight:700}
.arq-mapa-matriz th.arq-lin.mx-sel{box-shadow:inset 3px 0 0 var(--primaria)}
.arq-mapa-matriz th.arq-col.mx-sel{box-shadow:inset 0 -3px 0 var(--primaria)}
.arq-mapa-matriz td.mx-nova{box-shadow:inset 0 0 0 2px var(--aviso)}
.arq-consulta{border:1px solid var(--borda);border-radius:var(--r2);background:var(--fundo);padding:12px 14px;margin:0 0 12px}
.arq-consulta .cn-linha{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:4px 0;font-size:.84rem;color:var(--texto-sutil)}
.arq-consulta label{display:flex;align-items:center;gap:6px}
.arq-consulta select,.arq-consulta input{font:inherit;padding:5px 8px;border:1px solid var(--borda);border-radius:var(--r1);background:var(--superficie);color:var(--texto)}
.arq-consulta .cn-ns{min-width:280px}.arq-consulta .cn-valor{width:90px}
.arq-consulta .cn-conds{display:flex;flex-direction:column;gap:6px;margin:8px 0}
.arq-consulta .cn-cond{display:flex;gap:6px;align-items:center}
.arq-consulta .cn-texto{margin:12px 0 6px;font-size:.86rem}
.arq-consulta .cn-caixa{max-height:440px}
.arq-mapa-metricas{border:1px solid var(--borda);border-radius:var(--r2);background:var(--fundo);padding:12px 14px;margin-top:12px}
.arq-mapa-metricas .arq-nota{margin:4px 0 8px}
.arq-mt-caixa{max-height:340px}
.arq-mt{width:100%;border-collapse:collapse;font-size:.8rem;font-variant-numeric:tabular-nums}
.arq-mt th,.arq-mt td{padding:4px 6px;border-bottom:1px solid var(--borda);text-transform:none;letter-spacing:0;font-weight:400}
.arq-mt thead th{position:sticky;top:0;background:var(--fundo);z-index:1;white-space:nowrap;color:var(--texto-sutil)}
.arq-mt .num{text-align:right;white-space:nowrap}
.arq-mt button{font:inherit;color:var(--texto);background:none;border:none;padding:0;cursor:pointer;text-align:left;overflow-wrap:anywhere}
.arq-mt thead button{color:var(--texto-sutil)}.arq-mt thead [aria-sort]{color:var(--texto);font-weight:700}
.arq-mt button:hover,.arq-mt button:focus-visible{text-decoration:underline}
.arq-mt tr.mt-sel th button,.arq-mt tr.mt-sel td{font-weight:700;color:var(--primaria)}
.arq-mapa-matriz td.mx-par{outline:3px solid var(--texto);outline-offset:-1px}
.mp-no.mp-par>rect{stroke:var(--texto);stroke-width:3}
.arq-mapa-svg.foco .mp-no.mp-par{opacity:1}
.arq-mapa-svg.foco .mp-ar.mp-par{opacity:1;stroke:var(--texto)}
@media (max-width:900px){.arq-mapa.explorar .arq-mapa-corpo{grid-template-columns:1fr}}
@media print{.arq-mapa-ctl{display:none}}
"""

# A conta do desenho. Funcao pura, sem pagina: recebe o dado e quais blocos estao abertos, devolve caixas e
# ligacoes com posicao. Roda igual no navegador e no Node (os testes a chamam pelo Node).
NUCLEO_JS = r"""
var DepsnitchMapa=(function(){
var ALT=28,VAO_V=10,VAO_H=70,VAO_H_DENTRO=38,VAO_SUB=16,MARGEM=14,CAB=26,POR_COLUNA=12,POR_LINHA_SOLTOS=4,LETRAS_A=44,LETRAS_N=28,LETRAS_T=30,LETRAS_M=40,ALT_T=24,MAX_ATALHO=2500,LARGURA_SEM_DOBRA=1600,PROPORCAO=2,LIMITE_MATRIZ=60,LIMITE_DETALHE=200;
function criar(d){
  var filhos=[],raizes=[],i;
  for(i=0;i<d.nos.length;i++)filhos.push([]);
  for(i=0;i<d.nos.length;i++){if(d.nos[i].p>=0)filhos[d.nos[i].p].push(i);else raizes.push(i)}
  return {d:d,filhos:filhos,raizes:raizes,aberto:{}};
}
function estaAberto(m,i){return !!m.aberto[i]&&m.filhos[i].length>0}
// o bloco que representa `i` na tela: ele mesmo, ou o ancestral fechado mais de fora
function visivelDe(m,i){
  var caminho=[],x=i,k;
  while(x>=0){caminho.push(x);x=m.d.nos[x].p}
  for(k=caminho.length-1;k>0;k--)if(!estaAberto(m,caminho[k]))return caminho[k];
  return caminho[0];
}
// cada ligacao miuda (tipo usa tipo, ou metodo chama metodo) entre blocos visiveis diferentes: fn(bloco de, bloco
// para, origem, alvo, como). Tipo aberto (os metodos dele na tela, AB#75): as ligacoes dele passam a ser as chamadas.
function percorrer(m,fn){
  var vis=[],i,j,t=m.d.tipos,u,v,nv,alvo,nos=m.d.nos,mt=m.d.metodos||[];
  for(i=0;i<nos.length;i++)vis.push(visivelDe(m,i));
  function tipoAberto(no){return vis[no]===no&&estaAberto(m,no)}
  for(i=0;i<t.length;i++){
    u=vis[t[i][0]];nv=t[i][2];
    for(j=0;j<t[i][1].length;j++){
      alvo=t[t[i][1][j]][0];v=vis[alvo];
      if(u===v)continue;
      if(mt.length&&(tipoAberto(t[i][0])||tipoAberto(alvo)))continue;
      // ligacao em que nenhum dos dois tipos e gerado: so ela conta para ciclo (a mesma regra do arquitetura.json)
      fn(u,v,t[i][0],alvo,{escrita:!nos[t[i][0]].g&&!nos[alvo].g,nova:!!(nv&&nv.indexOf(t[i][1][j])>=0),chamada:false});
    }
  }
  for(i=0;i<mt.length;i++){
    var ta=nos[mt[i][0]].p;u=vis[mt[i][0]];
    for(j=0;j<mt[i][1].length;j++){
      alvo=mt[mt[i][1][j]][0];v=vis[alvo];
      if(u===v||!(tipoAberto(ta)||tipoAberto(nos[alvo].p)))continue;
      fn(u,v,mt[i][0],alvo,{escrita:true,nova:false,chamada:true});
    }
  }
}
// ligacoes entre os blocos visiveis; o peso e o numero de ligacoes entre tipos (o mesmo do arquitetura.json)
function ligacoes(m){
  var peso={},novas={},escritas={},chamadas={},saida=[];
  percorrer(m,function(u,v,a,b,k){var ch=u+','+v;peso[ch]=(peso[ch]||0)+1;
    if(k.escrita)escritas[ch]=(escritas[ch]||0)+1;if(k.nova)novas[ch]=(novas[ch]||0)+1;if(k.chamada)chamadas[ch]=(chamadas[ch]||0)+1});
  Object.keys(peso).forEach(function(ch){var p=ch.split(',');saida.push({de:+p[0],para:+p[1],peso:peso[ch],novas:novas[ch]||0,escritas:escritas[ch]||0,chamadas:chamadas[ch]||0})});
  saida.sort(function(a,b){return a.de-b.de||a.para-b.para});
  return saida;
}
// o que forma a ligacao entre dois blocos da tela (AB#67): os pares de tipos (ou de metodos), por ordem de nome
function detalhe(m,de,para,limite){
  var pares=[];
  percorrer(m,function(u,v,a,b,k){if(u===de&&v===para)pares.push([a,b,k.nova?1:0])});
  pares.sort(function(x,y){return x[0]-y[0]||x[1]-y[1]});
  return {total:pares.length,pares:pares.slice(0,limite||LIMITE_DETALHE)};
}
// o endereco de um bloco (AB#67): os nomes do assembly para dentro, separados por /; o namespace global vai como ~
function endereco(m,v){var p=[],x=v,n;while(x>=0){n=m.d.nos[x].n;p.unshift(n?encodeURIComponent(n):'~');x=m.d.nos[x].p}return p.join('/')}
// o bloco mais de dentro que o caminho alcanca (-1 se nem o primeiro nome existe): link de outra corrida para no meio
function noDoEndereco(m,segs){
  var atual=-1,lista=m.raizes,i,nome,achou;
  for(i=0;i<segs.length;i++){
    try{nome=segs[i]==='~'?'':decodeURIComponent(segs[i])}catch(e){return atual}
    achou=-1;lista.forEach(function(v){if(achou<0&&m.d.nos[v].n===nome)achou=v});
    if(achou<0)return atual;atual=achou;lista=m.filhos[achou];
  }
  return atual;
}
// a busca no codigo (AB#68): o que se busca, onde e as condicoes. Os campos sao os das metricas da selecao, e a busca
// tambem se escreve como texto ("métodos · parâmetros > 5 · namespace Loja.Pedidos"), que vai no endereco da pagina
var CAMPOS={
  t:[['linhas',0],['métodos',1],['usado por',2],['usa',3],['instabilidade',-1],['dívida',4]],
  m:[['linhas',0],['complexidade',1],['complexidade IL',2],['parâmetros',3],['aninhamento',4],['dívida',5]],
  n:[['tipos',-2],['linhas',0],['métodos',1],['dívida',4]]
};
var OQUE={t:'tipos',m:'métodos',n:'namespaces'},OPS=['>','>=','<','<=','=','!='];
function acimaDe(m,v,e){var x=v;while(x>=0&&m.d.nos[x].e!==e)x=m.d.nos[x].p;return x}
// o numero de um campo; no namespace, a soma dos tipos dele (o numero de tipos e o proprio bloco)
function valor(m,v,k){
  var n=m.d.nos[v],x,s=0,tem=false;
  if(n.e==='n'){
    if(k===-2)return n.t;
    m.filhos[v].forEach(function(f){var y=m.d.nos[f].x;if(y&&y[k]!==null&&y[k]!==undefined){s+=y[k];tem=true}});
    return tem?Math.round(s*10)/10:null;
  }
  x=n.x;if(!x)return null;
  if(k===-1){var ca=x[2],ce=x[3];return ca+ce?Math.round(ce/(ca+ce)*100)/100:null}
  return x[k]===undefined?null:x[k];
}
function campoDe(o,nome){var k=null;(CAMPOS[o]||[]).forEach(function(f){if(f[0]===nome)k=f[1]});return k}
function compara(a,op,b){return op==='>'?a>b:op==='>='?a>=b:op==='<'?a<b:op==='<='?a<=b:op==='='?a===b:a!==b}
// os blocos que atendem a busca, na ordem do mapa. Tipo gerado por ferramenta fica de fora, como nas listas da aba
function buscar(m,c){
  var nos=m.d.nos,conds=[],saida=[],v,i;
  (c.cond||[]).forEach(function(q){var k=campoDe(c.o,q[0]);if(k===null)throw new Error('"'+q[0]+'" não é campo de '+OQUE[c.o]);conds.push([k,q[1],q[2]])});
  for(v=0;v<nos.length;v++){
    var n=nos[v];if(n.e!==c.o||n.g)continue;
    var ns=c.o==='n'?n.n:nos[acimaDe(m,v,'n')].n;
    if(c.ns&&!(ns===c.ns||ns.indexOf(c.ns+'.')===0))continue;
    if(c.asm&&nos[acimaDe(m,v,'a')].n!==c.asm)continue;
    if(c.camada){var t=c.o==='m'?n.p:v;if(c.o==='n'||nos[t].y===undefined||(m.d.camadas||[])[nos[t].y]!==c.camada)continue}
    var ok=true;
    for(i=0;i<conds.length&&ok;i++){var a=valor(m,v,conds[i][0]);ok=a!==null&&compara(a,conds[i][1],conds[i][2])}
    if(ok)saida.push(v);
  }
  return saida;
}
function numeroDoTexto(n){return String(n).replace('.',',')}
function textoDaBusca(c){
  var p=[OQUE[c.o]];
  (c.cond||[]).forEach(function(q){p.push(q[0]+' '+q[1]+' '+numeroDoTexto(q[2]))});
  if(c.ns)p.push('namespace '+c.ns);if(c.asm)p.push('assembly '+c.asm);if(c.camada)p.push('camada '+c.camada);
  return p.join(' · ');
}
function lerBusca(texto){
  var p=String(texto).split('·').map(function(s){return s.trim()}).filter(function(s){return s}),c={o:null,cond:[]},i,r;
  Object.keys(OQUE).forEach(function(k){if(OQUE[k]===p[0])c.o=k});
  if(!c.o)throw new Error('a busca começa por tipos, métodos ou namespaces');
  for(i=1;i<p.length;i++){
    if((r=/^namespace\s+(.+)$/.exec(p[i])))c.ns=r[1];
    else if((r=/^assembly\s+(.+)$/.exec(p[i])))c.asm=r[1];
    else if((r=/^camada\s+(.+)$/.exec(p[i])))c.camada=r[1];
    else if((r=/^(.+?)\s*(>=|<=|!=|>|<|=)\s*(-?\d+(?:[.,]\d+)?)$/.exec(p[i]))){
      if(campoDe(c.o,r[1])===null)throw new Error('"'+r[1]+'" não é campo de '+OQUE[c.o]);
      c.cond.push([r[1],r[2],parseFloat(r[3].replace(',','.'))]);
    }else throw new Error('não entendi "'+p[i]+'"');
  }
  return c;
}
function debaixo(m,v,pai){var x=v;while(x>=0){if(x===pai)return true;x=m.d.nos[x].p}return false}
// a matriz do modo explorar (AB#67): linhas e colunas sao os blocos fechados da tela, e a celula diz quanto a linha
// usa a coluna. Com um bloco selecionado, so ele (ou o que esta dentro dele), o que ele usa e quem o usa. A ordem poe
// quem e usado antes de quem usa, como a matriz entre namespaces: em camadas, tudo fica abaixo da diagonal.
function matriz(m,des,sel,limite){
  var fechados=Object.keys(des.caixas).map(Number).filter(function(v){return !des.caixas[v].aberto}),esc=fechados;
  if(sel!==null&&sel!==undefined){
    var dentro={},viz={};
    fechados.forEach(function(v){if(debaixo(m,v,sel))dentro[v]=1});
    des.arestas.forEach(function(a){if(dentro[a.de]&&!dentro[a.para])viz[a.para]=1;if(dentro[a.para]&&!dentro[a.de])viz[a.de]=1});
    esc=fechados.filter(function(v){return dentro[v]||viz[v]});
  }
  if(esc.length>(limite||LIMITE_MATRIZ))return {nos:[],celulas:[],demais:esc.length};
  var em={},adj={},usadas=[];
  esc.forEach(function(v){em[v]=1;adj[v]=[]});
  des.arestas.forEach(function(a){if(em[a.de]&&em[a.para]){usadas.push(a);if(a.escritas)adj[a.de].push(a.para)}});
  var c=camadas(esc,adj).camada,pos={};
  esc=esc.slice().sort(function(a,b){return c[a]-c[b]||(nome(m,a)<nome(m,b)?-1:1)});
  esc.forEach(function(v,i){pos[v]=i});
  return {nos:esc,demais:0,celulas:usadas.map(function(a){
    return {l:pos[a.de],c:pos[a.para],de:a.de,para:a.para,peso:a.peso,novas:a.novas,chamadas:a.chamadas,tras:!!a.ciclo&&pos[a.para]>pos[a.de]}})};
}
// componentes fortemente ligados (Tarjan, sem recursao): devolve o numero do componente de cada no
function componentes(nos,adj){
  var indice={},baixo={},naPilha={},pilha=[],comp={},n=0,c=0;
  nos.forEach(function(raiz){
    if(indice[raiz]!==undefined)return;
    var trabalho=[[raiz,0]];
    while(trabalho.length){
      var topo=trabalho[trabalho.length-1],v=topo[0],viz=adj[v]||[];
      if(topo[1]===0){indice[v]=baixo[v]=n++;pilha.push(v);naPilha[v]=1}
      var desceu=false;
      while(topo[1]<viz.length){
        var w=viz[topo[1]++];
        if(indice[w]===undefined){trabalho.push([w,0]);desceu=true;break}
        if(naPilha[w])baixo[v]=Math.min(baixo[v],indice[w]);
      }
      if(desceu)continue;
      if(baixo[v]===indice[v]){var x;do{x=pilha.pop();naPilha[x]=0;comp[x]=c}while(x!==v);c++}
      trabalho.pop();
      if(trabalho.length){var pai=trabalho[trabalho.length-1][0];baixo[pai]=Math.min(baixo[pai],baixo[v])}
    }
  });
  return comp;
}
// camada de cada no: 0 para quem nao usa ninguem; quem usa fica uma acima do mais alto que usa. Ciclo divide a camada.
function camadas(nos,adj){
  var comp=componentes(nos,adj),suc={},memo={},cam={};
  nos.forEach(function(v){(adj[v]||[]).forEach(function(w){if(comp[v]!==comp[w])(suc[comp[v]]=suc[comp[v]]||{})[comp[w]]=1})});
  // o Tarjan numera os componentes de quem e usado para quem usa: a ordem crescente ja resolve as dependencias
  var ids=[];nos.forEach(function(v){if(ids.indexOf(comp[v])<0)ids.push(comp[v])});ids.sort(function(a,b){return a-b});
  ids.forEach(function(c){var maior=-1;Object.keys(suc[c]||{}).forEach(function(s){maior=Math.max(maior,memo[s])});memo[c]=maior+1});
  nos.forEach(function(v){cam[v]=memo[comp[v]]});
  return {camada:cam,comp:comp};
}
function textoDaMarca(m,i){var k=marcas(m)[i],s='';if(k.v)s+=' ＋'+(m.d.nos[i].e==='t'?'':k.v);if(k.l)s+=' ▲'+(k.l>1||m.d.nos[i].e!=='t'?k.l:'');if(k.c)s+=' ↺!'+(m.d.nos[i].e==='n'?'':k.c);return s}
function largura(m,i){var n=m.d.nos[i];return 22+6.9*rotulo(m,i).length+(m.filhos[i].length?16:0)+(n.e==='a'?10:0)+6.4*textoDaMarca(m,i).length}
function rotulo(m,i){
  var n=m.d.nos[i],s=n.n;
  // namespace: o fim do nome e o que distingue um do outro; assembly: o comeco
  if(n.e==='n')return s.length<=LETRAS_N?s:'…'+s.slice(s.length-LETRAS_N+1);
  if(n.e==='t')return s.length<=LETRAS_T?s:s.slice(0,LETRAS_T-1)+'…';
  if(n.e==='m')return s.length<=LETRAS_M?s:s.slice(0,LETRAS_M-1)+'…';
  return s.length<=LETRAS_A?s:s.slice(0,LETRAS_A-1)+'…';
}
// arruma os filhos visiveis de um bloco (ou a raiz): devolve o tamanho e a posicao de cada um, relativa ao bloco
function arrumar(m,ids,arestas,tam,vao){
  var dentro={},adj={},ligado={},i;
  ids.forEach(function(v){dentro[v]=1;adj[v]=[]});
  arestas.forEach(function(a){if(dentro[a.de]&&dentro[a.para]&&a.de!==a.para&&adj[a.de].indexOf(a.para)<0){adj[a.de].push(a.para);ligado[a.de]=ligado[a.para]=1}});
  var comLig=ids.filter(function(v){return ligado[v]}),soltos=ids.filter(function(v){return !ligado[v]});
  var pos={},x=0,alturaMax=0,colunas=[];
  if(comLig.length){
    var c=camadas(comLig,adj).camada,maior=0,porCam={};
    comLig.forEach(function(v){maior=Math.max(maior,c[v])});
    comLig.forEach(function(v){var k=maior-c[v];(porCam[k]=porCam[k]||[]).push(v)});
    var chaves=Object.keys(porCam).map(Number).sort(function(a,b){return a-b});
    // ordem dentro da coluna: perto da media dos vizinhos das outras colunas (menos cruzamento); empate pelo nome
    var viz={};comLig.forEach(function(v){viz[v]=[]});
    comLig.forEach(function(v){adj[v].forEach(function(w){viz[v].push(w);viz[w].push(v)})});
    var lugar={};
    chaves.forEach(function(k){porCam[k].sort(function(a,b){return nome(m,a)<nome(m,b)?-1:1});porCam[k].forEach(function(v,p){lugar[v]=p})});
    for(var volta=0;volta<4;volta++){
      (volta%2?chaves.slice().reverse():chaves).forEach(function(k){
        var col=porCam[k],centro={};
        col.forEach(function(v){
          var ps=viz[v].filter(function(w){return col.indexOf(w)<0}).map(function(w){return lugar[w]});
          centro[v]=ps.length?ps.reduce(function(a,b){return a+b},0)/ps.length:lugar[v];
        });
        col.sort(function(a,b){return centro[a]-centro[b]||(nome(m,a)<nome(m,b)?-1:1)});
        col.forEach(function(v,p){lugar[v]=p});
      });
    }
    // coluna alta demais vira varias, lado a lado
    chaves.forEach(function(k){
      var col=porCam[k],partes=Math.ceil(col.length/POR_COLUNA),por=Math.ceil(col.length/partes);
      for(var p=0;p<partes;p++)colunas.push({nos:col.slice(p*por,(p+1)*por),ultima:p===partes-1});
    });
    var total=-vao,maisLarga=0;
    colunas.forEach(function(col){
      col.w=0;col.h=-VAO_V;
      col.nos.forEach(function(v){col.w=Math.max(col.w,tam[v].w);col.h+=tam[v].h+VAO_V});
      alturaMax=Math.max(alturaMax,col.h);maisLarga=Math.max(maisLarga,col.w);total+=col.w+(col.ultima?vao:VAO_SUB);
    });
    // desenho comprido demais dobra em faixas, como texto que quebra de linha: fica perto do formato da tela
    var limite=total<=LARGURA_SEM_DOBRA?Infinity:Math.max(Math.sqrt(total*(alturaMax+3*VAO_V)*PROPORCAO),maisLarga,LARGURA_SEM_DOBRA);
    var faixas=[[]],xf=0;
    colunas.forEach(function(col){
      if(xf>0&&xf+col.w>limite){faixas.push([]);xf=0}
      faixas[faixas.length-1].push(col);xf+=col.w+(col.ultima?vao:VAO_SUB);
    });
    var yf=0;alturaMax=0;
    faixas.forEach(function(faixa){
      var hf=0,xc=0;
      faixa.forEach(function(col){hf=Math.max(hf,col.h)});
      faixa.forEach(function(col,k){
        var y=yf+(hf-col.h)/2;
        col.nos.forEach(function(v){pos[v]={x:xc,y:y};y+=tam[v].h+VAO_V});
        x=Math.max(x,xc+col.w);
        xc+=col.w+(col.ultima?vao:VAO_SUB);
      });
      alturaMax=yf+hf;yf+=hf+vao*.9;
    });
  }
  // quem nao tem ligacao neste nivel fica embaixo, em linhas
  var w=Math.max(x,0),h=alturaMax;
  if(soltos.length){
    soltos.sort(function(a,b){return nome(m,a)<nome(m,b)?-1:1});
    var y0=h?h+VAO_V*2.4:0,xs=0,linhaH=0,naLinha=0,limite=Math.max(w,soltos.length>POR_LINHA_SOLTOS?640:0);
    soltos.forEach(function(v){
      if(naLinha&&(xs+tam[v].w>limite&&limite||(!limite&&naLinha>=POR_LINHA_SOLTOS))){xs=0;y0+=linhaH+VAO_V;linhaH=0;naLinha=0}
      pos[v]={x:xs,y:y0};xs+=tam[v].w+VAO_SUB;linhaH=Math.max(linhaH,tam[v].h);naLinha++;
      w=Math.max(w,xs-VAO_SUB);
    });
    h=y0+linhaH;
  }
  return {w:w,h:h,pos:pos};
}
function nome(m,i){return m.d.nos[i].n+'\u0000'+i}
// o que a branch mudou dentro de cada bloco (ele e tudo o que esta debaixo dele): tipos novos, acima de limiar, namespaces que entraram em ciclo
function marcas(m){
  if(m.marcas)return m.marcas;
  var r=[],i,x,n;for(i=0;i<m.d.nos.length;i++)r.push({v:0,l:0,c:0});
  for(i=0;i<m.d.nos.length;i++){n=m.d.nos[i];if(!(n.v||n.l||n.c))continue;
    x=i;while(x>=0){r[x].v+=n.v||0;r[x].l+=n.l||0;r[x].c+=n.c||0;x=m.d.nos[x].p}}
  return m.marcas=r;
}
// o ancestral de `v` que e filho direto de `pai` (-1 = raiz); null se `v` nao esta debaixo de `pai`
function filhoDe(m,v,pai){var x=v;while(x>=0){if(m.d.nos[x].p===pai)return x;x=m.d.nos[x].p}return null}
function desenhar(m){
  var ar=ligacoes(m),caixas={},rel={};
  function medir(pai){
    var ids=pai<0?m.raizes:m.filhos[pai],tam={};
    ids.forEach(function(v){
      if(estaAberto(m,v)){var r=medir(v);tam[v]={w:Math.max(r.w+2*MARGEM,largura(m,v)),h:r.h+CAB+MARGEM}}
      else tam[v]={w:largura(m,v),h:m.d.nos[v].e==='t'||m.d.nos[v].e==='m'?ALT_T:ALT};
    });
    var sub=[];
    ar.forEach(function(a){var x=filhoDe(m,a.de,pai),y=filhoDe(m,a.para,pai);if(x!==null&&y!==null&&x!==y)sub.push({de:x,para:y})});
    var r=arrumar(m,ids,sub,tam,pai<0?VAO_H:VAO_H_DENTRO);
    ids.forEach(function(v){rel[v]={x:r.pos[v].x,y:r.pos[v].y,w:tam[v].w,h:tam[v].h}});
    return r;
  }
  var raiz=medir(-1);
  function assentar(ids,ox,oy){
    ids.forEach(function(v){
      var r=rel[v],aberto=estaAberto(m,v);
      caixas[v]={x:ox+r.x,y:oy+r.y,w:r.w,h:r.h,aberto:aberto};
      if(aberto)assentar(m.filhos[v],ox+r.x+MARGEM,oy+r.y+CAB);
    });
  }
  assentar(m.raizes,MARGEM,MARGEM);
  // ciclo e atalho, no grafo que esta na tela
  var nos=Object.keys(caixas).map(Number).filter(function(v){return !caixas[v].aberto}),adj={};
  nos.forEach(function(v){adj[v]=[]});
  ar.forEach(function(a){if(a.escritas)adj[a.de].push(a.para)});
  var comp=componentes(nos,adj),tamanhoDoComp={};
  nos.forEach(function(v){tamanhoDoComp[comp[v]]=(tamanhoDoComp[comp[v]]||0)+1});
  ar.forEach(function(a){
    a.ciclo=a.escritas>0&&comp[a.de]===comp[a.para];
    a.atalho=false;
    if(a.ciclo||ar.length>MAX_ATALHO)return;
    var visto={},fila=adj[a.de].filter(function(b){return b!==a.para}),n;visto[a.de]=1;
    while(fila.length){n=fila.pop();if(n===a.para){a.atalho=true;break}if(visto[n])continue;visto[n]=1;
      adj[n].forEach(function(x){if(!visto[x])fila.push(x)})}
  });
  ar.forEach(function(a){a.d=caminho(caixas[a.de],caixas[a.para])});
  return {caixas:caixas,arestas:ar,semAtalho:ar.length>MAX_ATALHO,w:raiz.w+2*MARGEM,h:raiz.h+2*MARGEM,emCiclo:nos.filter(function(v){return tamanhoDoComp[comp[v]]>1})};
}
function f(n){return (Math.round(n*10)/10).toString()}
function caminho(a,b){
  var y1=a.y+a.h/2,y2=b.y+b.h/2,x1,x2,meio,fora;
  if(b.x>=a.x+a.w){x1=a.x+a.w;x2=b.x-5;meio=(x1+x2)/2;return 'M'+f(x1)+','+f(y1)+' C'+f(meio)+','+f(y1)+' '+f(meio)+','+f(y2)+' '+f(x2)+','+f(y2)}
  if(b.x+b.w<=a.x){x1=a.x;x2=b.x+b.w+5;meio=(x1+x2)/2;return 'M'+f(x1)+','+f(y1)+' C'+f(meio)+','+f(y1)+' '+f(meio)+','+f(y2)+' '+f(x2)+','+f(y2)}
  x1=a.x+a.w;x2=b.x+b.w+5;fora=Math.max(x1,x2)+26+Math.min(40,Math.abs(y2-y1)/6);
  return 'M'+f(x1)+','+f(y1)+' C'+f(fora)+','+f(y1)+' '+f(fora)+','+f(y2)+' '+f(x2)+','+f(y2);
}
return {criar:criar,desenhar:desenhar,ligacoes:ligacoes,matriz:matriz,detalhe:detalhe,buscar:buscar,textoDaBusca:textoDaBusca,lerBusca:lerBusca,valor:valor,CAMPOS:CAMPOS,OQUE:OQUE,OPS:OPS,endereco:endereco,noDoEndereco:noDoEndereco,marcas:marcas,textoDaMarca:textoDaMarca,visivelDe:visivelDe,rotulo:rotulo,estaAberto:estaAberto,ALT:ALT,CAB:CAB};
})();
if(typeof module!=='undefined')module.exports=DepsnitchMapa;
"""

# A parte que toca na pagina: desenha o que o nucleo calculou e cuida de clique, teclado, zoom e busca.
PAGINA_JS = r"""
(function(){
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
[].forEach.call(document.querySelectorAll('.arq-mapa'),function(cx){
  var bruto=cx.getAttribute('data-mapa-dados');if(!bruto)return;
  cx.removeAttribute('data-mapa-dados');
  // sem DecompressionStream (navegador antigo) o mapa nao abre: fica o grafo fixo, o mesmo de quem esta sem JavaScript
  function semMapa(){cx.style.display='none';var fixo=cx.parentNode&&cx.parentNode.querySelector('.arq-sem-mapa-js');if(fixo)fixo.style.display='block'}
  if(typeof DecompressionStream==='undefined'){semMapa();return}
  try{
    var z=bruto+'==='.slice(0,(4-bruto.length%4)%4),bin=atob(z),u=new Uint8Array(bin.length);
    for(var i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);
    new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
      .then(function(t){iniciar(cx,JSON.parse(t))},semMapa);
  }catch(e){semMapa()}
});
function iniciar(cx,d){
  var m=DepsnitchMapa.criar(d),nos=m.d.nos;
  var svg=cx.querySelector('.arq-mapa-svg'),palco=cx.querySelector('.arq-mapa-palco'),ficha=cx.querySelector('.arq-mapa-ficha');
  var estado=cx.querySelector('.arq-mapa-estado'),busca=cx.querySelector('.arq-mapa-busca'),mxEl=cx.querySelector('.arq-mapa-matriz');
  // o endereco da pagina guarda o modo e a selecao (AB#67): #aba-arquitetura/explorar/<assembly>/<namespace>/<tipo>/<metodo>
  var pedido=/^#aba-arquitetura\/(explorar|mapa|buscar)(?:\/(.*))?$/.exec(location.hash||''),focoMx=null;
  var explorar=false,par=null,mtEl=cx.querySelector('.arq-mapa-metricas'),ordemMt={k:null,desc:true};
  // as colunas das metricas da selecao (AB#67): [titulo, posicao em `x` do bloco (-1 = instabilidade, calculada), dica]
  var COLS_T=[['linhas',0,'linhas lógicas'],['métodos',1,'métodos'],['usado por',2,'quantos tipos o usam (Ca)'],['usa',3,'quantos tipos ele usa (Ce)'],
    ['instab.',-1,'instabilidade: usa / (usa + usado por); 0 é estável, 1 é instável'],['dívida',4,'dívida técnica, em minutos']];
  var COLS_M=[['linhas',0,'linhas lógicas'],['complex.',1,'complexidade ciclomática do fonte'],['IL',2,'complexidade ciclomática do IL'],
    ['parâm.',3,'parâmetros'],['aninh.',4,'aninhamento'],['dívida',5,'dívida técnica, em minutos (só de quem passou de um limiar)']];
  var des=null,sel=null,vista=null,termo='',focoDepois=null,ancora=null,comp=m.d.comp||null;
  var caixaMudou=cx.querySelector('.arq-mapa-mudou');
  if(comp){cx.classList.add('comp');
    caixaMudou.checked=!!(comp.tiposNovos||comp.ligacoesNovas||comp.entraramEmCiclo||DepsnitchMapa.marcas(m).some(function(k){return k.l}));
    caixaMudou.addEventListener('change',function(){svg.classList.toggle('mudou',caixaMudou.checked)})}
  var especie={a:'assembly',n:'namespace',t:'tipo',m:'método'},qual={c:'classe',i:'interface',e:'enum',s:'struct',d:'delegate'};
  function oQueE(n){return n.e==='t'?qual[n.k]||'tipo':especie[n.e]}
  function inteiro(v){var n=nos[v];return n.e==='m'?inteiro(n.p)+'.'+n.n:(n.e==='t'&&n.p>=0?nos[n.p].n+'.'+n.n:n.n)}
  function seta(id,cl){return "<marker id='"+id+"' class='mp-seta "+cl+"' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='8' markerHeight='8' markerUnits='userSpaceOnUse' orient='auto'><path d='M0,0 L10,5 L0,10 z'/></marker>"}
  function oQueMudou(n,k){var p=[];
    if(k.v)p.push(n.e==='t'?'tipo novo':k.v+' tipo(s) novo(s)');
    if(k.l)p.push(k.l+' passou(aram) de um limiar ou piorou(aram)'+(n.e==='t'?' (o tipo ou métodos dele)':''));
    if(k.c)p.push(n.e==='n'?'entrou em ciclo':k.c+' namespace(s) entrou(aram) em ciclo');
    return p.join(', ')}
  function debaixo(v,pai){var x=v;while(x>=0){if(x===pai)return true;x=nos[x].p}return false}
  function pintar(){
    des=DepsnitchMapa.desenhar(m);
    // abrir ou fechar um bloco muda o desenho inteiro: o bloco mexido fica onde estava na tela
    if(ancora&&vista&&des.caixas[ancora.v]){vista.x+=des.caixas[ancora.v].x-ancora.x;vista.y+=des.caixas[ancora.v].y-ancora.y}
    ancora=null;
    if(sel!==null&&!des.caixas[sel])sel=DepsnitchMapa.visivelDe(m,sel);
    // o par da matriz so vale enquanto os dois blocos estao fechados na tela
    if(par&&!(des.caixas[par[0]]&&!des.caixas[par[0]].aberto&&des.caixas[par[1]]&&!des.caixas[par[1]].aberto))par=null;
    var usa={},usado={},q=termo.toLowerCase(),partes=[],maior=1;
    des.arestas.forEach(function(a){maior=Math.max(maior,a.peso)});
    if(sel!==null)des.arestas.forEach(function(a){
      var de=debaixo(a.de,sel),para=debaixo(a.para,sel);
      a.sai=de&&!para;a.vem=para&&!de;
      if(a.sai)usa[a.para]=1;if(a.vem)usado[a.de]=1;
    });
    var emCiclo={};des.emCiclo.forEach(function(v){emCiclo[v]=1});
    var ordem=Object.keys(des.caixas).map(Number).sort(function(a,b){return a-b});
    function no(v){
      var marca=comp?DepsnitchMapa.textoDaMarca(m,v):'',k=comp?DepsnitchMapa.marcas(m)[v]:null;
      var c=des.caixas[v],n=nos[v],cl='mp-no mp-'+n.e+(n.k?' mp-k-'+n.k:'')+(n.g?' mp-gerado':'')+(c.aberto?' mp-aberto':'')+(marca?' mp-mudou':'')+(v===sel?' mp-sel':'')+(usa[v]?' mp-usa':'')+(usado[v]?' mp-usado':'')
        +(sel!==null&&v!==sel&&debaixo(v,sel)?' mp-dentro':'')+(q&&n.n.toLowerCase().indexOf(q)>=0?' mp-achou':'')+(par&&(v===par[0]||v===par[1])?' mp-par':'');
      var tem=m.filhos[v].length>0,rot=DepsnitchMapa.rotulo(m,v),x=c.x+8;
      var dica=inteiro(v)+' ('+oQueE(n)+(n.e==='t'||n.e==='m'?'':', '+n.t+' tipo'+(n.t===1?'':'s'))+(n.g?', gerado por ferramenta':'')+')'+(emCiclo[v]?' · está num ciclo':'')+(marca?' · nesta branch: '+oQueMudou(n,k):'');
      var meio=c.y+(c.aberto?17:c.h/2+4);
      var s="<g class='"+cl+"' data-no='"+v+"' tabindex='0' role='button' aria-label='"+esc(dica)+(tem?(c.aberto?'. Aberto.':'. Fechado.'):'')+"'>"
        +"<rect x='"+c.x+"' y='"+c.y+"' width='"+c.w+"' height='"+c.h+"' rx='6'/>";
      if(tem){s+="<text class='mp-abre' data-abre='1' x='"+x+"' y='"+meio+"'>"+(c.aberto?'▾':'▸')+"</text>";x+=14}
      s+="<text x='"+x+"' y='"+meio+"'>"+(emCiclo[v]?'↺ ':'')+esc(rot)+(marca?"<tspan class='mp-marca'>"+esc(marca)+"</tspan>":'')+"</text><title>"+esc(dica)+"</title></g>";
      return s;
    }
    ordem.filter(function(v){return des.caixas[v].aberto}).forEach(function(v){partes.push(no(v))});
    des.arestas.forEach(function(a){
      var dopar=!!(par&&a.de===par[0]&&a.para===par[1]),liga=a.sai||a.vem||dopar,cl='mp-ar'+(a.novas?' mp-nova':'')+(a.ciclo?' mp-ciclo':'')+(a.atalho?' mp-atalho':'')+(liga?' mp-liga':'')+(a.vem?' mp-vem':'')+(dopar?' mp-par':'');
      var marca=a.ciclo?'mp-s-c':(a.sai?'mp-s-u':(a.vem?'mp-s-v':(a.novas?'mp-s-n':'mp-s')));
      var g=1+2.2*Math.log(1+a.peso)/Math.log(1+maior);
      partes.push("<path class='"+cl+"' d='"+a.d+"' stroke-width='"+g.toFixed(1)+"' marker-end='url(#"+marca+")'><title>"
        +esc(inteiro(a.de)+(a.chamadas?' chama ':' usa ')+inteiro(a.para)+': '+(a.chamadas?a.chamadas+' chamada(s) entre métodos':a.peso+' ligação(ões) entre tipos')+(a.novas?(a.novas===a.peso?' · todas novas nesta branch: estes blocos não se ligavam':' · '+a.novas+' nova(s) nesta branch'):'')+(a.ciclo?' · parte de um ciclo':'')+(a.atalho?' · atalho: também chega lá por outro caminho':''))+"</title></path>");
    });
    ordem.filter(function(v){return !des.caixas[v].aberto}).forEach(function(v){partes.push(no(v))});
    svg.innerHTML="<defs>"+seta('mp-s','')+seta('mp-s-c','mp-ciclo')+seta('mp-s-u','mp-usa')+seta('mp-s-v','mp-usado')+seta('mp-s-n','mp-nova')+"</defs>"+partes.join('');
    svg.classList.toggle('foco',sel!==null||!!par);svg.classList.toggle('mudou',!!(comp&&caixaMudou.checked));svg.classList.toggle('busca',!!q);
    if(!vista)ajustar();else aplicar();
    var atalhos=des.arestas.filter(function(a){return a.atalho}).length,abertos=ordem.filter(function(v){return des.caixas[v].aberto}).length;
    estado.textContent=ordem.length+' bloco(s) na tela, '+des.arestas.length+' ligação(ões)'
      +(des.semAtalho?' (ligações demais na tela para separar os atalhos: aparecem todas)':'')
      +(atalhos?' ('+atalhos+' são só atalho e ficam escondidas até selecionar um bloco ou marcar "mostrar atalhos")':'')
      +(abertos?'. '+abertos+' aberto(s).':'.')
      +(m.d.metodosDemais?' O produto tem '+m.d.metodosDemais+' métodos: o mapa para na classe, para a página não ficar pesada demais.':'')
      +(comp?' Nesta branch, em relação ao commit base: '+comp.tiposNovos+' tipo(s) novo(s), '+comp.tiposRemovidos+' removido(s); '
        +comp.ligacoesNovas+' ligação(ões) nova(s) entre tipos, '+comp.ligacoesRemovidas+' removida(s). O que foi removido não tem como aparecer no desenho.':'');
    escreverFicha();escreverMatriz();escreverMetricas();marcarEndereco();
    if(focoMx){var fm=mxEl.querySelector(focoMx);if(fm)fm.focus({preventScroll:true});focoMx=null}
    if(focoDepois!==null){var g=svg.querySelector("[data-no='"+focoDepois+"']");if(g)g.focus({preventScroll:true});focoDepois=null}
  }
  // a celula da matriz escolhida (AB#67): o que forma a ligacao, tipo a tipo (ou metodo a metodo)
  function fichaDoPar(){
    var dt=DepsnitchMapa.detalhe(m,par[0],par[1]),chama=dt.pares.length>0&&nos[dt.pares[0][0]].e==='m';
    var li=dt.pares.map(function(p){return "<li><span>"+esc(inteiro(p[0]))+" → "+esc(inteiro(p[1]))+"</span>"+(p[2]?"<span class='num'>nova nesta branch</span>":"")+"</li>"}).join('');
    ficha.innerHTML="<p class='arq-ficha-tit'><b>"+esc(inteiro(par[0]))+"</b> "+(chama?'chama':'usa')+" <b>"+esc(inteiro(par[1]))+"</b>"
      +" <button type='button' class='acao' data-mapa='soltar-par'>voltar</button></p>"
      +"<p class='arq-ficha-nums'><b>"+dt.total+"</b> "+(chama?'chamada(s) entre métodos':'ligação(ões) entre tipos')
      +(dt.total>dt.pares.length?' · as '+dt.pares.length+' primeiras abaixo':'')+"</p><ul>"+li+"</ul>";
    ficha.hidden=false;
  }
  function escreverMatriz(){
    if(!explorar){mxEl.hidden=true;mxEl.innerHTML='';return}
    var mx=DepsnitchMapa.matriz(m,des,sel),s='';
    if(mx.demais)s="<p class='arq-nota'>São "+mx.demais+" blocos: demais para uma matriz legível. Selecione um bloco no mapa, ou feche alguns, e a matriz mostra só o que importa.</p>";
    else if(mx.nos.length<2)s="<p class='arq-nota'>"+(sel!==null?'Este bloco não usa nem é usado por outro bloco da tela.':'Abra um bloco no mapa para a matriz ter o que comparar.')+"</p>";
    else{
      var cel={},maior=1;mx.celulas.forEach(function(c){cel[c.l+','+c.c]=c;maior=Math.max(maior,c.peso)});
      function marcado(v){return sel!==null&&debaixo(v,sel)?' mx-sel':''}
      s="<div class='arq-rolagem arq-dsm-caixa'><table class='arq-dsm'><thead><tr><th class='arq-canto'></th>";
      mx.nos.forEach(function(v,i){s+="<th class='arq-col"+marcado(v)+"' scope='col' title='"+esc(inteiro(v))+"'>"+(i+1)+"</th>"});
      s+="</tr></thead><tbody>";
      mx.nos.forEach(function(v,l){
        s+="<tr><th scope='row' class='arq-lin"+marcado(v)+"' title='"+esc(inteiro(v))+"'><span class='arq-idx'>"+(l+1)+"</span> <button type='button' data-ir='"+v+"'>"+esc(DepsnitchMapa.rotulo(m,v))+"</button></th>";
        mx.nos.forEach(function(w,c){
          if(l===c){s+="<td class='arq-diag'></td>";return}
          var x=cel[l+','+c];if(!x){s+="<td></td>";return}
          var forca=maior>1?1+Math.min(3,Math.floor(3*Math.log(1+x.peso)/Math.log(1+maior))):2;
          var cl=(x.tras?'arq-tras':'arq-f'+forca)+(x.novas?' mx-nova':'')+(par&&par[0]===x.de&&par[1]===x.para?' mx-par':'');
          var dica=inteiro(x.de)+(x.chamadas?' chama ':' usa ')+inteiro(x.para)+': '+x.peso+(x.chamadas?' chamada(s)':' ligação(ões)')
            +(x.novas?', '+x.novas+' nova(s) nesta branch':'')+(x.tras?' · para trás, parte de um ciclo':'');
          s+="<td class='"+cl+"'><button type='button' data-par='"+x.de+","+x.para+"' title='"+esc(dica)+"' aria-label='"+esc(dica)+"'>"+(x.tras?'↺':'')+x.peso+"</button></td>";
        });
        s+="</tr>";
      });
      s+="</tbody></table></div>";
    }
    mxEl.innerHTML="<p class='arq-ficha-tit'><b>Matriz</b> <span class='arq-selo'>"+(sel!==null?'o selecionado e os vizinhos':'o que está na tela')+"</span></p>"
      +"<p class='arq-nota'>Cada linha <b>usa</b> as colunas marcadas; o número é quantas ligações entre tipos (ou chamadas entre métodos). "
      +"Quem é usado vem antes de quem usa: em camadas, tudo fica abaixo da diagonal.</p>"+s;
    mxEl.hidden=false;
  }
  function medida(v,k){var x=nos[v].x;if(!x)return null;if(k===-1){var ca=x[2],ce=x[3];return ca+ce?ce/(ca+ce):null}return x[k]===undefined?null:x[k]}
  function numero(v,k){var n=medida(v,k);if(n===null)return '—';return k===-1?n.toFixed(2):(Math.round(n*10)/10).toLocaleString('pt-BR')}
  function escreverMetricas(){
    if(!explorar||sel===null){mtEl.hidden=true;mtEl.innerHTML='';return}
    var n=nos[sel],linhas=[],metodos=false,dono=sel,i;
    if(n.e==='t'||n.e==='m'){
      dono=n.e==='m'?n.p:sel;
      m.filhos[dono].forEach(function(v){if(nos[v].e==='m')linhas.push(v)});
      metodos=linhas.length>0;if(!metodos)linhas=[dono];
    }else for(i=0;i<nos.length;i++)if(nos[i].e==='t'&&debaixo(i,sel))linhas.push(i);
    var cols=metodos?COLS_M:COLS_T,k=ordemMt.k===null||ordemMt.k>=cols.length?cols.length-1:ordemMt.k,pos=cols[k][1];
    linhas.sort(function(a,b){var x=medida(a,pos),y=medida(b,pos);x=x===null?-1:x;y=y===null?-1:y;
      return (ordemMt.desc?y-x:x-y)||(medida(b,0)||0)-(medida(a,0)||0)||(nos[a].n<nos[b].n?-1:1)});
    var total=linhas.length,mostra=linhas.slice(0,300),semX=mostra.some(function(v){return !nos[v].x}),comCamada=!metodos&&!!m.d.camadas;
    var s="<div class='arq-rolagem arq-mt-caixa'><table class='arq-mt'><thead><tr><th>"+(metodos?'método':'tipo')+"</th>";
    cols.forEach(function(c,j){s+="<th class='num'><button type='button' data-ordem='"+j+"' title='"+esc(c[2])+" · clique para ordenar'"
      +(j===k?" aria-sort='"+(ordemMt.desc?'descending':'ascending')+"'":"")+">"+c[0]+(j===k?(ordemMt.desc?' ▾':' ▴'):'')+"</button></th>"});
    if(comCamada)s+="<th>camada</th>";
    s+="</tr></thead><tbody>";
    mostra.forEach(function(v){
      // dentro do namespace selecionado o nome vai curto; selecionado o assembly, com o fim do namespace na frente
      var nn=nos[v],ns=nn.e==='t'&&nn.p>=0&&nn.p!==sel&&nn.p!==dono?nos[nn.p].n:'',nome=(ns?ns.split('.').pop()+'.':'')+nn.n;
      s+="<tr"+(v===sel?" class='mt-sel'":"")+"><th scope='row'><button type='button' data-ir-abre='"+v+"' title='"+esc(inteiro(v))+"'>"+esc(nome)+"</button>"
        +"</th>";
      cols.forEach(function(c){s+="<td class='num'>"+numero(v,c[1])+"</td>"});
      if(comCamada)s+="<td>"+(nn.y!==undefined?esc(m.d.camadas[nn.y]):'—')+"</td>";
      s+="</tr>";
    });
    s+="</tbody></table></div>";
    mtEl.innerHTML="<p class='arq-ficha-tit'><b>Métricas</b> <span class='arq-selo'>"+(metodos?'os métodos de '+esc(inteiro(dono)):(n.e==='t'?esc(inteiro(dono)):'os tipos de '+esc(inteiro(sel))))+"</span>"
      +(n.p>=0?" <button type='button' class='acao' data-mapa='subir'>subir</button>":"")+"</p>"
      +"<p class='arq-nota'>"+total+" "+(metodos?'método(s)':'tipo(s)')+(total>mostra.length?', os '+mostra.length+' primeiros na ordem escolhida':'')
      +". Clique no nome para ir até ele no mapa; no título da coluna, para ordenar.</p>"+s
      +(semX?"<p class='arq-nota'>A corrida foi gravada antes das métricas por método (11/12/2026): rode de novo para ver os números.</p>":"");
    mtEl.hidden=false;
  }
  // a busca no codigo (AB#68): um formulario que escreve a busca como texto; o texto vai no endereco da pagina
  var cnEl=cx.querySelector('.arq-consulta'),buscando=false,consulta=null,achados=[],ordemCn={k:null,desc:true},erroCn='';
  var NOMES_OP={'>':'>','>=':'≥','<':'<','<=':'≤','=':'=','!=':'≠'};
  function opcoes(lista,atual){return lista.map(function(x){return "<option value='"+esc(x[0])+"'"+(x[0]===atual?' selected':'')+">"+esc(x[1])+"</option>"}).join('')}
  function linhaDeCondicao(o,q){
    return "<span class='cn-cond'><select class='cn-campo' aria-label='campo'>"+opcoes(DepsnitchMapa.CAMPOS[o].map(function(f){return [f[0],f[0]]}),q&&q[0])+"</select>"
      +"<select class='cn-op' aria-label='comparação'>"+opcoes(DepsnitchMapa.OPS.map(function(x){return [x,NOMES_OP[x]]}),q?q[1]:'>')+"</select>"
      +"<input class='cn-valor' type='number' step='any' aria-label='valor' value='"+(q?q[2]:'')+"'>"
      +"<button type='button' class='acao' data-cn='tirar' aria-label='tirar esta condição'>×</button></span>";
  }
  function montarConsulta(c){
    var asms=[],ns=[];nos.forEach(function(n){if(n.e==='a')asms.push(n.n);if(n.e==='n'&&n.n&&ns.indexOf(n.n)<0)ns.push(n.n)});ns.sort();
    c=c||{o:'m',cond:[['parâmetros','>',5]]};
    cnEl.innerHTML="<div class='cn-linha'><label>buscar <select class='cn-o'>"+opcoes([['m','métodos'],['t','tipos'],['n','namespaces']],c.o)+"</select></label>"
      +"<label>no namespace <input class='cn-ns' list='cn-ns-lista' value='"+esc(c.ns||'')+"' placeholder='todos (vale com os de dentro)'></label>"
      +"<datalist id='cn-ns-lista'>"+ns.map(function(x){return "<option value='"+esc(x)+"'>"}).join('')+"</datalist>"
      +"<label>assembly <select class='cn-asm'>"+opcoes([['','todos']].concat(asms.map(function(a){return [a,a]})),c.asm||'')+"</select></label>"
      +(m.d.camadas?"<label class='cn-camada-r'>camada <select class='cn-camada'>"+opcoes([['','todas']].concat(m.d.camadas.map(function(a){return [a,a]})),c.camada||'')+"</select></label>":"")
      +"</div><div class='cn-conds'>"+(c.cond||[]).map(function(q){return linhaDeCondicao(c.o,q)}).join('')+"</div>"
      +"<div class='cn-linha'><button type='button' class='acao' data-cn='mais'>+ condição</button><button type='button' class='acao' data-cn='buscar'>buscar</button></div>"
      +"<div class='cn-res' aria-live='polite'></div>";
    ajustarCamada();
  }
  function ajustarCamada(){var r=cnEl.querySelector('.cn-camada-r');if(r)r.hidden=cnEl.querySelector('.cn-o').value==='n'}
  function lerFormulario(){
    var o=cnEl.querySelector('.cn-o').value,c={o:o,cond:[]},cam=cnEl.querySelector('.cn-camada');
    [].forEach.call(cnEl.querySelectorAll('.cn-cond'),function(s){var v=s.querySelector('.cn-valor').value.replace(',','.');if(v==='')return;
      c.cond.push([s.querySelector('.cn-campo').value,s.querySelector('.cn-op').value,parseFloat(v)])});
    var ns=cnEl.querySelector('.cn-ns').value.trim(),asm=cnEl.querySelector('.cn-asm').value;
    if(ns)c.ns=ns;if(asm)c.asm=asm;if(cam&&cam.value&&o!=='n')c.camada=cam.value;
    return c;
  }
  function rodarConsulta(c){
    consulta=c;erroCn='';
    try{achados=DepsnitchMapa.buscar(m,c)}catch(e){achados=[];erroCn=e.message}
    escreverResultado();marcarEndereco();
  }
  function ondeEsta(v){var n=nos[v];return n.e==='m'?inteiro(n.p):(nos[n.p].n||'(namespace global)')}
  function escreverResultado(){
    var r=cnEl.querySelector('.cn-res');if(!consulta){r.innerHTML='';return}
    if(erroCn){r.innerHTML="<p class='arq-nota'>"+esc(erroCn)+"</p>";return}
    var campos=DepsnitchMapa.CAMPOS[consulta.o],k=ordemCn.k,lista=achados.slice();
    if(k!==null&&k<campos.length)lista.sort(function(a,b){var x=DepsnitchMapa.valor(m,a,campos[k][1]),y=DepsnitchMapa.valor(m,b,campos[k][1]);
      x=x===null?-Infinity:x;y=y===null?-Infinity:y;return (ordemCn.desc?y-x:x-y)||a-b});
    var mostra=lista.slice(0,500);
    var s="<p class='cn-texto'><b>"+achados.length+"</b> "+(achados.length===1?'resultado':'resultados')+" · <code>"+esc(DepsnitchMapa.textoDaBusca(consulta))+"</code> "
      +"<button type='button' class='acao' data-cn='csv'>baixar CSV</button>"+(lista.length>mostra.length?" <span class='arq-nota'>os "+mostra.length+" primeiros abaixo; o CSV leva todos</span>":"")+"</p>";
    if(mostra.length){
      s+="<div class='arq-rolagem cn-caixa'><table class='arq-mt'><thead><tr><th>"+{m:'método',t:'tipo',n:'namespace'}[consulta.o]+"</th><th>onde</th>";
      campos.forEach(function(f,j){s+="<th class='num'><button type='button' data-ordem-cn='"+j+"'"+(j===k?" aria-sort='"+(ordemCn.desc?'descending':'ascending')+"'":"")+">"
        +esc(f[0])+(j===k?(ordemCn.desc?' ▾':' ▴'):'')+"</button></th>"});
      s+="</tr></thead><tbody>";
      mostra.forEach(function(v){
        s+="<tr><th scope='row'><button type='button' data-ir-abre='"+v+"' title='"+esc(inteiro(v))+"'>"+esc(nos[v].n||'(namespace global)')+"</button></th><td>"+esc(ondeEsta(v))+"</td>";
        campos.forEach(function(f){var x=DepsnitchMapa.valor(m,v,f[1]);s+="<td class='num'>"+(x===null?'—':(Math.round(x*100)/100).toLocaleString('pt-BR'))+"</td>"});
        s+="</tr>";
      });
      s+="</tbody></table></div>";
    }
    r.innerHTML=s;
  }
  // CSV para planilha em portugues: ponto e virgula entre colunas, virgula decimal, e a marca de UTF-8 na frente
  function baixarCsv(){
    var campos=DepsnitchMapa.CAMPOS[consulta.o],q=function(t){t=String(t);return /[";\r\n]/.test(t)?'"'+t.replace(/"/g,'""')+'"':t};
    var l=[['nome','onde'].concat(campos.map(function(f){return f[0]})).map(q).join(';')];
    achados.forEach(function(v){l.push([inteiro(v),ondeEsta(v)].concat(campos.map(function(f){var x=DepsnitchMapa.valor(m,v,f[1]);return x===null?'':String(x).replace('.',',')})).map(q).join(';'))});
    var a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['﻿'+l.join('\r\n')],{type:'text/csv;charset=utf-8'}));a.download='busca-no-codigo.csv';
    document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove()},0);
  }
  function abrirBusca(aberto){
    buscando=aberto;cnEl.hidden=!aberto;cx.querySelector("[data-mapa='buscar']").setAttribute('aria-pressed',String(aberto));
    if(aberto&&!cnEl.innerHTML)montarConsulta(null);marcarEndereco();
  }
  cnEl.addEventListener('change',function(ev){
    if(!ev.target.classList.contains('cn-o'))return;var o=ev.target.value;
    [].forEach.call(cnEl.querySelectorAll('.cn-cond'),function(s){s.outerHTML=linhaDeCondicao(o,null)});ajustarCamada();
  });
  cnEl.addEventListener('keydown',function(ev){if(ev.key==='Enter'&&ev.target.tagName==='INPUT'){ev.preventDefault();ordemCn={k:null,desc:true};rodarConsulta(lerFormulario())}});
  cnEl.addEventListener('click',function(ev){
    var b=ev.target.closest('[data-cn]'),o=ev.target.closest('[data-ordem-cn]'),ia=ev.target.closest('[data-ir-abre]');
    if(ia){ev.stopPropagation();irPara(+ia.getAttribute('data-ir-abre'));palco.scrollIntoView({block:'nearest'});return}
    if(o){var j=+o.getAttribute('data-ordem-cn');ordemCn.desc=ordemCn.k===j?!ordemCn.desc:true;ordemCn.k=j;escreverResultado();return}
    if(!b)return;var a=b.getAttribute('data-cn');
    if(a==='mais')cnEl.querySelector('.cn-conds').insertAdjacentHTML('beforeend',linhaDeCondicao(cnEl.querySelector('.cn-o').value,null));
    else if(a==='tirar')b.parentNode.remove();
    else if(a==='buscar'){ordemCn={k:null,desc:true};rodarConsulta(lerFormulario())}
    else if(a==='csv')baixarCsv();
  });
  function marcarEndereco(){
    var h=location.hash||'';if(h.indexOf('#aba-arquitetura')!==0)return;
    var s=buscando&&consulta?'#aba-arquitetura/buscar/'+encodeURIComponent(DepsnitchMapa.textoDaBusca(consulta)):'#aba-arquitetura'+(explorar||sel!==null?'/'+(explorar?'explorar':'mapa')+(sel!==null?'/'+DepsnitchMapa.endereco(m,sel):''):'');
    if(s!==h)try{history.replaceState(null,'',s)}catch(e){}
  }
  function centrar(v){var c=des.caixas[v],r=palco.getBoundingClientRect();if(c&&vista){vista.x=c.x+c.w/2-r.width/2/vista.z;vista.y=c.y+c.h/2-r.height/2/vista.z;aplicar()}}
  // leva ate um bloco que pode estar escondido: abre o caminho, seleciona e centra o desenho nele
  function irPara(v){
    var x=nos[v].p;while(x>=0){m.aberto[x]=true;x=nos[x].p}
    sel=v;par=null;focoDepois=null;pintar();centrar(v);
  }
  function escreverFicha(){
    if(par){fichaDoPar();return}
    if(sel===null){ficha.hidden=true;ficha.innerHTML='';return}
    var n=nos[sel],usa=[],usado=[];
    des.arestas.forEach(function(a){if(a.sai)usa.push(a);if(a.vem)usado.push(a)});
    function soma(lista,chave){var por={},nov={};lista.forEach(function(a){por[a[chave]]=(por[a[chave]]||0)+a.peso;nov[a[chave]]=(nov[a[chave]]||0)+a.novas});
      return Object.keys(por).map(Number).sort(function(a,b){return por[b]-por[a]||(nos[a].n<nos[b].n?-1:1)}).map(function(v){
        return "<li><button type='button' data-ir='"+v+"'>"+esc(inteiro(v))+"</button><span class='num'>"+por[v]+" ligação(ões)"+(nov[v]?", "+nov[v]+" nova(s)":"")+"</span></li>"}).join('')||"<li class='vazio'>ninguém</li>"}
    var u=soma(usa,'para'),p=soma(usado,'de');
    ficha.innerHTML="<p class='arq-ficha-tit'><b>"+esc(inteiro(sel))+"</b> <span class='arq-selo'>"+oQueE(n)+"</span>"
      +(n.e==='n'?" <span class='arq-selo'>em "+esc(nos[n.p].n)+"</span>":"")+(n.e==='t'?" <span class='arq-selo'>em "+esc(nos[nos[n.p].p].n)+"</span>":"")+(n.e==='m'?" <span class='arq-selo'>em "+esc(inteiro(n.p))+"</span>":"")+(n.g?" <span class='arq-selo'>gerado por ferramenta</span>":"")
      +(n.e==='a'?" <button type='button' class='acao' data-arq-projeto='"+esc(n.n)+"'>ver só este projeto</button>":"")
      +" <button type='button' class='acao' data-mapa='soltar'>soltar</button></p>"
      +(n.e==='t'||n.e==='m'?"":"<p class='arq-ficha-nums'><b>"+n.t+"</b> tipo"+(n.t===1?'':'s')+(n.e==='a'?" · <b>"+m.filhos[sel].length+"</b> namespace(s)":"")+"</p>")
      +(comp&&DepsnitchMapa.textoDaMarca(m,sel)?"<p class='arq-ficha-nums'><b>Nesta branch:</b> "+esc(oQueMudou(n,DepsnitchMapa.marcas(m)[sel]))+".</p>":"")
      +"<div class='arq-ficha-cols'><div><h4>Usa ("+(u.split('<li>').length-1)+")</h4><ul>"+u+"</ul></div>"
      +"<div><h4>É usado por ("+(p.split('<li>').length-1)+")</h4><ul>"+p+"</ul></div></div>";
    ficha.hidden=false;
  }
  // vista: o retangulo do desenho que cabe no palco (x, y do canto e escala)
  function aplicar(){
    var r=palco.getBoundingClientRect(),w=Math.max(r.width,50),h=Math.max(r.height,50);
    svg.setAttribute('viewBox',[vista.x,vista.y,w/vista.z,h/vista.z].join(' '));
  }
  function ajustar(){
    var r=palco.getBoundingClientRect(),w=Math.max(r.width,50),h=Math.max(r.height,50);
    var z=Math.min(w/des.w,h/des.h,1.4);
    vista={z:z,x:-(w/z-des.w)/2,y:-(h/z-des.h)/2};aplicar();
  }
  function zoom(fator,px,py){
    var r=palco.getBoundingClientRect();
    if(px===undefined){px=r.width/2;py=r.height/2}
    var z=Math.min(4,Math.max(.05,vista.z*fator)),mx=vista.x+px/vista.z,my=vista.y+py/vista.z;
    vista={z:z,x:mx-px/z,y:my-py/z};aplicar();
  }
  function alternar(v){if(!m.filhos[v].length)return;var c=des&&des.caixas[v];ancora=c?{v:v,x:c.x,y:c.y}:null;m.aberto[v]=!m.aberto[v];focoDepois=v;pintar()}
  function selecionar(v){sel=sel===v?null:v;par=null;focoDepois=v;pintar()}
  // clique e arrasto: so e clique se o ponteiro quase nao andou
  var ap=null;
  svg.addEventListener('pointerdown',function(ev){if(ev.button!==0)return;ap={x:ev.clientX,y:ev.clientY,vx:vista.x,vy:vista.y,andou:false,alvo:ev.target}});
  window.addEventListener('pointermove',function(ev){
    if(!ap)return;var dx=ev.clientX-ap.x,dy=ev.clientY-ap.y;
    if(!ap.andou&&Math.abs(dx)+Math.abs(dy)<5)return;
    ap.andou=true;svg.classList.add('arrastando');vista.x=ap.vx-dx/vista.z;vista.y=ap.vy-dy/vista.z;aplicar();
  });
  window.addEventListener('pointerup',function(){
    if(!ap)return;var a=ap;ap=null;svg.classList.remove('arrastando');
    if(a.andou)return;
    var g=a.alvo.closest?a.alvo.closest('.mp-no'):null;
    if(!g){if(sel!==null||par){sel=null;par=null;pintar()}return}
    var v=+g.getAttribute('data-no');
    if(a.alvo.getAttribute('data-abre'))alternar(v);else selecionar(v);
  });
  svg.addEventListener('dblclick',function(ev){var g=ev.target.closest('.mp-no');if(g){ev.preventDefault();var v=+g.getAttribute('data-no');sel=v;alternar(v)}});
  svg.addEventListener('keydown',function(ev){
    var g=ev.target.closest('.mp-no');if(!g)return;var v=+g.getAttribute('data-no');
    if(ev.key==='Enter'){ev.preventDefault();selecionar(v)}
    else if(ev.key===' '){ev.preventDefault();alternar(v)}
    else if(ev.key==='Escape'&&(sel!==null||par)){if(par)par=null;else sel=null;focoDepois=v;pintar()}
  });
  palco.addEventListener('wheel',function(ev){
    if(!ev.ctrlKey&&document.fullscreenElement!==cx)return;
    ev.preventDefault();var r=palco.getBoundingClientRect();
    zoom(ev.deltaY<0?1.15:1/1.15,ev.clientX-r.left,ev.clientY-r.top);
  },{passive:false});
  cx.addEventListener('click',function(ev){
    var b=ev.target.closest('[data-mapa]'),ir=ev.target.closest('[data-ir]'),pr=ev.target.closest('[data-par]');
    if(pr){var q=pr.getAttribute('data-par').split(',');par=[+q[0],+q[1]];focoMx="[data-par='"+q[0]+","+q[1]+"']";pintar();return}
    var oa=ev.target.closest('[data-ordem]');
    if(oa){var j=+oa.getAttribute('data-ordem');ordemMt.desc=ordemMt.k===j?!ordemMt.desc:true;ordemMt.k=j;escreverMetricas();return}
    var ia=ev.target.closest('[data-ir-abre]');
    if(ia){irPara(+ia.getAttribute('data-ir-abre'));return}
    if(ir){var v=+ir.getAttribute('data-ir');sel=v;par=null;if(mxEl.contains(ir))focoMx="[data-ir='"+v+"']";else focoDepois=v;pintar();return}
    if(!b)return;var o=b.getAttribute('data-mapa');
    if(o==='abrir'){nos.forEach(function(n,i){if(n.e==='a')m.aberto[i]=true});vista=null;pintar()}
    else if(o==='fechar'){m.aberto={};vista=null;pintar()}
    else if(o==='mais')zoom(1.25);else if(o==='menos')zoom(.8);
    else if(o==='ajustar')ajustar();
    else if(o==='soltar'){sel=null;par=null;pintar()}
    else if(o==='soltar-par'){par=null;pintar()}
    else if(o==='subir'&&sel!==null&&nos[sel].p>=0){sel=nos[sel].p;par=null;pintar()}
    else if(o==='buscar')abrirBusca(!buscando);
    else if(o==='explorar'){explorar=!explorar;cx.classList.toggle('explorar',explorar);b.setAttribute('aria-pressed',String(explorar));vista=null;pintar()}
    else if(o==='cheia'){if(document.fullscreenElement)document.exitFullscreen();else if(cx.requestFullscreen)cx.requestFullscreen()}
  });
  document.addEventListener('fullscreenchange',function(){if(des)ajustar()});
  cx.querySelector('.arq-mapa-atalhos').addEventListener('change',function(ev){svg.classList.toggle('atalhos',ev.target.checked)});
  var espera=null;
  busca.addEventListener('input',function(){
    clearTimeout(espera);espera=setTimeout(function(){
      termo=busca.value.trim();var q=termo.toLowerCase(),achou=[];
      if(q)nos.forEach(function(n,i){if(n.n.toLowerCase().indexOf(q)>=0)achou.push(i)});
      // abre o caminho ate o que foi achado, se nao for coisa demais
      if(achou.length&&achou.length<=25)achou.forEach(function(i){var x=nos[i].p;while(x>=0){if(!m.aberto[x]){m.aberto[x]=true;vista=null}x=nos[x].p}});
      pintar();
      if(q)estado.textContent=achou.length+' bloco(s) com "'+termo+'" no nome. '+estado.textContent;
    },180);
  });
  // o mapa mora numa aba que pode estar escondida: so da para medir o palco quando ele aparece
  var pronto=false;
  // no teclado, as setas andam pela matriz: de celula em celula com numero, e na coluna dos nomes
  mxEl.addEventListener('keydown',function(ev){
    var b=ev.target.closest('button');if(!b||!b.closest('tbody'))return;
    if(ev.key==='Escape'&&(par||sel!==null)){ev.preventDefault();var era=b.getAttribute('data-par');if(par)par=null;else sel=null;if(era&&sel!==null)focoMx="[data-par='"+era+"']";pintar();return}
    var passo={ArrowRight:[0,1],ArrowLeft:[0,-1],ArrowDown:[1,0],ArrowUp:[-1,0]}[ev.key];if(!passo)return;
    ev.preventDefault();
    var linhas=[].slice.call(mxEl.querySelectorAll('tbody tr')),cel=b.closest('td,th'),l=linhas.indexOf(cel.parentNode),c=[].indexOf.call(cel.parentNode.children,cel);
    for(;;){l+=passo[0];c+=passo[1];if(l<0||l>=linhas.length||c<0||c>=linhas[l].children.length)return;
      var alvo=linhas[l].children[c].querySelector('button');if(alvo){alvo.focus();return}}
  });
  function ligar(){
    if(pronto||!palco.getBoundingClientRect().width)return;pronto=true;
    if(pedido&&pedido[1]==='buscar'){
      var c=null,erro='';try{c=DepsnitchMapa.lerBusca(decodeURIComponent(pedido[2]||''))}catch(e){erro=e.message}
      abrirBusca(true);montarConsulta(c);
      if(c)rodarConsulta(c);else cnEl.querySelector('.cn-res').innerHTML="<p class='arq-nota'>A busca do endereço não deu para ler: "+esc(erro)+"</p>";
    }else if(pedido){
      explorar=pedido[1]==='explorar';cx.classList.toggle('explorar',explorar);
      cx.querySelector("[data-mapa='explorar']").setAttribute('aria-pressed',String(explorar));
      var v=pedido[2]?DepsnitchMapa.noDoEndereco(m,pedido[2].split('/')):-1;
      if(v>=0){var x=nos[v].p;while(x>=0){m.aberto[x]=true;x=nos[x].p}sel=v}
    }
    pintar();
    if(pedido){if(sel!==null)centrar(sel);cx.scrollIntoView({block:'start'});pedido=null}
  }
  ligar();
  if(!pronto&&window.IntersectionObserver)new IntersectionObserver(function(){ligar()}).observe(palco);
  window.addEventListener('resize',function(){if(pronto)aplicar()});
}
})();
"""

JS = NUCLEO_JS + PAGINA_JS
