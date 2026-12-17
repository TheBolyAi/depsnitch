"""Configuracao do produto: o arquivo `.depsnitch.yml` na raiz do repositorio analisado (docs/v1, paginas 2 e 4).

O dev na maquina dele e o job da esteira leem o MESMO arquivo, do commit que esta sendo analisado. Mudar a
configuracao e mudar o repositorio do produto, por merge request.

Aqui so ha leitura e validacao, em funcoes puras: recebem o texto do arquivo e devolvem o perfil pronto ou a
lista do que esta errado. Quem le o disco e quem decide o codigo de saida e o `__main__`.

O perfil devolvido tem o mesmo formato dos arquivos de `perfis/` (que continuam valendo com `--perfil`),
para as etapas nao precisarem saber de onde a configuracao veio.
"""
from __future__ import annotations

import difflib
import math
import re

import yaml

from . import gates
from .arquitetura import divida, metricas

ARQUIVO = ".depsnitch.yml"

# O que roda quando o `.depsnitch.yml` nao lista etapas: tudo o que a V1 faz para .NET (docs/v1/01-escopo.md).
ETAPAS_PADRAO = ("segredos", "dependencias", "dependencias-dotnet", "sast-dotnet", "testes", "sbom", "estrutura")
# Todas as etapas que o arquivo aceita: as de partida, a `sast` (front) e a `cobertura`. O `doutor` e a corrida usam esta lista.
ETAPAS_CONHECIDAS = frozenset(ETAPAS_PADRAO) | {"sast", "cobertura"}
# As etapas que leem `dotnet.solution`. Sem nenhuma delas na lista, o `.depsnitch.yml` nao precisa declarar solution.
ETAPAS_QUE_LEEM_A_SOLUTION = ("dependencias-dotnet", "sast-dotnet", "testes", "sbom", "estrutura")

# Limiares de arquitetura que o `.depsnitch.yml` pode trocar (ADR-0018): a chave no arquivo e a chave no
# `arquitetura.json`. No arquivo o nome segue o resto dele (`test_projects`); no JSON, o resto do JSON.
LIMIARES_DE_ARQUITETURA = {
    "complexidade_de_fonte": "complexidadeDeFonte",
    "complexidade_il": "complexidadeIl",
    "linhas_logicas": "linhasLogicas",
    "parametros": "parametros",
    "aninhamento": "aninhamentoDeFonte",
    "variaveis": "variaveis",
    "distancia": "distancia",
    "profundidade_de_heranca": "profundidadeDeHeranca",
    "dependencias_do_tipo": "dependenciasDoTipo",
    "lcom": "lcom",
    "lcom_hs": "lcomHs",
}
# Metrica que tem teto: limiar acima dele nunca seria passado, e so pode ser engano.
TETO_DO_LIMIAR = {"distancia": 1, "lcom": 1, "lcom_hs": 2}

# Numeros da conta da divida que o `.depsnitch.yml` pode trocar (ADR-0027): a chave no arquivo e a chave no
# `arquitetura.json`. As formulas que vem das regras do NDepend nao estao aqui: ficam fixas.
NUMEROS_DA_DIVIDA = {
    "dias_por_mil_linhas": "diasPorMilLinhas",
    "horas_por_dia": "horasPorDia",
    "minutos_por_ligacao_proibida": "minutosPorLigacaoProibida",
    "minutos_por_tipo_com_dependencias_demais": "minutosPorTipoComDependenciasDemais",
}

EXEMPLO = """\
dotnet:
  solution: <arquivo>.sln
politica:
  modo: portao        # ou "relatorio": mostra tudo e nao barra
  regras: [G1, G2]
"""


class ErroDeConfiguracao(Exception):
    """O `.depsnitch.yml` nao existe, nao e YAML ou nao diz o minimo. A mensagem e para o dev ler."""


