"""Da estrutura lida pelo extrator para o documento de arquitetura: metricas por nivel, dependencias e ciclos.

Entrada: o JSON do `depsnitch-estrutura` (esquema `depsnitch-estrutura/1`), ja carregado.
Saida: um dicionario pronto para virar `arquitetura.json` (esquema `depsnitch-arquitetura/1`).

O que conta como "o produto": os assemblies analisados que nao sao de teste. Tudo fora deles e "terceiro"
(a biblioteca base do .NET, pacotes NuGet). Um projeto de teste depende do produto inteiro por definicao; se
entrasse na conta, todo assembly pareceria mais estavel do que e.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence

from . import camadas as regua_de_camadas
from . import divida, grafo, metricas

ESQUEMA_DA_ESTRUTURA = "depsnitch-estrutura/1"
ESQUEMA = "depsnitch-arquitetura/1"
CASAS = 4  # casas decimais gravadas: o bastante para ordenar, e estavel entre plataformas


def _r(valor: float | None) -> float | None:
    return None if valor is None else round(valor, CASAS)


def _namespace_de(nome_do_tipo: str) -> str:
    """Namespace pelo nome completo: tudo antes do ultimo ponto do tipo mais externo ("A.B.C+D" -> "A.B")."""
    externo = nome_do_tipo.split("+", 1)[0].split("`", 1)[0]
    return externo.rsplit(".", 1)[0] if "." in externo else ""


def analisar(estrutura: dict, assemblies_de_teste: frozenset[str] | set[str] = frozenset(),
             limiares: Mapping[str, float] | None = None, camadas: Mapping[str, Mapping] | None = None,
             proibido: Sequence[tuple[str, str] | Mapping] = (), exigir_camadas: bool = True,
             constantes_da_divida: Mapping[str, float] | None = None) -> dict:
    """Calcula o documento de arquitetura. Funcao pura: a mesma estrutura da sempre o mesmo documento.

    `camadas` e a declaracao do `.depsnitch.yml` (`camada -> {"assemblies": [...], "namespaces": [...]}`). Com ela,
    cada tipo sai com a sua camada e o documento traz as dependencias entre camadas. Levanta
    `camadas.ErroDeCamadas` se a declaracao nao bater com o produto; com `exigir_camadas=False` (o commit
    base, lido com as camadas da branch) nao levanta.

    `constantes_da_divida` troca os numeros da conta da divida (`divida.CONSTANTES_PADRAO`).

    `proibido` e a lista de dependencias que o `.depsnitch.yml` proibe: o par (camada de, camada para), ou o mapa
    com `de`, `para` e `exceto` quando a regra tem excecao. Cada uma vira uma linha em `regrasDeCamada`, com as
    ligacoes entre tipos que a quebram.

    `limiares` troca os de partida (`metricas.LIMIARES_PADRAO`), chave a chave: o que nao vier fica no de
    partida. Os numeros usados saem no documento, em `limiares`, para o relatorio dizer com que regua
    a lista foi feita.
    """
    desconhecidos = sorted(set(limiares or {}) - set(metricas.LIMIARES_PADRAO))
    if desconhecidos:
        raise ValueError(f"limiar desconhecido: {', '.join(desconhecidos)}")
    limiares = {**metricas.LIMIARES_PADRAO, **(limiares or {})}
    if estrutura.get("esquema") != ESQUEMA_DA_ESTRUTURA:
        raise ValueError(f"esquema de estrutura desconhecido: {estrutura.get('esquema')!r} (esperado {ESQUEMA_DA_ESTRUTURA})")

    produto = [a for a in estrutura["assemblies"] if a["nome"] not in assemblies_de_teste]
    nomes_do_produto = {a["nome"] for a in produto}

    # ---- indices: cada tipo do produto, e o que ele usa (dentro e fora do produto)
    tipo_info: dict[str, dict] = {}
    usa_dentro: dict[str, set[str]] = {}
    usa_fora: dict[str, set[tuple[str, str]]] = {}
    # O nome completo nao e unico no produto: dois executaveis tem cada um o seu `Program`, e nada impede duas
    # bibliotecas de declararem um tipo com o mesmo nome. Quando o nome se repete, a identidade leva o assembly.
    # Sem isso um tipo sobrescrevia o outro, e as dependencias do que sumia se perdiam sem aviso.
    repeticoes = Counter(t["nome"] for a in produto for t in a["tipos"])

    def identidade(nome: str, assembly: str) -> str:
        return nome if repeticoes[nome] <= 1 else f"{nome} ({assembly})"

    for a in produto:
        for t in a["tipos"]:
            ident = identidade(t["nome"], a["nome"])
            tipo_info[ident] = {**t, "nome": ident, "assembly": a["nome"]}
    for nome, t in tipo_info.items():
        dentro, fora = set(), set()
        for d in t["dependencias"]:
            alvo = identidade(d["tipo"], d["assembly"]) if d["assembly"] in nomes_do_produto else None
            if alvo in tipo_info:
                if alvo != nome:
                    dentro.add(alvo)
            else:
                fora.add((d["tipo"], d["assembly"]))
        usa_dentro[nome], usa_fora[nome] = dentro, fora

    usado_por: dict[str, set[str]] = defaultdict(set)
    for nome, destinos in usa_dentro.items():
        for d in destinos:
            usado_por[d].add(nome)

    ns_de = {nome: t["namespace"] for nome, t in tipo_info.items()}
    asm_de = {nome: t["assembly"] for nome, t in tipo_info.items()}

    # ---- tipos
    nivel_tipo = grafo.niveis(usa_dentro, {n: bool(usa_fora[n]) for n in tipo_info})
    rank_tipo = grafo.rank(usa_dentro)
    tipos = [_metricas_do_tipo(t, usado_por[nome], usa_dentro[nome], usa_fora[nome], nivel_tipo[nome], rank_tipo[nome], limiares)
             for nome, t in sorted(tipo_info.items())]

    # ---- pacotes (assembly e namespace): a mesma conta, mudando so o agrupamento
    assemblies, dep_assemblies, grafo_asm, _ = _pacotes(tipo_info, usa_dentro, usa_fora, usado_por, asm_de,
                                                        terceiro=lambda par: par[1], limiar=limiares["distancia"])
    namespaces, dep_namespaces, grafo_ns, fora_ns = _pacotes(tipo_info, usa_dentro, usa_fora, usado_por, ns_de,
                                                             terceiro=lambda par: _namespace_de(par[0]),
                                                             limiar=limiares["distancia"])
    for n in namespaces:
        n["assemblies"] = sorted({asm_de[t] for t in tipo_info if ns_de[t] == n["nome"]})
    # O grafo que vale para ciclo e para nivel: sem a ligacao em que um dos lados e tipo gerado (AB#10973, AB#10978)
    grafo_escrito = _grafo_dos_ciclos(tipo_info, usa_dentro, ns_de)
    nivel_ns = grafo.niveis(grafo_escrito, {n: bool(fora_ns[n]) for n in grafo_escrito})
    for n in namespaces:
        n["nivel"] = nivel_ns[n["nome"]]
        n["usaSemGerados"] = sorted(grafo_escrito[n["nome"]])
    nivel_asm = grafo.niveis(grafo_asm, {a: True for a in grafo_asm})
    for a in assemblies:
        a["nivel"] = nivel_asm[a["nome"]]

    # ---- camadas: o que o time declarou, por cima do que o codigo e
    camada_de = regua_de_camadas.classificar(tipo_info, camadas or {}, exigir_camadas)
    for t in tipos:
        t["camada"] = camada_de[t["nome"]]
    linhas_de_camada, dep_camadas = _camadas(camadas or {}, camada_de, usa_dentro)
    proibido = [regua_de_camadas.regra(r) for r in proibido]
    fora = sorted({c for r in proibido for c in (r["de"], r["para"])} - set(camadas or {}))
    if fora:
        raise ValueError(f"regra de dependencia proibida cita camada nao declarada: {', '.join(fora)}")
    regras = regua_de_camadas.conferir(proibido, camada_de, usa_dentro, tipo_info)

    ciclos_ns = grafo.ciclos(grafo_escrito)
    ciclos_tipo = grafo.ciclos(usa_dentro)
    metodos, records = _metodos_acima_do_limiar(tipo_info, limiares)
    sem_chamada = metodos_sem_chamada(tipo_info)
    duplicados = codigo_duplicado(tipo_info)
    chamadas = chamadas_entre_metodos(tipo_info)
    medidas = medidas_dos_metodos(tipo_info)

    return divida.calcular({
        "esquema": ESQUEMA,
        "limiares": limiares,
        "resumo": {
            "assemblies": len(assemblies),
            "namespaces": len(namespaces),
            "tipos": len(tipos),
            "tiposGerados": sum(1 for t in tipos if t["gerado"]),
            "tiposAcimaDoLimiar": sum(1 for t in tipos if t["acima"] and not t["gerado"]),
            "camadas": len(linhas_de_camada),
            # Sem camada declarada a pergunta nao se aplica: `None`, e nao "todos os tipos estao sem camada".
            "tiposSemCamada": sum(1 for c in camada_de.values() if c is None) if camadas else None,
            "regrasDeCamada": len(regras),
            "regrasQuebradas": sum(1 for r in regras if r["violacoes"]),
            "ligacoesProibidas": sum(r["violacoes"] for r in regras),
            "excecoesDeCamada": sum(len(r["excecoes"]) for r in regras),
            "excecoesSemUso": sum(1 for r in regras for e in r["excecoes"] if not e["ligacoes"]),
            "ligacoesEmExcecao": sum(r["ligacoesEmExcecao"] for r in regras),
            "metodos": sum(t["metodos"] for t in tipos),
            "metodosAcimaDoLimiar": sum(1 for m in metodos if not m["gerado"]),
            "recordsComMuitosCampos": sum(1 for r in records if not r["gerado"]),
            "metodosSemChamada": len(sem_chamada),
            "gruposDeCodigoDuplicado": len(duplicados),
            "metodosDuplicados": sum(len(g["metodos"]) for g in duplicados),
            "pontosDeSequencia": sum(t["pontosDeSequencia"] for t in tipos),
            "ciclosDeNamespace": len(ciclos_ns),
            "namespacesEmCiclo": sum(len(c) for c in ciclos_ns),
            "ciclosDeTipo": len(ciclos_tipo),
            "tiposEmCiclo": sum(len(c) for c in ciclos_tipo),
            "assembliesDeTesteIgnorados": sorted(set(assemblies_de_teste) & {a["nome"] for a in estrutura["assemblies"]}),
            "assembliesSemPdb": sorted(a["nome"] for a in produto if not a["temPdb"]),
        },
        "assemblies": assemblies,
        "namespaces": namespaces,
        "camadas": linhas_de_camada,
        "regrasDeCamada": regras,
        "tipos": tipos,
        "metodos": metodos,
        "dependencias": {"assemblies": dep_assemblies, "namespaces": dep_namespaces, "camadas": dep_camadas},
        "ciclos": {"namespaces": ciclos_ns, "tipos": ciclos_tipo},
        "recordsComMuitosCampos": records,
        "metodosSemChamada": sem_chamada,
        "codigoDuplicado": duplicados,
        "chamadas": chamadas,
        "medidasDosMetodos": medidas,
        "naoCobre": list(estrutura.get("naoCobre", [])),
        "avisos": list(estrutura.get("avisos", [])),
    }, dict(constantes_da_divida or {}))


def _grafo_dos_ciclos(tipo_info: dict[str, dict], usa_dentro: dict[str, set[str]], ns_de: dict[str, str]) -> dict[str, set[str]]:
    """O grafo entre namespaces que serve para achar ciclo: so as ligacoes entre tipos que alguem escreveu.

    Ligacao em que um dos lados e tipo gerado fica de fora (AB#10973). O compilador poe os tipos que ele cria
    (`<PrivateImplementationDetails>`, `<>z__ReadOnly...`) sem namespace, que e onde tambem mora o `Program` de nivel
    superior. O `Program` usa todo mundo; basta um tipo do dominio "usar" um desses gerados (uma lista literal faz
    isso) para a volta fechar, e o produto inteiro aparecer num ciclo que ninguem escreveu. A regua de camadas ja
    ignora a ligacao que sai de tipo gerado, pelo mesmo motivo. As metricas de namespace continuam com todas.
    """
    g: dict[str, set[str]] = {n: set() for n in set(ns_de.values())}
    for origem, destinos in usa_dentro.items():
        if tipo_info[origem].get("gerado"):
            continue
        for destino in destinos:
            if not tipo_info[destino].get("gerado") and ns_de[destino] != ns_de[origem]:
                g[ns_de[origem]].add(ns_de[destino])
    return g


def _metricas_do_tipo(t: dict, usado_por: set[str], usa_dentro: set[str], usa_fora: set, nivel, rank: float,
                      limiares: Mapping[str, float] = metricas.LIMIARES_PADRAO) -> dict:
    """Metricas de um tipo.

    LCOM e LCOM HS seguem o NDepend ("Code Metrics Definitions", relida em 26/11/2026):

    - M conta metodo estatico, de instancia e construtor, "but not properties get/set and events add/remove
      methods";
    - F sao os campos de instancia, e "properties and events backing fields are not counted";
    - MF e quantos metodos de M acessam o campo direto. Ler a propriedade nao conta como acessar o campo.

    Sem essas duas exclusoes, toda classe de dados sai com LCOM perto de 1 sem ter defeito nenhum.

    Uma excecao que e do depsnitch: os metodos que o compilador escreve para um `record` (Equals, ToString,
    copia...) ficam de fora de tudo. Ninguem os escreveu.
    """
    metodos = [m for m in t["metodos"] if not (m["sintetizado"] and m["especie"] != "acessor")]
    campos = sorted(c["nome"] for c in t["campos"] if not c["estatico"])
    metodos_lcom = [m for m in metodos if m["especie"] != "acessor"]
    campos_lcom = sorted(c["nome"] for c in t["campos"] if not c["estatico"] and not c["autoPropriedade"])
    acessos = [sum(1 for m in metodos_lcom if c in m["camposAcessados"]) for c in campos_lcom]

    # Grupos de coesao (LCOM4): so metodo que alguem escreveu e que opera sobre a instancia.
    # - construtor fica de fora: inicializa tudo e juntaria todos os grupos num so;
    # - acessor de propriedade tambem: cada um toca so o proprio campo, e uma classe de dados com 40
    #   propriedades sairia com 40 "grupos" sem ter defeito nenhum. Em troca, o metodo que LE uma propriedade
    #   conta como quem usa o campo por tras dela.
    # Sem campo de instancia, ou sem metodo que nao seja acessor, nao ha o que dividir: a conta nao se aplica.
    campos_do_acessor = {m["nome"]: m["camposAcessados"] for m in metodos if m["especie"] == "acessor"}
    de_instancia = [m for m in metodos if not m["estatico"] and not m["abstrato"]
                    and m["especie"] not in ("construtor", "acessor")]
    grupos = metricas.grupos_de_coesao(
        {m["nome"]: sorted(set(m["camposAcessados"]).union(
            *(campos_do_acessor.get(c, ()) for c in m["metodosChamados"]))) for m in de_instancia},
        {m["nome"]: m["metodosChamados"] for m in de_instancia},
    ) if de_instancia and campos else None

    ce = len(usa_dentro) + len(usa_fora)
    lcom, lcom_hs = _r(metricas.lcom(len(metodos_lcom), acessos)), _r(metricas.lcom_hs(len(metodos_lcom), acessos))

    return {
        "nome": t["nome"],
        "namespace": t["namespace"],
        "assembly": t["assembly"],
        "especie": t["especie"],
        "abstrato": t["abstrato"],
        # Uma ferramenta escreveu o tipo. Ele fica no grafo e nas metricas (outros dependem dele); a marca
        # serve para ele nao entrar em lista nem em regra, como o "not my code" do NDepend.
        "gerado": bool(t.get("gerado", False)),
        "visibilidade": t["visibilidade"],
        "arquivo": t["arquivo"],
        "linha": t["linha"],
        "ca": len(usado_por),
        "ce": ce,
        "ceNoProduto": len(usa_dentro),
        # Quais tipos do produto ele usa, pelo `nome` com que aparecem nesta lista. E a ligacao mais fina que o
        # documento guarda: as de namespace e de assembly sao esta, agrupada. O mapa do relatorio nasce dela.
        "usa": sorted(usa_dentro),
        "metodos": len(metodos),
        "campos": len(campos),
        "pontosDeSequencia": sum(m["pontosDeSequencia"] for m in metodos),
        "instrucoes": sum(m["instrucoes"] for m in metodos),
        "maiorComplexidadeIl": max((il for m in metodos if (il := complexidade_il_do_metodo(m)) is not None), default=None),
        "maiorComplexidadeDeFonte": max((m["complexidadeDeFonte"] for m in metodos
                                         if m.get("complexidadeDeFonte") is not None), default=None),
        "metodosNaCoesao": len(metodos_lcom),
        "camposNaCoesao": len(campos_lcom),
        "lcom": lcom,
        "lcomHs": lcom_hs,
        "gruposDeCoesao": grupos,
        "profundidadeDeHeranca": t.get("profundidadeDeHeranca"),
        "nivel": nivel,
        "rank": _r(rank),
        # Em quais limiares de tipo ele passa (ADR-0018). A comparacao usa o numero como esta gravado acima,
        # arredondado: quem le o arquivo tem de conseguir refazer a conta com o que esta nele.
        "acima": metricas.tipo_acima_do_limiar(t.get("profundidadeDeHeranca"), ce, lcom, lcom_hs,
                                               len(metodos_lcom), len(campos_lcom), limiares),
    }


def _camadas(declaradas: Mapping[str, Mapping], camada_de: Mapping[str, str | None],
             usa_dentro: Mapping[str, set[str]]) -> tuple[list[dict], list[dict]]:
    """As linhas de camada e as dependencias entre elas, na ordem em que o arquivo declara.

    O peso de uma dependencia e o numero de ligacoes entre tipos (o tipo A da camada X usa o tipo B da camada
    Y conta 1), a mesma conta das dependencias entre assemblies e entre namespaces. Tipo sem camada nao entra:
    nao ha o que dizer sobre o sentido de uma dependencia que sai de lugar nenhum.
    """
    pesos: dict[tuple[str, str], int] = defaultdict(int)
    for tipo, destinos in usa_dentro.items():
        de = camada_de[tipo]
        for d in destinos:
            para = camada_de[d]
            if de is not None and para is not None and de != para:
                pesos[(de, para)] += 1
    ordem = {nome: i for i, nome in enumerate(declaradas)}
    linhas = [{
        "nome": nome,
        "assemblies": list(c.get("assemblies", [])),
        "namespaces": list(c.get("namespaces", [])),
        "tipos": sum(1 for x in camada_de.values() if x == nome),
        "usa": sorted((para for de, para in pesos if de == nome), key=ordem.get),
        "usadaPor": sorted((de for de, para in pesos if para == nome), key=ordem.get),
    } for nome, c in declaradas.items()]
    dependencias = [{"de": de, "para": para, "tipos": peso}
                    for (de, para), peso in sorted(pesos.items(), key=lambda p: (ordem[p[0][0]], ordem[p[0][1]]))]
    return linhas, dependencias


def metodos_sem_chamada(tipo_info: dict[str, dict]) -> list[dict]:
    """Os metodos privados que nenhum metodo do proprio tipo chama (ADR-0061): codigo morto, com certeza quase total.

    Privado so e chamado de dentro do tipo, e o extrator ja junta ao metodo o que o compilador gerou para ele (lambda,
    async), inclusive quem o passa como delegate (`+=`, `Select(Metodo)`). Fica de fora o que o compilador escreveu, o
    construtor, o finalizador e a implementacao explicita de interface (nome com ponto), que e chamada pela interface.
    O que escapa: metodo chamado por reflexao (pelo nome, num texto). Tipo gerado por ferramenta tambem fica de fora.
    """
    saida = []
    for nome_do_tipo, t in tipo_info.items():
        if t.get("gerado"):
            continue
        chamados = {c for m in t["metodos"] for c in m.get("metodosChamados") or []}
        for m in t["metodos"]:
            simples = m["nome"].split("(")[0]
            if (m.get("visibilidade") != "private" or m.get("sintetizado") or simples in (".ctor", ".cctor", "Finalize")
                    or "." in simples or simples.startswith("<") or m["nome"] in chamados):
                continue
            saida.append({"tipo": nome_do_tipo, "metodo": m["nome"], "assembly": t["assembly"], "arquivo": m.get("arquivo"),
                          "linha": m.get("linha"), "linhasLogicas": m.get("pontosDeSequencia", 0)})
    return sorted(saida, key=lambda x: (-x["linhasLogicas"], x["tipo"], x["metodo"]))


def chamadas_entre_metodos(tipo_info: dict[str, dict]) -> dict[str, dict[str, list[list[str]]]]:
    """Para o mapa descer ate o metodo (AB#75): por tipo escrito, cada metodo e os metodos que ele chama, como
    `[tipo, metodo]`. Junta as chamadas ao proprio tipo (`metodosChamados`) e as de outros tipos do produto
    (`chamadasDeFora`, que o extrator so grava para tipos dos assemblies lidos). O tipo de fora vem pelo nome
    completo: quando o nome se repete em dois assemblies, a chamada fica sem destino e nao entra.

    Fica de fora o que o compilador escreveu (metodo sintetizado, nome com `<`) e o tipo gerado por ferramenta.
    Estrutura antiga, sem `chamadasDeFora`, sai so com as chamadas dentro do tipo.
    """
    por_nome: dict[str, list[str]] = defaultdict(list)
    for ident, t in tipo_info.items():
        por_nome[ident.split(" (")[0]].append(ident)
    saida: dict[str, dict[str, list[list[str]]]] = {}
    for ident, t in sorted(tipo_info.items()):
        if t.get("gerado"):
            continue
        metodos = {}
        for m in t["metodos"]:
            if m.get("sintetizado") or m["nome"].startswith("<"):
                continue
            alvos = {(ident, c) for c in m.get("metodosChamados") or []}
            for x in m.get("chamadasDeFora") or []:
                tipo, _, metodo = x.partition("::")
                donos = por_nome.get(tipo) or []
                if len(donos) == 1 and not tipo_info[donos[0]].get("gerado"):
                    alvos.add((donos[0], metodo))
            metodos[m["nome"]] = [list(a) for a in sorted(alvos)]
        if metodos:
            saida[ident] = metodos
    return saida


def complexidade_il_do_metodo(m: dict) -> int | None:
    """A complexidade de IL do metodo, ou `None` no async e no iterador (AB#128): o corpo proprio deles so dispara a
    maquina de estados, e o numero (sempre 1) nao mede o codigo escrito. Para eles vale a regua do fonte, como na
    regra de metodo complexo do NDepend, que deixa async de fora. Estrutura gravada antes da marca segue como era."""
    return None if m.get("maquinaDeEstados") else metricas.complexidade_il(m["desviosIl"])


def variaveis_do_metodo(m: dict) -> int | None:
    """As variaveis locais no IL, ou `None` no async e no iterador, pelo mesmo motivo: as variaveis deles viram campos
    da maquina de estados, e o corpo proprio quase nao tem nenhuma (AB#128)."""
    return None if m.get("maquinaDeEstados") else m.get("variaveis")


MEDIDAS_DO_METODO = ["linhasLogicas", "complexidadeDeFonte", "complexidadeIl", "parametros", "aninhamentoDeFonte"]


def medidas_dos_metodos(tipo_info: dict[str, dict]) -> dict[str, dict[str, list]]:
    """Para as metricas da selecao no mapa (AB#67): por tipo escrito, cada metodo e os numeros dele, na ordem de
    MEDIDAS_DO_METODO. Os mesmos metodos de `chamadas` (sem tipo gerado, sem o que o compilador escreveu). A complexidade
    de fonte e o aninhamento ficam `None` quando o metodo nao tem fonte lida (sem PDB, por exemplo)."""
    saida: dict[str, dict[str, list]] = {}
    for ident, t in sorted(tipo_info.items()):
        if t.get("gerado"):
            continue
        medidas = {m["nome"]: [m["pontosDeSequencia"], m.get("complexidadeDeFonte"), complexidade_il_do_metodo(m),
                               m["parametros"], m.get("aninhamentoDeFonte")]
                   for m in t["metodos"] if not (m.get("sintetizado") or m["nome"].startswith("<"))}
        if medidas:
            saida[ident] = medidas
    return saida


DUPLICADO_MINIMO = 10      # linhas logicas do metodo, para contar como codigo duplicado (AB#76)


def codigo_duplicado(tipo_info: dict[str, dict], minimo: int = DUPLICADO_MINIMO) -> list[dict]:
    """Os metodos copiados (AB#76, decisao do arquiteto em 10/12/2026): mesma forma de corpo, com `minimo` linhas logicas
    ou mais. A forma vem do extrator: os simbolos do corpo com cada nome e cada valor fixo trocados por um marcador, entao
    pega a copia exata e a copia com nomes trocados; nao pega a copia com uma linha a mais ou a menos.

    Fica de fora o que o compilador ou uma ferramenta escreveu, e o metodo sem fonte casado (sem forma). Cada grupo tem
    dois ou mais metodos; o maior grupo, de metodos maiores, vem primeiro.
    """
    por_forma: dict[str, list[dict]] = defaultdict(list)
    for nome_do_tipo, t in tipo_info.items():
        if t.get("gerado"):
            continue
        for m in t["metodos"]:
            forma, linhas = m.get("formaDoCorpo"), m.get("pontosDeSequencia") or 0
            if not forma or m.get("sintetizado") or linhas < minimo or not m.get("arquivo"):
                continue
            por_forma[forma].append({"tipo": nome_do_tipo, "metodo": m["nome"], "assembly": t["assembly"],
                                     "arquivo": m["arquivo"], "linha": m.get("linha"), "linhasLogicas": linhas})
    grupos = []
    for metodos in por_forma.values():
        if len(metodos) > 1:
            metodos.sort(key=lambda x: (x["arquivo"], x["linha"] or 0, x["metodo"]))
            grupos.append({"linhasLogicas": max(x["linhasLogicas"] for x in metodos), "metodos": metodos})
    return sorted(grupos, key=lambda g: (-g["linhasLogicas"] * len(g["metodos"]), g["metodos"][0]["arquivo"], g["metodos"][0]["linha"] or 0))


def campos_do_record_posicional(tipo: dict) -> int | None:
    """Quantos campos tem a lista de um record posicional (`record Pedido(Guid Id, string Nome)`), ou None se o tipo nao e um.

    O compilador escreve um `Deconstruct` com um parametro por campo para todo record posicional, de classe ou de
    struct, e so para ele. O `PrintMembers` confirma que e record: um `Deconstruct` escrito a mao nao vem marcado.
    """
    feitos_pelo_compilador = {m["nome"].split("(")[0]: m for m in tipo["metodos"] if m.get("sintetizado")}
    if "PrintMembers" not in feitos_pelo_compilador or "Deconstruct" not in feitos_pelo_compilador:
        return None
    return feitos_pelo_compilador["Deconstruct"]["parametros"]


def _metodos_acima_do_limiar(tipo_info: dict[str, dict], limiares: Mapping[str, float]) -> tuple[list[dict], list[dict]]:
    """Os metodos que passam de algum limiar da corrida, com os quatro numeros de cada um.

    So esses entram no `arquitetura.json`: os numeros de TODOS os metodos ja estao no `estrutura.json`, e um
    produto medio tem dezenas de milhares. Membro que o compilador escreveu fica de fora. Metodo de tipo gerado
    por ferramenta entra, com a marca, para quem quiser ver; o relatorio e a contagem do resumo o deixam de fora.

    Ordem: quem passa de mais limiares primeiro; depois a maior complexidade de fonte.

    O construtor de um record posicional nao conta como "parametros demais" (ADR-0058): a lista de parametros dele e a
    lista de campos do record, nao a assinatura de um metodo dificil de chamar. O record com campos acima do limiar sai
    na segunda lista, sem divida. Se o mesmo construtor passa de outro limiar, continua na primeira por esse motivo.
    """
    linhas, records = [], []
    for nome_do_tipo, t in tipo_info.items():
        campos = campos_do_record_posicional(t)
        for m in t["metodos"]:
            if m["sintetizado"]:
                continue
            fonte = m.get("complexidadeDeFonte")
            il = complexidade_il_do_metodo(m)
            acima = metricas.acima_do_limiar(fonte, il, m["pontosDeSequencia"], m["parametros"], limiares,
                                             m.get("aninhamentoDeFonte"), variaveis_do_metodo(m))
            if "parametros" in acima and m["especie"] == "construtor" and m["parametros"] == campos:
                acima = [a for a in acima if a != "parametros"]
                records.append({"tipo": nome_do_tipo, "assembly": t["assembly"], "arquivo": m["arquivo"] or t.get("arquivo"),
                                "linha": m["linha"] or t.get("linha"), "campos": campos, "gerado": bool(t.get("gerado", False))})
            if acima:
                linhas.append({
                    "tipo": nome_do_tipo,
                    "nome": m["nome"],
                    "assembly": t["assembly"],
                    "arquivo": m["arquivo"],
                    "linha": m["linha"],
                    "gerado": bool(t.get("gerado", False)),
                    "complexidadeDeFonte": fonte,
                    "complexidadeIl": il,
                    "linhasLogicas": m["pontosDeSequencia"],
                    "parametros": m["parametros"],
                    # ADR-0061: aninhamento (fonte) e variaveis (IL) tem limiar desde 08/12; comentario so informa
                    "aninhamentoDeFonte": m.get("aninhamentoDeFonte"),
                    "variaveis": variaveis_do_metodo(m),
                    "linhasDeComentario": m.get("linhasDeComentario"),
                    "acima": acima,
                })
    linhas.sort(key=lambda l: (-len(l["acima"]), -(l["complexidadeDeFonte"] or 0), -l["linhasLogicas"], l["tipo"], l["nome"]))
    records.sort(key=lambda r: (-r["campos"], r["tipo"]))
    return linhas, records


def _pacotes(tipo_info, usa_dentro, usa_fora, usado_por, grupo_de: dict[str, str], terceiro, limiar: float):
    """Metricas de pacote para um agrupamento de tipos (por assembly ou por namespace).

    Definicoes do NDepend para assembly, aplicadas igual ao namespace:

    - Ca: tipos de FORA do pacote (no produto) que dependem de tipos de dentro;
    - Ce: tipos de FORA do pacote usados por tipos de dentro, terceiros incluidos.

    Duas instabilidades saem, porque respondem perguntas diferentes:

    - `instabilidade` (e `distancia`, `zona`): a do NDepend, com terceiros no Ce. Como todo codigo usa dezenas
      de tipos da biblioteca base, ela fica perto de 1 em quase tudo e separa pouco;
    - `instabilidadeNoProduto` (e `distanciaNoProduto`, `zonaNoProduto`): so com as dependencias entre os
      pacotes do proprio produto. E a que mostra quem sustenta quem la dentro, e a que o grafico usa.

    Para namespace o NDepend publica so Ca e Ce contados em namespaces. Instabilidade, abstracao e distancia
    por namespace sao extensao do depsnitch, com a mesma formula do assembly: num monolito de um assembly so, e no
    namespace que a arquitetura aparece.

    Devolve (linhas, dependencias, grafo entre pacotes do produto, terceiros usados por pacote).
    """
    membros: dict[str, list[str]] = defaultdict(list)
    for nome in tipo_info:
        membros[grupo_de[nome]].append(nome)

    grafo_pacotes: dict[str, set[str]] = {g: set() for g in membros}
    pesos: dict[tuple[str, str], int] = defaultdict(int)
    terceiros_usados: dict[str, set[str]] = {g: set() for g in membros}
    linhas = []
    for g in sorted(membros):
        dentro = set(membros[g])
        entram = {u for t in dentro for u in usado_por.get(t, ()) if u not in dentro}
        saem_produto = {d for t in dentro for d in usa_dentro[t] if d not in dentro}
        saem_terceiros = {par for t in dentro for par in usa_fora[t]}
        relacoes = sum(1 for t in dentro for d in usa_dentro[t] if d in dentro)
        for t in dentro:
            for d in usa_dentro[t]:
                if d not in dentro:
                    grafo_pacotes[g].add(grupo_de[d])
                    pesos[(g, grupo_de[d])] += 1
        terceiros_usados[g] = {terceiro(par) for par in saem_terceiros}

        ca, ce = len(entram), len(saem_produto) + len(saem_terceiros)
        abstratos = sum(1 for t in dentro if tipo_info[t]["abstrato"])
        a = metricas.abstracao(abstratos, len(dentro))
        i = metricas.instabilidade(ca, ce)
        i_produto = metricas.instabilidade(ca, len(saem_produto))
        linhas.append({
            "nome": g,
            "tipos": len(dentro),
            "tiposAbstratos": abstratos,
            "tiposGerados": sum(1 for t in dentro if tipo_info[t].get("gerado")),
            "ca": ca,
            "ce": ce,
            "ceNoProduto": len(saem_produto),
            "instabilidade": _r(i),
            "abstracao": _r(a),
            "distancia": _r(metricas.distancia(a, i)),
            "zona": metricas.zona(a, i, limiar),
            "instabilidadeNoProduto": _r(i_produto),
            "distanciaNoProduto": _r(metricas.distancia(a, i_produto)),
            "zonaNoProduto": metricas.zona(a, i_produto, limiar),
            "coesaoRelacional": _r(metricas.coesao_relacional(relacoes, len(dentro))),
            "usa": sorted(grafo_pacotes[g]),
            "usadoPor": [],
            "terceiros": sorted(terceiros_usados[g]),
        })
    por_nome = {l["nome"]: l for l in linhas}
    for g, destinos in grafo_pacotes.items():
        for d in destinos:
            por_nome[d]["usadoPor"].append(g)
    for l in linhas:
        l["usadoPor"].sort()

    dependencias = [{"de": de, "para": para, "tipos": peso} for (de, para), peso in sorted(pesos.items())]
    return linhas, dependencias, grafo_pacotes, terceiros_usados
