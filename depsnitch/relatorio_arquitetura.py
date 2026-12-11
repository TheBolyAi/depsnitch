"""A aba Arquitetura do relatorio: do documento de arquitetura (`depsnitch.arquitetura.analise`) para HTML.

Tres desenhos, cada um com a mesma informacao em tabela logo abaixo (docs/v1/06-o-que-sai.md):

- abstracao por instabilidade: onde cada pacote esta em relacao ao equilibrio;
- matriz de dependencia: quem usa quem, com o que foge das camadas em destaque;
- grafo de dependencia: as camadas, de quem usa (a esquerda) para quem e usado (a direita).

Tudo aqui e funcao pura: recebe o documento, devolve texto. Nada de recurso externo (ADR-0014): os desenhos
sao SVG embutido e as cores vem das variaveis de tema do relatorio, entao acompanham claro e escuro.

Cor: uma cor so para os dados (`--primaria`), mais clara ou mais forte conforme a quantidade. Vermelho e
laranja ficam reservados para o que pede atencao, e nunca vao sozinhos: sempre com um rotulo ou um simbolo.
"""
from __future__ import annotations

import html
import math
import re

from . import gates, relatorio_calor, relatorio_mapa
from .arquitetura import divida, grafo, metricas

LIMITE_DO_GRAFO = 30      # acima disto o grafo de namespaces vira novelo; a matriz e a vista que escala
ROTULOS_NO_GRAFICO = 6    # no maximo quantos pontos recebem nome escrito ao lado


def _e(v) -> str:
    return html.escape(str(v), quote=True) if v is not None else ""


def _n(v, casas: int = 2) -> str:
    """Numero para tabela: virgula decimal, e travessao para "nao se aplica" (None nunca vira zero)."""
    if v is None:
        return "—"
    return f"{v:.{casas}f}".replace(".", ",") if isinstance(v, float) else str(v)


def _lim(v) -> str:
    """Limiar escrito em frase: so as casas que ele tem (0,7 e nao 0,70; 15 e nao 15,00)."""
    return f"{v:g}".replace(".", ",")


def _nome_de_lista(nome: str) -> str:
    """Nome de tipo ou de metodo para uma lista estreita: so o fim, que e o que identifica.

    "Loja.Infra.Dados.LojaContext.OnModelCreating(Microsoft.EntityFrameworkCore.ModelBuilder)" vira
    "LojaContext.OnModelCreating(…)". O nome inteiro continua no `title`, para o passar do mouse.
    """
    # "Program (AnalyzerService)": o assembly entre parenteses desempata tipo de nome repetido, e nao e parametro.
    # O parentese dos parametros de um metodo vem colado no nome; o do assembly vem depois de um espaco.
    sem_assembly = re.sub(r" \([^()]*\)", "", nome)
    assembly = nome[len(sem_assembly):] if nome.startswith(sem_assembly) else ""
    antes, abre, _ = sem_assembly.partition("(")
    partes = antes.split(".")
    # construtor: o nome do metodo e ".ctor", e o split deixa um pedaco vazio antes dele
    if len(partes) >= 3 and partes[-2] == "" and partes[-1] in ("ctor", "cctor"):
        return f"{partes[-3]}, construtor" + (" estático" if partes[-1] == "cctor" else "")
    parametros = "" if not abre else ("()" if sem_assembly.endswith("()") else "(…)")
    return ".".join(partes[-2:]) + parametros + assembly


def _curto(nome: str, limite: int = 34) -> str:
    """Nome longo de namespace cortado pelo comeco: o fim e a parte que distingue um do outro."""
    return nome if len(nome) <= limite else "…" + nome[-(limite - 1):]


_ZONA = {"dor": ("erro", "zona da dor"), "inutilidade": ("aviso", "zona da inutilidade"), "equilibrio": ("", "equilíbrio"), "": ("", "—")}


# ------------------------------------------------------------------ abstracao por instabilidade
def grafico_abstracao_instabilidade(pacotes: list[dict], titulo: str, limiar: float = metricas.LIMIAR_DISTANCIA) -> str:
    """Um ponto por pacote: instabilidade (no produto) na horizontal, abstracao na vertical."""
    lado, margem = 300, 44
    def x(i): return margem + i * lado
    def y(a): return margem + (1 - a) * lado

    pontos = [p for p in pacotes if p["instabilidadeNoProduto"] is not None and p["abstracao"] is not None]
    fora = len(pacotes) - len(pontos)
    def raio_de(p): return max(5, min(16, 3 + math.sqrt(p["tipos"])))

    # Nome escrito so para poucos pontos: primeiro os mais longe do equilibrio, depois os maiores. Um nome so
    # entra se a caixa dele nao bater na de outro ja escrito; o resto fica no passar do mouse e na tabela.
    caixas: dict[str, tuple[float, float, float, float, bool]] = {}
    for p in sorted(pontos, key=lambda p: (p["zonaNoProduto"] == "equilibrio", -(p["distanciaNoProduto"] or 0), -p["tipos"])):
        if len(caixas) >= ROTULOS_NO_GRAFICO:
            break
        i, a, raio = p["instabilidadeNoProduto"], p["abstracao"], raio_de(p)
        a_direita = i < 0.6
        largura_txt = 6.2 * len(_curto(p["nome"], 28))
        x0 = x(i) + raio + 4 if a_direita else x(i) - raio - 4 - largura_txt
        caixa = (x0, y(a) - 8, x0 + largura_txt, y(a) + 6, a_direita)
        livre_de_rotulo = all(caixa[2] < c[0] or caixa[0] > c[2] or caixa[3] < c[1] or caixa[1] > c[3] for c in caixas.values())
        # nem por cima de outro ponto: o nome esconderia a marca, ou a marca cortaria o nome
        livre_de_ponto = all(
            q is p or caixa[2] < x(q["instabilidadeNoProduto"]) - raio_de(q) or caixa[0] > x(q["instabilidadeNoProduto"]) + raio_de(q)
            or caixa[3] < y(q["abstracao"]) - raio_de(q) or caixa[1] > y(q["abstracao"]) + raio_de(q) for q in pontos)
        if livre_de_rotulo and livre_de_ponto:
            caixas[p["nome"]] = caixa
    com_nome = set(caixas)
    marcas = []
    for p in sorted(pontos, key=lambda p: -p["tipos"]):          # os grandes primeiro, para nao cobrirem os pequenos
        i, a = p["instabilidadeNoProduto"], p["abstracao"]
        classe, rotulo_zona = _ZONA[p["zonaNoProduto"]]
        raio = raio_de(p)
        dica = (f"{p['nome']}: {p['tipos']} tipos, instabilidade {_n(i)}, abstração {_n(a)}, "
                f"distância {_n(p['distanciaNoProduto'])} ({rotulo_zona})")
        marcas.append(f"<circle class='arq-ponto {('arq-' + classe) if classe else ''}' cx='{x(i):.1f}' cy='{y(a):.1f}' r='{raio:.1f}'>"
                      f"<title>{_e(dica)}</title></circle>")
        if p["nome"] in com_nome:
            a_direita = i < 0.6
            marcas.append(f"<text class='arq-rot' x='{x(i) + (raio + 4 if a_direita else -raio - 4):.1f}' y='{y(a) + 4:.1f}' "
                          f"text-anchor='{'start' if a_direita else 'end'}'>{_e(_curto(p['nome'], 28))}</text>")

    d = limiar
    svg = (
        f"<svg class='arq-svg' viewBox='0 0 {lado + 2 * margem} {lado + 2 * margem}' role='img' "
        f"aria-label='{_e(titulo)}: abstração por instabilidade. Os mesmos números estão na tabela abaixo.'>"
        # as duas zonas: triangulos nos cantos, alem do limiar de distancia
        f"<polygon class='arq-zona arq-erro' points='{x(0)},{y(0)} {x(1 - d)},{y(0)} {x(0)},{y(1 - d)}'/>"
        f"<polygon class='arq-zona arq-aviso' points='{x(1)},{y(1)} {x(d)},{y(1)} {x(1)},{y(d)}'/>"
        f"<rect class='arq-quadro' x='{x(0)}' y='{y(1)}' width='{lado}' height='{lado}'/>"
        f"<line class='arq-principal' x1='{x(0)}' y1='{y(1)}' x2='{x(1)}' y2='{y(0)}'/>"
        f"<text class='arq-zona-rot' x='{x(0) + 6}' y='{y(1 - d) + 2:.0f}' text-anchor='start' dy='-6'>zona da dor</text>"
        f"<text class='arq-zona-rot' x='{x(1) - 6}' y='{y(d) + 14:.0f}' text-anchor='end'>zona da inutilidade</text>"
        + "".join(f"<text class='arq-eixo' x='{x(v):.0f}' y='{y(0) + 16}' text-anchor='middle'>{_n(float(v), 1)}</text>"
                  f"<text class='arq-eixo' x='{x(0) - 8}' y='{y(v) + 4:.0f}' text-anchor='end'>{_n(float(v), 1)}</text>" for v in (0, 0.5, 1))
        + f"<text class='arq-eixo-nome' x='{x(0.5)}' y='{y(0) + 34}' text-anchor='middle'>instabilidade no produto →</text>"
        f"<text class='arq-eixo-nome' transform='translate({x(0) - 36},{y(0.5)}) rotate(-90)' text-anchor='middle'>abstração →</text>"
        + "".join(marcas) + "</svg>")
    nota = (f"<p class='arq-nota'>{fora} sem ponto: nada no produto usa nem é usado por ele(s), então não há instabilidade a medir.</p>"
            if fora else "")
    return f"<figure class='arq-fig'><figcaption>{_e(titulo)}</figcaption>{svg}{nota}</figure>"


def tabela_de_pacotes(pacotes: list[dict], rotulo: str, limiar: float = metricas.LIMIAR_DISTANCIA) -> str:
    linhas = []
    for p in sorted(pacotes, key=lambda p: (-(p["distanciaNoProduto"] or -1), p["nome"])):
        classe, zona = _ZONA[p["zonaNoProduto"]]
        selo = f"<span class='arq-selo arq-{classe}'>{_e(zona)}</span>" if classe else _e(zona)
        linhas.append(
            f"<tr><td class='arq-nome' title='{_e(p['nome'])}'>{_e(p['nome'])}</td><td class='num'>{p['tipos']}</td>"
            f"<td class='num'>{p['ca']}</td><td class='num'>{p['ceNoProduto']}</td>"
            f"<td class='num'>{_n(p['instabilidadeNoProduto'])}</td><td class='num'>{_n(p['abstracao'])}</td>"
            f"<td class='num'>{_n(p['distanciaNoProduto'])}</td><td>{selo}</td>"
            f"<td class='num'>{_n(p.get('nivel'))}</td></tr>")
    return (f"<details class='arq-det'><summary>Tabela: {len(pacotes)} {_e(rotulo)}</summary><div class='arq-rolagem'><table class='arq-tab'>"
            "<thead><tr><th>nome</th><th class='num' title='quantos tipos tem'>tipos</th>"
            "<th class='num' title='tipos de fora que dependem dele'>Ca</th>"
            "<th class='num' title='tipos do produto, de fora dele, que ele usa'>Ce</th>"
            "<th class='num' title='Ce / (Ca + Ce): 0 estável, 1 instável'>instab.</th>"
            "<th class='num' title='interfaces e classes abstratas sobre o total de tipos'>abstr.</th>"
            f"<th class='num' title='distância do equilíbrio; acima de {_lim(limiar)} merece olhar'>dist.</th><th>zona</th>"
            "<th class='num' title='camada; vazio quando está num ciclo ou depende de um'>nível</th></tr></thead>"
            f"<tbody>{''.join(linhas)}</tbody></table></div></details>")


# ------------------------------------------------------------------ matriz de dependencia
def matriz_de_dependencia(pacotes: list[dict], dependencias: list[dict]) -> str:
    """Linha usa coluna. Na ordem de dependencia, codigo em camadas fica abaixo da diagonal."""
    nomes = [p["nome"] for p in pacotes]
    # A ordem e o ciclo seguem o grafo sem a ligacao de tipo gerado, o mesmo do cartao Ciclos (AB#10978). Documento
    # gravado antes nao tem o campo: vale o grafo inteiro, como era.
    usa = {n: set(p.get("usaSemGerados", p["usa"])) for n, p in zip(nomes, pacotes)}
    ordem = grafo.ordem_de_dependencia(usa)
    posicao = {n: i for i, n in enumerate(ordem)}
    peso = {(d["de"], d["para"]): d["tipos"] for d in dependencias}
    maior = max(peso.values(), default=1)
    ciclo_de = {n: i for i, c in enumerate(grafo.ciclos(usa)) for n in c}
    em_ciclo = set(ciclo_de)

    cab = "".join(f"<th class='arq-col' title='{_e(n)}' scope='col'>{i + 1}</th>" for i, n in enumerate(ordem))
    linhas = []
    for de in ordem:
        celulas = []
        for para in ordem:
            if de == para:
                celulas.append("<td class='arq-diag'></td>")
                continue
            n = peso.get((de, para))
            if not n:
                celulas.append("<td></td>")
                continue
            # acima da diagonal e no mesmo ciclo; ligacao que so existe por tipo gerado fica fora da conta do ciclo
            para_tras = posicao[para] > posicao[de] and de in ciclo_de and ciclo_de.get(para) == ciclo_de[de]
            forca = 1 + min(3, int(3 * math.log1p(n) / math.log1p(maior))) if maior > 1 else 2
            classe = "arq-tras" if para_tras else f"arq-f{forca}"
            marca = "↺" if para_tras else ""
            dica = f"{de} usa {n} tipo(s) de {para}" + (" · dependência para trás, parte de um ciclo" if para_tras else "")
            celulas.append(f"<td class='{classe}' title='{_e(dica)}'>{marca}{n}</td>")
        ciclo = " <span class='arq-selo arq-erro'>↺ ciclo</span>" if de in em_ciclo else ""
        linhas.append(f"<tr><th scope='row' class='arq-lin' title='{_e(de)}'><span class='arq-idx'>{posicao[de] + 1}</span> "
                      f"{_e(_curto(de, 40))}{ciclo}</th>{''.join(celulas)}</tr>")
    return (
        "<p class='cartao-sub'>Cada linha <b>usa</b> as colunas marcadas; o número é quantos tipos. A ordem põe quem é usado antes de "
        "quem usa: num código em camadas, tudo fica <b>abaixo</b> da diagonal. Célula com <b>↺</b>, acima da diagonal, é dependência "
        "para trás e só existe dentro de um ciclo.</p>"
        "<p class='arq-legenda'><span class='arq-chave arq-f1'></span>poucos tipos <span class='arq-chave arq-f4'></span>muitos "
        "<span class='arq-chave arq-tras'></span>↺ para trás (ciclo)</p>"
        f"<div class='arq-rolagem arq-dsm-caixa'><table class='arq-dsm'><thead><tr><th class='arq-canto'></th>{cab}</tr></thead>"
        f"<tbody>{''.join(linhas)}</tbody></table></div>")


