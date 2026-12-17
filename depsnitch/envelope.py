"""Envelope: o JSON de uma corrida (docs/v1, pagina 6).

Toda corrida grava `envelope.json` na pasta dela: as etapas com o estado de cada uma, os achados em
SARIF 2.1.0, os gates e as versoes usadas. E o arquivo que uma maquina le; o HTML e para gente.

Tres regras que este modulo garante, e o schema confere:

1. `null` quer dizer "nao registrado", nunca zero.
2. Nada de dado pessoal: autor e data de commit, nome de maquina e caminho local nao entram.
3. O arquivo so e gravado depois de validar contra o schema. Envelope invalido nao vai para o disco.

Este modulo so MONTA a partir do que as etapas ja concluiram (`Resultado`). Ele nao roda ferramenta e
nao decide gate: recebe o veredito pronto.
"""
from __future__ import annotations

import hashlib
import json
import platform
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from jsonschema import Draft202012Validator

from . import __version__, alcance, correcao, ferramentas, gates
from .nucleo import Achado, Estado, Resultado, Severidade

VERSAO_DO_SCHEMA = "1.5.0"
ARQUIVO = "envelope.json"
CAMINHO_DO_SCHEMA = Path(__file__).resolve().parent / "schema" / f"envelope-{VERSAO_DO_SCHEMA}.schema.json"

NAO_IDENTIFICADO = "nao identificado"
CAMINHO_LOCAL = "<caminho local>"
SEM_MOTIVO = "a etapa nao registrou o motivo"
LIMITE_DETALHE_DE_TESTE = 1000   # saida de teste pode carregar string de conexao: fica curta


class EnvelopeInvalido(Exception):
    """O envelope montado nao passa no schema. `problemas` diz onde e por que."""

    def __init__(self, problemas: list[str]):
        super().__init__("; ".join(problemas[:5]))
        self.problemas = problemas


# --------------------------------------------------------------------------- o que cada etapa e
@dataclass(frozen=True)
class Descritor:
    """O que nao muda de uma corrida para outra numa etapa: a categoria e o que ela nunca cobre."""
    categoria: str
    unidade: str                  # o que a etapa conta quando diz quanto leu
    nao_cobre: tuple[str, ...]    # por desenho, nao por falha: vai para o relatorio antes dos numeros


DESCRITORES: dict[str, Descritor] = {
    "segredos": Descritor("segredos", "commits", (
        "segredo fora do repositório git (variáveis de ambiente, cofres, pipelines)",
        "segredo cifrado ou codificado de um jeito que nenhuma regra reconhece",
    )),
    "dependencias": Descritor("dependencias", "arquivos de dependencia", (
        "NuGet sem packages.lock.json (quem lê os projetos .NET é a etapa dependencias-dotnet)",
        "vulnerabilidade que ainda não foi publicada na base consultada",
    )),
    "dependencias-dotnet": Descritor("dependencias", "projetos", (
        "projetos fora da solution configurada",
        "vulnerabilidade que ainda não foi publicada na base de avisos do NuGet",
    )),
    "sast": Descritor("sast", "arquivos", (
        "C# (quem lê é a etapa sast-dotnet)",
        "defeito que nenhuma das regras configuradas descreve",
    )),
    "sast-dotnet": Descritor("sast", "projetos", (
        "projetos fora da solution configurada",
        "TypeScript e JavaScript (quem lê é a etapa sast)",
    )),
    "testes": Descritor("testes", "projetos de teste", (
        "projetos de teste que não estão na configuração",
        "comportamento que nenhum teste exercita",
    )),
    "cobertura": Descritor("testes", "projetos de teste", (
        "comportamento: linha executada por um teste não é linha conferida por ele",
        "código que não está em nenhum assembly carregado pelos testes",
    )),
    "sbom": Descritor("sbom", "componentes", (
        "componentes de fora do NuGet (npm, imagens de contêiner)",
    )),
    "estrutura": Descritor("arquitetura", "assemblies", (
        "projetos fora da solution configurada",
        "dependência criada só em tempo de execução (reflexão, injeção por nome)",
    )),
}
_SEM_DESCRITOR = ("o depsnitch nao descreve o alcance desta etapa",)

