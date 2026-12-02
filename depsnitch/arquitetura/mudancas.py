"""Pontos quentes: o codigo que deve muito E muda sempre.

Divida parada num arquivo que ninguem toca custa pouco. A mesma divida num arquivo mexido toda semana custa a cada
mudanca. O ponto quente e o cruzamento dos dois: quantas vezes o arquivo mudou no periodo (do historico do git)
e quanto os tipos dele devem (da analise de arquitetura). A ideia e de Adam Tornhill ("Your Code as a Crime Scene");
a conta aqui e propria e simples, para qualquer pessoa refazer com o `git log` e o `arquitetura.json`.

Funcoes puras: recebem o texto do `git log` e o documento. Nenhum nome de autor e lido: so arquivo e contagem.
"""
from __future__ import annotations

JANELA_EM_MESES = 12
QUANTOS = 30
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
