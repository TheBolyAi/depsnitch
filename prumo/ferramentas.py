"""Uma funcao por ferramenta. Cada uma recebe o clone e o perfil, e devolve um Resultado.

Contrato de todas: NUNCA levantar excecao. Ferramenta que nao rodou vira Resultado com estado
INDISPONIVEL e o motivo. Numa corrida de horas, perder tudo no minuto 40 porque um container nao
subiu seria pior que o problema que a ferramenta ia achar.

⚠️ Tags PINADAS. Scan que muda de resultado sozinho entre duas execucoes nao serve para comparar.
"""
from __future__ import annotations

import re
from pathlib import Path

from .nucleo import (
    Achado,
    Estado,
    Resultado,
    Severidade,
    docker_disponivel,
    ler_json,
    rodar,
    rodar_container,
    tem_executavel,
)

IMG_GITLEAKS = "zricethezav/gitleaks:v8.21.2"
IMG_OSV = "ghcr.io/google/osv-scanner:v1.9.1"
IMG_SEMGREP = "semgrep/semgrep:1.97.0"
IMG_CDX_NPM = "cyclonedx/cyclonedx-npm:1.19.3"


def _sem_docker(nome: str, categoria: str, motivo: str) -> Resultado:
    return Resultado(nome, categoria, Estado.INDISPONIVEL, mensagem=motivo)


# --------------------------------------------------------------------------- segredos
def segredos(alvo: Path, perfil: dict) -> Resultado:
    ok, motivo = docker_disponivel()
    if not ok:
        return _sem_docker("gitleaks", "segredos", motivo)

    # 'detect' varre o HISTORICO, nao so a arvore. Segredo removido num commit posterior continua
    # vivo no objeto anterior — e continua valido, porque remover do codigo nao revoga a chave.
    s = rodar_container(
        IMG_GITLEAKS,
        ["detect", "--source", "/alvo", "--report-format", "json", "--report-path", "/dev/stdout", "--no-banner"],
        alvo,
        timeout=perfil.get("timeouts", {}).get("segredos", 1800),
    )
    if s.expirou:
        return Resultado("gitleaks", "segredos", Estado.TIMEOUT, s.duracao_s, s.err)

    dados = ler_json(s.out) or []
    achados = [
        Achado(
            "gitleaks",
            "segredos",
            Severidade.CRITICA,
            f"Segredo detectado: {d.get('RuleID', '?')}",
            arquivo=d.get("File", ""),
            linha=d.get("StartLine"),
            regra=d.get("RuleID", ""),
            detalhe=(
                f"commit {str(d.get('Commit', ''))[:10]} · autor {d.get('Author', '?')} · "
                f"{d.get('Date', '')[:10]}. "
                "⚠️ Remover do codigo NAO revoga a credencial: ela precisa ser rotacionada."
            ),
        )
        for d in (dados if isinstance(dados, list) else [])
    ]
    return Resultado("gitleaks", "segredos", Estado.OK, s.duracao_s, achados=achados)


# --------------------------------------------------------------------------- dependencias
def dependencias_osv(alvo: Path, perfil: dict) -> Resultado:
    ok, motivo = docker_disponivel()
    if not ok:
        return _sem_docker("osv-scanner", "dependencias", motivo)

    s = rodar_container(
        IMG_OSV,
        ["--recursive", "--format", "json", "/alvo"],
        alvo,
        timeout=perfil.get("timeouts", {}).get("dependencias", 1800),
    )
    if s.expirou:
        return Resultado("osv-scanner", "dependencias", Estado.TIMEOUT, s.duracao_s, s.err)

    dados = ler_json(s.out) or {}
    achados: list[Achado] = []
    for res in (dados.get("results") or []):
        origem = (res.get("source") or {}).get("path", "")
        for pkg in (res.get("packages") or []):
            info = pkg.get("package") or {}
            for v in (pkg.get("vulnerabilities") or []):
                achados.append(
                    Achado(
                        "osv-scanner",
                        "dependencias",
                        _sev_osv(v),
                        f"{info.get('name', '?')} {info.get('version', '')} — {v.get('id', '?')}",
                        arquivo=origem.replace("/alvo/", ""),
                        regra=v.get("id", ""),
                        detalhe=(v.get("summary") or "")[:400],
                    )
                )
    return Resultado("osv-scanner", "dependencias", Estado.OK, s.duracao_s, achados=achados)