# ------------------------------------------------------------------ grafo de dependencia
def atalhos(usa: dict[str, set[str]], em_ciclo_juntos) -> set[tuple[str, str]]:
    """As ligacoes que sao so atalho: `a` usa `c`, mas `a` ja chega em `c` por outro caminho (`a` usa `b`, `b` usa `c`).

    Sao verdadeiras, e continuam na matriz e na ficha de cada bloco. No desenho elas so repetem o que os caminhos
    mais longos ja dizem, e sao elas que viram o novelo: num produto em camadas, a camada de cima usa todas as de
    baixo. Escondidas, sobra a espinha do grafo. Ligacao entre dois nos do mesmo ciclo nunca e atalho: o ciclo
    tem de aparecer inteiro.
    """
    achados = set()
    for a, destinos in usa.items():
        for c in destinos:
            if c == a or em_ciclo_juntos(a, c):
                continue
            # da para chegar de `a` em `c` sem usar a ligacao direta?
            visitados, fila = {a}, [b for b in destinos if b != c and b != a]
            while fila:
                n = fila.pop()
                if n == c:
                    achados.add((a, c))
                    break
                if n in visitados:
                    continue
                visitados.add(n)
                fila.extend(x for x in usa.get(n, ()) if x not in visitados)
    return achados


def _ordenar_colunas(colunas: dict[int, list[str]], vizinhos: dict[str, set[str]], voltas: int = 4) -> None:
    """Reordena os nos de cada coluna para as linhas cruzarem menos (heuristica do baricentro).

    Cada no vai para perto da media da posicao dos vizinhos nas outras colunas. Algumas voltas, indo e
    voltando, bastam; o empate fica na ordem alfabetica, para o desenho ser sempre o mesmo.
    """
    for volta in range(voltas):
        ordem = sorted(colunas) if volta % 2 == 0 else sorted(colunas, reverse=True)
        posicao = {n: k for ns in colunas.values() for k, n in enumerate(ns)}
        for c in ordem:
            def centro(n: str) -> float:
                pos = [posicao[v] for v in vizinhos.get(n, ()) if v in posicao and v not in colunas[c]]
                return sum(pos) / len(pos) if pos else posicao[n]
            colunas[c].sort(key=lambda n: (centro(n), n))
            for k, n in enumerate(colunas[c]):
                posicao[n] = k


def _ficha(p: dict, peso: dict[tuple[str, str], int], em_ciclo: set[str], abre_projeto: bool = False) -> str:
    """O projeto isolado: os numeros dele, o que ele usa e quem o usa. Aparece ao clicar no bloco."""
    n = p["nome"]

    def lista(nomes, par) -> str:
        itens = sorted(nomes, key=lambda o: (-peso.get(par(o), 0), o))
        return "".join(f"<li><span class='arq-nome'>{_e(o)}</span><span class='num'>{_n(peso.get(par(o), 0))} tipo(s)</span></li>"
                       for o in itens) or "<li class='vazio'>ninguém</li>"

    classe, zona = _ZONA.get(p.get("zonaNoProduto", ""), ("", "—"))
    selos = (f" <span class='arq-selo arq-{classe}'>{_e(zona)}</span>" if classe else "") \
        + (" <span class='arq-selo arq-erro'>↺ em ciclo</span>" if n in em_ciclo else "")
    numeros = " · ".join(f"<b>{_n(v)}</b> {rot}" for v, rot in [
        (p.get("tipos"), "tipos"), (p.get("instabilidadeNoProduto"), "de instabilidade"), (p.get("abstracao"), "de abstração"),
        (p.get("distanciaNoProduto"), "de distância do equilíbrio")] if v is not None)
    abrir = (f" <button type='button' class='acao' data-arq-projeto='{_e(n)}' hidden>ver só este projeto</button>" if abre_projeto else "")
    return (f"<div class='arq-ficha' data-ficha='{_e(n)}' hidden><p class='arq-ficha-tit'><b>{_e(n)}</b>{selos}{abrir}</p>"
            f"<p class='arq-ficha-nums'>{numeros}</p><div class='arq-ficha-cols'>"
            f"<div><h4>Usa ({len(p['usa'])})</h4><ul>{lista(p['usa'], lambda o: (n, o))}</ul></div>"
            f"<div><h4>É usado por ({len(p['usadoPor'])})</h4><ul>{lista(p['usadoPor'], lambda o: (o, n))}</ul></div></div></div>")


def grafo_de_dependencia(pacotes: list[dict], dependencias: list[dict], abre_projeto: bool = False) -> str:
    """Camadas da esquerda (quem usa) para a direita (quem e usado). Aresta de ciclo em destaque, com ↺.

    Para continuar legivel com dezenas de projetos:

    - as ligacoes que sao so atalho de um caminho mais longo ficam escondidas (`atalhos`). Aparecem ao focar um
      bloco, ou ao marcar "mostrar todas". Sem JavaScript, aparecem todas, tracejadas;
    - os blocos de cada coluna sao ordenados para as linhas cruzarem menos;
    - quem nao tem ligacao nenhuma sai do desenho e vira uma linha de texto;
    - clicar num bloco isola o projeto (o que ele usa e quem o usa) e abre a ficha dele.

    `abre_projeto` poe na ficha o botao "ver só este projeto" (so faz sentido no grafo de assemblies).
    """
    usa = {p["nome"]: set(p["usa"]) for p in pacotes}
    ligados = {n for n, ds in usa.items() if ds} | {d for ds in usa.values() for d in ds}
    soltos = sorted(n for n in usa if n not in ligados) if ligados else []
    nomes = sorted(p["nome"] for p in pacotes if p["nome"] not in soltos)    # ordem fixa: o desenho nao depende da entrada
    camada = grafo.camadas(usa)
    em_ciclo = {n for c in grafo.ciclos(usa) for n in c}
    ciclo_de = {n: i for i, c in enumerate(grafo.ciclos(usa)) for n in c}

    def mesmo_ciclo(a: str, b: str) -> bool:
        return a in ciclo_de and b in ciclo_de and ciclo_de[a] == ciclo_de[b]

    so_atalho = atalhos(usa, mesmo_ciclo)
    maior_camada = max((camada[n] for n in nomes), default=0)
    colunas: dict[int, list[str]] = {}
    for n in sorted(nomes):
        colunas.setdefault(maior_camada - camada[n], []).append(n)     # coluna 0 = quem mais usa
    diretos: dict[str, set[str]] = {n: set() for n in nomes}
    for a, ds in usa.items():
        for b in ds:
            if (a, b) not in so_atalho and a in diretos and b in diretos:
                diretos[a].add(b)
                diretos[b].add(a)
    _ordenar_colunas(colunas, diretos)

    alt, vao_v, margem = 30, 12, 16
    larg = {n: 16 + 6.6 * len(_curto(n, 30)) for n in nomes}
    larg_col = {c: max(larg[n] for n in ns) for c, ns in colunas.items()}
    vao_h = 90
    x_col, x = {}, margem
    for c in sorted(colunas):
        x_col[c] = x
        x += larg_col[c] + vao_h
    largura = x - vao_h + margem
    altura_max = max(len(ns) for ns in colunas.values()) * (alt + vao_v) - vao_v
    pos = {}
    for c, ns in colunas.items():
        topo = margem + (altura_max - (len(ns) * (alt + vao_v) - vao_v)) / 2
        for k, n in enumerate(ns):
            pos[n] = (x_col[c], topo + k * (alt + vao_v))
    altura = altura_max + 2 * margem

    peso = {(d["de"], d["para"]): d["tipos"] for d in dependencias}
    maior = max(peso.values(), default=1)
    arestas = []
    for (de, para), n in sorted(peso.items()):
        if de not in pos or para not in pos:
            continue
        no_ciclo = de in em_ciclo and para in em_ciclo and ciclo_de[de] == ciclo_de[para]
        atalho = (de, para) in so_atalho
        x1, y1 = pos[de][0] + larg[de], pos[de][1] + alt / 2
        x2, y2 = pos[para][0], pos[para][1] + alt / 2
        if x2 <= x1:      # mesma coluna (ciclo): sai e volta pela direita, em arco
            x2 = pos[para][0] + larg[para]
            fora_ = max(x1, x2) + 34
            caminho = f"M{x1:.1f},{y1:.1f} C{fora_:.1f},{y1:.1f} {fora_:.1f},{y2:.1f} {x2 + 6:.1f},{y2:.1f}"
        else:
            meio = (x1 + x2) / 2
            caminho = f"M{x1:.1f},{y1:.1f} C{meio:.1f},{y1:.1f} {meio:.1f},{y2:.1f} {x2 - 6:.1f},{y2:.1f}"
        grossura = 1 + 2.5 * math.log1p(n) / math.log1p(maior) if maior > 1 else 1.5
        dica = (f"{de} usa {n} tipo(s) de {para}" + (" · parte de um ciclo" if no_ciclo else "")
                + (" · atalho: também chega lá por outro caminho" if atalho else ""))
        classe = "arq-aresta" + (" arq-erro" if no_ciclo else "") + (" arq-atalho" if atalho else "")
        arestas.append(f"<path class='{classe}' d='{caminho}' stroke-width='{grossura:.1f}' "
                       f"marker-end='url(#arq-seta{'-c' if no_ciclo else ''})' data-de='{_e(de)}' data-para='{_e(para)}'>"
                       f"<title>{_e(dica)}</title></path>")
    nos = []
    por_nome = {p["nome"]: p for p in pacotes}
    for n in nomes:
        nx, ny = pos[n]
        p = por_nome[n]
        dica = f"{n}: {p['tipos']} tipos; usa {len(p['usa'])}, usado por {len(p['usadoPor'])}" + (" · está num ciclo" if n in em_ciclo else "")
        marca = "↺ " if n in em_ciclo else ""
        nos.append(f"<g class='arq-no{' arq-erro' if n in em_ciclo else ''}' data-no='{_e(n)}' tabindex='0' role='button' "
                   f"aria-label='{_e(dica)}. Enter isola este bloco.'>"
                   f"<rect x='{nx:.1f}' y='{ny:.1f}' width='{larg[n] + (12 if marca else 0):.1f}' height='{alt}' rx='6'/>"
                   f"<text x='{nx + 8:.1f}' y='{ny + alt / 2 + 4:.1f}'>{marca}{_e(_curto(n, 30))}</text><title>{_e(dica)}</title></g>")
    seta = ("<marker id='arq-seta{s}' class='arq-seta{c}' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='9' markerHeight='9' "
            "markerUnits='userSpaceOnUse' orient='auto-start-reverse'><path d='M0,0 L10,5 L0,10 z'/></marker>")

    escondidas = sum(1 for par in so_atalho if par[0] in pos and par[1] in pos)
    controles = (
        "<div class='arq-grafo-ctl' hidden><input type='search' class='arq-grafo-busca' placeholder='achar um bloco pelo nome' "
        "aria-label='achar um bloco do grafo pelo nome'>"
        + (f"<label><input type='checkbox' class='arq-grafo-todas'> mostrar também os {_n(escondidas)} atalho(s)</label>" if escondidas else "")
        + "<button type='button' class='acao arq-grafo-soltar' hidden>soltar o bloco</button></div>")
    nota = ("<p class='arq-nota'>Clique num bloco para isolar o que ele usa e quem o usa, e ver a ficha dele."
            + (f" <b>{_n(escondidas)} ligação(ões) são só atalho</b> e ficam fora do desenho (aparecem tracejadas ao isolar um bloco): "
               "quem usa já chega lá por outro caminho. Todas continuam na matriz." if escondidas else "")
            + (f" Sem ligação com os outros, e por isso fora do desenho: {_e(', '.join(soltos))}." if soltos else "") + "</p>")
    fichas = "".join(_ficha(por_nome[n], peso, em_ciclo, abre_projeto) for n in nomes)
    return (
        f"<div class='arq-grafo-caixa'>{controles}"
        f"<div class='arq-rolagem'><svg class='arq-grafo' viewBox='0 0 {largura + 40:.0f} {altura:.0f}' "
        f"width='{largura + 40:.0f}' height='{altura:.0f}' role='img' aria-label='Grafo de dependência. As mesmas ligações estão na matriz.'>"
        f"<defs>{seta.format(s='', c='')}{seta.format(s='-c', c=' arq-erro')}</defs>{''.join(arestas)}{''.join(nos)}</svg></div>"
        f"{nota}{fichas}</div>")


# ------------------------------------------------------------------ tipos e ciclos
def _lista_de_tipos(titulo: str, explicacao: str, tipos: list[dict], colunas: list[tuple[str, str]]) -> str:
    if not tipos:
        return ""
    cab = "".join(f"<th class='num'>{_e(rot)}</th>" for rot, _ in colunas)
    linhas = "".join(
        f"<tr><td class='arq-nome' title='{_e(t['nome'])}'>{_e(t['nome']).replace('.', '.<wbr>')}"
        + (f"<div class='det'>{_e(t['arquivo'])}:{t['linha']}</div>" if t.get("arquivo") else "") + "</td>"
        + "".join(f"<td class='num'>{_n(t[c])}</td>" for _, c in colunas) + "</tr>" for t in tipos)
    return (f"<div class='cartao'><h3>{_e(titulo)}</h3><p class='cartao-sub'>{_e(explicacao)}</p>"
            f"<table class='arq-tab'><thead><tr><th>tipo</th>{cab}</tr></thead><tbody>{linhas}</tbody></table></div>")


def nota_dos_gerados(tipos: list[dict]) -> str:
    """Quantos tipos uma ferramenta escreveu e de onde vem. Vazio se nao ha nenhum."""
    gerados = [t for t in tipos if t.get("gerado")]
    if not gerados:
        return ""
    por_arquivo: dict[str, int] = {}
    for t in gerados:
        origem = t.get("arquivo") or ""
        por_arquivo[origem] = por_arquivo.get(origem, 0) + 1
    maiores = sorted(por_arquivo.items(), key=lambda p: (-p[1], p[0]))
    de_onde = "; ".join(f"{_n(n)} de {_e(arq)}" if arq else f"{_n(n)} sem arquivo no repositório (gerados durante o build)"
                        for arq, n in maiores[:3]) + ("; e outros" if len(maiores) > 3 else "")
    return (f"<p class='arq-nota'><b>{_n(len(gerados))} tipo(s) gerado(s) por ferramenta</b> ficam fora das listas abaixo: "
            f"ninguém os escreveu, então não há o que revisar neles. Continuam no grafo e nas métricas dos pacotes, "
            f"porque outros tipos dependem deles. De onde vêm: {de_onde}.</p>")


def _origem_dos_limiares(lim: dict, chaves: tuple[str, ...]) -> str:
    """A frase que diz de onde vem a regua: do NDepend, ou do `.depsnitch.yml` (e ai quais eram os do NDepend)."""
    fecho = "Servem para escolher onde olhar primeiro, não como sentença."
    if all(lim[c] == metricas.LIMIARES_PADRAO[c] for c in chaves):
        return f"São os limiares do NDepend. {fecho}"
    return ("São os limiares que este repositório declarou no <code>.depsnitch.yml</code>; os do NDepend são "
            + ", ".join(_lim(metricas.LIMIARES_PADRAO[c]) for c in chaves[:-1])
            + f" e {_lim(metricas.LIMIARES_PADRAO[chaves[-1]])}, na mesma ordem. {fecho}")


def _selo_da_branch(item: dict) -> str:
    """A marca do que a branch fez com o metodo ou o tipo: passou do limiar agora, ou ja passava e piorou."""
    if item.get("cruzou"):
        return "<span class='arq-selo arq-erro'>passou nesta branch</span> "
    if item.get("piorou"):
        return "<span class='arq-selo arq-aviso'>piorou</span> "
    return ""


def _frase_da_branch(itens: list[dict], o_que: str) -> str:
    """Quantos itens da lista cruzaram um limiar nesta branch e quantos pioraram. Vazio se nao houve comparacao."""
    if not any("cruzou" in i for i in itens):
        return ""
    cruzaram, pioraram = sum(1 for i in itens if i.get("cruzou")), sum(1 for i in itens if i.get("piorou"))
    if not cruzaram and not pioraram:
        return f" Nenhum passou do limiar nem piorou nesta branch: todos já estavam assim no commit base."
    return (f" <b>Nesta branch, {_n(cruzaram)} {o_que} passaram de um limiar</b> e {_n(pioraram)} que já estavam acima pioraram. "
            "Eles vêm primeiro na lista.")