def ler(texto: str | None, etapas_conhecidas: frozenset[str] | set[str]) -> dict:
    """Do texto do `.depsnitch.yml` para o perfil, com os padroes aplicados. Levanta ErroDeConfiguracao.

    `texto` e None quando o arquivo nao existe no commit analisado.
    """
    if texto is None:
        raise ErroDeConfiguracao(
            f"o repositorio nao tem {ARQUIVO} na raiz, no commit analisado. Crie o arquivo, faca commit e rode de novo:\n\n{EXEMPLO}")
    try:
        dados = yaml.safe_load(texto)
    except yaml.YAMLError as exc:
        raise ErroDeConfiguracao(f"{ARQUIVO} nao e YAML valido: {str(exc).splitlines()[0]}") from None
    if not isinstance(dados, dict):
        raise ErroDeConfiguracao(f"{ARQUIVO} esta vazio ou nao e um mapa de chaves. Exemplo:\n\n{EXEMPLO}")

    problemas = _problemas(dados, etapas_conhecidas)
    if problemas:
        raise ErroDeConfiguracao(f"{ARQUIVO} invalido: " + "; ".join(problemas))

    perfil = dict(dados)
    perfil.setdefault("etapas", list(ETAPAS_PADRAO))
    return perfil


NOME_ACEITO = re.compile(r"[\w .-]{1,80}")

# AB#79: chave que o arquivo aceita, por bloco. Chave desconhecida e erro, e nao aviso: `politca:` no lugar de `politica:`
# ignorada em silencio deixava o projeto sem gate, e ninguem percebia. O bloco `arquitetura` tem a validacao dele.
CHAVES = ("nome", "etapas", "dotnet", "sast", "politica", "arquitetura", "timeouts")
CHAVES_DE_BLOCO = {
    "dotnet": ("solution", "test_projects"),
    "sast": ("caminho", "regras"),
    "politica": ("modo", "regras", "g4"),
    "timeouts": ("segredos", "dependencias", "sast", "testes", "estrutura", "cobertura"),
}


def _sugestao(chave: str, aceitas) -> str:
    parecida = difflib.get_close_matches(chave, aceitas, n=1, cutoff=0.6)
    return f" (quis dizer {parecida[0]}?)" if parecida else ""


def chaves_desconhecidas(dados: dict) -> list[str]:
    """As chaves que o depsnitch nao conhece, no primeiro nivel e dentro de dotnet, sast, politica e timeouts."""
    problemas = []
    fora = [str(k) for k in dados if k not in CHAVES and k != "ambiente"]   # ambiente tem mensagem propria
    if fora:
        problemas.append("chaves desconhecidas no .depsnitch.yml: "
                         + ", ".join(f"{k}{_sugestao(k, CHAVES)}" for k in fora)
                         + f" (aceitas: {', '.join(CHAVES)})")
    for bloco, aceitas in CHAVES_DE_BLOCO.items():
        corpo = dados.get(bloco)
        if not isinstance(corpo, dict):
            continue
        fora = [str(k) for k in corpo if k not in aceitas]
        if fora:
            problemas.append(f"chaves desconhecidas em {bloco}: "
                             + ", ".join(f"{k}{_sugestao(k, aceitas)}" for k in fora)
                             + f" (aceitas: {', '.join(aceitas)})")
    return problemas


def _erros_de_timeouts(bloco) -> list[str]:
    if bloco is None:
        return []
    if not isinstance(bloco, dict):
        return ["timeouts tem de ser um mapa de etapa para segundos"]
    return [f"timeouts.{k} tem de ser um numero de segundos maior que zero (veio {v!r})"
            for k, v in bloco.items() if k in CHAVES_DE_BLOCO["timeouts"]
            and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0)]


