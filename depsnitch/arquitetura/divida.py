"""Divida tecnica de arquitetura: quanto tempo custaria corrigir o que o depsnitch aponta (ADR-0027).

Cada problema vale um tempo estimado. A soma, dividida pelo custo de reescrever o produto, da a RAZAO de divida;
a razao da a NOTA, de A a E. O modelo e o do NDepend ("Technical Debt", lido em 30/11/2026):

- custo de reescrever: 18 homens-dia por mil linhas logicas;
- nota: A abaixo de 5%, B abaixo de 10%, C abaixo de 20%, D abaixo de 50%, E com 50% ou mais.

Os tempos por problema seguem as formulas das regras padrao do NDepend onde elas existem. Dois sao do depsnitch,
porque o NDepend nao tem regra padrao para eles: a ligacao proibida entre camadas e o tipo com dependencias demais.

ATENCAO: a nota NAO e a do NDepend. As formulas sao dele, mas os limiares do depsnitch sao os da pagina de metricas
(complexidade acima de 15, mais de 5 parametros, LCOM acima de 0,8), e as regras dele disparam mais tarde (17, 8 e
0,91). O depsnitch marca mais coisa, e a divida sai maior para o mesmo codigo.

Codigo gerado por ferramenta nao entra, nem na divida nem no custo: ninguem o escreveu e ninguem vai reescrever.

Tudo aqui e funcao pura. As fontes de cada formula estao em docs/arquitetura.md, secao da divida tecnica.
"""
from __future__ import annotations

DIAS_POR_MIL_LINHAS = 18          # "The default value is 18 man-days"
HORAS_POR_DIA = 8                 # o NDepend tem a configuracao, e a pagina nao diz o padrao: 8 e escolha do depsnitch
MINUTOS_POR_LIGACAO_PROIBIDA = 30          # do depsnitch
MINUTOS_POR_TIPO_COM_DEPENDENCIAS = 60     # do depsnitch
MINUTOS_POR_CICLO = 120                    # ND1401: "Estimated Debt doesn't depend on cycle length"
MINUTOS_POR_CLASSE_BASE = 3                # ND1202: (classes base - 2) * 3 minutos

# Faixas da nota: (limite de cima, fora da faixa; nota). A razao e uma fracao: 0.05 e 5%.
FAIXAS = ((0.05, "A"), (0.10, "B"), (0.20, "C"), (0.50, "D"))

# Os numeros que o repositorio pode trocar no `.depsnitch.yml`, com o valor de partida. As chaves sao as do
# `arquitetura.json` (`divida.constantes`).
CONSTANTES_PADRAO: dict[str, float] = {
    "diasPorMilLinhas": DIAS_POR_MIL_LINHAS,
    "horasPorDia": HORAS_POR_DIA,
    "minutosPorLigacaoProibida": MINUTOS_POR_LIGACAO_PROIBIDA,
    "minutosPorTipoComDependenciasDemais": MINUTOS_POR_TIPO_COM_DEPENDENCIAS,
}

PROBLEMAS = ("metodoGrandeOuComplexo", "metodoComParametrosDemais", "tipoComBaixaCoesao", "herancaFunda",
             "tipoComDependenciasDemais", "cicloEntreNamespaces", "ligacaoProibida")


