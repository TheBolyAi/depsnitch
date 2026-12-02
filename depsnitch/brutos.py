"""A pasta `brutos/` da corrida: o que cada ferramenta respondeu, antes de o depsnitch interpretar.

Serve para quem investiga uma duvida: "o depsnitch disse 3 achados; o que a ferramenta disse?".

Entra so a resposta principal de cada etapa (o JSON do gitleaks, o log do build, o TRX dos testes),
com o codigo de saida. Comando auxiliar (restore, docker, git) nao entra.

A resposta e LIMPA antes de gravar (docs/v1, pagina 6): sem autor, e-mail, mensagem e data de commit,
sem nome de maquina e sem caminho de pasta local. Por isso o arquivo nao e byte a byte o que a
ferramenta escreveu: e o que ela disse, sem o que nao pode circular.

Como funciona: a etapa chama `guardar` logo depois de rodar a ferramenta, e a corrida chama `recolher`
quando a etapa termina. Assim a resposta fica guardada tambem quando a etapa falha no meio.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .nucleo import decodificar

PASTA = "brutos"
INDICE = "indice.json"
REDIGIDO = "REDACTED"
# A marca do `envelope.Limpador` (o envelope importa este modulo, e nao o contrario; um teste confere que e a mesma).
_MARCA = "<caminho local>"
_MARCA_EM_XML = "&lt;caminho local&gt;"
_XML = (".trx", ".xml")


@dataclass
class Bruto:
    nome: str                           # nome do arquivo, sem a etapa: "gitleaks.json", "build.log"
    texto: str
    codigo: int | None = None           # codigo de saida da ferramenta; None quando o arquivo nao veio de um processo
    pessoais: tuple[str, ...] = ()      # chaves de JSON que saem inteiras (autor, e-mail, mensagem, data)
    sigilosas: tuple[str, ...] = ()     # chaves de JSON cujo valor vira REDACTED, mesmo que ja venha assim


_caixa: list[Bruto] = []


def guardar(nome: str, texto: str, codigo: int | None = None,
            pessoais: tuple[str, ...] = (), sigilosas: tuple[str, ...] = ()) -> None:
    """Chamado pela etapa, logo depois de a ferramenta responder."""
    _caixa.append(Bruto(nome, texto or "", codigo, pessoais, sigilosas))


def guardar_arquivo(nome: str, caminho: Path, codigo: int | None = None) -> None:
    """Como `guardar`, para resposta que a ferramenta gravou em arquivo. Arquivo que nao existe nao entra."""
    if caminho.is_file():
        guardar(nome, decodificar(caminho.read_bytes()), codigo)


def recolher() -> list[Bruto]:
    """Devolve o que foi guardado desde a ultima chamada, e esvazia."""
    colhidos = list(_caixa)
    _caixa.clear()
    return colhidos


# --------------------------------------------------------------------------- limpeza
# O TRX do `dotnet test` traz o nome da maquina e o usuario em atributos. Dois deles nao tem nome que denuncie:
# o `name` da corrida ("usuario@MAQUINA 2026-11-26 17:06:10") e a pasta de deploy ("usuario_MAQUINA_2026-...").
# Achados numa corrida real em 26/11/2026; os quatro primeiros nomes vieram da leitura do formato.
_ATRIBUTO_PESSOAL = re.compile(r'\b(computerName|runUser|machineName|userName|runDeploymentRoot)="[^"]*"', re.IGNORECASE)
_NOME_DA_CORRIDA = re.compile(r'(<TestRun\b[^>]*?\bname=")[^"]*(")')


def _limpar_json(valor, limpa, pessoais: frozenset[str], sigilosas: frozenset[str]):
    if isinstance(valor, dict):
        return {k: (REDIGIDO if k.lower() in sigilosas else _limpar_json(v, limpa, pessoais, sigilosas))
                for k, v in valor.items() if k.lower() not in pessoais}
    if isinstance(valor, list):
        return [_limpar_json(v, limpa, pessoais, sigilosas) for v in valor]
    if isinstance(valor, str):
        return limpa.texto(valor)
    return valor


def limpar(b: Bruto, limpa) -> str:
    """O texto que vai para o disco. `limpa` tira os caminhos da maquina (`envelope.Limpador`)."""
    if b.nome.endswith(".json"):
        try:
            dados = json.loads(b.texto)
        except (json.JSONDecodeError, TypeError):
            dados = None
        if dados is not None:
            limpo = _limpar_json(dados, limpa, frozenset(k.lower() for k in b.pessoais),
                                 frozenset(k.lower() for k in b.sigilosas))
            return json.dumps(limpo, ensure_ascii=False, indent=1) + "\n"
        if b.pessoais or b.sigilosas:
            # Era para ser JSON com campo pessoal e nao deu para ler: sem saber onde esta o campo, nao grava.
            return "(resposta ilegivel: nao foi gravada, porque pode trazer dado pessoal)\n"
    texto = _ATRIBUTO_PESSOAL.sub(lambda m: f'{m[1]}=""', limpa.texto(b.texto))
    if b.nome.endswith(_XML):
        # A marca que entra no lugar do caminho tem "<" e ">": dentro de um XML ela quebraria o arquivo (visto num
        # produto real em 01/12/2026: teste com nome parecido com caminho, e o TRX guardado nao abria mais).
        texto = texto.replace(_MARCA, _MARCA_EM_XML)
    return _NOME_DA_CORRIDA.sub(r"\1\2", texto)


def gravar(pasta_da_corrida: Path, colhidos: list[tuple[str, list[Bruto]]], limpa) -> Path | None:
    """Grava `brutos/<etapa>.<nome>` de cada resposta e o `brutos/indice.json`. None se nao houve resposta."""
    entradas = []
    destino = pasta_da_corrida / PASTA
    for etapa, brutos in colhidos:
        for b in brutos:
            destino.mkdir(parents=True, exist_ok=True)
            arquivo = f"{etapa}.{b.nome}"
            (destino / arquivo).write_text(limpar(b, limpa), encoding="utf-8", newline="\n")
            entradas.append({"etapa": etapa, "arquivo": arquivo, "codigoSaida": b.codigo})
    if not entradas:
        return None
    (destino / INDICE).write_text(json.dumps(entradas, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8", newline="\n")
    return destino