def _problemas(dados: dict, etapas_conhecidas) -> list[str]:
    problemas = chaves_desconhecidas(dados) + _erros_de_timeouts(dados.get("timeouts"))
    if dados.get("sast") is not None and not isinstance(dados["sast"], dict):
        problemas.append("sast tem de ser um mapa com caminho e regras")
    nome = dados.get("nome")
    if nome is not None and (not isinstance(nome, str) or not NOME_ACEITO.fullmatch(nome) or nome.strip(". ") == ""):
        # o nome vira nome de pasta e de arquivo: barra, dois-pontos ou ".." levariam a corrida para fora da pasta de saida
        problemas.append("nome so pode ter letras, numeros, espaco, ponto, hifen e sublinhado (ate 80 caracteres)")
    if "ambiente" in dados:
        # AB#10979: a lista de variaveis que o build do produto recebe nao pode vir do proprio produto. Uma branch poderia
        # acrescentar ali o nome de uma credencial de quem roda, e o build dela passaria a le-la.
        problemas.append("a chave ambiente nao vale no .depsnitch.yml: quem libera variavel para o build e quem roda, "
                         "com --permitir-ambiente NOME (docs/referencia.md, secao 9)")
    dotnet = dados.get("dotnet")
    # A solution so e exigida quando alguma etapa pedida a le. Um `.depsnitch.yml` so com `segredos` (o da raiz de um
    # monorepo, por exemplo) nao tem solution para declarar. Sem `etapas`, valem todas: ai a solution e exigida.
    pedidas = dados.get("etapas") if isinstance(dados.get("etapas"), list) else list(ETAPAS_PADRAO)
    precisam = [e for e in pedidas if e in ETAPAS_QUE_LEEM_A_SOLUTION]
    tem_solution = isinstance(dotnet, dict) and isinstance(dotnet.get("solution"), str) and bool(dotnet["solution"].strip())
    if dotnet is not None and not isinstance(dotnet, dict):
        problemas.append("dotnet tem de ser um mapa de chaves (dotnet.solution, dotnet.test_projects)")
    elif not tem_solution and (precisam or (isinstance(dotnet, dict) and "solution" in dotnet)):
        problemas.append("falta dotnet.solution (o caminho da solution, a partir da raiz do repositorio)"
                         + (f"; quem precisa dela: {', '.join(precisam)}" if precisam and dados.get("etapas") is not None else ""))
    elif isinstance(dotnet, dict) and "test_projects" in dotnet and not isinstance(dotnet["test_projects"], list):
        problemas.append("dotnet.test_projects, quando existe, tem de ser uma lista")
    etapas = dados.get("etapas")
    if etapas is not None:
        if not isinstance(etapas, list) or not etapas:
            problemas.append("etapas, quando existe, tem de ser uma lista com ao menos uma etapa")
        else:
            desconhecidas = [str(e) for e in etapas if e not in etapas_conhecidas]
            if desconhecidas:
                # Etapa desconhecida ignorada em silencio seria verificacao que nao rodou sem ninguem saber.
                problemas.append(f"etapas desconhecidas: {', '.join(desconhecidas)} (aceitas: {', '.join(sorted(etapas_conhecidas))})")
    problemas += erros_de_arquitetura(dados)
    if dados.get("politica") is not None and not isinstance(dados["politica"], dict):
        problemas.append("politica tem de ser um mapa com modo e regras")
    else:
        problemas += gates.erros_de_politica(dados)
    return problemas


