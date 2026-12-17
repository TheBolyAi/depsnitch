"""Veredito dos gates G1, G2, G3 e G4 e codigo de saida (ADR-0013; o G3 e do ADR-0024; o G4, da ADR-0079).

Funcoes puras: recebem o perfil, os Resultados, o inventario do clone e o .gitleaksignore ja lidos.
Nada aqui roda processo nem le disco, para que cada linha da tabela do veredito vire um teste.

Regra que manda em tudo: GATE QUE NAO RODOU NUNCA PASSA. Um "PASSOU" so sai com prova de leitura.

Codigos (D6 + ADR-0013): 0 aprovado e completo · 1 gate reprovado · 2 so aviso incompleto ·
3 erro do depsnitch · 4 gate nao executado. Precedencia: 3 > 1 > 4 > 2 > 0.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .nucleo import Estado, Resultado, e_medida

PASSOU = "PASSOU"
REPROVADO = "REPROVADO"
NAO_EXECUTADO = "NAO EXECUTADO"
NAO_SE_APLICA = "NAO SE APLICA"

REGRAS_CONHECIDAS = ("G1", "G2", "G3", "G4")
SEVERIDADES_DO_G4 = ("critica", "alta", "media", "baixa", "nota")
MINIMO_PADRAO_DO_G4 = "alta"
MOSTRAR_NO_G4 = 10     # quantos achados novos o cartao do G4 lista antes do "e mais N"
MOSTRAR_NO_GATE = 10   # quantas ligacoes o cartao do G3 lista antes do "e mais N"
# Para cada limiar de tipo, o campo do tipo em que esta o numero (o mesmo mapa de `arquitetura.comparacao`).
_CAMPO_DO_TIPO = {"profundidadeDeHeranca": "profundidadeDeHeranca", "dependenciasDoTipo": "ce", "lcom": "lcom", "lcomHs": "lcomHs"}
MODOS = ("relatorio", "portao")

# Regras de achado da etapa `testes` (ferramentas.build_e_testes) que decidem o G1.
G1_REPROVA = frozenset({"build-quebrado", "teste-vermelho"})
G1_NAO_EXECUTOU = frozenset({
    "build-nao-executou", "teste-nao-executou", "teste-ausente-no-clone",
    "teste-fora-do-perfil", "sem-projeto-de-teste", "zero-testes",
})

OK, REPROVA, AVISO_INCOMPLETO, ERRO_DEPSNITCH, GATE_NAO_EXECUTADO = 0, 1, 2, 3, 4

# Fingerprint do gitleaks em modo git: commit:arquivo:regra:linha
_FINGERPRINT = re.compile(r"^[0-9a-f]{40}:.+:[\w-]+:\d+$")
_BASELINE = re.compile(r"^#\s*depsnitch:baseline\b(?P<resto>.*)$")


@dataclass
class Gate:
    nome: str
    estado: str
    motivo: str
    detalhes: list[str] = field(default_factory=list)


@dataclass
class Veredito:
    modo: str                     # "portao" ou "relatorio"
    gates: list[Gate]
    incompletas: list[str]        # etapas fora dos gates que nao terminaram ok
    codigo: int
    frase: str


# --------------------------------------------------------------------------- perfil
def politica(perfil: dict) -> tuple[str, list[str]]:
    p = perfil.get("politica") or {}
    return str(p.get("modo", "relatorio")), list(p.get("regras") or [])


def minimo_do_g4(perfil: dict) -> str:
    """A severidade a partir da qual um achado novo reprova no G4 (`politica.g4.severidade_minima`, padrao alta)."""
    g4 = (perfil.get("politica") or {}).get("g4") or {}
    return str(g4.get("severidade_minima") or MINIMO_PADRAO_DO_G4) if isinstance(g4, dict) else MINIMO_PADRAO_DO_G4


def erros_de_politica(perfil: dict) -> list[str]:
    """Perfil invalido para a politica: o depsnitch para antes do clone, com codigo 3."""
    modo, regras = politica(perfil)
    erros = []
    g4 = (perfil.get("politica") or {}).get("g4")
    if g4 is not None:
        if not isinstance(g4, dict) or set(g4) - {"severidade_minima"}:
            erros.append("politica.g4 aceita so severidade_minima")
        elif str(g4.get("severidade_minima")) not in SEVERIDADES_DO_G4:
            erros.append(f"politica.g4.severidade_minima desconhecida: {g4.get('severidade_minima')!r} "
                         f"(aceitas: {', '.join(SEVERIDADES_DO_G4)})")
    if modo not in MODOS:
        erros.append(f"politica.modo desconhecido: {modo!r} (aceitos: {', '.join(MODOS)})")
    desconhecidas = [r for r in regras if r not in REGRAS_CONHECIDAS]
    if desconhecidas:
        erros.append(f"politica.regras desconhecidas: {desconhecidas} (aceitas: {', '.join(REGRAS_CONHECIDAS)})")
    if modo == "portao" and not regras:
        erros.append("politica.modo = portao sem nenhuma regra")
    return erros


# --------------------------------------------------------------------------- .gitleaksignore
@dataclass
class Baseline:
    card: str
    valido_ate: date | None
    fingerprints: int
    problema: str = ""            # bloco mal formado: o G2 fica NAO EXECUTADO


@dataclass
class Ignore:
    existe: bool = False
    comuns: int = 0               # fingerprints fora de bloco de baseline (rotacionados)
    baselines: list[Baseline] = field(default_factory=list)
    malformadas: list[str] = field(default_factory=list)


def ler_gitleaksignore(texto: str | None) -> Ignore:
    """Le o .gitleaksignore do clone.

    Bloco de baseline: a linha `# depsnitch:baseline card=AB#123 valido-ate=AAAA-MM-DD` vale para os
    fingerprints logo abaixo, ate a proxima linha em branco ou o proximo comentario. Medido na Fase 3:
    o gitleaks 8.21.2 trata o cabecalho como comentario e o fingerprint abaixo suprime. Comentario na
    MESMA linha do fingerprint nao suprime e nao avisa: por isso a linha malformada vira aviso aqui.
    """
    if texto is None:
        return Ignore()
    ig = Ignore(existe=True)
    atual: Baseline | None = None
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
            atual = None
            continue
        m = _BASELINE.match(linha)
        if m:
            atual = _cabecalho(m["resto"])
            ig.baselines.append(atual)
            continue
        if linha.startswith("#"):
            atual = None
            continue
        if not _FINGERPRINT.match(linha):
            ig.malformadas.append(linha[:200])
            continue
        if atual is not None:
            atual.fingerprints += 1
        else:
            ig.comuns += 1
    return ig


def _cabecalho(resto: str) -> Baseline:
    campos = dict(re.findall(r"([\w-]+)=(\S+)", resto))
    card = campos.get("card", "")
    bruto = campos.get("valido-ate", "")
    problemas = []
    if not re.fullmatch(r"AB#\d+", card):
        problemas.append("sem card=AB#<n>")
    valido = None
    try:
        valido = date.fromisoformat(bruto)
    except ValueError:
        problemas.append(f"valido-ate invalido ({bruto or 'ausente'})")
    return Baseline(card, valido, 0, "; ".join(problemas))


# --------------------------------------------------------------------------- avaliacao
def _primeiro(resultados: list[Resultado], categoria: str) -> Resultado | None:
    return next((r for r in resultados if r.categoria == categoria and not e_medida(r)), None)


def avaliar_g2(resultados: list[Resultado], ignore: Ignore, alteradas: list[str] | None, hoje: date) -> Gate:
    r = _primeiro(resultados, "segredos")
    detalhes = _detalhes_ignore(ignore, alteradas, hoje)
    if r is None:
        return Gate("G2", NAO_EXECUTADO, "a etapa segredos nao rodou nesta corrida", detalhes)
    if r.estado is not Estado.OK:
        return Gate("G2", NAO_EXECUTADO, f"gitleaks {r.estado.value}: {r.mensagem or 'sem motivo'}"[:300], detalhes)
    ruins = [b for b in ignore.baselines if b.problema]
    if ruins:
        return Gate("G2", NAO_EXECUTADO,
                    "bloco de baseline mal formado no .gitleaksignore: " + " | ".join(b.problema for b in ruins), detalhes)
    if r.achados:
        return Gate("G2", REPROVADO, f"{len(r.achados)} segredo(s) fora do .gitleaksignore", detalhes)
    vencidas = [b for b in ignore.baselines if b.valido_ate and b.valido_ate < hoje]
    if vencidas:
        txt = ", ".join(f"{b.card} em {b.valido_ate.isoformat()}" for b in vencidas)
        return Gate("G2", REPROVADO, f"baseline de segredos vencida ({txt})", detalhes)
    return Gate("G2", PASSOU, "gitleaks leu o historico e nao achou segredo fora do .gitleaksignore", detalhes)


def _detalhes_ignore(ig: Ignore, alteradas: list[str] | None, hoje: date) -> list[str]:
    d = []
    for b in ig.baselines:
        if b.problema:
            continue
        estado = "VENCIDA" if b.valido_ate < hoje else "em vigor"
        d.append(f"baseline {estado}: {b.fingerprints} segredo(s) legado(s), {b.card}, valido ate {b.valido_ate.isoformat()}")
    if ig.comuns:
        d.append(f"{ig.comuns} fingerprint(s) ignorado(s) fora de baseline (rotacionados)")
    for m in ig.malformadas:
        d.append(f"AVISO: linha do .gitleaksignore que o gitleaks nao reconhece (nao suprime nada): {m}")
    if alteradas is None:
        d.append("AVISO: nao foi possivel comparar o .gitleaksignore com a branch principal")
    else:
        for a in alteradas:
            d.append(f"ALTERADO NESTA BRANCH (confira no MR): {a}")
    return d


def avaliar_g1(perfil: dict, resultados: list[Resultado], inventario: dict) -> Gate:
    tem_dotnet = inventario.get("tem_dotnet", False)
    sln = (perfil.get("dotnet") or {}).get("solution")
    if not tem_dotnet:
        return Gate("G1", NAO_SE_APLICA, "o clone nao tem .sln nem .csproj")
    if not sln:
        n = inventario.get("csproj", 0)
        return Gate("G1", NAO_EXECUTADO, f"o perfil diz que nao e .NET, mas o clone tem {n} .csproj")
    r = _primeiro(resultados, "testes")
    if r is None:
        return Gate("G1", NAO_EXECUTADO, "a etapa testes nao rodou nesta corrida")
    regras = {a.regra for a in r.achados}
    reprova = [a for a in r.achados if a.regra in G1_REPROVA]
    if reprova:
        return Gate("G1", REPROVADO, "; ".join(a.titulo for a in reprova)[:300])
    nao_rodou = [a for a in r.achados if a.regra in G1_NAO_EXECUTOU]
    if nao_rodou:
        return Gate("G1", NAO_EXECUTADO, "; ".join(a.titulo for a in nao_rodou)[:300])
    if r.estado is not Estado.OK:
        return Gate("G1", NAO_EXECUTADO, f"testes {r.estado.value}: {r.mensagem or 'sem motivo'}"[:300])
    if "teste-verde" not in regras:
        return Gate("G1", NAO_EXECUTADO, "nenhum projeto de teste com prova de execucao (TRX)")
    verdes = [a.titulo for a in r.achados if a.regra == "teste-verde"]
    return Gate("G1", PASSOU, "build ok e testes verdes com TRX: " + "; ".join(verdes)[:250])


def renomeacoes(regra: dict) -> tuple[list[dict], list[tuple[dict, dict]]]:
    """Separa as ligacoes novas de uma regra em (novas de verdade, renomeacoes).

    Renomear um tipo que ja quebrava a regra aparece na comparacao como uma ligacao nova e uma corrigida,
    porque para o binario o tipo com outro nome e outro tipo. Barrar o merge por isso seria punir quem so
    arrumou um nome. Entao a ligacao nova que tem, NA MESMA REGRA, uma corrigida com o MESMO TIPO USADO e
    tratada como renomeacao: nao reprova, e o gate diz que tratou assim.

    Cada corrigida cobre uma nova so. Tres novas e uma corrigida para o mesmo tipo usado dao uma renomeacao e
    duas novas de verdade.
    """
    livres: dict[str, list[dict]] = {}
    for c in regra.get("corrigidas", []):
        livres.setdefault(c["para"], []).append(c)
    de_verdade, renomeadas = [], []
    for l in regra.get("ligacoes", []):
        if l.get("estado") != "nova":
            continue
        fila = livres.get(l["para"])
        if fila:
            renomeadas.append((fila.pop(0), l))
        else:
            de_verdade.append(l)
    return de_verdade, renomeadas


def avaliar_g3(resultados: list[Resultado], arquitetura: dict | None) -> Gate:
    """A arquitetura nao piorou (ADR-0024 e ADR-0025). `arquitetura` e o `arquitetura.json` da corrida, ja lido.

    Olha tres coisas: dependencia proibida nova, pelas regras de `arquitetura.proibido`; namespace que entrou
    em ciclo; e metodo ou tipo que cruzou um limiar (ADR-0026). As duas ultimas nao dependem de configuracao,
    entao o gate tem o que conferir mesmo sem regra.

    Reprova o que a branch criou, e so isso: o que ja estava no commit base nao e culpa de quem chegou
    depois. Sem comparacao nao ha como saber o que e novo, e o gate fica NAO EXECUTADO.
    """
    r = _primeiro(resultados, "arquitetura")
    if r is None:
        return Gate("G3", NAO_EXECUTADO, "a etapa estrutura nao rodou nesta corrida")
    if r.estado is not Estado.OK:
        return Gate("G3", NAO_EXECUTADO, f"estrutura {r.estado.value}: {r.mensagem or 'sem motivo'}"[:300])
    if not isinstance(arquitetura, dict) or "regrasDeCamada" not in arquitetura or "ciclos" not in arquitetura:
        return Gate("G3", NAO_EXECUTADO, "a etapa estrutura nao gravou o arquitetura.json com as regras de camada e os ciclos")
    regras = arquitetura["regrasDeCamada"]
    comp = arquitetura.get("comparacao") or {}
    if comp.get("estado") != "comparado":
        motivo = (arquitetura.get("linhaDeBase") or {}).get("motivo") or "a corrida nao comparou com o commit base"
        return Gate("G3", NAO_EXECUTADO, f"sem linha de base: {motivo}"[:300])
    if "namespacesQueEntraramEmCiclo" not in comp:
        return Gate("G3", NAO_EXECUTADO, "a comparacao desta corrida nao olhou os ciclos entre namespaces")
    if "metodosQueCruzaramLimiar" not in comp:
        return Gate("G3", NAO_EXECUTADO, "a comparacao desta corrida nao olhou os limiares de metodo e de tipo")

    novas, renomeadas = [], []
    for regra in regras:
        de_verdade, pares = renomeacoes(regra)
        novas += [(regra, l) for l in de_verdade]
        renomeadas += [(regra, antes, agora) for antes, agora in pares]
    entraram = comp["namespacesQueEntraramEmCiclo"]
    ciclo_de = {ns: ciclo for ciclo in arquitetura["ciclos"].get("namespaces", []) for ns in ciclo}
    detalhes = []
    for ns in entraram[:MOSTRAR_NO_GATE]:
        vizinhos = [v or "(namespace global)" for v in ciclo_de.get(ns, []) if v != ns]
        detalhes.append(f"CICLO NOVO: o namespace {ns or '(namespace global)'} entrou em ciclo com "
                        + (", ".join(vizinhos[:4]) + (f" e mais {len(vizinhos) - 4}" if len(vizinhos) > 4 else "")))
    if len(entraram) > MOSTRAR_NO_GATE:
        detalhes.append(f"e mais {len(entraram) - MOSTRAR_NO_GATE} namespace(s) que entraram em ciclo; a lista inteira esta no arquitetura.json")
    detalhes += [f"NOVA: {l['de']} usa {l['para']} (regra {regra['de']} -> {regra['para']})"
                 + (f" em {l['arquivo']}:{l['linha']}" if l.get("arquivo") else "") for regra, l in novas[:MOSTRAR_NO_GATE]]
    if len(novas) > MOSTRAR_NO_GATE:
        detalhes.append(f"e mais {len(novas) - MOSTRAR_NO_GATE} ligacao(oes) nova(s); a lista inteira esta no arquitetura.json")
    # ---- limiares: quem estava no limiar ou abaixo no commit base e esta acima agora
    limiares = arquitetura.get("limiares") or {}
    cruzaram = [("o metodo", f"{m['tipo']}.{m['nome']}", m, m) for m in arquitetura.get("metodos", []) if m.get("cruzou")] \
        + [("o tipo", t["nome"], t, {l: t.get(c) for l, c in _CAMPO_DO_TIPO.items()}) for t in arquitetura.get("tipos", []) if t.get("cruzou")]
    for o_que, nome, item, valores in cruzaram[:MOSTRAR_NO_GATE]:
        partes = ", ".join(f"{l} {valores.get(l)} (limiar {limiares.get(l)})" for l in item["cruzou"])
        detalhes.append(f"LIMIAR: {o_que} {nome} passou de {partes}"
                        + (f" em {item['arquivo']}:{item['linha']}" if item.get("arquivo") else ""))
    if len(cruzaram) > MOSTRAR_NO_GATE:
        detalhes.append(f"e mais {len(cruzaram) - MOSTRAR_NO_GATE} metodo(s) ou tipo(s) que passaram de um limiar; "
                        "a lista inteira esta no arquitetura.json")
    detalhes += [f"tratada como renomeacao, nao reprova: {antes['de']} virou {agora['de']} (os dois usam {agora['para']})"
                 for _, antes, agora in renomeadas[:MOSTRAR_NO_GATE]]
    if len(renomeadas) > MOSTRAR_NO_GATE:
        detalhes.append(f"e mais {len(renomeadas) - MOSTRAR_NO_GATE} renomeacao(oes)")

    base = ((arquitetura.get("linhaDeBase") or {}).get("commit") or "")[:12]
    if novas or entraram or cruzaram:
        o_que = ([f"{len(novas)} ligacao(oes) proibida(s) nova(s)"] if novas else []) \
            + ([f"{len(entraram)} namespace(s) que entraram em ciclo"] if entraram else []) \
            + ([f"{len(cruzaram)} metodo(s) ou tipo(s) que passaram de um limiar"] if cruzaram else [])
        return Gate("G3", REPROVADO, f"{', '.join(o_que)} nesta branch, em relacao ao commit base {base}", detalhes)
    return Gate("G3", PASSOU,
                f"{len(regras)} regra(s) e os ciclos conferidos contra o commit base {base}: nenhuma ligacao proibida nova "
                f"({comp['ligacoesExistentes']} ja existia(m), {comp['ligacoesCorrigidas']} corrigida(s)) e nenhum namespace "
                f"entrou em ciclo ({comp['namespacesQueJaEstavamEmCiclo']} ja estava(m), "
                f"{len(comp['namespacesQueSairamDeCiclo'])} saiu(iram)); nenhum metodo ou tipo passou de limiar "
                f"({comp['metodosQuePioraram'] + comp['tiposQuePioraram']} que ja estava(m) acima piorou(aram), "
                f"{comp['metodosQueSairamDoLimiar'] + comp['tiposQueSairamDoLimiar']} saiu(iram))", detalhes)


def avaliar(perfil: dict, resultados: list[Resultado], inventario: dict, ignore: Ignore,
            alteradas: list[str] | None, hoje: date, arquitetura: dict | None = None) -> Veredito:
    modo, regras = politica(perfil)
    etapas_gate = set()
    gates: list[Gate] = []
    if modo == "portao":
        if "G1" in regras:
            gates.append(avaliar_g1(perfil, resultados, inventario))
            etapas_gate.add("testes")
        if "G2" in regras:
            gates.append(avaliar_g2(resultados, ignore, alteradas, hoje))
            etapas_gate.add("segredos")
        if "G3" in regras:
            gates.append(avaliar_g3(resultados, arquitetura))
            etapas_gate.add("arquitetura")
    incompletas = [f"{r.ferramenta} ({r.estado.value})" for r in resultados
                   if (r.categoria not in etapas_gate or e_medida(r)) and r.estado is not Estado.OK]
    codigo = codigo_de_saida(gates, incompletas)
    return Veredito(modo, gates, incompletas, codigo, frase(modo, codigo))


def avaliar_g4(envelope: dict, minimo: str) -> Gate:
    """G4 (AB#155): a branch nao traz achado novo de severidade `minimo` ou pior, em relacao ao envelope da principal.

    Gate que nao rodou nunca passa: sem a comparacao, ou com etapa que nao teve com o que comparar, NAO EXECUTADO.
    """
    from . import achados_novos        # aqui, e nao no topo: o modulo e pequeno, e so o G4 o usa
    linha = (envelope.get("corrida") or {}).get("linhaDeBase") or {}
    if linha.get("estado") != "comparada":
        motivo = linha.get("motivo") or "a corrida nao foi comparada com a principal"
        return Gate("G4", NAO_EXECUTADO, f"sem comparacao completa com a principal: {motivo}"[:300])
    novos = achados_novos.novos_a_partir_de(envelope, minimo)
    base = (linha.get("commit") or "")[:12]
    if not novos:
        return Gate("G4", PASSOU, f"nenhum achado novo de severidade {minimo} ou pior em relacao a principal (commit {base})")
    detalhes = []
    for r in novos[:MOSTRAR_NO_G4]:
        local = ((r.get("locations") or [{}])[0].get("physicalLocation") or {})
        arquivo = (local.get("artifactLocation") or {}).get("uri", "")
        linha_do_arquivo = (local.get("region") or {}).get("startLine")
        onde = f"{arquivo}:{linha_do_arquivo}" if arquivo and linha_do_arquivo else arquivo
        sev = (r.get("properties") or {}).get("depsnitch/severidade", "")
        detalhes.append(f"[{sev}] {r.get('ruleId', '')}: {(r.get('message') or {}).get('text', '')[:160]}" + (f" ({onde})" if onde else ""))
    if len(novos) > MOSTRAR_NO_G4:
        detalhes.append(f"e mais {len(novos) - MOSTRAR_NO_G4}: a lista inteira esta no envelope.json (baselineState = new)")
    return Gate("G4", REPROVADO, f"{len(novos)} achado(s) novo(s) de severidade {minimo} ou pior em relacao a principal (commit {base})",
                detalhes)


def com_gate(v: Veredito, gate: Gate) -> Veredito:
    """O veredito com mais um gate, e o codigo de saida e a frase refeitos."""
    gates_ = [*v.gates, gate]
    codigo = codigo_de_saida(gates_, v.incompletas)
    return Veredito(v.modo, gates_, v.incompletas, codigo, frase(v.modo, codigo))


def codigo_de_saida(gates: list[Gate], incompletas: list[str]) -> int:
    estados = {g.estado for g in gates}
    if REPROVADO in estados:
        return REPROVA
    if NAO_EXECUTADO in estados:
        return GATE_NAO_EXECUTADO
    if incompletas:
        return AVISO_INCOMPLETO
    return OK


def frase(modo: str, codigo: int) -> str:
    if modo != "portao":
        return {OK: "modo relatorio, sem gates: leitura completa",
                AVISO_INCOMPLETO: "modo relatorio, sem gates: leitura INCOMPLETA"}.get(codigo, "")
    return {
        OK: "PODE MERGEAR",
        REPROVA: "NAO MERGEAR: reprovado",
        GATE_NAO_EXECUTADO: "NAO MERGEAR: verificacao incompleta, veja o motivo em cada gate",
        AVISO_INCOMPLETO: "PODE MERGEAR; ver os avisos que nao rodaram",
    }[codigo]


def url_sem_credencial(url: str) -> str:
    """Tira usuario e senha da URL antes de ela ir para o relatorio (`https://u:tok@host/x` -> `https://host/x`)."""
    return re.sub(r"^([a-zA-Z][\w+.-]*://)[^/@]+@", r"\1", url or "")