_ESTADO = {
    Estado.OK: "ok",
    Estado.FALHOU: "falhou",
    Estado.TIMEOUT: "timeout",
    # Docker fechado e etapa pulada dao no mesmo para quem le: a etapa nao olhou o codigo.
    Estado.INDISPONIVEL: "naoExecutada",
    Estado.PULADA: "naoExecutada",
}
# 1.3.0: para quem le, as duas dao "a etapa nao olhou o codigo"; para quem conserta, sao coisas diferentes.
_NAO_EXECUTADA_POR = {Estado.INDISPONIVEL: "ferramentaIndisponivel", Estado.PULADA: "pulada"}
_SEVERIDADES = ("critica", "alta", "media", "baixa", "nota")
_NIVEL_SARIF = {"critica": "error", "alta": "error", "media": "warning", "baixa": "note", "nota": "note"}


# --------------------------------------------------------------------------- limpeza de texto
# O mesmo que o schema recusa (`semDadoPessoal`): letra de unidade, file:/, caminho de rede, /home/ e
# /Users/ no comeco de um caminho, e qualquer coisa que passe por AppData.
#
# O corte vai ate o fim da linha (ou ate uma aspa), e nao ate o primeiro espaco: pasta de usuario pode ter
# espaco ("C:\Users\Fulano de Tal\..."), e parar no espaco deixaria o sobrenome no texto. Perde-se o resto
# da linha; o que esta dentro do clone nao chega aqui, porque ja virou caminho relativo.
_CAMINHO_LOCAL = re.compile(
    r"""(?:(?<![A-Za-z0-9])[A-Za-z]:[\\/]      # C:\ ou C:/
        |file:/+                               # file:///
        |(?:^|(?<=\s))\\\\                     # \\servidor
        |(?:^|(?<=[\s"'=(\[:,;]))/(?:home|Users)/
        |[^\s"'<>|]*[\\/]AppData[\\/]
        )[^\r\n"'<>|]*""",
    re.VERBOSE | re.MULTILINE,
)


class Limpador:
    """Tira caminho da maquina dos textos. O que esta dentro do clone vira caminho relativo."""

    def __init__(self, clone: Path | None = None):
        self._raizes: list[str] = []
        if clone is not None:
            # a pasta do clone primeiro: e o prefixo mais longo
            for pasta in (clone, clone.parent):
                for forma in {str(pasta), pasta.as_posix()}:
                    self._raizes += [forma + "\\", forma + "/"]
        self._raizes += ["/alvo/"]    # onde o clone aparece dentro dos conteineres

    def texto(self, valor: str | None) -> str:
        t = str(valor or "")
        for raiz in self._raizes:
            t = re.sub(re.escape(raiz), "", t, flags=re.IGNORECASE)
        return _CAMINHO_LOCAL.sub(CAMINHO_LOCAL, t)

    def uri(self, arquivo: str | None) -> str:
        """Caminho do arquivo relativo a raiz do repositorio, como URI. "" se nao der para relativizar."""
        t = self.texto(arquivo).replace("\\", "/").lstrip("/")
        if not t or CAMINHO_LOCAL in t:
            return ""
        return quote(t, safe="/")


# --------------------------------------------------------------------------- achado -> SARIF
_AUTOR_E_DATA = re.compile(r" · autor .*? · [0-9-]{0,10}\. ")
_COMMIT = re.compile(r"\bcommit ([0-9a-f]{7,40})\b")


def sem_autor(detalhe: str) -> tuple[str, str]:
    """Tira o autor e a data do commit do texto de um achado de segredo. Devolve (texto, commit curto).

    O texto vem da etapa `segredos`, que hoje escreve "... commit <hash> · autor <nome> · <data>. ...".
    Se o formato mudar e o autor continuar la, o trecho inteiro a partir dele e cortado: perder o resto
    da frase e melhor que publicar o nome de alguem.
    """
    achou = _COMMIT.search(detalhe)
    limpo = _AUTOR_E_DATA.sub(". ", detalhe, count=1)
    if " · autor " in limpo:
        limpo = limpo.split(" · autor ", 1)[0] + "."
    return limpo, (achou[1] if achou else "")