def erros_de_arquitetura(dados: dict) -> list[str]:
    """O que esta errado no bloco `arquitetura` do perfil. Lista vazia: o bloco esta certo, ou nao existe.

    Chave desconhecida e erro, e nao aviso: limiar com nome errado que fosse ignorado deixaria o dev achando
    que apertou a regua, com a lista saindo pela de partida.
    """
    bloco = dados.get("arquitetura")
    if bloco is None:
        return []
    if not isinstance(bloco, dict):
        return ["arquitetura tem de ser um mapa, com as chaves limiares, camadas, proibido e divida"]
    problemas = []
    sobrando = sorted(str(k) for k in bloco if k not in ("limiares", "camadas", "proibido", "divida"))
    if sobrando:
        problemas.append(f"chaves desconhecidas em arquitetura: {', '.join(sobrando)} (aceitas: limiares, camadas, proibido, divida)")
    problemas += _erros_de_divida(bloco.get("divida"))
    problemas += _erros_de_camadas(bloco.get("camadas"))
    problemas += _erros_de_proibido(bloco.get("proibido"), bloco.get("camadas"))
    limiares = bloco.get("limiares")
    if limiares is None:
        return problemas
    if not isinstance(limiares, dict):
        return problemas + ["arquitetura.limiares tem de ser um mapa de limiar para numero"]
    desconhecidos = sorted(str(k) for k in limiares if k not in LIMIARES_DE_ARQUITETURA)
    if desconhecidos:
        problemas.append(f"limiares desconhecidos em arquitetura.limiares: {', '.join(desconhecidos)} "
                         f"(aceitos: {', '.join(LIMIARES_DE_ARQUITETURA)})")
    for chave in LIMIARES_DE_ARQUITETURA:
        if chave not in limiares:
            continue
        valor = limiares[chave]
        # `true` e numero para o Python (vale 1); num limiar e engano de digitacao.
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or valor <= 0:
            problemas.append(f"arquitetura.limiares.{chave} tem de ser um numero maior que zero (veio {valor!r})")
        elif valor > TETO_DO_LIMIAR.get(chave, math.inf):
            problemas.append(f"arquitetura.limiares.{chave} vai de 0 a {TETO_DO_LIMIAR[chave]} (veio {valor!r}): "
                             "a metrica nunca passa disso, e o limiar nao pegaria nada")
    return problemas


def limiares_de_arquitetura(perfil: dict) -> dict[str, float]:
    """Os limiares de arquitetura da corrida, com as chaves do `arquitetura.json`: os de partida, trocados
    pelos que o perfil declara. Levanta ErroDeConfiguracao se o bloco estiver errado.

    A etapa chama isto mesmo depois do `ler`, porque o perfil de `perfis/` (forma antiga) nao passa por la.
    """
    problemas = erros_de_arquitetura(perfil)
    if problemas:
        raise ErroDeConfiguracao("; ".join(problemas))
    declarados = (perfil.get("arquitetura") or {}).get("limiares") or {}
    return {**metricas.LIMIARES_PADRAO, **{LIMIARES_DE_ARQUITETURA[k]: v for k, v in declarados.items()}}


def _erros_de_camadas(camadas) -> list[str]:
    """O que esta errado em `arquitetura.camadas`, so pelo formato. Se os nomes existem no produto, quem
    confere e a etapa, depois de ler o binario (`depsnitch.arquitetura.camadas`)."""
    if camadas is None:
        return []
    if not isinstance(camadas, dict):
        return ["arquitetura.camadas tem de ser um mapa: o nome da camada e, embaixo, assemblies ou namespaces"]
    problemas = []
    dono_do_assembly: dict[str, str] = {}
    for nome, corpo in camadas.items():
        onde = f"arquitetura.camadas.{nome}"
        if not isinstance(nome, str) or not nome.strip():
            problemas.append(f"nome de camada invalido em arquitetura.camadas: {nome!r} (use um texto, como dominio)")
            continue
        if not isinstance(corpo, dict):
            problemas.append(f"{onde} tem de ser um mapa com assemblies ou namespaces")
            continue
        sobrando = sorted(str(k) for k in corpo if k not in ("assemblies", "namespaces"))
        if sobrando:
            problemas.append(f"chaves desconhecidas em {onde}: {', '.join(sobrando)} (aceitas: assemblies, namespaces)")
        itens = 0
        for chave in ("assemblies", "namespaces"):
            lista = corpo.get(chave)
            if lista is None:
                continue
            if not isinstance(lista, list) or not all(isinstance(x, str) and x.strip() for x in lista):
                problemas.append(f"{onde}.{chave} tem de ser uma lista de nomes")
                continue
            itens += len(lista)
            for x in lista:
                if chave == "assemblies":
                    if "*" in x:
                        problemas.append(f"{onde}.assemblies: '{x}' tem '*'. Assembly e pelo nome exato; "
                                         "para pegar varios de uma vez, use namespaces")
                    elif dono_do_assembly.setdefault(x, nome) != nome:
                        problemas.append(f"o assembly '{x}' esta em duas camadas: {dono_do_assembly[x]} e {nome}")
                elif "*" in x.removesuffix(".*") or x == ".*":
                    problemas.append(f"{onde}.namespaces: '{x}' tem '*' fora do lugar. "
                                     "O unico formato aceito e '.*' no fim, como Loja.Dominio.*")
        if itens == 0 and not sobrando:
            problemas.append(f"{onde} nao diz o que e a camada: ponha assemblies ou namespaces com ao menos um nome")
    return problemas