def _sev_osv(v: dict) -> Severidade:
    """A severidade do OSV vem em lugares diferentes conforme a base de origem.

    GHSA usa database_specific.severity; outras usam o array severity com CVSS. Quando nenhuma
    das duas aparece, MEDIA — subestimar e pior que superestimar num relatorio de diagnostico.
    """
    bruto = str((v.get("database_specific") or {}).get("severity", "")).lower()
    if not bruto:
        for s in v.get("severity") or []:
            if str(s.get("type", "")).upper().startswith("CVSS"):
                bruto = str(s.get("score", "")).lower()
                break
    return {
        "critical": Severidade.CRITICA,
        "high": Severidade.ALTA,
        "moderate": Severidade.MEDIA,
        "medium": Severidade.MEDIA,
        "low": Severidade.BAIXA,
    }.get(bruto, Severidade.MEDIA)


def dependencias_dotnet(alvo: Path, perfil: dict) -> Resultado:
    """Conferencia cruzada nativa. Nao substitui o osv: le o grafo restaurado, nao o lockfile."""
    if not tem_executavel("dotnet"):
        return _sem_docker("dotnet-vulnerable", "dependencias", "dotnet nao esta no PATH")

    sln = perfil.get("dotnet", {}).get("solution")
    if not sln:
        return Resultado("dotnet-vulnerable", "dependencias", Estado.PULADA, mensagem="perfil sem dotnet.solution")

    caminho = alvo / sln
    if not caminho.exists():
        return Resultado("dotnet-vulnerable", "dependencias", Estado.PULADA, mensagem=f"{sln} nao existe no clone")

    r = rodar(["dotnet", "restore", str(caminho)], cwd=alvo, timeout=1800)
    if r.codigo != 0:
        return Resultado("dotnet-vulnerable", "dependencias", Estado.FALHOU, r.duracao_s, r.err[-400:])

    s = rodar(
        ["dotnet", "list", str(caminho), "package", "--vulnerable", "--include-transitive"],
        cwd=alvo,
        timeout=900,
    )
    achados = [
        Achado("dotnet-vulnerable", "dependencias", Severidade.ALTA, linha_txt.strip(), arquivo=sln)
        for linha_txt in s.out.splitlines()
        if linha_txt.strip().startswith(">")
    ]
    return Resultado("dotnet-vulnerable", "dependencias", Estado.OK, s.duracao_s, achados=achados)


# --------------------------------------------------------------------------- SAST
def sast(alvo: Path, perfil: dict) -> Resultado:
    """Semgrep — ⚠️ SO no front.

    MEDIDO em 04/08/2026 contra este repositorio: com p/csharp o semgrep escaneou 320 arquivos e
    devolveu 37 erros de PartialParsing e UM achado. O parser de C# dele esta atras da linguagem
    (o projeto e .NET 10 / C# 13: expressoes de colecao `= []`, construtores primarios, namespace
    com escopo de arquivo) — ele le parte do arquivo e desiste do resto, em silencio.

    Um SAST que nao consegue parsear o codigo devolve "nenhum problema encontrado", que e a pior
    resposta possivel: parece aprovacao.

    No TypeScript funciona: 146 arquivos, 1 erro, e o achado foi um XSS real (AB#9058).
    Para C#, quem faz esse trabalho e `sast_dotnet`, com o parser do proprio compilador.
    """
    ok, motivo = docker_disponivel()
    if not ok:
        return _sem_docker("semgrep", "sast", motivo)

    cfg = perfil.get("sast", {})
    regras = cfg.get("regras", ["p/typescript"])
    caminho = cfg.get("caminho", ".")

    args = ["semgrep", "scan", "--json", "--quiet", "--metrics=off"]
    for r in regras:
        args += ["--config", r]
    args.append(f"/alvo/{caminho}".rstrip("/."))

    s = rodar_container(
        IMG_SEMGREP, args, alvo,
        timeout=perfil.get("timeouts", {}).get("sast", 5400),
        entrypoint="",
    )
    if s.expirou:
        return Resultado("semgrep", "sast", Estado.TIMEOUT, s.duracao_s, s.err)

    dados = ler_json(s.out) or {}

    # Sem isto, "0 achados" e indistinguivel de "nao consegui ler o codigo".
    caminhos = dados.get("paths") or {}
    erros_parse = sum(1 for e in (dados.get("errors") or []) if "Parsing" in str(e.get("type", "")))
    nota = f"{len(caminhos.get('scanned') or [])} arquivos lidos"
    if erros_parse:
        nota += f" · ⚠️ {erros_parse} com erro de parsing (achado ausente pode ser cegueira, nao limpeza)"

    achados = [
        Achado(
            "semgrep",
            "sast",
            {"ERROR": Severidade.ALTA, "WARNING": Severidade.MEDIA, "INFO": Severidade.BAIXA}.get(
                (r.get("extra") or {}).get("severity", ""), Severidade.MEDIA
            ),
            ((r.get("extra") or {}).get("message") or r.get("check_id", "?"))[:180],
            arquivo=str(r.get("path", "")).replace("/alvo/", ""),
            linha=(r.get("start") or {}).get("line"),
            regra=r.get("check_id", ""),
        )
        for r in (dados.get("results") or [])
    ]
    return Resultado("semgrep", "sast", Estado.OK, s.duracao_s, nota, achados)