def linear(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    """A reta que vale `y0` em `x0` e `y1` em `x1`, presa nos dois extremos: abaixo de `x0` vale `y0`, acima de
    `x1` vale `y1`.

    E a leitura do `Linear(x0, y0, x1, y1)` das regras do NDepend, tirada do texto que acompanha cada uma
    ("linear from 1 hour (8 parameters) to 6 hours (40+)"). A pagina dele nao define a funcao.
    """
    if x <= x0:
        return y0
    if x >= x1:
        return y1
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def do_metodo_grande(linhas_logicas: int, complexidade_de_fonte: int | None, complexidade_il: int | None) -> float:
    """ND1003: de 20 minutos a 3 horas, pela nota de complexidade.

    A nota do NDepend e `linhas/2 + complexidade de fonte + complexidade de IL/3 + 3 x aninhamento de IL`. O depsnitch
    nao mede o aninhamento, e a parcela fica de fora: a estimativa sai, no maximo, mais baixa que a dele.
    Complexidade de fonte nao registrada conta zero; a de IL do metodo async ou iterador (AB#128) tambem.
    """
    nota = linhas_logicas / 2 + (complexidade_de_fonte or 0) + (complexidade_il or 0) / 3
    return linear(nota, 30, 20, 400, 180)


def dos_parametros(parametros: int) -> float:
    """ND1004: de 1 hora (8 parametros) a 6 horas (40 ou mais). Com 6 ou 7, que o depsnitch ja marca, fica em 1 hora."""
    return linear(parametros, 8, 60, 40, 360)


def da_coesao(lcom: float | None) -> float:
    """ND1007: de 5 minutos a 4 horas, pela nota `1 / (1,01 - LCOM)`. LCOM de 0,81 da 5 minutos; de 1,0 da 4 horas."""
    if lcom is None:
        return 0.0
    return linear(1 / (1.01 - lcom), 5, 5, 50, 240)


def da_heranca(profundidade: int | None) -> float:
    """ND1202: 3 minutos por classe base alem de duas. O NDepend nao conta as classes base de terceiros; o depsnitch
    conta todas, porque a profundidade que ele mede e a do NDepend para a metrica (com `object`)."""
    return max(0, (profundidade or 0) - 2) * MINUTOS_POR_CLASSE_BASE


def nota_da_razao(razao: float | None) -> str | None:
    """A nota da razao de divida. `None` quando nao ha codigo para medir."""
    if razao is None:
        return None
    return next((nota for limite, nota in FAIXAS if razao < limite), "E")


def calcular(doc: dict, constantes: dict | None = None) -> dict:
    """Calcula a divida do documento de arquitetura, grava em `doc["divida"]` e em cada metodo e tipo
    (`dividaMinutos`), e devolve `doc`.

    Um metodo pode dever por dois motivos (grande ou complexo, e parametros demais), e um tipo por tres (coesao,
    heranca, dependencias): as parcelas somam.

    `constantes` troca os numeros de partida (`CONSTANTES_PADRAO`), chave a chave.
    """
    desconhecidas = sorted(set(constantes or {}) - set(CONSTANTES_PADRAO))
    if desconhecidas:
        raise ValueError(f"constante de divida desconhecida: {', '.join(desconhecidas)}")
    c = {**CONSTANTES_PADRAO, **(constantes or {})}
    por_problema = {p: {"itens": 0, "minutos": 0.0} for p in PROBLEMAS}

    def somar(problema: str, minutos: float) -> float:
        por_problema[problema]["itens"] += 1
        por_problema[problema]["minutos"] += minutos
        return minutos

    for m in doc.get("metodos", []):
        minutos = 0.0
        if not m.get("gerado"):
            # aninhamento e variaveis demais sao o mesmo problema: metodo dificil de entender (ADR-0061)
            if {"complexidadeDeFonte", "complexidadeIl", "linhasLogicas", "aninhamentoDeFonte", "variaveis"} & set(m["acima"]):
                minutos += somar("metodoGrandeOuComplexo",
                                 do_metodo_grande(m["linhasLogicas"], m.get("complexidadeDeFonte"), m["complexidadeIl"]))
            if "parametros" in m["acima"]:
                minutos += somar("metodoComParametrosDemais", dos_parametros(m["parametros"]))
        m["dividaMinutos"] = round(minutos, 1)

    linhas = 0
    for t in doc.get("tipos", []):
        minutos = 0.0
        if not t.get("gerado"):
            linhas += t.get("pontosDeSequencia", 0)
            acima = set(t.get("acima", ()))
            if {"lcom", "lcomHs"} & acima:
                minutos += somar("tipoComBaixaCoesao", da_coesao(t.get("lcom")))
            if "profundidadeDeHeranca" in acima:
                minutos += somar("herancaFunda", da_heranca(t.get("profundidadeDeHeranca")))
            if "dependenciasDoTipo" in acima:
                minutos += somar("tipoComDependenciasDemais", c["minutosPorTipoComDependenciasDemais"])
        t["dividaMinutos"] = round(minutos, 1)

    for _ in (doc.get("ciclos") or {}).get("namespaces", []):
        somar("cicloEntreNamespaces", MINUTOS_POR_CICLO)
    for regra in doc.get("regrasDeCamada", []):
        for _ in range(regra["violacoes"]):
            somar("ligacaoProibida", c["minutosPorLigacaoProibida"])

    total = sum(p["minutos"] for p in por_problema.values())
    custo = linhas / 1000 * c["diasPorMilLinhas"] * c["horasPorDia"] * 60
    razao = total / custo if custo else None
    doc["divida"] = {
        "minutos": round(total),
        "linhasLogicas": linhas,                       # sem as de tipo gerado por ferramenta
        "custoDeReescreverMinutos": round(custo),
        "razao": None if razao is None else round(razao, 4),
        "nota": nota_da_razao(razao),
        "porProblema": [{"problema": p, "itens": v["itens"], "minutos": round(v["minutos"])} for p, v in por_problema.items()],
        # `construtorDeRecordPosicionalConta`: desde a ADR-0058 ele nao conta como parametros demais. Fica escrito aqui
        # porque isto e a regua: ponto do historico medido antes nao tem a chave, e sai marcado como "outra regua".
        "constantes": {**c, "minutosPorCiclo": MINUTOS_POR_CICLO, "minutosPorClasseBaseAlemDeDuas": MINUTOS_POR_CLASSE_BASE,
                       "construtorDeRecordPosicionalConta": False},
    }
    return doc