def camadas_de_arquitetura(perfil: dict) -> dict[str, dict[str, list[str]]]:
    """As camadas declaradas, na ordem do arquivo: `camada -> {"assemblies": [...], "namespaces": [...]}`.
    Vazio quando o perfil nao declara nenhuma. Levanta ErroDeConfiguracao se o bloco estiver errado."""
    problemas = erros_de_arquitetura(perfil)
    if problemas:
        raise ErroDeConfiguracao("; ".join(problemas))
    declaradas = (perfil.get("arquitetura") or {}).get("camadas") or {}
    return {nome: {"assemblies": list(c.get("assemblies") or []), "namespaces": list(c.get("namespaces") or [])}
            for nome, c in declaradas.items()}


def _nomes(valor) -> list[str] | None:
    """`de` e `para` aceitam um nome ou uma lista de nomes. Devolve a lista, ou None se nao for nem um nem outro."""
    if isinstance(valor, str) and valor.strip():
        return [valor]
    if isinstance(valor, list) and valor and all(isinstance(x, str) and x.strip() for x in valor):
        return list(valor)
    return None


def _erros_de_proibido(proibido, camadas) -> list[str]:
    """O que esta errado em `arquitetura.proibido`: a lista de dependencias que o time proibe entre camadas."""
    if proibido is None:
        return []
    if not isinstance(proibido, list):
        return ["arquitetura.proibido tem de ser uma lista de regras, cada uma com de e para"]
    declaradas = list(camadas) if isinstance(camadas, dict) else []
    problemas = []
    for i, regra in enumerate(proibido, 1):
        onde = f"arquitetura.proibido, regra {i}"
        if not isinstance(regra, dict):
            problemas.append(f"{onde}: tem de ser um mapa com de e para")
            continue
        sobrando = sorted(str(k) for k in regra if k not in ("de", "para", "exceto"))
        if sobrando:
            problemas.append(f"{onde}: chaves desconhecidas: {', '.join(sobrando)} (aceitas: de, para, exceto)")
        problemas += _erros_de_exceto(regra.get("exceto"), onde)
        de, para = _nomes(regra.get("de")), _nomes(regra.get("para"))
        if de is None or para is None:
            problemas.append(f"{onde}: de e para sao obrigatorios, cada um com o nome de uma camada ou uma lista de nomes")
            continue
        fora = sorted({c for c in de + para if c not in declaradas})
        if fora:
            # Regra sobre camada que nao existe passaria sempre, sem proteger nada.
            problemas.append(f"{onde}: camada nao declarada em arquitetura.camadas: {', '.join(fora)} "
                             f"(declaradas: {', '.join(declaradas) or 'nenhuma'})")
        iguais = sorted(set(de) & set(para))
        if iguais:
            problemas.append(f"{onde}: {', '.join(iguais)} aparece em de e em para. "
                             "Regra e entre camadas diferentes; dentro da mesma camada tudo e permitido")
    return problemas


