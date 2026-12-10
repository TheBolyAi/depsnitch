"""Pontos quentes e arquivos que mudam juntos, lidos do historico do git.

Pontos quentes: o codigo que deve muito E muda sempre.

Divida parada num arquivo que ninguem toca custa pouco. A mesma divida num arquivo mexido toda semana custa a cada
mudanca. O ponto quente e o cruzamento dos dois: quantas vezes o arquivo mudou no periodo (do historico do git)
e quanto os tipos dele devem (da analise de arquitetura). A ideia e de Adam Tornhill ("Your Code as a Crime Scene");
a conta aqui e propria e simples, para qualquer pessoa refazer com o `git log` e o `arquitetura.json`.

Arquivos que mudam juntos (AB#77, decisao do arquiteto em 10/12/2026): dois arquivos de codigo de pastas diferentes que
apareceram juntos em 5 commits ou mais, e em pelo menos metade das mudancas do que muda menos. E acoplamento que o
grafo de dependencia nao mostra: nenhum usa o outro, mas quem mexe num mexe no outro. Commit com mais de 30 arquivos nao
conta (renomeacao em massa, formatacao). So informa; nenhum gate le.

Funcoes puras: recebem o texto do `git log` e o documento. Nenhum nome de autor e lido: so arquivo e contagem.
"""
from __future__ import annotations

import posixpath
from itertools import combinations

JANELA_EM_MESES = 12
QUANTOS = 30
JUNTOS_MINIMO = 5             # vezes no mesmo commit
JUNTOS_FRACAO = 0.5           # das mudancas do arquivo que muda menos
JUNTOS_MAXIMO_POR_COMMIT = 30  # commit maior que isso nao conta
MARCA = "@@"          # o que o `--format` poe na frente de cada commit, para separar um do outro
# O comando que produz o texto que `ler_log` entende. `--no-renames`: arquivo renomeado conta como apagado e criado.
FORMATO_DO_LOG = ["--no-renames", "--numstat", f"--format={MARCA}%H"]


def ler_log(texto: str) -> tuple[dict[str, dict], int]:
    """Do `git log --numstat` para ({arquivo: {"mudancas", "linhas"}}, numero de commits).

    `mudancas` e em quantos commits o arquivo apareceu; `linhas`, a soma de linhas postas e tiradas. Arquivo
    binario (o git escreve "-") conta a mudanca e zero linha.
    """
    por_arquivo: dict[str, dict] = {}
    commits = 0
    for linha in (texto or "").splitlines():
        if linha.startswith(MARCA):
            commits += 1
            continue
        partes = linha.split("\t")
        if len(partes) != 3 or not partes[2]:
            continue
        postas, tiradas, arquivo = partes
        item = por_arquivo.setdefault(arquivo.replace("\\", "/"), {"mudancas": 0, "linhas": 0})
        item["mudancas"] += 1
        item["linhas"] += (int(postas) if postas.isdigit() else 0) + (int(tiradas) if tiradas.isdigit() else 0)
    return por_arquivo, commits


def ler_commits(texto: str) -> list[list[str]]:
    """Do mesmo `git log --numstat` de `ler_log`: a lista de arquivos de cada commit, na ordem do log."""
    commits: list[list[str]] = []
    for linha in (texto or "").splitlines():
        if linha.startswith(MARCA):
            commits.append([])
            continue
        partes = linha.split("\t")
        if len(partes) == 3 and partes[2] and commits:
            commits[-1].append(partes[2].replace("\\", "/"))
    return commits


def arquivos_de_codigo(doc: dict) -> set[str]:
    """Os arquivos que tem tipo escrito a mao no produto (o gerado por ferramenta fica de fora)."""
    return {(t.get("arquivo") or "").replace("\\", "/") for t in doc.get("tipos") or [] if t.get("arquivo") and not t.get("gerado")}