def impressao_digital(etapa: str, regra: str, uri: str, titulo: str, commit: str = "") -> str:
    """`depsnitch/v1`: identifica o mesmo achado entre corridas. Nao usa a linha, que muda a cada edicao."""
    base = "\x1f".join((etapa, regra, uri, titulo, commit))
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def _severidade(a: Achado) -> str:
    return "nota" if a.severidade is Severidade.INFO else a.severidade.value


def correcao_do_achado(a: Achado, limpa: Limpador) -> dict | None:
    """A correcao de um pacote vulneravel, em campos (1.3.0). None quando o depsnitch nao consultou a versao que corrige.

    Os campos sao os do bloco de correcao do relatorio; o comando e o mesmo texto que ele mostra.
    """
    d = a.dados
    if "corrige" not in d or not d.get("pacote") or not d.get("versao"):
        return None
    c: dict = {"pacote": limpa.texto(d["pacote"]), "versaoEmUso": limpa.texto(d["versao"]), "corrige": limpa.texto(d["corrige"]),
               "fonte": "osv" if d.get("fonte") == "osv" else "dotnet-list"}
    if correcao.de_outro_ecossistema(d):
        c["ecossistema"] = limpa.texto(d["ecossistema"])           # 1.4.0: pacote do front, lido do arquivo de dependencia
    if d.get("atualizarPara"):
        c["atualizarPara"] = limpa.texto(d["atualizarPara"])
    if c["fonte"] == "dotnet-list" and isinstance(d.get("direto"), bool):
        c["referencia"] = "direta" if d["direto"] else "transitiva"
    if d.get("projeto"):
        c["projeto"] = limpa.texto(d["projeto"])
    comando = correcao.comando(d)
    if comando:
        c["comando"] = limpa.texto(comando)
    central = limpa.uri(d.get("central"))
    if central:
        c["ondeTrocar"] = central
    if d.get("resumo"):
        c["resumo"] = limpa.texto(d["resumo"])
    return c


def resultado_sarif(etapa: str, a: Achado, limpa: Limpador, ferramenta_da_etapa: str = "") -> dict:
    severidade = _severidade(a)
    regra = a.regra or "sem-regra"
    titulo = limpa.texto(a.titulo) or regra
    detalhe = limpa.texto(a.detalhe)
    uri = limpa.uri(a.arquivo)
    propriedades: dict = {"depsnitch/severidade": severidade, "depsnitch/categoria": a.categoria}
    commit = ""
    if a.categoria == "segredos":
        detalhe, commit = sem_autor(detalhe)
        if commit:
            propriedades["depsnitch/commit"] = commit
    if a.categoria == "testes":
        detalhe = detalhe[:LIMITE_DETALHE_DE_TESTE]
    if detalhe:
        propriedades["depsnitch/detalhe"] = detalhe
    if ferramenta_da_etapa and a.ferramenta and a.ferramenta != ferramenta_da_etapa:
        propriedades["depsnitch/ferramenta"] = a.ferramenta
    corrige = correcao_do_achado(a, limpa)
    if corrige:
        propriedades["depsnitch/correcao"] = corrige

    r: dict = {
        "ruleId": regra,
        "level": _NIVEL_SARIF[severidade],
        "message": {"text": titulo},
        "partialFingerprints": {"depsnitch/v1": impressao_digital(etapa, regra, uri, titulo, commit)},
        "properties": propriedades,
    }
    if uri:
        local: dict = {"artifactLocation": {"uri": uri}}
        if a.linha:
            local["region"] = {"startLine": int(a.linha)}
        r["locations"] = [{"physicalLocation": local}]
    return r


