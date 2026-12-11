"""As formulas. Cada funcao recebe numeros ou conjuntos e devolve um numero; nenhuma conhece o formato do JSON.

Fonte das definicoes: NDepend, "Code Metrics Definitions" (https://www.ndepend.com/docs/code-metrics),
lida em 24/11/2026. As metricas de pacote sao as de Robert C. Martin ("Agile Software Development", cap. 20).

`None` quer dizer "nao se aplica" (divisao por zero na formula), nunca zero: um tipo sem campo nao tem coesao
zero, ele nao tem coesao a medir.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

# Limiares de partida, os do NDepend. Sao sugestao para ordenar o que olhar, nao sentenca.
LIMIAR_DISTANCIA = 0.7          # "D > 0.7 may be problematic"
LIMIAR_TIPO_CE = 50             # "TypeCe > 50": tipo com dependencias demais
LIMIAR_LCOM = 0.8               # com mais de 10 campos e mais de 10 metodos
LIMIAR_LCOM_HS = 1.0
LIMIAR_LCOM_CAMPOS = 10
LIMIAR_LCOM_METODOS = 10

# Por metodo. O NDepend da dois degraus para cada um; aqui fica o primeiro, que e onde ele comeca a avisar.
LIMIAR_COMPLEXIDADE_DE_FONTE = 15   # "CC > 15 are hard to understand and maintain" (grave acima de 30)
LIMIAR_COMPLEXIDADE_IL = 20         # "ILCC > 20" (grave acima de 40)
LIMIAR_LINHAS_LOGICAS = 20          # "NbLinesOfCode > 20" (grave acima de 40)
LIMIAR_PARAMETROS = 5               # "NbParameters > 5" (grave acima de 8)
LIMIAR_ANINHAMENTO = 4              # "ILNestingDepth > 4" (grave acima de 8); aqui contado no fonte (ADR-0061)
LIMIAR_VARIAVEIS = 8                # "NbVariables > 8" (grave acima de 15)
LIMIAR_PROFUNDIDADE_DE_HERANCA = 6  # "DIT >= 6": a partir de 6 ja avisa (aqui o limiar entra na conta)

# Os limiares que o repositorio do produto pode trocar no `.depsnitch.yml` (ADR-0018), com o valor de partida.
# As chaves sao as do `arquitetura.json`, e sao tambem os nomes que aparecem em `acima`, no metodo e no tipo.
# So entra aqui limiar que alguma lista ou desenho usa de verdade.
LIMIARES_PADRAO: dict[str, float] = {
    "complexidadeDeFonte": LIMIAR_COMPLEXIDADE_DE_FONTE,
    "complexidadeIl": LIMIAR_COMPLEXIDADE_IL,
    "linhasLogicas": LIMIAR_LINHAS_LOGICAS,
    "parametros": LIMIAR_PARAMETROS,
    "aninhamentoDeFonte": LIMIAR_ANINHAMENTO,
    "variaveis": LIMIAR_VARIAVEIS,
    "distancia": LIMIAR_DISTANCIA,
    "profundidadeDeHeranca": LIMIAR_PROFUNDIDADE_DE_HERANCA,
    "dependenciasDoTipo": LIMIAR_TIPO_CE,
    "lcom": LIMIAR_LCOM,
    "lcomHs": LIMIAR_LCOM_HS,
}


def instabilidade(ca: int, ce: int) -> float | None:
    """I = Ce / (Ce + Ca). De 0 (estavel: muitos dependem dele, ele depende de poucos) a 1 (instavel).

    Estavel aqui nao e elogio: quer dizer dificil de mudar, porque a mudanca atinge quem depende.
    """
    return None if ca + ce == 0 else ce / (ca + ce)


def abstracao(tipos_abstratos: int, tipos: int) -> float | None:
    """A = tipos abstratos (interface e classe abstrata) / total de tipos. De 0 (concreto) a 1 (abstrato)."""
    return None if tipos == 0 else tipos_abstratos / tipos


def distancia(a: float | None, i: float | None) -> float | None:
    """D = |A + I - 1|: distancia normalizada da "sequencia principal", a reta A + I = 1.

    Perto de 0 e o equilibrio: o que e estavel e abstrato (da para estender sem mexer), o que e instavel e
    concreto (da para mudar sem atingir ninguem). Os dois cantos ruins:

    - A = 0 e I = 0, "zona da dor": concreto e com muita gente dependendo. Mudar doi;
    - A = 1 e I = 1, "zona da inutilidade": abstrato e sem ninguem usando.

    A pagina do NDepend descreve a metrica e nao imprime a formula; esta e a forma normalizada de Martin.
    """
    return None if a is None or i is None else abs(a + i - 1.0)


def zona(a: float | None, i: float | None, limiar: float = LIMIAR_DISTANCIA) -> str:
    """Em que canto o elemento esta: "dor", "inutilidade", "equilibrio" ou "" quando nao da para dizer."""
    d = distancia(a, i)
    if d is None:
        return ""
    if d <= limiar:
        return "equilibrio"
    return "dor" if a + i < 1.0 else "inutilidade"


def coesao_relacional(relacoes_internas: int, tipos: int) -> float | None:
    """H = (R + 1) / N: R relacoes entre tipos do proprio assembly, N tipos.

    Abaixo de 1,5 os tipos mal se falam (por que estao juntos?); acima de 4,0 estao amarrados demais.
    """
    return None if tipos == 0 else (relacoes_internas + 1) / tipos


def lcom(metodos: int, acessos_por_campo: Sequence[int]) -> float | None:
    """LCOM = 1 - soma(MF) / (M x F). De 0 (todo metodo usa todo campo) a 1 (nenhum metodo usa campo).

    M = metodos do tipo, sem get/set de propriedade nem add/remove de evento; F = campos de instancia, sem o
    campo de propriedade automatica; MF = quantos metodos de M acessam cada campo. Quem aplica as exclusoes e
    quem chama (`analise._metricas_do_tipo`).
    """
    f = len(acessos_por_campo)
    return None if metodos == 0 or f == 0 else 1.0 - sum(acessos_por_campo) / (metodos * f)


def lcom_hs(metodos: int, acessos_por_campo: Sequence[int]) -> float | None:
    """LCOM de Henderson-Sellers = (M - soma(MF)/F) / (M - 1). De 0 a 2; acima de 1 e alarmante."""
    f = len(acessos_por_campo)
    return None if metodos <= 1 or f == 0 else (metodos - sum(acessos_por_campo) / f) / (metodos - 1)


def grupos_de_coesao(metodos: Mapping[str, Iterable[str]], chamadas: Mapping[str, Iterable[str]]) -> int:
    """Quantos grupos de metodos nao se relacionam dentro do tipo (LCOM4, Hitz e Montazeri).

    Dois metodos estao no mesmo grupo se usam um campo em comum ou se um chama o outro. `metodos` e
    `nome -> campos que acessa`; `chamadas` e `nome -> metodos do proprio tipo que chama`.

    1 e o ideal. 2 ou mais quer dizer que o tipo junta responsabilidades que nao conversam e pode ser
    dividido exatamente nesses grupos. E mais facil de agir que o LCOM, que so da um indice. Nao e metrica
    do NDepend; entra como complemento.
    """
    nomes = sorted(metodos)
    pai = {n: n for n in nomes}

    def raiz(n: str) -> str:
        while pai[n] != n:
            pai[n] = pai[pai[n]]
            n = pai[n]
        return n

    def unir(a: str, b: str) -> None:
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            pai[max(ra, rb)] = min(ra, rb)

    por_campo: dict[str, str] = {}
    for n in nomes:
        for campo in metodos[n]:
            if campo in por_campo:
                unir(n, por_campo[campo])
            else:
                por_campo[campo] = n
        for chamado in chamadas.get(n, ()):
            if chamado in pai:
                unir(n, chamado)
    return len({raiz(n) for n in nomes})


def complexidade_il(desvios: int) -> int:
    """Complexidade ciclomatica de IL = 1 + destinos distintos de desvio (definicao do NDepend).

    Sai um pouco acima da de fonte (um `foreach` gera tres destinos). Em metodo async ou iterador o desvio
    esta na maquina de estados, e o numero do corpo proprio fica baixo: para esses, a analise grava `None` e vale a de
    fonte (`analise.complexidade_il_do_metodo`, AB#128).
    """
    return 1 + desvios


def acima_do_limiar(complexidade_de_fonte: int | None, complexidade_il: int | None, linhas_logicas: int, parametros: int,
                    limiares: Mapping[str, float] = LIMIARES_PADRAO, aninhamento: int | None = None,
                    variaveis: int | None = None) -> list[str]:
    """Em quais dos seis limiares por metodo o metodo passa. Lista vazia: nada a olhar.

    `aninhamento` e `variaveis` chegaram depois (ADR-0061): `None` (estrutura antiga) nao passa de nada.

    `None` na complexidade de fonte quer dizer "nao registrada", e nao passa de limiar nenhum. `None` na de IL e nas
    variaveis e o metodo async ou iterador (AB#128): esses dois limiares nao valem para ele.
    Passar e ser MAIOR que o limiar: o metodo que esta exatamente nele nao entra.
    """
    return [nome for nome, valor in (
        ("complexidadeDeFonte", complexidade_de_fonte),
        ("complexidadeIl", complexidade_il),
        ("linhasLogicas", linhas_logicas),
        ("parametros", parametros),
        ("aninhamentoDeFonte", aninhamento),
        ("variaveis", variaveis),
    ) if valor is not None and nome in limiares and valor > limiares[nome]]


def tipo_acima_do_limiar(profundidade_de_heranca: int | None, ce: int, lcom: float | None, lcom_hs: float | None,
                         metodos_na_coesao: int, campos_na_coesao: int,
                         limiares: Mapping[str, float] = LIMIARES_PADRAO) -> list[str]:
    """Em quais dos quatro limiares por tipo o tipo passa. Lista vazia: nada a olhar.

    Cada um segue a frase do NDepend para a metrica:

    - profundidade de heranca: "higher or equal than 6". E o unico em que o proprio limiar ja passa;
    - dependencias do tipo: "TypeCe > 50";
    - LCOM e LCOM HS: maior que o limiar, e so em tipo com mais de 10 campos e mais de 10 metodos. Em tipo
      pequeno o indice salta com um metodo a mais ou a menos, e nao diz nada.

    `None` quer dizer "nao se aplica" ou "nao registrada", e nao passa de limiar nenhum.
    """
    grande = campos_na_coesao > LIMIAR_LCOM_CAMPOS and metodos_na_coesao > LIMIAR_LCOM_METODOS
    acima = []
    if profundidade_de_heranca is not None and profundidade_de_heranca >= limiares["profundidadeDeHeranca"]:
        acima.append("profundidadeDeHeranca")
    if ce > limiares["dependenciasDoTipo"]:
        acima.append("dependenciasDoTipo")
    if grande and lcom is not None and lcom > limiares["lcom"]:
        acima.append("lcom")
    if grande and lcom_hs is not None and lcom_hs > limiares["lcomHs"]:
        acima.append("lcomHs")
    return acima