def tipos_acima_do_limiar(tipos: list[dict], quantos: int = 15, limiares: dict | None = None) -> str:
    """Os tipos que passam de algum limiar da corrida, sem os gerados por ferramenta.

    Documento gravado antes de o tipo ter `acima` nao tem como responder: o cartao nao aparece, em vez de
    dizer "nenhum" sem ter olhado.
    """
    if not any("acima" in t for t in tipos):
        return ""
    lim = {**metricas.LIMIARES_PADRAO, **(limiares or {})}
    # quem cruzou nesta branch vem primeiro, depois quem piorou: e o que o dev pode desfazer agora
    escritos = sorted((t for t in tipos if t.get("acima") and not t.get("gerado")),
                      key=lambda t: (not t.get("cruzou"), not t.get("piorou"), -len(t["acima"]), -t["ce"], t["nome"]))
    if not escritos:
        return ("<div class='cartao largo'><h3>Tipos acima do limiar</h3>"
                "<p class='vazio'>Nenhum tipo passa dos limiares de herança, dependências ou coesão.</p></div>")
    # coluna: rotulo, campo do tipo, nome do limiar em `acima`
    colunas = [("classes base", "profundidadeDeHeranca", "profundidadeDeHeranca"), ("dependências", "ce", "dependenciasDoTipo"),
               ("LCOM", "lcom", "lcom"), ("LCOM HS", "lcomHs", "lcomHs")]

    def celula(t: dict, campo: str, limiar: str) -> str:
        valor = _n(t.get(campo))
        return f"<td class='num'><b class='arq-acima'>{valor}</b></td>" if limiar in t["acima"] else f"<td class='num'>{valor}</td>"

    linhas = "".join(
        f"<tr><td class='arq-nome' title='{_e(t['nome'])}'>{_selo_da_branch(t)}{_e(t['nome']).replace('.', '.<wbr>')}"
        + (f"<div class='det'>{_e(t['arquivo'])}:{t['linha']}</div>" if t.get("arquivo") else "") + "</td>"
        + "".join(celula(t, campo, limiar) for _, campo, limiar in colunas) + "</tr>" for t in escritos[:quantos])
    cab = "".join(f"<th class='num'>{_e(rot)}</th>" for rot, _, _ in colunas)
    resto = (f" Aparecem os {quantos} primeiros; os outros estão em <code>arquitetura.json</code>, nos tipos com <code>acima</code> preenchido."
             if len(escritos) > quantos else "")
    origem = _origem_dos_limiares(lim, ("profundidadeDeHeranca", "dependenciasDoTipo", "lcom", "lcomHs"))
    return (f"<div class='cartao largo'><h3>Tipos acima do limiar</h3>"
            f"<p class='cartao-sub'><b>{_n(len(escritos))} tipo(s)</b> passam de algum limiar: {_lim(lim['profundidadeDeHeranca'])} ou mais "
            f"classes base, mais de {_lim(lim['dependenciasDoTipo'])} dependências, LCOM acima de {_lim(lim['lcom'])} ou LCOM HS acima de "
            f"{_lim(lim['lcomHs'])}. Os dois de coesão só valem em tipo com mais de 10 campos e mais de 10 métodos. O número que passou "
            f"está em destaque. {origem}{resto}{_frase_da_branch(escritos, 'tipo(s)')}</p>"
            f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>tipo</th>{cab}</tr></thead><tbody>{linhas}</tbody></table></div></div>")


def tipos_que_merecem_olhar(tipos: list[dict], quantos: int = 8, limiar_de_dependencias: float = metricas.LIMIAR_TIPO_CE) -> str:
    nota = nota_dos_gerados(tipos)
    tipos = [t for t in tipos if not t.get("gerado")]
    centrais = sorted(tipos, key=lambda t: (-t["ca"], t["nome"]))[:quantos]
    dependentes = sorted(tipos, key=lambda t: (-t["ceNoProduto"], t["nome"]))[:quantos]
    divididos = sorted((t for t in tipos if (t["gruposDeCoesao"] or 0) >= 2), key=lambda t: (-t["gruposDeCoesao"], t["nome"]))[:quantos]
    return nota + "<div class='arq-grade'>" + "".join([
        _lista_de_tipos("Tipos mais usados", "Muita gente depende deles: um defeito aqui se espalha, e é onde teste e revisão rendem mais.",
                        [t for t in centrais if t["ca"] > 0], [("usado por", "ca"), ("rank", "rank")]),
        _lista_de_tipos("Tipos que mais dependem de outros", f"Quebram quando os outros mudam. Acima de {_lim(limiar_de_dependencias)} no total é dependência demais.",
                        [t for t in dependentes if t["ceNoProduto"] > 0], [("no produto", "ceNoProduto"), ("no total", "ce")]),
        _lista_de_tipos("Tipos que juntam coisas que não conversam", "Os métodos se dividem em grupos sem campo nem chamada em comum: a classe pode ser dividida nesses grupos.",
                        divididos, [("grupos", "gruposDeCoesao"), ("métodos", "metodos"), ("campos", "campos")]),
    ]) + "</div>"


def metodos_que_merecem_olhar(metodos: list[dict], quantos: int = 15, limiares: dict | None = None) -> str:
    """Os metodos que passam de algum limiar da corrida, sem os de tipo gerado por ferramenta.

    `limiares` e o do documento. Sem ele (arquivo gravado antes do ADR-0018), valem os de partida, que eram
    os unicos que existiam.
    """
    lim = {**metricas.LIMIARES_PADRAO, **(limiares or {})}
    origem = _origem_dos_limiares(lim, ("complexidadeDeFonte", "complexidadeIl", "linhasLogicas", "parametros",
                                        "aninhamentoDeFonte", "variaveis"))
    # A ordem do documento fica; so sobem os que cruzaram nesta branch, e depois os que pioraram.
    escritos = sorted((m for m in metodos if not m.get("gerado")), key=lambda m: (not m.get("cruzou"), not m.get("piorou")))
    if not escritos:
        return ("<div class='cartao largo'><h3>Métodos que merecem olhar</h3>"
                "<p class='vazio'>Nenhum método passa dos limiares de complexidade, tamanho ou número de parâmetros.</p></div>")
    colunas = [("complexidade de fonte", "complexidadeDeFonte"), ("complexidade no binário", "complexidadeIl"),
               ("linhas lógicas", "linhasLogicas"), ("parâmetros", "parametros"), ("aninhamento", "aninhamentoDeFonte"),
               ("variáveis", "variaveis"), ("comentário", "linhasDeComentario")]

    def celula(m: dict, campo: str) -> str:
        if campo == "linhasDeComentario":           # em percentual das linhas logicas, como o NDepend mostra
            c, l = m.get(campo), m.get("linhasLogicas") or 0
            return f"<td class='num'>{'—' if c is None or not (c + l) else _n(100 * c / (c + l), 0) + '%'}</td>"
        valor = "—" if m.get(campo) is None else _n(m[campo])
        return f"<td class='num'><b class='arq-acima'>{valor}</b></td>" if campo in m["acima"] else f"<td class='num'>{valor}</td>"

    linhas = "".join(
        f"<tr><td class='arq-nome' title='{_e(m['tipo'])}.{_e(m['nome'])}'>{_selo_da_branch(m)}{_e(_curto(m['tipo'], 60)).replace('.', '.<wbr>')}"
        f"<div><b>{_e(_curto(m['nome'], 70))}</b></div>"
        + (f"<div class='det'>{_e(m['arquivo'])}:{m['linha']}</div>" if m.get("arquivo") else "") + "</td>"
        + "".join(celula(m, c) for _, c in colunas) + "</tr>" for m in escritos[:quantos])
    cab = "".join(f"<th class='num'>{_e(rot)}</th>" for rot, _ in colunas)
    resto = (f" Aparecem os {quantos} primeiros; a lista inteira está em <code>arquitetura.json</code>, campo <code>metodos</code>."
             if len(escritos) > quantos else "")
    return (f"<div class='cartao largo'><h3>Métodos que merecem olhar</h3>"
            f"<p class='cartao-sub'><b>{_n(len(escritos))} método(s)</b> passam de algum limiar: complexidade de fonte acima de {_lim(lim['complexidadeDeFonte'])}, "
            f"complexidade no binário acima de {_lim(lim['complexidadeIl'])}, mais de {_lim(lim['linhasLogicas'])} linhas lógicas, "
            f"mais de {_lim(lim['parametros'])} parâmetros, aninhamento acima de {_lim(lim['aninhamentoDeFonte'])} ou "
            f"mais de {_lim(lim['variaveis'])} variáveis. O número que passou está em destaque. {origem}{resto}"
            f"{_frase_da_branch(escritos, 'método(s)')}</p>"
            f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>método</th>{cab}</tr></thead><tbody>{linhas}</tbody></table></div></div>")


def metodos_sem_chamada_html(doc: dict, quantos: int = 20) -> str:
    """Os metodos privados que ninguem chama (ADR-0061). Informacao: nao entram na divida nem em gate."""
    itens = doc.get("metodosSemChamada") or []
    if not itens:
        return ""
    linhas = "".join(
        f"<tr><td class='arq-nome' title='{_e(i['tipo'])}'>{_e(_curto(i['tipo'], 60)).replace('.', '.<wbr>')}"
        f"<div><b>{_e(_curto(i['metodo'], 70))}</b></div>"
        + (f"<div class='det'>{_e(i['arquivo'])}:{i['linha']}</div>" if i.get("arquivo") else "") + "</td>"
        f"<td class='num'>{_n(i['linhasLogicas'])}</td></tr>" for i in itens[:quantos])
    resto = (f" Aparecem os {quantos} maiores; a lista inteira está em <code>arquitetura.json</code>, campo <code>metodosSemChamada</code>."
             if len(itens) > quantos else "")
    return (f"<div class='cartao largo'><h3>Métodos privados que ninguém chama</h3>"
            f"<p class='cartao-sub'><b>{_n(len(itens))} método(s)</b> privados sem nenhuma chamada no próprio tipo: código que pode sair. "
            "Privado só é chamado de dentro do tipo, então a lista é confiável; o que escapa é método chamado por reflexão, "
            f"pelo nome num texto. Não entra na dívida nem em gate.{resto}</p>"
            "<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>método</th><th class='num'>linhas lógicas</th></tr></thead>"
            f"<tbody>{linhas}</tbody></table></div></div>")


def codigo_duplicado_html(doc: dict, quantos: int = 15) -> str:
    """Os metodos copiados (AB#76): grupos de metodos com a mesma forma de corpo. Informacao: nao entram na divida nem em gate.
    Documento antigo, sem o campo, fica sem cartao."""
    if "codigoDuplicado" not in doc:
        return ""
    grupos = doc.get("codigoDuplicado") or []
    cab = ("<h3>Código duplicado</h3><p class='cartao-sub'>Métodos com o mesmo corpo, em mais de um lugar: corrigir um e esquecer "
           "o outro é o defeito que isso costuma dar. Entram os métodos de <b>10 linhas lógicas ou mais</b> que são cópia exata, ou "
           "cópia com os nomes e os valores trocados. Cópia com uma linha a mais ou a menos não entra. Só C#; não entra na dívida "
           "nem em gate.</p>")
    if not grupos:
        return f"<div class='cartao largo'>{cab}<p class='arq-nota'>Nenhum método duplicado nesta corrida.</p></div>"

    def metodo(m: dict) -> str:
        return (f"<div><span title='{_e(m['tipo'])}'>{_e(_curto(m['tipo'], 60)).replace('.', '.<wbr>')}</span>."
                f"<b>{_e(_curto(m['metodo'].split('(')[0], 50))}</b>"
                f"<span class='det'> {_e(m['arquivo'])}:{m['linha']}</span></div>")
    linhas = "".join(
        f"<tr><td class='arq-nome'>{''.join(metodo(m) for m in g['metodos'])}</td>"
        f"<td class='num'>{_n(len(g['metodos']), 0)}</td><td class='num'>{_n(g['linhasLogicas'], 0)}</td></tr>"
        for g in grupos[:quantos])
    total = sum(len(g["metodos"]) for g in grupos)
    resto = (f" Aparecem os {quantos} primeiros grupos; a lista inteira está em <code>arquitetura.json</code>, campo <code>codigoDuplicado</code>."
             if len(grupos) > quantos else "")
    return (f"<div class='cartao largo'>{cab}<p class='arq-nota'><b>{_n(len(grupos), 0)} grupo(s)</b>, {_n(total, 0)} método(s). "
            f"O primeiro é o que mais linhas repete.{resto}</p>"
            "<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>os métodos iguais</th><th class='num'>cópias</th>"
            f"<th class='num'>linhas lógicas</th></tr></thead><tbody>{linhas}</tbody></table></div></div>")


def records_com_muitos_campos(doc: dict, quantos: int = 15) -> str:
    """Os records posicionais com mais campos do que o limiar de parametros. Informacao: nao entram na divida (ADR-0058)."""
    records = [r for r in doc.get("recordsComMuitosCampos") or [] if not r.get("gerado")]
    if not records:
        return ""
    lim = {**metricas.LIMIARES_PADRAO, **(doc.get("limiares") or {})}
    linhas = "".join(
        f"<tr><td class='arq-nome' title='{_e(r['tipo'])}'>{_e(_curto(r['tipo'], 80)).replace('.', '.<wbr>')}"
        + (f"<div class='det'>{_e(r['arquivo'])}:{r['linha']}</div>" if r.get("arquivo") else "") + "</td>"
        f"<td class='num'>{_n(r['campos'])}</td></tr>" for r in records[:quantos])
    resto = (f" Aparecem os {quantos} primeiros; a lista inteira está em <code>arquitetura.json</code>, campo <code>recordsComMuitosCampos</code>."
             if len(records) > quantos else "")
    return (f"<div class='cartao largo'><h3>Records com muitos campos</h3>"
            f"<p class='cartao-sub'><b>{_n(len(records))} record(s)</b> declaram mais de {_lim(lim['parametros'])} campos na lista "
            f"(<code>record Pedido(...)</code>). <b>Não contam na dívida técnica:</b> a lista de um record é a lista de campos dele, "
            f"não a assinatura de um método difícil de chamar. Ficam aqui para quem quiser ver se algum pede para ser dividido.{resto}</p>"
            f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>record</th><th class='num'>campos</th></tr></thead>"
            f"<tbody>{linhas}</tbody></table></div></div>")


def _corrigidas_html(regra: dict) -> str:
    """As ligacoes que estavam no commit base e nao estao mais: o que a branch consertou nesta regra."""
    corrigidas = regra.get("corrigidas") or []
    if not corrigidas:
        return ""
    itens = "".join(f"<li><span class='arq-nome'>{_e(c['de'])}</span> usava <span class='arq-nome'>{_e(c['para'])}</span></li>"
                    for c in corrigidas[:10])
    resto = f"<li>e mais {_n(len(corrigidas) - 10)}</li>" if len(corrigidas) > 10 else ""
    return (f"<details class='arq-det'><summary>Corrigidas nesta branch: {_n(len(corrigidas))}</summary>"
            f"<ul>{itens}{resto}</ul></details>")


def regras_de_camada_html(doc: dict, quantas_ligacoes: int = 10) -> str:
    """As regras de dependencia proibida, dentro do cartao das camadas: cumprida ou quebrada, e o que quebra."""
    regras = doc.get("regrasDeCamada")
    if regras is None:
        return ""
    if not regras:
        return ("<h4>Dependências proibidas</h4><p class='vazio'>Nenhuma regra declarada. Com as camadas acima, este repositório já pode "
                "dizer o que uma camada não pode usar: <code>docs/camadas.md</code>, \"Proibir uma dependência\".</p>")
    blocos = []
    for r in regras:
        titulo = f"<b>{_e(r['de'])}</b> não pode usar <b>{_e(r['para'])}</b>"
        gerados = (f" Fora da conta: {_n(r['ligacoesDeGerados'])} ligação(ões) que saem de tipo gerado por ferramenta."
                   if r.get("ligacoesDeGerados") else "")
        excecoes = r.get("excecoes") or []
        if excecoes:
            gerados += ("<ul class='arq-excecoes'>" + "".join(
                f"<li>Exceção: <span class='arq-nome'>{_e(e['tipo'])}</span>, "
                + (f"{_n(e['ligacoes'])} ligação(ões)." if e["ligacoes"] else
                   "<span class='arq-selo arq-aviso'>sem uso</span> nenhuma ligação: pode sair do <code>.depsnitch.yml</code>.")
                + f"<div class='det'>Motivo: {_e(e['motivo'])}</div></li>" for e in excecoes) + "</ul>")
        if not r["violacoes"]:
            quanto = (f"{_n(r['ligacoesEmExcecao'])} ligação(ões), todas em exceção." if r.get("ligacoesEmExcecao")
                      else "nenhuma ligação.")
            blocos.append(f"<li>{titulo}: <span class='arq-ok'>cumprida</span>, {quanto}{gerados}{_corrigidas_html(r)}</li>")
            continue
        comparada = "novas" in r
        # as novas primeiro: sao as que esta branch criou, e as que o dev pode desfazer agora
        ordenadas = sorted(r["ligacoes"], key=lambda l: l.get("estado") != "nova") if comparada else r["ligacoes"]
        itens = "".join(
            "<li>" + ("<span class='arq-selo arq-erro'>nova</span> " if l.get("estado") == "nova" else "")
            + f"<span class='arq-nome'>{_e(l['de'])}</span> usa <span class='arq-nome'>{_e(l['para'])}</span>"
            + (f"<div class='det'>{_e(l['arquivo'])}:{l['linha']}</div>" if l.get("arquivo") else "") + "</li>"
            for l in ordenadas[:quantas_ligacoes])
        if comparada:
            ja = r["violacoes"] - r["novas"]
            gerados = (f" <b>{_n(r['novas'])} nova(s) nesta branch</b>, {_n(ja)} já existia(m)." if r["novas"]
                       else " Nenhuma é desta branch: todas já existiam.") + gerados
        resto = (f"<p class='arq-nota'>Aparecem as {quantas_ligacoes} primeiras; as outras estão em <code>arquitetura.json</code>, "
                 "campo <code>regrasDeCamada</code>.</p>" if r["violacoes"] > quantas_ligacoes else "")
        blocos.append(f"<li>{titulo}: <span class='arq-selo arq-erro'>quebrada</span> em <b>{_n(r['violacoes'])} ligação(ões)</b>.{gerados}"
                      f"<details class='arq-det'><summary>Ver as ligações</summary><ul>{itens}</ul>{resto}</details>{_corrigidas_html(r)}</li>")
    quebradas = sum(1 for r in regras if r["violacoes"])
    resumo = (f"<b>{_n(quebradas)} de {_n(len(regras))} regra(s) quebrada(s).</b>" if quebradas
              else f"<b>As {_n(len(regras))} regra(s) estão cumpridas.</b>")
    comp = doc.get("comparacao") or {}
    if comp.get("estado") == "comparado":
        mudou = (f" <b>Esta branch criou {_n(comp['ligacoesNovas'])} ligação(ões) proibida(s) e corrigiu {_n(comp['ligacoesCorrigidas'])}.</b> "
                 f"Outras {_n(comp['ligacoesExistentes'])} já existiam no commit base.")
    elif comp.get("estado") == "semBase":
        mudou = " Sem linha de base, não dá para dizer quais ligações são desta branch e quais já existiam."
    else:
        mudou = ""
    return (f"<h4>Dependências proibidas</h4><p class='cartao-sub'>{resumo}{mudou} São as regras que este repositório declarou. "
            "Regra quebrada aparece aqui e nos achados da etapa; não reprova a corrida.</p>"
            f"<ul class='arq-regras'>{''.join(blocos)}</ul>")


def camadas_html(doc: dict) -> str:
    """O cartao das camadas declaradas no `.depsnitch.yml`: o tamanho de cada uma e quem usa quem.

    Documento gravado antes das camadas existirem nao tem a chave: o cartao nao aparece. Com a chave e sem
    nenhuma camada declarada, fica uma linha dizendo como declarar, porque e so assim que o dev descobre.
    """
    if "camadas" not in doc:
        return ""
    camadas = doc["camadas"]
    if not camadas:
        return ("<div class='cartao largo'><h3>Camadas</h3><p class='vazio'>Este repositório ainda não declarou as suas camadas. "
                "Declarando, o depsnitch mostra quanto cada camada depende das outras. Como fazer: <code>docs/camadas.md</code>, "
                "no repositório do depsnitch.</p></div>")
    peso = {(d["de"], d["para"]): d["tipos"] for d in doc["dependencias"].get("camadas", [])}

    def definicao(c: dict) -> str:
        partes = [f"assembly {_e(a)}" for a in c["assemblies"]] + [f"namespace {_e(n)}" for n in c["namespaces"]]
        return "; ".join(partes)

    def ligacoes(c: dict, chave: str, par) -> str:
        return ", ".join(f"{_e(o)} ({_n(peso[par(c['nome'], o)])})" for o in c[chave]) or "—"

    linhas = "".join(
        f"<tr><td class='arq-nome'><b>{_e(c['nome'])}</b><div class='det'>{definicao(c)}</div></td>"
        f"<td class='num'>{_n(c['tipos'])}</td>"
        f"<td>{ligacoes(c, 'usa', lambda eu, outra: (eu, outra))}</td>"
        f"<td>{ligacoes(c, 'usadaPor', lambda eu, outra: (outra, eu))}</td></tr>" for c in camadas)
    sem = doc["resumo"].get("tiposSemCamada") or 0
    nota = (f"<p class='arq-nota'><b>{_n(sem)} tipo(s) sem camada</b>, de {_n(doc['resumo']['tipos'])}: nenhuma camada declarada os pega, "
            "e as dependências deles não entram na conta acima. No <code>arquitetura.json</code>, são os tipos com "
            "<code>camada</code> vazio.</p>" if sem else
            "<p class='arq-nota'>Todos os tipos do produto estão em alguma camada.</p>")
    return (f"<div class='cartao largo'><h3>Camadas</h3>"
            f"<p class='cartao-sub'>São as camadas que este repositório declarou no <code>.depsnitch.yml</code>. O número entre parênteses é "
            f"quantas ligações entre tipos existem de uma camada para a outra.</p>"
            f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>camada</th><th class='num'>tipos</th>"
            f"<th>usa</th><th>é usada por</th></tr></thead><tbody>{linhas}</tbody></table></div>{nota}{regras_de_camada_html(doc)}</div>")


def _ciclos_da_branch_html(doc: dict) -> str:
    """O que a branch mudou nos ciclos entre namespaces: quem entrou e quem saiu. Vazio se nao houve comparacao."""
    comp = doc.get("comparacao") or {}
    if comp.get("estado") != "comparado" or "namespacesQueEntraramEmCiclo" not in comp:
        return ""
    nome = lambda n: _e(n or NAMESPACE_GLOBAL)   # noqa: E731
    entraram, sairam = comp["namespacesQueEntraramEmCiclo"], comp["namespacesQueSairamDeCiclo"]
    frases = []
    if entraram:
        frases.append(f"<b>Esta branch pôs {_n(len(entraram))} namespace(s) em ciclo:</b> {', '.join(nome(n) for n in entraram)}.")
    else:
        frases.append("Nenhum namespace entrou em ciclo nesta branch.")
    if sairam:
        frases.append(f"Saíram de ciclo: {', '.join(nome(n) for n in sairam)}.")
    frases.append(f"{_n(comp['namespacesQueJaEstavamEmCiclo'])} já estava(m) em ciclo no commit base.")
    return f"<p class='arq-nota'>{' '.join(frases)}</p>"


def ciclos_html(doc: dict) -> str:
    ns, tp = doc["ciclos"]["namespaces"], doc["ciclos"]["tipos"]
    if not ns and not tp:
        return "<p class='vazio'>Nenhum ciclo de dependência.</p>" + _ciclos_da_branch_html(doc)
    entraram = set((doc.get("comparacao") or {}).get("namespacesQueEntraramEmCiclo") or [])
    partes = []
    for c in ns:
        # o namespace que entrou nesta branch vai em negrito, dentro do ciclo em que entrou
        membros = ", ".join(f"<b>{_e(n)}</b> (entrou nesta branch)" if n in entraram else _e(n) for n in c)
        partes.append(f"<li><span class='arq-selo arq-erro'>↺ {len(c)} namespaces</span> {membros}</li>")
    if tp:
        maiores = sorted(tp, key=len, reverse=True)
        exemplo = ", ".join(_curto(n, 50) for n in maiores[0][:4]) + ("…" if len(maiores[0]) > 4 else "")
        partes.append(f"<li>{len(tp)} ciclo(s) entre tipos, o maior com {len(maiores[0])} tipos ({_e(exemplo)}). "
                      "Ciclo entre tipos do mesmo namespace é comum, por exemplo entidades com navegação nos dois sentidos; "
                      "o que cobra o preço é o ciclo entre namespaces.</li>")
    return f"<ul class='arq-ciclos'>{''.join(partes)}</ul>" + _ciclos_da_branch_html(doc)


# ------------------------------------------------------------------ a aba inteira
NAMESPACE_GLOBAL = "(namespace global)"


def com_namespace_global_nomeado(doc: dict) -> dict:
    """Copia do documento em que o namespace de nome vazio aparece como "(namespace global)".

    No `arquitetura.json` o nome e vazio, que e o que o binario diz: e onde mora o `Program` de um Program.cs
    sem classe declarada. Num desenho, um bloco sem nome parece defeito. So o que o relatorio mostra muda.
    """
    def nome(n: str) -> str:
        return n or NAMESPACE_GLOBAL

    if not any(n["nome"] == "" for n in doc["namespaces"]):
        return doc
    return {
        **doc,
        "namespaces": [{**n, "nome": nome(n["nome"]), "usa": [nome(x) for x in n["usa"]],
                        "usadoPor": [nome(x) for x in n["usadoPor"]]} for n in doc["namespaces"]],
        "tipos": [{**t, "namespace": nome(t["namespace"])} for t in doc["tipos"]],
        "dependencias": {**doc["dependencias"], "namespaces": [
            {**d, "de": nome(d["de"]), "para": nome(d["para"])} for d in doc["dependencias"]["namespaces"]]},
        "ciclos": {**doc["ciclos"], "namespaces": [[nome(x) for x in c] for c in doc["ciclos"]["namespaces"]]},
    }


_NOME_DO_PROBLEMA = {
    "metodoGrandeOuComplexo": ("Método grande ou complexo", "de 20 min a 3 h, conforme o tamanho e a complexidade"),
    "metodoComParametrosDemais": ("Método com parâmetros demais", "de 1 h a 6 h, conforme o número de parâmetros"),
    "tipoComBaixaCoesao": ("Tipo com baixa coesão (LCOM)", "de 5 min a 4 h, conforme o LCOM"),
    "herancaFunda": ("Herança funda", "3 min por classe base além de duas"),
    "tipoComDependenciasDemais": ("Tipo com dependências demais", "{minutosPorTipoComDependenciasDemais} por tipo"),
    "cicloEntreNamespaces": ("Ciclo entre namespaces", "2 h por ciclo, de qualquer tamanho"),
    "ligacaoProibida": ("Dependência proibida", "{minutosPorLigacaoProibida} por ligação"),
}
_NOME_DA_CONSTANTE = {
    "diasPorMilLinhas": "dias de trabalho por mil linhas:", "horasPorDia": "horas por dia:",
    "minutosPorLigacaoProibida": "minutos por ligação proibida:",
    "minutosPorTipoComDependenciasDemais": "minutos por tipo com dependências demais:",
}
_FRASE_DA_NOTA = {
    "A": "a dívida é menos de 5% do custo de reescrever",
    "B": "a dívida está entre 5% e 10% do custo de reescrever",
    "C": "a dívida está entre 10% e 20% do custo de reescrever",
    "D": "a dívida está entre 20% e 50% do custo de reescrever",
    "E": "a dívida é 50% ou mais do custo de reescrever",
}


def tempo(minutos: float, horas_por_dia: int = 8) -> str:
    """Minutos de trabalho escritos como gente fala: "45 min", "3 h 20 min", "12 dias e 4 h". O dia e o de trabalho."""
    minutos = round(minutos)
    if minutos < 60:
        return f"{minutos} min"
    horas, resto = divmod(minutos, 60)
    if horas < horas_por_dia:
        return f"{horas} h" + (f" {resto} min" if resto else "")
    dias, horas = divmod(horas, horas_por_dia)
    return f"{_n(dias)} dia{'s' if dias != 1 else ''}" + (f" e {horas} h" if horas else "")


def divida_html(doc: dict, quantos: int = 8) -> str:
    """O cartao da divida tecnica: a nota, de onde ela vem e como a conta e feita. Vazio em documento sem divida."""
    d = doc.get("divida")
    if not d:
        return ""
    c = d["constantes"]
    hpd = c["horasPorDia"]
    # o tempo dos dois problemas que sao do depsnitch, escrito com o numero da corrida ("30 min", "1 h")
    escritos = {k: tempo(c[k], hpd) for k in ("minutosPorLigacaoProibida", "minutosPorTipoComDependenciasDemais") if k in c}
    padrao = divida.CONSTANTES_PADRAO
    trocados = [k for k in padrao if k in c and c[k] != padrao[k]]
    trocou = (" <b>Este repositório trocou no <code>.depsnitch.yml</code>:</b> " + "; ".join(
        f"{_e(_NOME_DA_CONSTANTE[k])} {_lim(c[k])} (o de partida é {_lim(padrao[k])})" for k in trocados) + "."
        if trocados else "")
    if d["nota"] is None:
        return ("<div class='cartao largo'><h3>Dívida técnica</h3><p class='vazio'>Sem linhas lógicas para medir: "
                "não há custo de reescrever com que comparar a dívida.</p></div>")
    linhas = "".join(
        f"<tr><td class='arq-nome'>{_e(_NOME_DO_PROBLEMA[p['problema']][0])}"
        f"<div class='det'>{_e(_NOME_DO_PROBLEMA[p['problema']][1].format(**escritos))}</div></td>"
        f"<td class='num'>{_n(p['itens'])}</td><td class='num'>{_e(tempo(p['minutos'], hpd))}</td>"
        f"<td class='arq-parte'><div class='arq-parte-in'><div class='rk-trilho'><span class='rk-barra f-dado' "
        f"style='width:{max(100 * p['minutos'] / d['minutos'], 1.5) if d['minutos'] else 0:.1f}%' "
        f"data-dica='{_e(_NOME_DO_PROBLEMA[p['problema']][0])}: {_e(tempo(p['minutos'], hpd))}'></span></div>"
        f"<span class='num'>{_n(100 * p['minutos'] / d['minutos'], 0) if d['minutos'] else '0'}%</span></div></td></tr>"
        for p in sorted(d["porProblema"], key=lambda p: -p["minutos"]) if p["itens"])
    tabela = (f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>problema</th><th class='num'>quantos</th>"
              f"<th class='num'>tempo</th><th>parte da dívida</th></tr></thead><tbody>{linhas}</tbody></table></div>"
              if linhas else "<p class='vazio'>Nenhum problema com dívida: nada do que o depsnitch mede passa do combinado.</p>")

    devedores = sorted(
        [(f"{m['tipo']}.{m['nome']}", m) for m in doc.get("metodos", []) if m.get("dividaMinutos")]
        + [(t["nome"], t) for t in doc.get("tipos", []) if t.get("dividaMinutos")],
        key=lambda par: (-par[1]["dividaMinutos"], par[0]))
    maiores = "".join(
        f"<li><div class='arq-dev-nome'><span class='arq-nome' title='{_e(nome)}'>{_e(_nome_de_lista(nome))}</span>"
        + (f"<div class='det'>{_e(item['arquivo'])}:{item['linha']}</div>" if item.get("arquivo") else "") + "</div>"
        f"<span class='arq-dev-tempo'>{_e(tempo(item['dividaMinutos'], hpd))}</span></li>"
        for nome, item in devedores[:quantos])
    onde = (f"<div class='arq-lado'><h4>Onde está a maior parte: os {min(quantos, len(devedores))} que mais devem, "
            f"de {_n(len(devedores))}</h4><ol class='arq-devedores'>{maiores}</ol></div>" if devedores else "")

    cor_da_nota = {"A": "ok", "B": "ok", "C": "aviso", "D": "erro", "E": "erro"}[d["nota"]]
    return (f"<div class='cartao largo'><h3>Dívida técnica</h3>"
            f"<p class='cartao-sub'>Nota <b>{_e(d['nota'])}</b>: {_FRASE_DA_NOTA[d['nota']]}. É uma estimativa para comparar o produto com ele mesmo "
            f"ao longo do tempo, não uma medida exata.</p>"
            f"<div class='arq-nums'><div class='arq-num arq-heroi arq-n-{cor_da_nota}'><b>{_e(d['nota'])}</b><span>nota, de A a E</span></div>"
            f"<div class='arq-num'><b>{_n(100 * d['razao'], 1)}%</b><span>razão de dívida</span></div>"
            f"<div class='arq-num'><b>{_e(tempo(d['minutos'], hpd))}</b><span>para corrigir tudo</span></div>"
            f"<div class='arq-num'><b>{_e(tempo(d['custoDeReescreverMinutos'], hpd))}</b><span>para reescrever o produto</span></div></div>"
            f"<div class='arq-duas'><div>{tabela}</div>{onde}</div>"
            f"<details class='arq-det'><summary>Como a conta é feita</summary>"
            f"<p><b>Dívida</b> é a soma do tempo estimado para corrigir cada problema da tabela. <b>Custo de reescrever</b> são "
            f"{_n(d['linhasLogicas'])} linhas lógicas a {_n(c['diasPorMilLinhas'])} dias de trabalho por mil linhas, com dia de {_n(hpd)} horas. "
            f"<b>Razão</b> é a dívida dividida pelo custo. <b>Nota</b>: A abaixo de 5%, B abaixo de 10%, C abaixo de 20%, D abaixo de 50%, "
            f"E com 50% ou mais.</p>"
            f"<p>O modelo e as fórmulas de tempo vêm das regras padrão do NDepend. Dois tempos são do depsnitch: os da dependência proibida "
            f"e do tipo com dependências demais. <b>Esta não é a nota que o NDepend daria:</b> o depsnitch marca mais coisa do que as regras dele "
            f"(método a partir de complexidade 16, e não 18; a partir de 6 parâmetros, e não 8), então a dívida aqui sai maior. "
            f"Código gerado por ferramenta fica fora da dívida e do custo.{trocou}</p></details></div>")


def _teto_redondo(v: float) -> float:
    """O primeiro numero "redondo" (1, 2, 2,5, 5 ou 10 vezes uma potencia de dez) que nao fica abaixo de `v`."""
    if v <= 0:
        return 1.0
    potencia = 10 ** math.floor(math.log10(v))
    return next(m * potencia for m in (1, 2, 2.5, 5, 10) if m * potencia >= v - 1e-12)


def tendencia_html(doc: dict) -> str:
    """O cartao da tendencia: a razao de divida ao longo dos pontos do historico, mais a corrida atual.

    Ponto medido com outra regua (limiares, numeros da divida ou numero de regras diferentes dos desta corrida)
    aparece marcado, no desenho e na tabela: a diferenca dele para os outros pode ser da regua, e nao do codigo.
    """
    t = doc.get("tendencia")
    if not t:
        return ""
    arquivo = _e(t.get("arquivo", "depsnitch-historico.json"))
    if t["estado"] == "ilegivel":
        return (f"<div class='cartao largo'><h3>Tendência</h3><p class='vazio'>Não consegui ler o histórico: {_e(t['motivo'])}. "
                "Nada foi desenhado. O resto desta aba não depende dele.</p></div>")
    if t["estado"] == "semHistorico":
        return (f"<div class='cartao largo'><h3>Tendência</h3><p class='vazio'>Este repositório ainda não tem histórico. Rode "
                f"<code>python -m depsnitch executar --historico</code> e faça commit do <code>{arquivo}</code>: a partir do segundo ponto, "
                "este cartão mostra se a dívida está subindo ou descendo. Como fazer: <code>docs/arquitetura.md</code>, \"Tendência\".</p></div>")

    atual = t["atual"]
    pontos = [{**p, "estaCorrida": False} for p in t["pontos"] if p["commit"] != atual.get("commit")]
    serie = pontos + [{**atual, "outraRegua": False, "estaCorrida": True}]
    hpd = (doc.get("divida") or {}).get("constantes", {}).get("horasPorDia", 8)

    # ---- desenho: a razao de divida, um ponto por registro, espacados por igual
    com_razao = [p for p in serie if p.get("razao") is not None]
    desenho = ""
    if len(com_razao) >= 2:
        larg, alt, esq, dir_, topo, base = 760, 250, 52, 70, 18, 40
        maior = max(p["razao"] for p in com_razao) or 0.01
        teto = _teto_redondo(100 * maior * 1.2) / 100       # o eixo fecha num numero redondo, com folga em cima

        def x(i): return esq + i * (larg - esq - dir_) / (len(com_razao) - 1)
        def y(v): return alt - base - v / teto * (alt - topo - base)
        def dia(p): return f"{p['data'][8:10]}/{p['data'][5:7]}/{p['data'][2:4]}"
        grade = "".join(
            f"<line class='arq-grade-l' x1='{esq}' y1='{y(v):.1f}' x2='{larg - dir_}' y2='{y(v):.1f}'/>"
            f"<text class='arq-eixo' x='{esq - 8}' y='{y(v) + 4:.1f}' text-anchor='end'>{_lim(round(100 * v, 2))}%</text>"
            for v in (0, teto / 2, teto))
        linha = " ".join(f"{x(i):.1f},{y(p['razao']):.1f}" for i, p in enumerate(com_razao))
        area = f"{x(0):.1f},{y(0):.1f} {linha} {x(len(com_razao) - 1):.1f},{y(0):.1f}"
        marcas = "".join(
            f"<circle class='arq-ponto{' arq-aviso' if p['outraRegua'] else ''}{' arq-atual' if p['estaCorrida'] else ''}' "
            f"cx='{x(i):.1f}' cy='{y(p['razao']):.1f}' r='{5.5 if p['estaCorrida'] else 4.5}' tabindex='0' "
            f"data-dica='{_e(dia(p))} · commit {_e(p['commit'][:8])} · nota {_e(p.get('nota') or '—')} · razão {_n(100 * p['razao'], 1)}%"
            f"{' · régua diferente' if p['outraRegua'] else ''}{' · esta corrida' if p['estaCorrida'] else ''}' "
            f"aria-label='{_e(dia(p))}, nota {_e(p.get('nota') or '—')}, razão de dívida {_n(100 * p['razao'], 1)}%'/>"
            for i, p in enumerate(com_razao))
        # datas no eixo: todas quando sao poucas; so a primeira e a ultima quando sao muitas
        quais = range(len(com_razao)) if len(com_razao) <= 8 else (0, len(com_razao) - 1)
        datas = "".join(
            f"<text class='arq-eixo' x='{x(i):.1f}' y='{alt - base + 18}' text-anchor='middle'>"
            f"{'esta corrida' if com_razao[i]['estaCorrida'] else _e(dia(com_razao[i]))}</text>" for i in quais)
        ultimo = com_razao[-1]
        desenho = (f"<svg class='arq-svg arq-tendencia' viewBox='0 0 {larg} {alt}' role='img' aria-label='Razão de dívida ao longo dos "
                   f"pontos do histórico. Os mesmos números estão na tabela abaixo.'>{grade}"
                   f"<polygon class='arq-area' points='{area}'/><polyline class='arq-serie' points='{linha}'/>{marcas}{datas}"
                   f"<text class='arq-rot-fim' x='{x(len(com_razao) - 1) + 12:.1f}' y='{y(ultimo['razao']) + 4:.1f}'>"
                   f"{_n(100 * ultimo['razao'], 1)}%</text></svg>"
                   "<p class='arq-legenda'><span class='arq-bola'></span>ponto registrado "
                   "<span class='arq-bola arq-bola-atual'></span>esta corrida "
                   "<span class='arq-bola arq-bola-outra'></span>medido com outra régua</p>")

    # ---- a frase: do primeiro ponto comparavel ate agora
    comparaveis = [p for p in pontos if not p["outraRegua"] and p.get("razao") is not None]
    if comparaveis and atual.get("razao") is not None:
        de, para = comparaveis[0]["razao"], atual["razao"]
        sentido = "subiu" if para > de else "desceu" if para < de else "ficou igual"
        frase = (f"<b>Desde {_e(comparaveis[0]['data'][:10])}, a razão de dívida {sentido}: de {_n(100 * de, 1)}% para {_n(100 * para, 1)}%.</b>"
                 if sentido != "ficou igual" else
                 f"<b>Desde {_e(comparaveis[0]['data'][:10])}, a razão de dívida ficou em {_n(100 * para, 1)}%.</b>")
    else:
        frase = "Ainda não há ponto anterior medido com a mesma régua desta corrida para comparar."
    outras = sum(1 for p in pontos if p["outraRegua"])
    aviso = (f" <b>{_n(outras)} ponto(s) foram medidos com outra régua</b> (limiares, números da dívida ou número de regras diferentes dos "
             "de hoje). Estão marcados: a diferença deles para os outros pode ser da régua, e não do código." if outras else "")

    def linha_da_tabela(p: dict) -> str:
        marca = ("<span class='arq-selo'>esta corrida</span> " if p["estaCorrida"] else "") \
            + ("<span class='arq-selo arq-aviso'>régua diferente</span> " if p["outraRegua"] else "")
        razao = "—" if p.get("razao") is None else f"{_n(100 * p['razao'], 1)}%"
        return (f"<tr><td class='arq-nome'>{marca}{_e(p['data'][:10])}<div class='det'>{_e(p['commit'][:12])}</div></td>"
                f"<td class='num'><b>{_e(p.get('nota') or '—')}</b></td><td class='num'>{razao}</td>"
                f"<td class='num'>{_e(tempo(p.get('dividaMinutos') or 0, hpd))}</td>"
                + "".join(f"<td class='num'>{_n(p.get(c))}</td>" for c in ("linhasLogicas", "ciclosDeNamespace", "metodosAcimaDoLimiar",
                                                                             "tiposAcimaDoLimiar", "ligacoesProibidas")) + "</tr>")

    cab = "".join(f"<th class='num'>{rot}</th>" for rot in ("nota", "razão", "dívida", "linhas lógicas", "ciclos", "métodos acima",
                                                             "tipos acima", "ligações proibidas"))
    tabela = (f"<details class='arq-det'{' open' if len(serie) <= 4 else ''}><summary>Os {_n(len(serie))} pontos em tabela</summary>"
              f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>ponto</th>{cab}</tr></thead>"
              f"<tbody>{''.join(linha_da_tabela(p) for p in reversed(serie))}</tbody></table></div></details>")
    return (f"<div class='cartao largo'><h3>Tendência</h3><p class='cartao-sub'>{frase}{aviso} São {_n(len(pontos))} ponto(s) do "
            f"<code>{arquivo}</code> deste repositório, mais esta corrida.</p>{desenho}{tabela}</div>")


def branch_html(doc: dict) -> str:
    """O bloco do topo: o que esta branch mudou em relacao ao commit base, nas tres coisas que o gate G3 olha.

    Cada numero vem com um sinal (✓ ou ✕) e um rotulo: o estado nunca depende so da cor. As ligacoes novas ja
    descontam as tratadas como renomeacao, para o numero ser o mesmo que o gate usa.
    """
    comp = doc.get("comparacao") or {}
    base = linha_de_base_html(doc)
    if comp.get("estado") != "comparado" or "metodosQueCruzaramLimiar" not in comp:
        return (f"<div class='cartao largo'><h3>O que esta branch mudou</h3>{base}</div>" if base else "")
    novas = renomeadas = 0
    for regra in doc.get("regrasDeCamada", []):
        de_verdade, pares = gates.renomeacoes(regra)
        novas, renomeadas = novas + len(de_verdade), renomeadas + len(pares)
    entraram, sairam = len(comp["namespacesQueEntraramEmCiclo"]), len(comp["namespacesQueSairamDeCiclo"])
    cruzaram = comp["metodosQueCruzaramLimiar"] + comp["tiposQueCruzaramLimiar"]
    pioraram = comp["metodosQuePioraram"] + comp["tiposQuePioraram"]
    sairam_do_limiar = comp["metodosQueSairamDoLimiar"] + comp["tiposQueSairamDoLimiar"]

    def quadro(n: int, rotulo: str, extra: str) -> str:
        estado, sinal, dito = ("erro", "✕", "piorou") if n else ("ok", "✓", "sem mudança para pior")
        return (f"<div class='arq-num arq-n-{estado}'><span class='arq-sinal' aria-hidden='true'>{sinal}</span>"
                f"<b>{_n(n)}</b><span>{rotulo}</span><small>{extra}</small><span class='arq-so-leitor'>{dito}</span></div>")

    quadros = (
        quadro(novas, "ligação(ões) proibida(s) nova(s)",
               f"{_n(comp['ligacoesCorrigidas'] - renomeadas)} corrigida(s)" + (f", {_n(renomeadas)} renomeação(ões)" if renomeadas else ""))
        + quadro(entraram, "namespace(s) que entraram em ciclo", f"{_n(sairam)} saiu(íram) de ciclo")
        + quadro(cruzaram, "método(s) ou tipo(s) que passaram de um limiar",
                 f"{_n(pioraram)} já acima piorou(aram), {_n(sairam_do_limiar)} saiu(íram)"))
    total = novas + entraram + cruzaram
    frase = (f"<b>Esta branch piorou a arquitetura em {_n(total)} ponto(s).</b> Com o gate G3 ligado, a corrida é reprovada. "
             "Cada ponto está marcado mais abaixo, na seção dele." if total else
             "<b>Esta branch não piorou a arquitetura.</b> O que aparece mais abaixo já existia no commit base.")
    return (f"<div class='cartao largo'><h3>O que esta branch mudou</h3><p class='cartao-sub'>{frase}</p>"
            f"<div class='arq-nums'>{quadros}</div>{base}</div>")


def numeros_do_projeto(doc: dict, assembly: str) -> dict:
    """Os numeros de um projeto, tirados do documento do produto. Nada aqui e medido de novo: e outro recorte.

    A divida do projeto e a soma do que os tipos e os metodos dele devem, mais o tempo das ligacoes proibidas que
    saem dele. O ciclo entre namespaces e do produto (um namespace pode estar em dois projetos) e nao entra.
    """
    tipos = [t for t in doc.get("tipos", []) if t.get("assembly") == assembly]
    escritos = [t for t in tipos if not t.get("gerado")]
    metodos = [m for m in doc.get("metodos", []) if m.get("assembly") == assembly and not m.get("gerado")]
    dono = {t["nome"]: t.get("assembly") for t in doc.get("tipos", [])}
    ligacoes = [{**l, "regra": f"{r['de']} não pode usar {r['para']}"}
                for r in doc.get("regrasDeCamada", []) for l in r["ligacoes"] if dono.get(l["de"]) == assembly]
    por_ligacao = ((doc.get("divida") or {}).get("constantes") or {}).get("minutosPorLigacaoProibida", 0)
    devedores = sorted(
        [(f"{m['tipo']}.{m['nome']}", m) for m in metodos if m.get("dividaMinutos")]
        + [(t["nome"], t) for t in escritos if t.get("dividaMinutos")],
        key=lambda par: (-par[1]["dividaMinutos"], par[0]))
    return {
        "tipos": len(tipos), "tiposGerados": len(tipos) - len(escritos),
        "linhasLogicas": sum(t.get("pontosDeSequencia", 0) for t in escritos),
        "dividaMinutos": sum(i.get("dividaMinutos", 0) for _, i in devedores) + por_ligacao * len(ligacoes),
        "metodosAcima": len(metodos), "tiposAcima": sum(1 for t in escritos if t.get("acima")),
        "ligacoes": ligacoes, "devedores": devedores,
        "namespaces": sorted({t["namespace"] for t in tipos}),
        "cruzaram": sum(1 for i in [*metodos, *escritos] if i.get("cruzou")),
        "pioraram": sum(1 for i in [*metodos, *escritos] if i.get("piorou")),
        "ligacoesNovas": sum(1 for l in ligacoes if l.get("estado") == "nova"),
    }


def projeto_html(doc: dict, pacote: dict, quantos: int = 10) -> str:
    """A pagina de um projeto: o mesmo relatorio, so com o que e dele. Fica escondida ate o projeto ser escolhido."""
    nome = pacote["nome"]
    n = numeros_do_projeto(doc, nome)
    divida = doc.get("divida") or {}
    hpd = (divida.get("constantes") or {}).get("horasPorDia", 8)
    total = divida.get("minutos") or 0
    peso = {(d["de"], d["para"]): d["tipos"] for d in doc["dependencias"]["assemblies"]}
    ciclos = {x for c in grafo.ciclos({p["nome"]: set(p["usa"]) for p in doc["assemblies"]}) for x in c}
    classe, zona = _ZONA.get(pacote.get("zonaNoProduto", ""), ("", "—"))
    selos = (f" <span class='arq-selo arq-{classe}'>{_e(zona)}</span>" if classe else "") \
        + (" <span class='arq-selo arq-erro'>↺ em ciclo com outro projeto</span>" if nome in ciclos else "")

    parte = f"{_n(100 * n['dividaMinutos'] / total, 0)}% da dívida do produto" if total else "o produto não tem dívida"
    quadros = (
        f"<div class='arq-num'><b>{_e(tempo(n['dividaMinutos'], hpd))}</b><span>dívida deste projeto</span><small>{parte}</small></div>"
        f"<div class='arq-num'><b>{_n(n['metodosAcima'])}</b><span>método(s) acima de um limiar</span></div>"
        f"<div class='arq-num'><b>{_n(n['tiposAcima'])}</b><span>tipo(s) acima de um limiar</span></div>"
        f"<div class='arq-num{' arq-n-erro' if n['ligacoes'] else ''}'><b>{_n(len(n['ligacoes']))}</b>"
        f"<span>ligação(ões) proibida(s) que saem dele</span></div>")

    comp = doc.get("comparacao") or {}
    if comp.get("estado") == "comparado" and "metodosQueCruzaramLimiar" in comp:
        mudou = n["cruzaram"] + n["ligacoesNovas"]
        branch = (f"<p class='arq-nota'><b>Nesta branch, neste projeto:</b> {_n(n['ligacoesNovas'])} ligação(ões) proibida(s) nova(s), "
                  f"{_n(n['cruzaram'])} método(s) ou tipo(s) que passaram de um limiar e {_n(n['pioraram'])} que já estavam acima e pioraram."
                  + ("" if mudou else " Nada piorou aqui.") + "</p>")
    else:
        branch = ""

    def lista(nomes, par) -> str:
        itens = sorted(nomes, key=lambda o: (-peso.get(par(o), 0), o))
        return "".join(f"<li><span class='arq-nome'>{_e(o)}</span><span class='num'>{_n(peso.get(par(o), 0))} tipo(s)</span></li>"
                       for o in itens) or "<li class='vazio'>ninguém</li>"

    vizinhos = (f"<div class='arq-ficha-cols'><div><h4>Usa ({len(pacote['usa'])})</h4><ul class='arq-lista'>{lista(pacote['usa'], lambda o: (nome, o))}</ul></div>"
                f"<div><h4>É usado por ({len(pacote['usadoPor'])})</h4><ul class='arq-lista'>{lista(pacote['usadoPor'], lambda o: (o, nome))}</ul></div></div>")

    em_ciclo = {x for c in doc["ciclos"]["namespaces"] for x in c}
    do_namespace = {ns["nome"]: ns for ns in doc["namespaces"]}
    linhas_ns = "".join(
        f"<tr><td class='arq-nome'>{_e(ns or NAMESPACE_GLOBAL)}"
        + (" <span class='arq-selo arq-erro'>↺ ciclo</span>" if ns in em_ciclo else "") + "</td>"
        f"<td class='num'>{_n(sum(1 for t in doc['tipos'] if t.get('assembly') == nome and t['namespace'] == ns))}</td>"
        f"<td>{_e(_ZONA.get((do_namespace.get(ns) or {}).get('zonaNoProduto', ''), ('', '—'))[1])}</td></tr>" for ns in n["namespaces"])
    namespaces = (f"<details class='arq-det'{' open' if len(n['namespaces']) <= 8 else ''}><summary>Os {_n(len(n['namespaces']))} namespace(s) deste projeto</summary>"
                  f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>namespace</th><th class='num'>tipos deste projeto</th>"
                  f"<th>zona</th></tr></thead><tbody>{linhas_ns}</tbody></table></div></details>")

    maiores = "".join(
        f"<li><div class='arq-dev-nome'>{_selo_da_branch(item)}<span class='arq-nome' title='{_e(nm)}'>{_e(_nome_de_lista(nm))}</span>"
        + (f"<div class='det'>{_e(item['arquivo'])}:{item['linha']}</div>" if item.get("arquivo") else "") + "</div>"
        f"<span class='arq-dev-tempo'>{_e(tempo(item['dividaMinutos'], hpd))}</span></li>" for nm, item in n["devedores"][:quantos])
    onde = (f"<h4>Onde mexer primeiro: os {min(quantos, len(n['devedores']))} que mais devem, de {_n(len(n['devedores']))}</h4>"
            f"<ol class='arq-devedores'>{maiores}</ol>" if n["devedores"] else
            "<p class='vazio'>Nenhum tipo ou método deste projeto passa de um limiar.</p>")

    proibidas = ""
    if n["ligacoes"]:
        itens = "".join(
            "<li>" + ("<span class='arq-selo arq-erro'>nova</span> " if l.get("estado") == "nova" else "")
            + f"<span class='arq-nome'>{_e(l['de'])}</span> usa <span class='arq-nome'>{_e(l['para'])}</span>"
            f"<div class='det'>{_e(l['regra'])}" + (f" · {_e(l['arquivo'])}:{l['linha']}" if l.get("arquivo") else "") + "</div></li>"
            for l in sorted(n["ligacoes"], key=lambda l: (l.get("estado") != "nova", l["de"], l["para"]))[:quantos])
        resto = f"<p class='arq-nota'>Aparecem as {quantos} primeiras, de {_n(len(n['ligacoes']))}.</p>" if len(n["ligacoes"]) > quantos else ""
        proibidas = f"<h4>Dependências proibidas que saem deste projeto</h4><ul class='arq-regras'>{itens}</ul>{resto}"

    gerados = f", {_n(n['tiposGerados'])} gerado(s) por ferramenta" if n["tiposGerados"] else ""
    return (f"<section class='arq-projeto' data-projeto='{_e(nome)}' hidden><div class='cartao largo'>"
            f"<h3>{_e(nome)}{selos} <button type='button' class='acao' data-arq-projeto='' hidden>← voltar ao produto inteiro</button></h3>"
            f"<p class='cartao-sub'><b>{_n(n['tipos'])}</b> tipo(s){gerados} · <b>{_n(n['linhasLogicas'])}</b> linha(s) lógica(s) · "
            f"<b>{_n(len(n['namespaces']))}</b> namespace(s) · instabilidade <b>{_n(pacote.get('instabilidadeNoProduto'))}</b> · "
            f"abstração <b>{_n(pacote.get('abstracao'))}</b>. É o mesmo relatório, só com o que é deste projeto. "
            f"A dívida dos ciclos entre namespaces é do produto, e não entra aqui.</p>"
            f"<div class='arq-nums'>{quadros}</div>{branch}"
            f"<div class='arq-duas'><div>{onde}{proibidas}</div><div class='arq-lado'>{vizinhos}</div></div>{namespaces}</div></section>")


def pontos_quentes_html(doc: dict, quantos: int = 15) -> str:
    """O cartao dos pontos quentes: arquivos que devem muito e mudam sempre. Vazio em documento sem o campo."""
    pq = doc.get("pontosQuentes")
    if not pq:
        return ""
    if pq.get("estado") != "ok":
        return ("<div class='cartao largo'><h3>Pontos quentes</h3><p class='arq-nota'>Não calculado nesta corrida: "
                f"{_e(pq.get('motivo') or 'sem o histórico do git')}.</p></div>")
    arquivos = pq.get("arquivos") or []
    periodo = (f"Nos {_n(pq['janelaMeses'], 0)} meses antes do commit analisado (desde {_e(pq['desde'])}): "
               f"<b>{_n(pq['commits'], 0)}</b> commits, <b>{_n(pq['arquivosAlterados'], 0)}</b> arquivos alterados.")
    parcial = (" <b>O histórico desta cópia do repositório está incompleto</b> (clone raso): os números de mudança podem estar baixos."
               if pq.get("historicoParcial") else "")
    cab = ("<h3>Pontos quentes</h3><p class='cartao-sub'>Dívida parada num arquivo que ninguém toca custa pouco. A mesma dívida num "
           "arquivo mexido toda semana custa a cada mudança. Aqui estão os arquivos que <b>devem</b> e <b>mudam</b>: o primeiro "
           "é onde arrumar rende mais.</p>")
    if not arquivos:
        return f"<div class='cartao largo'>{cab}<p class='arq-nota'>{periodo}{parcial} Nenhum arquivo de código do produto mudou no período.</p></div>"
    com_divida = [a for a in arquivos if a["dividaMinutos"] > 0]
    maior = max((a["mudancas"] for a in arquivos), default=1) or 1
    linhas = "".join(
        f"<tr><td class='arq-nome mono'>{_e(a['arquivo'])}</td>"
        f"<td class='num'>{_n(a['mudancas'], 0)}</td>"
        f"<td class='arq-parte'><div class='rk-trilho'><span class='rk-barra f-dado' style='width:{100 * a['mudancas'] / maior:.1f}%'></span></div></td>"
        f"<td class='num'>{_n(a['linhasMexidas'], 0)}</td>"
        f"<td class='num'>{tempo(a['dividaMinutos']) if a['dividaMinutos'] else '—'}</td>"
        f"<td class='num'>{_n(a['maiorComplexidade'], 0) if a['maiorComplexidade'] is not None else '—'}</td>"
        f"<td class='num'>{_n(a['linhasLogicas'], 0)}</td></tr>" for a in arquivos[:quantos])
    resto = (f" Aparecem os {quantos} primeiros; os {len(arquivos)} estão em <code>arquitetura.json</code>, campo <code>pontosQuentes</code>."
             if len(arquivos) > quantos else "")
    sem = ("" if com_divida else " Nenhum dos arquivos que mudaram tem dívida: a lista está pela quantidade de mudanças.")
    return (f"<div class='cartao largo'>{cab}<p class='arq-nota'>{periodo}{parcial}{sem}</p>"
            "<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>Arquivo</th><th class='num'>Mudanças</th><th></th>"
            "<th class='num'>Linhas mexidas</th><th class='num'>Dívida</th><th class='num'>Maior complexidade</th>"
            f"<th class='num'>Linhas lógicas</th></tr></thead><tbody>{linhas}</tbody></table></div>"
            "<p class='arq-nota'>Ordenado por mudanças vezes dívida. <b>Mudanças</b> é em quantos commits o arquivo apareceu; "
            f"arquivo renomeado conta como novo. Só entra arquivo de código do produto; nenhum nome de autor é lido.{resto}</p></div>")


def mudam_juntos_html(doc: dict, quantos: int = 15) -> str:
    """O cartao dos arquivos que mudam juntos (AB#77). Vazio em documento sem o campo."""
    mj = doc.get("mudamJuntos")
    if not mj:
        return ""
    cab = ("<h3>Arquivos que mudam juntos</h3><p class='cartao-sub'>Dois arquivos de pastas diferentes que quase sempre mudam "
           "no mesmo commit: quem mexe num mexe no outro, mesmo quando o grafo de dependência não liga os dois. É acoplamento "
           "escondido: vale ver se um deles deveria estar junto do outro, ou se falta algo que os dois compartilham.</p>")
    if mj.get("estado") != "ok":
        return f"<div class='cartao largo'>{cab}<p class='arq-nota'>Não calculado nesta corrida: {_e(mj.get('motivo') or 'sem o histórico do git')}.</p></div>"
    regra = (f"Entram os pares que mudaram juntos em <b>{_n(mj['minimo'], 0)} commits ou mais</b>, e em pelo menos "
             f"<b>{_n(100 * mj['fracao'], 0)}%</b> das mudanças do arquivo que muda menos, nos {_n(mj['janelaMeses'], 0)} meses antes do "
             f"commit analisado (desde {_e(mj['desde'])}). Commit com mais de {_n(mj['maximoPorCommit'], 0)} arquivos não conta: "
             f"{_n(mj['commitsGrandesIgnorados'], 0)} de {_n(mj['commits'], 0)} ficaram de fora.")
    parcial = (" <b>O histórico desta cópia do repositório está incompleto</b> (clone raso): os números podem estar baixos."
               if mj.get("historicoParcial") else "")
    pares = mj.get("pares") or []
    if not pares:
        return f"<div class='cartao largo'>{cab}<p class='arq-nota'>Nenhum par no período. {regra}{parcial}</p></div>"
    linhas = "".join(
        f"<tr><td class='arq-nome mono'>{_e(p['a'])}<br>{_e(p['b'])}</td>"
        f"<td class='num'>{_n(p['juntos'], 0)}</td>"
        f"<td class='num'>{_n(p['mudancasA'], 0)} e {_n(p['mudancasB'], 0)}</td>"
        f"<td class='num'>{_n(100 * p['fracao'], 0)}%</td></tr>" for p in pares[:quantos])
    total = mj.get("total", len(pares))
    resto = (f" Aparecem os {quantos} primeiros de {_n(total, 0)}; os {_n(len(pares), 0)} primeiros estão em <code>arquitetura.json</code>, "
             "campo <code>mudamJuntos</code>." if total > quantos else "")
    return (f"<div class='cartao largo'>{cab}"
            "<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>Os dois arquivos</th><th class='num'>Juntos</th>"
            "<th class='num'>Mudanças de cada um</th><th class='num'>Das mudanças do que muda menos</th></tr></thead>"
            f"<tbody>{linhas}</tbody></table></div><p class='arq-nota'>{regra}{parcial} Só entra arquivo de código do produto; "
            f"nenhum nome de autor é lido. Não entra em gate nem em nota.{resto}</p></div>")


CODIGO_NA_TELA = 40


def mudancas_de_codigo_html(doc: dict) -> str:
    """O cartao "O que mudou no codigo": metodos novos, alterados e removidos, e a API publica que quebrou (ADR-0060).

    Vazio sem comparacao: a linha de base ja diz por que nao houve.
    """
    m = doc.get("mudancasDeCodigo") or {}
    if m.get("estado") not in ("comparado", "semCorpoNaBase"):
        return ""
    t = m["totais"]

    def tile(valor, rotulo, classe=""):
        return f"<div class='arq-tile{' ' + classe if classe else ''}'><b>{_n(valor)}</b><span>{rotulo}</span></div>"

    def lista(titulo, itens, total, com_o_que=False):
        if not total:
            return ""
        linhas = "".join(
            f"<tr><td class='arq-nome' title='{_e(i['tipo'])}'>{_e(_curto(i['tipo'], 60)).replace('.', '.<wbr>')}"
            + (f"<div><b>{_e(_curto(i['metodo'], 70))}</b></div>" if i.get("metodo") else "")
            + (f"<div class='det'>{_e(i['arquivo'])}:{i['linha']}</div>" if i.get("arquivo") else "") + "</td>"
            + (f"<td>{_e(i['oQue'])}</td>" if com_o_que else "") + "</tr>" for i in itens[:CODIGO_NA_TELA])
        resto = (f"<p class='cartao-sub'>Aparecem os {CODIGO_NA_TELA} primeiros de {_n(total)}; a lista vai até 200 no "
                 "<code>arquitetura.json</code>, campo <code>mudancasDeCodigo</code>.</p>") if total > CODIGO_NA_TELA else ""
        cab = "<th>o que</th>" if com_o_que else ""
        return (f"<details class='arq-det'{' open' if com_o_que else ''}><summary>{_e(titulo)} ({_n(total)})</summary>"
                f"<div class='arq-rolagem'><table class='arq-tab'><thead><tr><th>onde</th>{cab}</tr></thead><tbody>{linhas}</tbody></table></div>{resto}</details>")

    sem_corpo = ("<p class='cartao-sub'>O commit base foi lido por uma versão do extrator que não grava a impressão do corpo dos "
                 "métodos: os alterados não aparecem nesta corrida.</p>") if m["estado"] == "semCorpoNaBase" else ""
    quebra = t["apiPublicaQuebrada"]
    return ("<div class='cartao largo'><h3>O que mudou no código</h3>"
            "<p class='cartao-sub'>Métodos novos, alterados e removidos em relação ao commit base, e o que deixou de existir na "
            "<b>API pública</b> (o que outro projeto pode usar: tipo público e, dentro dele, método público ou protegido). "
            "Mudar só de linha não conta como alteração. Não entra em gate.</p>"
            f"<div class='arq-tiles'>{tile(t['metodosNovos'], 'métodos novos')}{tile(t['metodosAlterados'], 'métodos alterados')}"
            f"{tile(t['metodosRemovidos'], 'métodos removidos')}{tile(quebra, 'quebras de API pública', 'arq-tile-erro' if quebra else '')}</div>"
            f"{sem_corpo}"
            + lista("Quebras de API pública", m["apiPublicaQuebrada"], quebra, com_o_que=True)
            + lista("Métodos alterados", m["metodosAlterados"], t["metodosAlterados"])
            + lista("Métodos novos", m["metodosNovos"], t["metodosNovos"])
            + lista("Métodos removidos", m["metodosRemovidos"], t["metodosRemovidos"])
            + "</div>")


def linha_de_base_html(doc: dict) -> str:
    """Uma linha dizendo com que commit a corrida se compara, ou por que nao ha comparacao."""
    lb = doc.get("linhaDeBase")
    if not lb:
        return ""
    if lb.get("estado") == "comBase":
        origem = "lida do cache desta máquina" if lb.get("origem") == "cache" else "lida agora, e guardada em cache para as próximas corridas"
        return (f"<p class='arq-nota'><b>Linha de base:</b> commit <code>{_e(lb['commit'][:12])}</code>, de onde esta branch saiu de "
                f"<code>{_e(lb.get('ramo'))}</code> ({origem}). A arquitetura desse commit, com as regras desta branch, está em "
                "<code>arquitetura-base.json</code>.</p>")
    return f"<p class='arq-nota'><b>Sem linha de base:</b> {_e(lb.get('motivo'))}. Nada nesta aba foi comparado com outro commit.</p>"


def secao(doc: dict | None) -> str:
    """O conteudo da aba Arquitetura. Sem documento, nada: a etapa nao rodou e o aviso do relatorio ja diz."""
    if not doc:
        return ""
    doc = com_namespace_global_nomeado(doc)
    r = doc["resumo"]
    asm, ns = doc["assemblies"], doc["namespaces"]
    limiares = {**metricas.LIMIARES_PADRAO, **(doc.get("limiares") or {})}
    d = limiares["distancia"]
    grafo_asm = grafo_de_dependencia(asm, doc["dependencias"]["assemblies"], abre_projeto=True) if len(asm) > 1 else \
        "<p class='vazio'>Um assembly só: não há dependência entre assemblies a desenhar.</p>"
    if 1 < len(ns) <= LIMITE_DO_GRAFO:
        grafo_ns = "<h4>Entre namespaces</h4>" + grafo_de_dependencia(ns, doc["dependencias"]["namespaces"])
    else:
        grafo_ns = (f"<p class='arq-nota'>São {len(ns)} namespaces: num grafo virariam um novelo. Para eles, use a matriz acima, "
                    "que mostra as mesmas ligações.</p>" if len(ns) > LIMITE_DO_GRAFO else "")
    # O mapa navegavel so existe com JavaScript. Com ele ligado, o grafo fixo sai da tela (continua para quem
    # abre o relatorio sem script, e para corrida gravada antes de o documento trazer as ligacoes entre tipos).
    mapa = relatorio_mapa.html_do_mapa(doc)
    fixo = (f"<p class='cartao-sub'>Quem <b>usa</b> fica à esquerda; quem <b>é usado</b>, à direita. A linha engrossa com o número de "
            f"tipos envolvidos. Em vermelho e com <b>↺</b>, o que está num ciclo. Passe o mouse num bloco para destacar as ligações dele.</p>"
            f"<h4>Entre assemblies</h4>{grafo_asm}{grafo_ns}")
    if mapa:
        grafo_html = ("<p class='cartao-sub'>O produto num desenho só. Cada caixa é um assembly; aberta, mostra os namespaces dele, cada namespace aberto mostra as classes, e cada classe aberta mostra os métodos e as chamadas entre eles. "
                      "Quem <b>usa</b> fica à esquerda de quem <b>é usado</b>; num desenho grande as colunas dobram em faixas, e vale a seta, "
                      "que sempre aponta para quem é usado. A linha engrossa com o número de ligações entre tipos.</p>"
                      f"{mapa}<div class='arq-sem-mapa-js'>{fixo}</div>")
    else:
        grafo_html = fixo
    nao_cobre = "".join(f"<li>{_e(x)}</li>" for x in doc.get("naoCobre", []))
    fora = (f"<p class='arq-nota'>Fora das métricas, por serem de teste: {_e(', '.join(r['assembliesDeTesteIgnorados']))}.</p>"
            if r.get("assembliesDeTesteIgnorados") else "")
    tamanho = (f"<p class='arq-contexto'><b>{_n(r['assemblies'])}</b> assemblies · <b>{_n(r['namespaces'])}</b> namespaces · "
               f"<b>{_n(r['tipos'])}</b> tipos · <b>{_n(r['pontosDeSequencia'])}</b> linhas lógicas</p>")

    secoes = [
        ("branch", "Esta branch", "A comparação com o commit de onde a branch saiu. É o que o gate G3 olha.",
         branch_html(doc) + mudancas_de_codigo_html(doc)),
        ("divida", "Dívida e tendência", "Quanto custaria corrigir tudo o que esta aba aponta, e para onde esse número está indo.",
         divida_html(doc) + tendencia_html(doc)),
        ("camadas", "Camadas e regras", "O desenho que o time declarou no .depsnitch.yml, e o que o código faz de diferente.",
         camadas_html(doc)),
        ("estrutura", "Estrutura", "Quem depende de quem: o equilíbrio de cada pacote, as dependências entre namespaces e os ciclos.",
         f"""<div class='cartao largo'><h3>Equilíbrio dos pacotes</h3>
<p class='cartao-sub'>Cada ponto é um pacote, e o tamanho é o número de tipos. Perto da linha tracejada está o equilíbrio. No canto de baixo,
à esquerda, fica o que é concreto e muito usado: mudar ali atinge o resto. No de cima, à direita, o que é abstrato e ninguém usa.</p>
<p class='arq-legenda'><span class='arq-bola'></span>em equilíbrio <span class='arq-bola arq-bola-erro'></span>zona da dor
<span class='arq-bola arq-bola-aviso'></span>zona da inutilidade · passe o mouse num ponto para ver o nome e os números</p>
<div class='arq-par'>{grafico_abstracao_instabilidade(asm, "Assemblies", d)}{grafico_abstracao_instabilidade(ns, "Namespaces", d)}</div>
{tabela_de_pacotes(asm, "assemblies", d)}{tabela_de_pacotes(ns, "namespaces", d)}</div>
<div class='cartao largo'><h3>Matriz de dependência entre namespaces</h3>{matriz_de_dependencia(ns, doc["dependencias"]["namespaces"])}</div>
<div class='cartao largo'><h3>Grafo de dependência</h3>{grafo_html}</div>
<div class='cartao largo'><h3>Ciclos</h3>{ciclos_html(doc)}</div>"""),
        ("onde", "Onde mexer", "Os tipos e os métodos que mais pedem atenção. Quem passou de um limiar nesta branch vem primeiro.",
         relatorio_calor.html_do_calor(doc)
         + pontos_quentes_html(doc)
         + mudam_juntos_html(doc)
         + codigo_duplicado_html(doc)
         + tipos_que_merecem_olhar(doc["tipos"], limiar_de_dependencias=limiares["dependenciasDoTipo"])
         + tipos_acima_do_limiar(doc["tipos"], limiares=limiares)
         + metodos_que_merecem_olhar(doc.get("metodos", []), limiares=limiares)
         + records_com_muitos_campos(doc)
         + metodos_sem_chamada_html(doc)),
    ]
    presentes = [(sid, titulo, guia, corpo) for sid, titulo, guia, corpo in secoes if corpo.strip()]
    indice = "".join(f"<a href='#arq-{sid}' data-arq-ir='arq-{sid}'>{_e(titulo)}</a>" for sid, titulo, _, _ in presentes)
    blocos = "".join(
        f"<section class='arq-sec' id='arq-{sid}'><header class='arq-sec-cab'><p class='arq-sec-tit'>{_e(titulo)}</p>"
        f"<p class='arq-sec-guia'>{_e(guia)}</p></header>{corpo}</section>" for sid, titulo, guia, corpo in presentes)
    # um projeto so: o seletor e as paginas so existem com mais de um projeto, e so aparecem com JavaScript
    if len(asm) > 1:
        opcoes = "".join(f"<option value='{_e(p['nome'])}'>{_e(p['nome'])} ({_n(p['tipos'])} tipos)</option>"
                         for p in sorted(asm, key=lambda p: p["nome"]))
        seletor = ("<label class='arq-seletor' hidden>Ver <select class='arq-seletor-projeto' aria-label='ver o produto inteiro ou um projeto só'>"
                   f"<option value=''>o produto inteiro</option>{opcoes}</select></label>")
        paginas = "".join(projeto_html(doc, p) for p in sorted(asm, key=lambda p: p["nome"]))
    else:
        seletor = paginas = ""
    return f"""<div class='arq'>
<nav class='arq-indice' aria-label='seções da aba Arquitetura'>{seletor}<span class='arq-indice-links'>{indice}</span></nav>
<div class='arq-produto'>{tamanho}{fora}
{blocos}
<details class='arq-det'><summary>O que esta análise não vê</summary><ul>{nao_cobre}</ul></details></div>
{paginas}</div>"""


CSS = r"""
.arq-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:12px 0}.arq-tile{background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);padding:12px 14px}.arq-tile b{display:block;font-size:1.5rem;font-variant-numeric:tabular-nums}.arq-tile span{font-size:.8rem;color:var(--texto-sutil)}.arq-tile-erro{border-left:4px solid var(--erro)}.arq-det{margin-top:10px}.arq-det summary{cursor:pointer;font-weight:600;color:var(--primaria)}
.arq h3{margin:0 0 4px;font-size:1.05rem;font-weight:700}
.arq h4{margin:16px 0 6px;font-size:.84rem;color:var(--texto-sutil);font-weight:600}
.arq .cartao.largo{margin-bottom:16px}.arq .cartao-sub{max-width:92ch}
.arq-indice{position:sticky;top:46px;z-index:3;display:flex;flex-wrap:wrap;gap:6px;background:var(--fundo);padding:10px 0}
.arq-indice a{font-size:.82rem;font-weight:600;text-decoration:none;color:var(--texto-sutil);border:1px solid var(--borda);
background:var(--superficie);border-radius:999px;padding:5px 12px}
.arq-indice a:hover,.arq-indice a:focus-visible{color:var(--texto);border-color:var(--texto-sutil)}
.arq-indice-links{display:contents}
.arq-seletor{display:flex;align-items:center;gap:8px;font-size:.84rem;font-weight:600;color:var(--texto-sutil);margin-right:8px}
.js [hidden].arq-seletor{display:flex}.js [hidden][data-arq-projeto]{display:inline-block;margin-left:10px}
.arq-seletor select{font:inherit;font-weight:600;color:var(--texto);background:var(--superficie);border:1px solid var(--borda);
border-radius:var(--r1);padding:5px 8px;max-width:320px}
.arq.isolado .arq-produto,.arq.isolado .arq-indice-links{display:none}
.arq-projeto{margin-top:16px}.arq-projeto h3{font-size:1.25rem}
.arq-lista{margin:0;padding:0;list-style:none;max-height:300px;overflow:auto}
.arq-lista li{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--borda);font-size:.85rem}
.arq-lista li:last-child{border-bottom:none}.arq-lista li .num{color:var(--texto-sutil);white-space:nowrap}
.arq-contexto{margin:4px 0 0;font-size:.88rem;color:var(--texto-sutil)}.arq-contexto b{color:var(--texto);font-variant-numeric:tabular-nums}
.arq-sec{margin-top:36px;scroll-margin-top:104px}.arq-sec:first-of-type{margin-top:20px}
.arq-sec-cab{margin:0 0 12px;padding-left:12px;border-left:3px solid var(--marca)}
.arq-sec-tit{margin:0;font-size:1.2rem;font-weight:700;line-height:1.25}
.arq-sec-guia{margin:2px 0 0;font-size:.88rem;color:var(--texto-sutil);max-width:80ch}
.arq-nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:12px 0 4px}
.arq-num{position:relative;background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);padding:14px 16px;min-width:0}
.arq-num b{display:block;font-size:1.7rem;font-weight:700;line-height:1.15}
.arq-num>span:not(.arq-sinal):not(.arq-so-leitor){display:block;font-size:.82rem;color:var(--texto-sutil);margin-top:2px;padding-right:20px}
.arq-num small{display:block;font-size:.76rem;color:var(--texto-sutil);margin-top:8px;padding-top:8px;border-top:1px solid var(--borda)}
.arq-heroi b{font-size:2.6rem}
.arq-n-ok{border-left:4px solid var(--ok)}.arq-n-aviso{border-left:4px solid var(--aviso)}.arq-n-erro{border-left:4px solid var(--erro)}
.arq-sinal{position:absolute;right:12px;top:12px;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;
font-size:.78rem;font-weight:700;color:var(--superficie)}
.arq-n-ok .arq-sinal{background:var(--ok)}.arq-n-erro .arq-sinal{background:var(--erro)}
.arq-so-leitor{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.arq-duas{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:28px;align-items:start;margin-top:16px}
.arq-duas>div:only-child{grid-column:1/-1}.arq-lado h4{margin-top:6px}
.arq-devedores{margin:0;padding:0;list-style:none}
.arq-devedores li{display:flex;gap:12px;justify-content:space-between;align-items:baseline;padding:7px 0;border-bottom:1px solid var(--borda);font-size:.85rem}
.arq-devedores li:last-child{border-bottom:none}
.arq-dev-nome{min-width:0;overflow-wrap:anywhere}.arq-dev-nome .arq-nome{font-weight:600}.arq-dev-tempo{flex:none;font-variant-numeric:tabular-nums;font-weight:600;white-space:nowrap}
.arq-parte{min-width:170px;vertical-align:middle}.arq-parte-in{display:grid;grid-template-columns:1fr 3em;gap:10px;align-items:center}
.f-dado{background:var(--primaria)}
.arq-acima{color:var(--erro,#b3261e)}
.arq-excecoes{margin:.2rem 0;padding-left:1.1rem;list-style:none}.arq-regras{margin:.4rem 0 0;padding-left:1.2rem}.arq-regras>li{margin:.5rem 0}
.arq-ok{color:var(--ok);font-weight:600}
.arq-par{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px;align-items:stretch;margin-top:8px}
.arq-fig{margin:0;border:1px solid var(--borda);border-radius:var(--r2);padding:12px 12px 8px;background:var(--fundo)}
.arq-fig figcaption{font-weight:600;font-size:.88rem;margin-bottom:4px}
.arq-svg{width:100%;max-width:440px;height:auto;display:block;margin:0 auto;font-family:var(--fonte)}
.arq-tendencia{max-width:860px;margin:4px 0 0}
.arq-grafo{display:block;font-family:var(--fonte)}
.arq-quadro{fill:none;stroke:var(--borda)}.arq-grade-l{stroke:var(--borda);stroke-width:1}
.arq-principal{stroke:var(--texto-sutil);stroke-width:1.5;stroke-dasharray:5 4}
.arq-zona{opacity:.1}.arq-zona.arq-erro{fill:var(--erro)}.arq-zona.arq-aviso{fill:var(--aviso)}
.arq-zona-rot,.arq-eixo,.arq-eixo-nome{fill:var(--texto-sutil);font-size:11px}.arq-rot{fill:var(--texto);font-size:11px}
.arq-area{fill:var(--primaria);opacity:.1}
.arq-serie{fill:none;stroke:var(--primaria);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.arq-rot-fim{fill:var(--texto);font-size:12px;font-weight:700}
.arq-ponto{fill:var(--primaria);stroke:var(--superficie);stroke-width:2;opacity:.92}
.arq-ponto.arq-erro{fill:var(--erro)}.arq-ponto.arq-aviso{fill:var(--aviso)}
.arq-tendencia .arq-ponto.arq-aviso{fill:var(--superficie);stroke:var(--aviso);stroke-width:2.5}
.arq-tendencia .arq-ponto.arq-atual{stroke:var(--texto);stroke-width:2}
.arq-ponto:hover,.arq-ponto:focus{opacity:1;stroke:var(--texto);outline:none}
.arq-nota{font-size:.84rem;color:var(--texto-sutil);margin:10px 0 0;max-width:92ch}
.arq-det{margin-top:12px}.arq-det summary{cursor:pointer;font-size:.86rem;font-weight:600;color:var(--primaria)}
.arq-det[open]>summary{margin-bottom:8px}
.arq-rolagem{overflow:auto;max-width:100%}
.arq-tab{width:100%;border-collapse:collapse;font-size:.86rem}.arq-tab td,.arq-tab th{padding:8px 10px}
.arq-nome{max-width:440px;overflow-wrap:break-word}.arq-tab td.arq-nome{min-width:150px}.arq-tab th.num,.arq-tab td.num{white-space:nowrap;width:1%}
.arq-tab .det{overflow-wrap:anywhere}
.arq-selo{display:inline-block;border-radius:999px;padding:1px 8px;font-size:.72rem;font-weight:700;white-space:nowrap;
background:var(--chip-neutro-fundo);color:var(--chip-neutro-texto)}
.arq-selo.arq-erro{background:var(--chip-perigo-fundo);color:var(--chip-perigo-texto)}
.arq-selo.arq-aviso{background:var(--chip-aviso-fundo);color:var(--chip-aviso-texto)}
.arq-legenda{font-size:.8rem;color:var(--texto-sutil);margin:6px 0 8px}
.arq-chave{display:inline-block;width:14px;height:14px;border-radius:3px;vertical-align:-2px;margin:0 4px 0 10px}
.arq-bola{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--primaria);margin:0 6px 0 14px;vertical-align:-1px}
.arq-legenda .arq-bola:first-child{margin-left:0}
.arq-bola-erro{background:var(--erro)}.arq-bola-aviso{background:var(--aviso)}
.arq-bola-atual{box-shadow:0 0 0 2px var(--texto)}
.arq-bola-outra{background:var(--superficie);box-shadow:inset 0 0 0 2.5px var(--aviso)}
.arq-dsm-caixa{max-height:560px;border:1px solid var(--borda);border-radius:var(--r2);padding:0 6px 6px 0}
.arq-dsm{width:auto;border-collapse:separate;border-spacing:2px;font-size:.72rem;font-variant-numeric:tabular-nums}
.arq-dsm td{width:26px;min-width:26px;height:24px;padding:0;text-align:center;vertical-align:middle;border:none;border-radius:3px;background:var(--trilho)}
.arq-dsm th{padding:0 6px;border:none;text-transform:none;letter-spacing:0;font-size:.72rem;white-space:nowrap}
.arq-dsm thead th{position:sticky;top:0;z-index:2;background:var(--superficie);height:28px}
.arq-dsm .arq-col{text-align:center;color:var(--texto-sutil);font-weight:400}
.arq-dsm .arq-lin{text-align:left;font-weight:400;color:var(--texto);position:sticky;left:0;background:var(--superficie);z-index:1}
.arq-dsm thead .arq-canto{left:0;z-index:3}
.arq-idx{display:inline-block;min-width:20px;color:var(--texto-sutil)}
.arq-dsm td.arq-diag{background:var(--borda)}
.arq-f1{background:color-mix(in srgb,var(--primaria) 22%,var(--superficie))!important}
.arq-f2{background:color-mix(in srgb,var(--primaria) 42%,var(--superficie))!important}
.arq-f3{background:color-mix(in srgb,var(--primaria) 66%,var(--superficie))!important;color:var(--superficie)}
.arq-f4{background:var(--primaria)!important;color:var(--superficie)}
.arq-tras{background:var(--erro)!important;color:#fff;font-weight:700}
.arq-aresta{fill:none;stroke:var(--texto-sutil);opacity:.55}.arq-aresta.arq-erro{stroke:var(--erro);opacity:.9}
.arq-seta path{fill:var(--texto-sutil)}.arq-seta.arq-erro path{fill:var(--erro)}
.arq-no rect{fill:var(--superficie);stroke:var(--primaria);stroke-width:1.5}.arq-no.arq-erro rect{stroke:var(--erro);stroke-width:2}
.arq-no text{fill:var(--texto);font-size:11px}.arq-no{cursor:default}
.arq-grafo.foco .arq-aresta,.arq-grafo.foco .arq-no{opacity:.12}
.arq-grafo.foco .arq-aresta.liga{opacity:1;stroke:var(--primaria)}.arq-grafo.foco .arq-aresta.liga.arq-erro{stroke:var(--erro)}
.arq-grafo.foco .arq-no.liga{opacity:1}
.arq-no{cursor:pointer}.arq-no:focus{outline:none}.arq-no:focus-visible rect{stroke-width:3}
.arq-no.fixo rect{stroke-width:3;fill:color-mix(in srgb,var(--primaria) 14%,var(--superficie))}
.arq-no.fora{opacity:.18}
.arq-atalho{stroke-dasharray:5 4}
.js .arq-grafo:not(.todas):not(.foco) .arq-atalho{display:none}
.arq-grafo.foco .arq-atalho:not(.liga){display:none}
.arq-grafo-ctl{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;margin:8px 0 10px;font-size:.84rem;color:var(--texto-sutil)}
.js [hidden].arq-grafo-ctl{display:flex}
.arq-grafo-busca{font:inherit;padding:6px 10px;border:1px solid var(--borda);border-radius:var(--r1);background:var(--superficie);
color:var(--texto);min-width:230px}
.arq-grafo-ctl label{display:flex;align-items:center;gap:6px;cursor:pointer}
.arq-ficha{border:1px solid var(--borda);border-left:4px solid var(--primaria);border-radius:var(--r2);background:var(--fundo);
padding:12px 16px;margin-top:12px}
.arq-ficha-tit{margin:0;font-size:1rem}.arq-ficha-nums{margin:4px 0 0;font-size:.86rem;color:var(--texto-sutil)}
.arq-ficha-nums b{color:var(--texto)}
.arq-ficha-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px 28px;margin-top:6px}
.arq-ficha ul{margin:0;padding:0;list-style:none;max-height:260px;overflow:auto}
.arq-ficha li{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--borda);font-size:.85rem}
.arq-ficha li:last-child{border-bottom:none}.arq-ficha li .num{color:var(--texto-sutil);white-space:nowrap}
.arq-grade{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-bottom:16px}
.arq-grade .arq-nome{overflow-wrap:anywhere;min-width:150px}
.arq-grade .arq-tab th{text-transform:none;letter-spacing:0;font-size:.78rem}.arq-grade .arq-tab td,.arq-grade .arq-tab th{padding:8px 6px}
.arq-ciclos{margin:0;padding-left:18px}.arq-ciclos li{margin:6px 0;overflow-wrap:anywhere}
@media (max-width:900px){.arq-duas{grid-template-columns:1fr}.arq-indice{position:static}}
@media (max-width:700px){.arq-parte .rk-trilho{display:none}.arq-parte{min-width:0}.arq-parte-in{grid-template-columns:1fr}.arq-nums{grid-template-columns:repeat(auto-fit,minmax(140px,1fr))}.arq-heroi b{font-size:2.1rem}}
@media print{.arq-indice{display:none}.arq-dsm-caixa{max-height:none}}
""" + relatorio_mapa.CSS + relatorio_calor.CSS

# O indice da aba rola ate a secao sem mexer no endereco (que e da aba). E o destaque das ligacoes de um bloco do
# grafo, no mouse e no teclado. Sem script, o indice sao links comuns e o grafo continua legivel.
JS = r"""
(function(){
document.addEventListener('click',function(ev){
  var a=ev.target.closest('[data-arq-ir]');if(!a)return;
  var alvo=document.getElementById(a.getAttribute('data-arq-ir'));
  if(alvo){ev.preventDefault();alvo.scrollIntoView({behavior:'smooth',block:'start'})}
});
[].forEach.call(document.querySelectorAll('.arq'),function(arq){
  var sel=arq.querySelector('.arq-seletor-projeto');if(!sel)return;
  function ver(nome){
    sel.value=nome;arq.classList.toggle('isolado',!!nome);
    [].forEach.call(arq.querySelectorAll('.arq-projeto'),function(p){p.hidden=p.getAttribute('data-projeto')!==nome});
    if(nome)window.scrollTo({top:0});
  }
  sel.addEventListener('change',function(){ver(sel.value)});
  arq.addEventListener('click',function(ev){var b=ev.target.closest('[data-arq-projeto]');if(b)ver(b.getAttribute('data-arq-projeto'))});
});
[].forEach.call(document.querySelectorAll('.arq-grafo-caixa'),function(cx){
  var svg=cx.querySelector('.arq-grafo'),fixo=null,soltar=cx.querySelector('.arq-grafo-soltar');
  var nos=[].slice.call(svg.querySelectorAll('.arq-no'));
  function nomeDe(n){return n.getAttribute('data-no')}
  function foco(nome){
    svg.classList.toggle('foco',!!nome);
    [].forEach.call(svg.querySelectorAll('.liga'),function(e){e.classList.remove('liga')});
    if(!nome)return;var vizinhos={};vizinhos[nome]=1;
    [].forEach.call(svg.querySelectorAll('.arq-aresta'),function(a){
      var de=a.getAttribute('data-de'),para=a.getAttribute('data-para');
      if(de===nome||para===nome){a.classList.add('liga');vizinhos[de]=1;vizinhos[para]=1}});
    nos.forEach(function(n){if(vizinhos[nomeDe(n)])n.classList.add('liga')});
  }
  function fixar(nome){
    fixo=fixo===nome?null:nome;
    nos.forEach(function(n){n.classList.toggle('fixo',nomeDe(n)===fixo)});
    [].forEach.call(cx.querySelectorAll('.arq-ficha'),function(f){f.hidden=f.getAttribute('data-ficha')!==fixo});
    if(soltar)soltar.hidden=!fixo;
    foco(fixo);
  }
  nos.forEach(function(n){
    n.addEventListener('mouseenter',function(){if(!fixo)foco(nomeDe(n))});
    n.addEventListener('mouseleave',function(){if(!fixo)foco(null)});
    n.addEventListener('focus',function(){if(!fixo)foco(nomeDe(n))});
    n.addEventListener('blur',function(){if(!fixo)foco(null)});
    n.addEventListener('click',function(ev){ev.stopPropagation();fixar(nomeDe(n))});
    n.addEventListener('keydown',function(ev){
      if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();fixar(nomeDe(n))}
      if(ev.key==='Escape'&&fixo)fixar(fixo)});
  });
  svg.addEventListener('click',function(){if(fixo)fixar(fixo)});
  if(soltar)soltar.addEventListener('click',function(){if(fixo)fixar(fixo)});
  var todas=cx.querySelector('.arq-grafo-todas');
  if(todas)todas.addEventListener('change',function(){svg.classList.toggle('todas',todas.checked)});
  var busca=cx.querySelector('.arq-grafo-busca');
  if(busca)busca.addEventListener('input',function(){
    var q=busca.value.trim().toLowerCase(),achou=[];
    nos.forEach(function(n){var ok=!q||nomeDe(n).toLowerCase().indexOf(q)>=0;n.classList.toggle('fora',!ok);if(ok&&q)achou.push(n)});
    if(!fixo)foco(achou.length===1?nomeDe(achou[0]):null);
  });
});
})();
""" + relatorio_mapa.JS + relatorio_calor.JS