# --------------------------------------------------------------------------- etapas
def _ferramenta(r: Resultado, versoes: dict[str, str]) -> dict:
    """Nome, versao e imagem executada. A versao vem do bloco de versoes da corrida, quando ha."""
    bruto = versoes.get(r.ferramenta, "")
    imagem, _, digest = bruto.partition(" · ")
    if not digest.startswith("sha256:"):
        # dentro da imagem do depsnitch nao ha digest por ferramenta: a proveniencia traz "gitleaks 8.30.1"
        m = re.fullmatch(re.escape(r.ferramenta) + r" (\d+\.\d+\.\d+)", bruto)
        return {"nome": r.ferramenta, "versao": m[1] if m else None, "imagem": None}
    repositorio, _, etiqueta = imagem.rpartition(":")
    return {"nome": r.ferramenta, "versao": etiqueta or None, "imagem": f"{repositorio}@{digest}"}


def etapa_do_envelope(etapa: str, r: Resultado, limpa: Limpador, versoes: dict[str, str]) -> dict:
    d = DESCRITORES.get(etapa)
    estado = _ESTADO[r.estado]
    nota = limpa.texto(r.mensagem).strip()
    e: dict = {
        "id": etapa,
        "categoria": d.categoria if d else r.categoria,
        "ferramenta": _ferramenta(r, versoes),
        "estado": estado,
        "duracaoS": round(max(r.duracao_s, 0.0), 3),
        "alcance": None,
    }
    if estado == "ok":
        # elegiveis e analisados: null = nao registrado, nunca zero. Fica null onde a ferramenta nao da o
        # numero (ADR-0038); o depsnitch nao estima.
        a = r.alcance
        e["alcance"] = {
            "unidade": d.unidade if d else (a.unidade if a else "nao registrada"),
            "elegiveis": a.elegiveis if a else None,
            "analisados": a.analisados if a else None,
            "naoCobre": list(d.nao_cobre if d else _SEM_DESCRITOR),
        }
        if a and a.falhas_parse is not None:
            e["alcance"]["falhasParse"] = a.falhas_parse
        faltou = [limpa.texto(t) for t in alcance.lacunas(a)]
        if faltou:
            # O que a etapa devia ter lido e nao leu. Aparece; nao muda o estado dela (decisao de 01/12/2026).
            e["alcance"]["lacunas"] = faltou
        if nota:
            e["nota"] = nota
    else:
        e["motivo"] = nota or SEM_MOTIVO
        if r.estado in _NAO_EXECUTADA_POR:
            e["naoExecutadaPor"] = _NAO_EXECUTADA_POR[r.estado]
    return e


# --------------------------------------------------------------------------- blocos pequenos
def pesos() -> dict:
    """As severidades que o depsnitch fixa. Ferramenta que traz a propria severidade nao aparece aqui."""
    regras = [
        {"ferramenta": "gitleaks", "padrao": "*", "severidade": "critica",
         "motivo": "todo segredo e critico: tirar do codigo nao revoga a credencial"},
        {"ferramenta": "roslyn", "padrao": "CA5*", "severidade": "alta",
         "motivo": "regras de seguranca do .NET (criptografia e configuracao insegura)"},
    ]
    regras += [{"ferramenta": "roslyn", "padrao": c, "severidade": "alta",
                "motivo": "regra de seguranca: injecao, desserializacao ou XML inseguro"}
               for c in ferramentas._CA_ALTA]
    regras += [{"ferramenta": "roslyn", "padrao": c, "severidade": "media",
                "motivo": "regra de confiabilidade: recurso nao liberado, excecao engolida, uso incorreto de API"}
               for c in ferramentas._CA_MEDIA]
    regras.append({"ferramenta": "roslyn", "padrao": "*", "severidade": "baixa",
                   "motivo": "as demais regras: estilo, nomes e microdesempenho"})
    return {"versao": "1", "regras": regras}


def _zeros() -> dict[str, int]:
    return {s: 0 for s in _SEVERIDADES}