# Familias de regra CA por peso. Sem isto o Roslyn devolve 3 mil achados todos na mesma
# severidade, e um relatorio onde tudo e "medio" nao ordena nada — e o mesmo que nao ter.
# ⚠️ MEDIDO em 04/08/2026: das 55 regras que dispararam neste repositorio, as 5 mais frequentes
# (CA2007, CA1848, CA1515, CA1873, CA1002) somam 2.271 dos 3.353 achados e sao TODAS de estilo
# ou microperformance. Colocar isso em pe de igualdade com uma falha de cripto enterra a falha.
_CA_ALTA = ("CA2100", "CA2153", "CA2300", "CA2301", "CA2302", "CA2305", "CA2310", "CA2311",
            "CA2312", "CA2315", "CA2321", "CA2322", "CA2326", "CA2327", "CA2328", "CA2329",
            "CA2330", "CA2350", "CA2351", "CA2352", "CA2353", "CA2354", "CA2355", "CA2356",
            "CA2361", "CA2362", "CA3001", "CA3002", "CA3003", "CA3004", "CA3005", "CA3006",
            "CA3007", "CA3008", "CA3009", "CA3010", "CA3011", "CA3012", "CA3061", "CA3075",
            "CA3076", "CA3077", "CA3147")
_CA_MEDIA = ("CA1031", "CA1062", "CA1063", "CA1508", "CA1816", "CA1849", "CA2000", "CA2011",
             "CA2013", "CA2016", "CA2017", "CA2018", "CA2019", "CA2020", "CA2201", "CA2208",
             "CA2213", "CA2215", "CA2219", "CA2241", "CA2242", "CA2244", "CA2245", "CA2246",
             "CA2247", "CA2248", "CA2249", "CA2250", "CA2251", "CA2252", "CA1307", "CA1308",
             "CA1305", "CA1310", "CA1416", "CA2227")


def _sev_ca(regra: str) -> Severidade:
    if regra.startswith("CA5") or regra in _CA_ALTA:
        return Severidade.ALTA
    if regra in _CA_MEDIA:
        return Severidade.MEDIA
    return Severidade.BAIXA


def sast_dotnet(alvo: Path, perfil: dict) -> Resultado:
    """SAST de C# pelos analisadores do proprio compilador.

    Por que nao semgrep: ver o docstring de `sast`. O parser dele nao le C# 13.

    Os analisadores do .NET SDK (CAxxxx) usam o parser do Roslyn — o mesmo que compila — entao
    nao existe a classe de erro "nao consegui ler". `AnalysisMode=All` liga o conjunto completo
    de regras sem tocar em nenhum arquivo do repositorio alvo: e tudo por propriedade de MSBuild
    na linha de comando.
    """
    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado("roslyn", "sast", Estado.PULADA, mensagem="perfil sem dotnet.solution valido")

    s = rodar(
        [
            "dotnet", "build", str(alvo / sln), "--nologo", "--no-incremental",
            "-p:EnableNETAnalyzers=true", "-p:AnalysisMode=All", "-p:AnalysisLevel=latest",
            "-p:TreatWarningsAsErrors=false", "-p:RunAnalyzersDuringBuild=true",
        ],
        cwd=alvo,
        timeout=perfil.get("timeouts", {}).get("sast", 5400),
    )
    if s.expirou:
        return Resultado("roslyn", "sast", Estado.TIMEOUT, s.duracao_s, s.err)

    # 'arquivo(linha,col): warning CAxxxx: mensagem [projeto]'
    padrao = re.compile(r"^(?P<arq>[^(]+)\((?P<lin>\d+),\d+\):\s+warning\s+(?P<regra>CA\d+):\s+(?P<msg>.+?)(?:\s+\[[^\]]+\])?$")
    vistos: set[tuple[str, str, str]] = set()
    achados: list[Achado] = []
    for linha in s.out.splitlines():
        m = padrao.match(linha.strip())
        if not m:
            continue
        chave = (m["arq"], m["lin"], m["regra"])
        if chave in vistos:  # o mesmo arquivo compila uma vez por TFM/projeto
            continue
        vistos.add(chave)
        achados.append(
            Achado(
                "roslyn", "sast", _sev_ca(m["regra"]),
                m["msg"][:180],
                arquivo=m["arq"].replace(str(alvo) + "\\", "").replace(str(alvo) + "/", ""),
                linha=int(m["lin"]),
                regra=m["regra"],
            )
        )
    distintas = len({a.regra for a in achados})
    nota = (
        f"analisadores do .NET SDK (parser do Roslyn), AnalysisMode=All · "
        f"{len(achados)} achados em {distintas} regras CA distintas. "
        "AnalysisMode=All liga TUDO, inclusive estilo e microperformance — ordene pela severidade, "
        "nao pelo total."
    )
    return Resultado("roslyn", "sast", Estado.OK, s.duracao_s, nota, achados)


