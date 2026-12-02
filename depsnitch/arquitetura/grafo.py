"""Algoritmos de grafo usados pelas metricas: ciclos, nivel e rank.

Um grafo aqui e um dicionario `no -> conjunto de nos que ele usa`. Todo no que aparece como destino tambem
tem de ser chave (com conjunto vazio, se nao usa ninguem): `completar` garante isso.
"""
from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping

Grafo = Mapping[Hashable, Iterable[Hashable]]


def completar(grafo: Grafo) -> dict[Hashable, set]:
    """Copia o grafo garantindo que todo destino e chave, e tira o laco de um no para ele mesmo."""
    completo: dict[Hashable, set] = {no: {d for d in destinos if d != no} for no, destinos in grafo.items()}
    for destinos in list(completo.values()):
        for d in destinos:
            completo.setdefault(d, set())
    return completo


def componentes_fortes(grafo: Grafo) -> list[list]:
    """Componentes fortemente conexos (Tarjan), cada um ordenado, e a lista ordenada pelo primeiro elemento.

    Dois nos estao no mesmo componente quando um alcanca o outro e vice-versa. Componente com mais de um no
    e um ciclo de dependencia.
    """
    return sorted(_tarjan(grafo), key=lambda c: str(c[0]))


def _tarjan(grafo: Grafo) -> list[list]:
    """Os componentes na ordem em que o Tarjan os fecha: cada um DEPOIS de todos os que ele usa.

    Versao iterativa: grafo de tipos de um produto real estoura a recursao do Python.
    """
    g = completar(grafo)
    indice: dict = {}
    baixo: dict = {}
    na_pilha: set = set()
    pilha: list = []
    componentes: list[list] = []
    contador = 0

    for raiz in sorted(g, key=str):
        if raiz in indice:
            continue
        trabalho = [(raiz, iter(sorted(g[raiz], key=str)))]
        indice[raiz] = baixo[raiz] = contador
        contador += 1
        pilha.append(raiz)
        na_pilha.add(raiz)
        while trabalho:
            no, vizinhos = trabalho[-1]
            avancou = False
            for v in vizinhos:
                if v not in indice:
                    indice[v] = baixo[v] = contador
                    contador += 1
                    pilha.append(v)
                    na_pilha.add(v)
                    trabalho.append((v, iter(sorted(g[v], key=str))))
                    avancou = True
                    break
                if v in na_pilha:
                    baixo[no] = min(baixo[no], indice[v])
            if avancou:
                continue
            trabalho.pop()
            if trabalho:
                pai = trabalho[-1][0]
                baixo[pai] = min(baixo[pai], baixo[no])
            if baixo[no] == indice[no]:
                componente = []
                while True:
                    topo = pilha.pop()
                    na_pilha.discard(topo)
                    componente.append(topo)
                    if topo == no:
                        break
                componentes.append(sorted(componente, key=str))
    return componentes


def ordem_de_dependencia(grafo: Grafo) -> list:
    """Os nos com quem e usado ANTES de quem usa, e os membros de um ciclo lado a lado.

    E a ordem das linhas da matriz de dependencia: com ela, codigo em camadas fica todo de um lado da
    diagonal, e o que cai do outro lado e dependencia "para tras", que so existe dentro de ciclo.
    """
    return [no for componente in _tarjan(grafo) for no in componente]


def camadas(grafo: Grafo) -> dict[Hashable, int]:
    """Camada de cada no para desenhar o grafo: 0 para quem nao usa ninguem do grafo, e 1 + a maior camada
    usada para os outros. Os membros de um ciclo ficam na mesma camada (diferente de `niveis`, que os deixa
    sem numero: aqui todo no precisa de um lugar no desenho)."""
    g = completar(grafo)
    camada: dict[Hashable, int] = {}
    for componente in _tarjan(g):
        membros = set(componente)
        fora = [camada[d] for no in componente for d in g[no] if d not in membros]
        for no in componente:
            camada[no] = 1 + max(fora) if fora else 0
    return camada


def ciclos(grafo: Grafo) -> list[list]:
    """So os componentes com mais de um no: os grupos de elementos que dependem uns dos outros em circulo."""
    return [c for c in componentes_fortes(grafo) if len(c) > 1]


def niveis(grafo: Grafo, usa_terceiros: Mapping[Hashable, bool] | None = None) -> dict[Hashable, int | None]:
    """Nivel de cada no, na definicao do NDepend ("Level").

    - 0 se o no nao usa nada;
    - 1 se so usa elementos de terceiros (fora do grafo);
    - 1 + o maior nivel entre os que ele usa, nos outros casos;
    - None se o no esta num ciclo ou depende, direta ou indiretamente, de um ciclo.

    O nivel diz em que camada o elemento esta: da para montar e testar de baixo para cima. `None` e o sinal
    de que nao existe essa ordem.
    """
    g = completar(grafo)
    terceiros = usa_terceiros or {}
    em_ciclo = {no for c in ciclos(g) for no in c}
    resultado: dict[Hashable, int | None] = {}

    # Ordem topologica pelos componentes: Tarjan devolve cada componente depois dos que ele alcanca,
    # mas a lista vem reordenada por nome; por isso resolvemos por tentativas ate nada mudar.
    pendentes = set(g)
    while pendentes:
        progrediu = False
        for no in sorted(pendentes, key=str):
            if no in em_ciclo:
                resultado[no] = None
            elif any(d in pendentes for d in g[no]):
                continue
            elif any(resultado[d] is None for d in g[no]):
                resultado[no] = None
            elif g[no]:
                resultado[no] = 1 + max(max(resultado[d] for d in g[no]), 0)
            else:
                resultado[no] = 1 if terceiros.get(no) else 0
            pendentes.discard(no)
            progrediu = True
        if not progrediu:  # so acontece se `em_ciclo` estiver errado; nunca deixar em laco infinito
            for no in pendentes:
                resultado[no] = None
            break
    return resultado


def rank(grafo: Grafo, amortecimento: float = 0.85, iteracoes: int = 100, tolerancia: float = 1e-9) -> dict[Hashable, float]:
    """PageRank sobre o grafo de dependencia, com media 1 (o "Rank" do NDepend).

    Um elemento tem rank alto quando muitos dependem dele, ou quando dependem dele elementos de rank alto.
    Um defeito num elemento de rank alto se espalha mais, entao e onde teste e revisao rendem mais.

    Afastamento do NDepend: a documentacao dele diz so "PageRank" e "media 1", sem o fator de amortecimento.
    Aqui e o valor classico, 0,85. Os numeros nao sao comparaveis casa a casa com os dele; a ordem costuma ser.
    """
    g = completar(grafo)
    nos = sorted(g, key=str)
    n = len(nos)
    if n == 0:
        return {}
    valor = {no: 1.0 / n for no in nos}
    for _ in range(iteracoes):
        # no que nao usa ninguem distribui o proprio valor por todos, como no PageRank original
        solto = sum(valor[no] for no in nos if not g[no])
        novo = {no: (1.0 - amortecimento) / n + amortecimento * solto / n for no in nos}
        for no in nos:
            if g[no]:
                parte = amortecimento * valor[no] / len(g[no])
                for d in g[no]:
                    novo[d] += parte
        diferenca = sum(abs(novo[no] - valor[no]) for no in nos)
        valor = novo
        if diferenca < tolerancia:
            break
    return {no: valor[no] * n for no in nos}