def resumo(etapas: list[dict], runs: list[dict]) -> dict:
    incompletas = [{"id": e["id"], "estado": e["estado"], "motivo": e.get("motivo") or SEM_MOTIVO}
                   for e in etapas if e["estado"] not in ("ok", "naoAplicavel")]
    por_categoria = {e["categoria"]: _zeros() for e in etapas}
    for run in runs:
        for r in run["results"]:
            p = r["properties"]
            por_categoria.setdefault(p["depsnitch/categoria"], _zeros())[p["depsnitch/severidade"]] += 1
    return {
        "completo": not incompletas,
        "etapasOk": sum(1 for e in etapas if e["estado"] == "ok"),
        "etapasIncompletas": incompletas,
        "lacunasDeAlcance": [{"etapa": e["id"], "texto": t} for e in etapas
                             for t in ((e.get("alcance") or {}).get("lacunas") or [])],
        "porCategoria": por_categoria,
        "porEstadoDeBase": None,
    }


def politica(veredito: gates.Veredito, limpa: Limpador) -> dict:
    return {
        "modo": veredito.modo,
        "violacoes": [{"regra": g.nome, "detalhe": limpa.texto(g.motivo)}
                      for g in veredito.gates if g.estado == gates.REPROVADO],
        "gates": [{"nome": g.nome, "estado": g.estado, "motivo": limpa.texto(g.motivo),
                   "detalhes": [limpa.texto(x) for x in g.detalhes]} for g in veredito.gates],
        "codigo": veredito.codigo,
        "frase": veredito.frase,
        "incompletas": [limpa.texto(x) for x in veredito.incompletas],
    }


def nome_do_repositorio(repo: str, rotulo: str) -> str:
    """URL remota sem credencial, ou so o nome. Caminho local nunca: ele diz onde fica a pasta de alguem."""
    repo = (repo or "").strip()
    if "://" in repo:
        return gates.url_sem_credencial(repo)
    if re.match(r"^[\w.-]+@[\w.-]+:", repo):          # git@servidor:grupo/projeto.git
        return repo
    nome = re.split(r"[\\/]", repo.rstrip("\\/"))[-1].removesuffix(".git")
    return nome or rotulo


# --------------------------------------------------------------------------- a corrida
@dataclass
class Corrida:
    """O que identifica a corrida. Tudo aqui ja e conhecido quando as etapas terminam."""
    id: str                   # o mesmo nome da pasta da corrida
    perfil: str
    repositorio: str          # URL do remoto, ou caminho; `nome_do_repositorio` decide o que sai
    ref: str
    commit: str               # hash completo
    inicio: datetime          # com fuso
    fim: datetime
    duracao_s: float          # inclui a copia do repositorio
    clone_s: float
    clone: Path | None = None # a pasta analisada, para tirar o caminho dela dos textos


def artefatos_da_pasta(pasta: Path | None) -> list[str]:
    """Os arquivos e as pastas da corrida, menos o proprio envelope. Pasta termina em "/". Em ordem, para ser estavel."""
    if pasta is None or not pasta.is_dir():
        return []
    return sorted(p.name + ("/" if p.is_dir() else "") for p in pasta.iterdir() if p.name != ARQUIVO)