def mudam_juntos(doc: dict, commits: list[list[str]], minimo: int = JUNTOS_MINIMO, fracao: float = JUNTOS_FRACAO,
                 maximo_por_commit: int = JUNTOS_MAXIMO_POR_COMMIT, quantos: int = QUANTOS) -> dict:
    """Os pares de arquivos de codigo, de pastas diferentes, que mudam juntos. O par que mais muda junto primeiro.

    So contam os commits com ate `maximo_por_commit` arquivos (de qualquer tipo); as mudancas de cada arquivo sao
    contadas nesses mesmos commits. `fracao` do par = vezes juntos / mudancas do arquivo que muda menos.
    """
    codigo = arquivos_de_codigo(doc)
    mudancas_por_arquivo: dict[str, int] = {}
    juntos: dict[tuple[str, str], int] = {}
    contados = ignorados = 0
    for arquivos in commits:
        if len(arquivos) > maximo_por_commit:
            ignorados += 1
            continue
        contados += 1
        deste = sorted(set(a for a in arquivos if a in codigo))
        for a in deste:
            mudancas_por_arquivo[a] = mudancas_por_arquivo.get(a, 0) + 1
        for a, b in combinations(deste, 2):
            if posixpath.dirname(a) != posixpath.dirname(b):
                juntos[(a, b)] = juntos.get((a, b), 0) + 1
    pares = []
    for (a, b), n in juntos.items():
        menor = min(mudancas_por_arquivo[a], mudancas_por_arquivo[b])
        if n >= minimo and n / menor >= fracao:
            pares.append({"a": a, "b": b, "juntos": n, "mudancasA": mudancas_por_arquivo[a],
                          "mudancasB": mudancas_por_arquivo[b], "fracao": round(n / menor, 2)})
    pares.sort(key=lambda p: (-p["juntos"], -p["fracao"], p["a"], p["b"]))
    return {"minimo": minimo, "fracao": fracao, "maximoPorCommit": maximo_por_commit, "commitsContados": contados,
            "commitsGrandesIgnorados": ignorados, "total": len(pares), "pares": pares[:quantos]}


def pontos_quentes(doc: dict, por_arquivo: dict[str, dict], quantos: int = QUANTOS) -> list[dict]:
    """Os arquivos de codigo do produto que mudaram no periodo, o mais quente primeiro.

    Um arquivo entra se tem tipo escrito a mao (gerado por ferramenta fica de fora) e mudou pelo menos uma vez.
    `pontuacao` = mudancas x divida em minutos: e so para ordenar, nao e uma medida. Arquivo sem divida fica com
    zero e vai para o fim, por mais que mude: muito mexido e sem divida e codigo saudavel em uso.
    """
    por_fonte: dict[str, dict] = {}
    for t in doc.get("tipos") or []:
        arquivo = (t.get("arquivo") or "").replace("\\", "/")
        if not arquivo or t.get("gerado"):
            continue
        f = por_fonte.setdefault(arquivo, {"tipos": 0, "dividaMinutos": 0.0, "maiorComplexidade": None, "linhasLogicas": 0})
        f["tipos"] += 1
        f["dividaMinutos"] += t.get("dividaMinutos") or 0
        f["linhasLogicas"] += t.get("pontosDeSequencia") or 0
        cx = t.get("maiorComplexidadeDeFonte")
        if cx is not None and (f["maiorComplexidade"] is None or cx > f["maiorComplexidade"]):
            f["maiorComplexidade"] = cx
    linhas = []
    for arquivo, f in por_fonte.items():
        m = por_arquivo.get(arquivo)
        if not m or not m["mudancas"]:
            continue
        divida = round(f["dividaMinutos"], 1)
        linhas.append({"arquivo": arquivo, "mudancas": m["mudancas"], "linhasMexidas": m["linhas"], "dividaMinutos": divida,
                       "maiorComplexidade": f["maiorComplexidade"], "linhasLogicas": f["linhasLogicas"], "tipos": f["tipos"],
                       "pontuacao": round(m["mudancas"] * divida, 1)})
    linhas.sort(key=lambda l: (-l["pontuacao"], -l["mudancas"], l["arquivo"]))
    return linhas[:quantos]


def desde(data_do_commit: str, meses: int = JANELA_EM_MESES) -> str:
    """A data (AAAA-MM-DD) de `meses` antes do commit analisado. "" se a data nao e ISO.

    Conta a partir do commit, e nao de hoje: a mesma corrida refeita amanha da o mesmo resultado.
    """
    try:
        ano, mes, dia = (int(p) for p in data_do_commit[:10].split("-"))
    except ValueError:
        return ""
    total = ano * 12 + (mes - 1) - meses
    ano, mes = divmod(total, 12)
    return f"{ano:04d}-{mes + 1:02d}-{min(dia, 28):02d}"