# --------------------------------------------------------------------------- SBOM
def _licenca(c: dict) -> str:
    """Extrai o rotulo da licenca de um componente CycloneDX.

    O campo aparece em tres formatos diferentes no mesmo arquivo (`license.id`, `license.name`,
    `expression`) conforme o pacote de origem. Ler so um deles perde os outros dois.
    """
    for entrada in c.get("licenses") or []:
        detalhe = entrada.get("license") or {}
        rotulo = detalhe.get("id") or detalhe.get("name") or entrada.get("expression")
        if rotulo:
            return str(rotulo).strip()
    return ""


def _licenca_desconhecida(rotulo: str) -> bool:
    """⚠️ Campo preenchido NAO e licenca conhecida.

    MEDIDO em 04/08/2026 no AgentFlow: 5 dos 109 componentes declaram a licenca com o texto
    literal "Unknown - See URL". Um teste de `if not componente["licenses"]` da esses 5 como
    licenciados e o relatorio afirma "0 sem licenca" — que e falso.
    """
    if not rotulo:
        return True
    baixo = rotulo.lower()
    return any(t in baixo for t in ("unknown", "see url", "nao especificad", "unlicensed", "proprietary"))


def _copyleft(rotulo: str) -> bool:
    baixo = rotulo.lower().replace("-", "").replace(" ", "")
    return any(t in baixo for t in ("gpl", "agpl", "lgpl", "mpl", "epl", "cddl", "osl", "sspl"))


def sbom_dotnet(alvo: Path, perfil: dict, saida: Path) -> Resultado:
    if not tem_executavel("dotnet"):
        return _sem_docker("cyclonedx-dotnet", "sbom", "dotnet nao esta no PATH")

    sln = perfil.get("dotnet", {}).get("solution")
    if not sln or not (alvo / sln).exists():
        return Resultado("cyclonedx-dotnet", "sbom", Estado.PULADA, mensagem="perfil sem dotnet.solution valido")

    saida.mkdir(parents=True, exist_ok=True)
    s = rodar(
        ["dotnet", "CycloneDX", str(alvo / sln), "-o", str(saida), "-f", "sbom-dotnet.json", "-j"],
        cwd=alvo,
        timeout=1800,
    )
    arq = saida / "sbom-dotnet.json"
    if s.codigo != 0 or not arq.exists():
        return Resultado("cyclonedx-dotnet", "sbom", Estado.FALHOU, s.duracao_s, (s.err or s.out)[-400:])

    dados = ler_json(arq.read_text(encoding="utf-8", errors="replace")) or {}
    componentes = dados.get("components") or []

    contagem: dict[str, int] = {}
    desconhecidas: list[str] = []
    copyleft: list[tuple[str, str]] = []
    for c in componentes:
        nome = f"{c.get('name', '?')} {c.get('version', '')}".strip()
        lic = _licenca(c)
        contagem[lic] = contagem.get(lic, 0) + 1
        if _licenca_desconhecida(lic):
            desconhecidas.append(nome)
        elif _copyleft(lic):
            copyleft.append((nome, lic))

    quebra = " · ".join(f"{n}× {k}" for k, n in sorted(contagem.items(), key=lambda kv: -kv[1]))
    achados = [
        Achado(
            "cyclonedx-dotnet", "sbom", Severidade.INFO,
            f"{len(componentes)} componentes .NET no SBOM (CycloneDX {dados.get('specVersion', '?')})",
            detalhe=quebra,
        )
    ]
    achados += [
        Achado(
            "cyclonedx-dotnet", "sbom", Severidade.BAIXA,
            f"Licenca nao identificada: {nome}",
            regra="licenca-desconhecida",
            detalhe=(
                "O componente traz o campo de licenca preenchido, mas com valor que nao identifica "
                "nenhuma licenca. Precisa ser conferido na origem antes de qualquer distribuicao."
            ),
        )
        for nome in desconhecidas
    ]
    achados += [
        Achado(
            "cyclonedx-dotnet", "sbom", Severidade.ALTA,
            f"Licenca copyleft: {nome} — {lic}",
            regra="licenca-copyleft",
            detalhe=(
                "Copyleft forte em produto distribuido a cliente e decisao juridica, nao tecnica. "
                "Escale antes de seguir."
            ),
        )
        for nome, lic in copyleft
    ]
    return Resultado("cyclonedx-dotnet", "sbom", Estado.OK, s.duracao_s, achados=achados, artefatos=[arq])