def montar(corrida: Corrida, etapas: list[tuple[str, Resultado]], veredito: gates.Veredito,
           proveniencia: list[tuple[str, str]] | None = None, artefatos: list[str] | None = None,
           testes: dict | None = None, notas: list[dict] | None = None) -> dict:
    """Monta o envelope. Nao valida nem grava: ver `validar` e `gravar`.

    `testes` e o bloco dos testes ja no formato do schema (`relatorio_testes.do_envelope`), ou None.
    `notas` sao as notas por assunto, ja no formato do schema (`relatorio_painel.para_o_envelope`); None = o campo nao sai.
    """
    limpa = Limpador(corrida.clone)
    itens = [(nome, limpa.texto(versao)) for nome, versao in (proveniencia or [])]
    versoes = dict(itens)
    commit_do_depsnitch = versoes.get("depsnitch", "").split(" ")[0]

    blocos = [etapa_do_envelope(nome, r, limpa, versoes) for nome, r in etapas]
    runs = [{
        "tool": {"driver": {"name": r.ferramenta}},
        "results": [resultado_sarif(nome, a, limpa, r.ferramenta) for a in r.achados],
        "properties": {"depsnitch/etapa": nome},
    } for nome, r in etapas]

    return {
        "schemaVersion": VERSAO_DO_SCHEMA,
        "corrida": {
            "id": corrida.id,
            "perfil": corrida.perfil,
            "modo": "completo",
            "inicio": corrida.inicio.isoformat(timespec="seconds"),
            "fim": corrida.fim.isoformat(timespec="seconds"),
            "duracaoTotalS": round(max(corrida.duracao_s, 0.0), 3),
            "maquina": {"so": versoes.get("sistema") or f"{platform.system()} {platform.release()}",
                        "runtimeConteiner": versoes.get("docker")},
            "depsnitch": {"versao": __version__,
                      "commit": commit_do_depsnitch if re.fullmatch(r"[0-9a-f]{40}", commit_do_depsnitch) else NAO_IDENTIFICADO},
            "alvo": {
                "repositorio": nome_do_repositorio(corrida.repositorio, corrida.perfil),
                "ref": corrida.ref,
                "commit": corrida.commit,
                "clone": {"tipo": "completo", "commits": None, "duracaoS": round(max(corrida.clone_s, 0.0), 3)},
            },
            "linhaDeBase": {"origem": "nenhuma", "estado": "semBase",
                            "motivo": "sem envelope da principal para comparar os achados (--comparar-com)"},
        },
        "etapas": blocos,
        "testes": testes,
        "pesos": pesos(),
        "resumo": resumo(blocos, runs),
        "politica": politica(veredito, limpa),
        "achados": {"version": "2.1.0", "runs": runs},
        "artefatos": [{"arquivo": nome} for nome in (artefatos or [])],
        "versoes": [{"nome": nome, "versao": versao} for nome, versao in itens],
        **({"notas": [{**n, "motivo": limpa.texto(n["motivo"]), **({"base": limpa.texto(n["base"])} if n.get("base") else {})}
                      for n in notas]} if notas is not None else {}),
    }


# --------------------------------------------------------------------------- validar e gravar
@lru_cache(maxsize=1)
def schema_da_versao(versao: str) -> Path | None:
    """O arquivo de schema de uma versao do envelope (a correcao, o terceiro numero, nao muda o schema). None se o
    depsnitch nao conhece a versao: arquivo de um depsnitch mais novo, ou que nao e um envelope."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.\d+", str(versao or ""))
    if not m:
        return None
    caminho = CAMINHO_DO_SCHEMA.parent / f"envelope-{m[1]}.{m[2]}.0.schema.json"
    return caminho if caminho.is_file() else None


def _validador(caminho: Path | None = None) -> Draft202012Validator:
    schema = json.loads((caminho or CAMINHO_DO_SCHEMA).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validar(envelope: dict, schema: Path | None = None) -> list[str]:
    """Os problemas do envelope contra o schema, um por linha ("onde: o que"). Lista vazia = valido.

    Sem `schema`, vale o da versao que este depsnitch grava. Para conferir um arquivo guardado, passe o da versao dele.

    A mensagem diz ONDE esta o problema, mas nao repete o valor recusado: quando o motivo e um caminho
    local ou um dado pessoal, repetir o valor na tela seria publicar o que o schema acabou de barrar.
    """
    erros = sorted(_validador(schema).iter_errors(envelope), key=lambda e: [str(p) for p in e.absolute_path])
    problemas = []
    for e in erros:
        onde = "/".join(str(p) for p in e.absolute_path) or "(raiz)"
        regra = "/".join(str(p) for p in list(e.absolute_schema_path)[-3:])
        problemas.append(f"{onde}: recusado pela regra {regra}")
    return problemas


def gravar(envelope: dict, pasta: Path) -> Path:
    """Valida e grava `envelope.json` na pasta da corrida. Levanta `EnvelopeInvalido` sem gravar nada."""
    problemas = validar(envelope)
    if problemas:
        raise EnvelopeInvalido(problemas)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / ARQUIVO
    destino.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return destino
