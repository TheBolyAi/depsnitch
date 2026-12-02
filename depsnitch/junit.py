"""`junit.xml` da corrida, gerado do TRX dos testes (AB#10923, ADR-0034).

O `dotnet test` grava um TRX por projeto de teste. O GitLab nao le TRX: le o formato do JUnit, e com ele
mostra os testes no merge request. Aqui cada TRX vira um `<testsuite>`, e cada teste um `<testcase>`.

So sai do TRX o que o JUnit pede: nome do teste, classe, resultado, duracao, mensagem e pilha da falha. O TRX
traz tambem o nome da maquina, o usuario e a saida padrao dos testes; nada disso e copiado. Mensagem e pilha
passam pelo mesmo limpador do `envelope.json`, que tira o caminho da maquina.

Funcoes puras, menos `gravar`.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath

ARQUIVO = "junit.xml"
BRUTO_DE_TESTE = re.compile(r"^testes-(\d+)\.trx$")      # o nome com que a etapa `testes` guarda cada TRX

PASSOU = {"passed", "passedbutrunaborted", "warning", "completed"}
PULADO = {"notexecuted", "inconclusive", "notrunnable", "pending"}
# caractere que o XML 1.0 nao aceita: um deles na mensagem de um teste deixaria o arquivo inteiro ilegivel
_INVALIDO = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
LIMITE_DE_TEXTO = 8000


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _filho(no, nome: str):
    return next((f for f in no if _local(f.tag) == nome), None)


def segundos(duracao: str | None) -> float:
    """`00:00:01.2345678` (hh:mm:ss.fracao) em segundos. Vazio ou ilegivel: 0."""
    m = re.fullmatch(r"(?:(\d+)\.)?(\d+):(\d+):(\d+(?:\.\d+)?)", (duracao or "").strip())
    if not m:
        return 0.0
    dias, h, mi, s = int(m[1] or 0), int(m[2]), int(m[3]), float(m[4])
    return dias * 86400 + h * 3600 + mi * 60 + s


def ler_trx(texto: str) -> dict | None:
    """Do TRX para {"nome", "quando", "testes": [{classe, nome, resultado, segundos, mensagem, pilha}]}.

    `resultado` e "passou", "falhou", "erro" ou "pulado". None quando o texto nao e um TRX legivel.
    """
    try:
        raiz = ET.fromstring((texto or "").lstrip("﻿").encode("utf-8"))
    except (ET.ParseError, ValueError):
        return None
    classes: dict[str, str] = {}
    modulo = ""
    for no in raiz.iter():
        if _local(no.tag) != "UnitTest":
            continue
        metodo = _filho(no, "TestMethod")
        if metodo is not None:
            classes[no.get("id", "")] = metodo.get("className", "")
            modulo = modulo or metodo.get("codeBase", "") or no.get("storage", "")
    testes = []
    for no in raiz.iter():
        if _local(no.tag) != "UnitTestResult":
            continue
        bruto = (no.get("outcome") or "").lower()
        resultado = ("passou" if bruto in PASSOU else "falhou" if bruto == "failed" else "pulado" if bruto in PULADO else "erro")
        mensagem = pilha = ""
        saida = _filho(no, "Output")
        erro = _filho(saida, "ErrorInfo") if saida is not None else None
        if erro is not None:
            m, p = _filho(erro, "Message"), _filho(erro, "StackTrace")
            mensagem, pilha = (m.text or "") if m is not None else "", (p.text or "") if p is not None else ""
        if resultado == "erro" and not mensagem:
            mensagem = f"resultado do teste: {no.get('outcome') or 'desconhecido'}"
        classe, nome = classes.get(no.get("testId", ""), ""), no.get("testName", "")
        if classe and nome.startswith(classe + "."):
            nome = nome[len(classe) + 1:]                 # o xUnit poe a classe no nome do teste; no JUnit ela tem campo proprio
        testes.append({"classe": classe, "nome": nome, "resultado": resultado,
                       "segundos": segundos(no.get("duration")), "mensagem": mensagem, "pilha": pilha})
    tempos = next((n for n in raiz.iter() if _local(n.tag) == "Times"), None)
    return {"nome": PureWindowsPath(modulo.replace("/", "\\")).stem if modulo else "",
            "quando": (tempos.get("start") or "")[:19] if tempos is not None else "", "testes": testes}


def _texto(valor: str, limpa) -> str:
    return _INVALIDO.sub("", limpa(valor or ""))[:LIMITE_DE_TEXTO]


def suite(lido: dict, nome_reserva: str, limpa) -> ET.Element:
    """Um `<testsuite>` do JUnit. `limpa` e a funcao que tira caminho da maquina de um texto."""
    testes = lido["testes"]
    conta = {r: sum(1 for t in testes if t["resultado"] == r) for r in ("falhou", "erro", "pulado")}
    no = ET.Element("testsuite", {
        "name": _texto(lido["nome"] or nome_reserva, limpa), "tests": str(len(testes)), "failures": str(conta["falhou"]),
        "errors": str(conta["erro"]), "skipped": str(conta["pulado"]), "time": f"{sum(t['segundos'] for t in testes):.3f}"})
    if lido["quando"]:
        no.set("timestamp", lido["quando"])
    for t in sorted(testes, key=lambda t: (t["classe"], t["nome"])):
        caso = ET.SubElement(no, "testcase", {"classname": _texto(t["classe"] or lido["nome"] or nome_reserva, limpa),
                                              "name": _texto(t["nome"], limpa), "time": f"{t['segundos']:.3f}"})
        if t["resultado"] == "pulado":
            # o motivo (o `Skip = "..."` do teste) vem na mensagem do resultado; sem ele, a marca fica vazia
            motivo = _texto(t["mensagem"], limpa)[:500]
            ET.SubElement(caso, "skipped", {"message": motivo} if motivo else {})
        elif t["resultado"] in ("falhou", "erro"):
            filho = ET.SubElement(caso, "failure" if t["resultado"] == "falhou" else "error",
                                  {"message": _texto(t["mensagem"], limpa)[:500]})
            filho.text = _texto((t["mensagem"] + "\n" + t["pilha"]).strip(), limpa)
    return no


def montar(trxs: list[tuple[str, str]], limpa) -> tuple[ET.Element | None, list[str]]:
    """De [(nome de reserva, texto do TRX)] para o `<testsuites>`. Devolve tambem os TRX que nao deu para ler.

    None quando nenhum TRX foi lido: sem teste nao ha `junit.xml`.
    """
    raiz = ET.Element("testsuites")
    ilegiveis = []
    for reserva, texto in trxs:
        lido = ler_trx(texto)
        if lido is None:
            ilegiveis.append(reserva)
            continue
        raiz.append(suite(lido, reserva, limpa))
    if not len(raiz):
        return None, ilegiveis
    for campo in ("tests", "failures", "errors", "skipped"):
        raiz.set(campo, str(sum(int(s.get(campo)) for s in raiz)))
    raiz.set("time", f"{sum(float(s.get('time')) for s in raiz):.3f}")
    return raiz, ilegiveis


def gravar(pasta: Path, respostas: list[tuple[str, list]], limpa) -> tuple[Path | None, list[str]]:
    """Grava `junit.xml` na pasta da corrida, dos TRX que a etapa `testes` guardou. (None, ...) se nao havia TRX.

    `respostas` e a lista (etapa, brutos) da corrida; `limpa` e o `envelope.Limpador` dela.
    """
    trxs = []
    for _etapa, brutos in respostas:
        for b in brutos:
            m = BRUTO_DE_TESTE.match(b.nome)
            if m:
                trxs.append((int(m[1]), f"testes-{m[1]}", b.texto))
    raiz, ilegiveis = montar([(nome, texto) for _, nome, texto in sorted(trxs)], limpa.texto)
    if raiz is None:
        return None, ilegiveis
    ET.indent(raiz, space=" ")
    destino = pasta / ARQUIVO
    pasta.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(raiz, encoding="utf-8") + b"\n")
    return destino, ilegiveis