# --------------------------------------------------------------------------- build e testes
def build_e_testes(alvo: Path, perfil: dict) -> Resultado:
    """Build + testes. O build e SEMPRE completo, nunca incremental.

    ⚠️ MEDIDO em 04/08/2026: com a etapa sast-dotnet rodando antes no mesmo clone, o build aqui
    virava incremental, o MSBuild pulava os projetos ja atualizados e os warnings deles nunca eram
    impressos. A contagem caiu de 84 para 4 sem uma linha de codigo mudar — so pela ORDEM das
    etapas.

    Isso importa alem do numero: a catraca de review usa esta baseline para rejeitar MR que
    aumenta warning. Baseline que depende da ordem de execucao nao rejeita nada — ela aprova
    regressao em silencio. Por isso --no-incremental, mesmo custando alguns minutos.
    """
    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado("dotnet-test", "testes", Estado.PULADA, mensagem="perfil sem dotnet.solution valido")

    b = rodar(["dotnet", "build", str(alvo / sln), "--nologo", "--no-incremental"], cwd=alvo, timeout=2700)
    # Distintos: o mesmo arquivo compila uma vez por TFM/projeto e o warning sai repetido.
    warnings = len({l.strip() for l in b.out.splitlines() if ": warning " in l})
    gasto = b.duracao_s
    achados: list[Achado] = []

    if b.codigo != 0:
        achados.append(
            Achado("dotnet-test", "testes", Severidade.CRITICA, "Build falhou", detalhe=b.out[-800:])
        )
        return Resultado("dotnet-test", "testes", Estado.FALHOU, b.duracao_s, "build falhou", achados)

    achados.append(
        Achado("dotnet-test", "testes", Severidade.INFO, f"Build ok com {warnings} warnings distintos",
               detalhe=(
                   "Build completo (--no-incremental). So compare este numero com outro tirado do "
                   "mesmo jeito: build incremental omite os warnings dos projetos que nao recompilou."
               ))
    )

    projetos = cfg.get("test_projects") or []
    for proj in projetos:
        caminho = alvo / proj
        if not caminho.exists():
            achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA,
                                  f"Projeto de teste do perfil nao existe no clone: {proj}"))
            continue
        t = rodar(["dotnet", "test", str(caminho), "--nologo"], cwd=alvo, timeout=3600)
        gasto += t.duracao_s
        linha = next((l for l in t.out.splitlines() if "Passed!" in l or "Failed!" in l), "")
        achados.append(
            Achado(
                "dotnet-test", "testes",
                Severidade.INFO if t.codigo == 0 else Severidade.CRITICA,
                f"{proj}: {'verde' if t.codigo == 0 else 'VERMELHO'}",
                arquivo=proj,
                detalhe=linha.strip()[:300],
            )
        )
    return Resultado("dotnet-test", "testes", Estado.OK, gasto, achados=achados)


CATALOGO = {
    "segredos": segredos,
    "dependencias": dependencias_osv,
    "dependencias-dotnet": dependencias_dotnet,
    "sast": sast,
    "sast-dotnet": sast_dotnet,
    "testes": build_e_testes,
}