def _erros_de_exceto(exceto, onde: str) -> list[str]:
    """O que esta errado em `exceto`, a lista de tipos que podem quebrar a regra. O motivo e obrigatorio:
    excecao sem motivo vira lista de coisas que ninguem lembra por que estao la."""
    if exceto is None:
        return []
    if not isinstance(exceto, list):
        return [f"{onde}: exceto tem de ser uma lista de excecoes, cada uma com tipo e motivo"]
    problemas, vistos = [], set()
    for j, excecao in enumerate(exceto, 1):
        aqui = f"{onde}, excecao {j}"
        if not isinstance(excecao, dict):
            problemas.append(f"{aqui}: tem de ser um mapa com tipo e motivo")
            continue
        sobrando = sorted(str(k) for k in excecao if k not in ("tipo", "motivo"))
        if sobrando:
            problemas.append(f"{aqui}: chaves desconhecidas: {', '.join(sobrando)} (aceitas: tipo, motivo)")
        tipo, motivo = excecao.get("tipo"), excecao.get("motivo")
        if not isinstance(tipo, str) or not tipo.strip():
            problemas.append(f"{aqui}: falta tipo, o nome completo do tipo que pode quebrar a regra")
        elif "*" in tipo:
            problemas.append(f"{aqui}: '{tipo}' tem '*'. Excecao e para um tipo, pelo nome completo; "
                             "se um namespace inteiro precisa de excecao, a regra e que esta errada")
        elif tipo in vistos:
            problemas.append(f"{aqui}: o tipo {tipo} ja tem excecao nesta regra")
        else:
            vistos.add(tipo)
        if not isinstance(motivo, str) or not motivo.strip():
            problemas.append(f"{aqui}: falta motivo. Escreva por que este tipo pode quebrar a regra")
    return problemas


def proibido_de_arquitetura(perfil: dict) -> list[dict]:
    """As dependencias proibidas, uma por par de camadas, na ordem do arquivo e sem repeticao:
    `{"de", "para", "exceto": [{"tipo", "motivo"}]}`. Regra com lista em `de` ou `para` vira uma para cada
    combinacao, todas com as excecoes da regra. Par que se repete em duas regras junta as excecoes das duas.
    Levanta ErroDeConfiguracao se o bloco estiver errado."""
    problemas = erros_de_arquitetura(perfil)
    if problemas:
        raise ErroDeConfiguracao("; ".join(problemas))
    regras: dict[tuple[str, str], dict] = {}
    for regra in (perfil.get("arquitetura") or {}).get("proibido") or []:
        for de in _nomes(regra["de"]):
            for para in _nomes(regra["para"]):
                linha = regras.setdefault((de, para), {"de": de, "para": para, "exceto": []})
                for e in regra.get("exceto") or []:
                    if all(e["tipo"] != ja["tipo"] for ja in linha["exceto"]):
                        linha["exceto"].append({"tipo": e["tipo"], "motivo": e["motivo"].strip()})
    return list(regras.values())


def _erros_de_divida(bloco) -> list[str]:
    """O que esta errado em `arquitetura.divida`: os numeros da conta da divida tecnica."""
    if bloco is None:
        return []
    if not isinstance(bloco, dict):
        return ["arquitetura.divida tem de ser um mapa de nome para numero"]
    problemas = []
    desconhecidas = sorted(str(k) for k in bloco if k not in NUMEROS_DA_DIVIDA)
    if desconhecidas:
        problemas.append(f"chaves desconhecidas em arquitetura.divida: {', '.join(desconhecidas)} "
                         f"(aceitas: {', '.join(NUMEROS_DA_DIVIDA)})")
    for chave in NUMEROS_DA_DIVIDA:
        if chave not in bloco:
            continue
        valor = bloco[chave]
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or valor <= 0:
            problemas.append(f"arquitetura.divida.{chave} tem de ser um numero maior que zero (veio {valor!r})")
        elif chave == "horas_por_dia" and valor > 24:
            problemas.append(f"arquitetura.divida.horas_por_dia nao pode passar de 24 (veio {valor!r})")
    return problemas


def divida_de_arquitetura(perfil: dict) -> dict[str, float]:
    """Os numeros da conta da divida, com as chaves do `arquitetura.json`: os de partida, trocados pelos que o
    perfil declara. Levanta ErroDeConfiguracao se o bloco estiver errado."""
    problemas = erros_de_arquitetura(perfil)
    if problemas:
        raise ErroDeConfiguracao("; ".join(problemas))
    declarados = (perfil.get("arquitetura") or {}).get("divida") or {}
    return {**divida.CONSTANTES_PADRAO, **{NUMEROS_DA_DIVIDA[k]: v for k, v in declarados.items()}}
