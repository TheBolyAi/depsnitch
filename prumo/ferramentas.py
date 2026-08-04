"""Uma funcao por ferramenta. Cada uma recebe o clone e o perfil, e devolve um Resultado.

Contrato de todas: NUNCA levantar excecao. Ferramenta que nao rodou vira Resultado com estado
INDISPONIVEL e o motivo. Numa corrida de horas, perder tudo no minuto 40 porque um container nao
subiu seria pior que o problema que a ferramenta ia achar.

⚠️ Tags PINADAS. Scan que muda de resultado sozinho entre duas execucoes nao serve para comparar.
"""
from __future__ import annotations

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
    ok, motivo = docker_disponivel()
    if not ok:
        return _sem_docker("semgrep", "sast", motivo)

    regras = perfil.get("sast", {}).get("regras", ["p/default"])
    args = ["semgrep", "scan", "--json", "--quiet", "--metrics=off"]
    for r in regras:
        args += ["--config", r]
    args.append("/alvo")

    s = rodar_container(
        IMG_SEMGREP, args, alvo,
        timeout=perfil.get("timeouts", {}).get("sast", 5400),
        entrypoint="",
    )
    if s.expirou:
        return Resultado("semgrep", "sast", Estado.TIMEOUT, s.duracao_s, s.err)

    dados = ler_json(s.out) or {}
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
    return Resultado("semgrep", "sast", Estado.OK, s.duracao_s, achados=achados)


# --------------------------------------------------------------------------- SBOM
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
    sem_licenca = [c for c in componentes if not c.get("licenses")]

    achados = [
        Achado(
            "cyclonedx-dotnet", "sbom", Severidade.INFO,
            f"{len(componentes)} componentes .NET no SBOM",
            detalhe=f"{len(sem_licenca)} sem licenca declarada",
        )
    ]
    achados += [
        Achado(
            "cyclonedx-dotnet", "sbom", Severidade.BAIXA,
            f"Sem licenca declarada: {c.get('name', '?')} {c.get('version', '')}",
            regra="licenca-ausente",
        )
        for c in sem_licenca
    ]
    return Resultado("cyclonedx-dotnet", "sbom", Estado.OK, s.duracao_s, achados=achados, artefatos=[arq])


# --------------------------------------------------------------------------- build e testes
def build_e_testes(alvo: Path, perfil: dict) -> Resultado:
    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado("dotnet-test", "testes", Estado.PULADA, mensagem="perfil sem dotnet.solution valido")

    b = rodar(["dotnet", "build", str(alvo / sln), "--nologo"], cwd=alvo, timeout=2700)
    warnings = sum(1 for l in b.out.splitlines() if ": warning " in l)
    achados: list[Achado] = []

    if b.codigo != 0:
        achados.append(
            Achado("dotnet-test", "testes", Severidade.CRITICA, "Build falhou", detalhe=b.out[-800:])
        )
        return Resultado("dotnet-test", "testes", Estado.FALHOU, b.duracao_s, "build falhou", achados)

    achados.append(
        Achado("dotnet-test", "testes", Severidade.INFO, f"Build ok com {warnings} warnings",
               detalhe="warnings distintos contados na saida do build")
    )

    projetos = cfg.get("test_projects") or []
    for proj in projetos:
        caminho = alvo / proj
        if not caminho.exists():
            achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA,
                                  f"Projeto de teste do perfil nao existe no clone: {proj}"))
            continue
        t = rodar(["dotnet", "test", str(caminho), "--nologo"], cwd=alvo, timeout=3600)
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
    return Resultado("dotnet-test", "testes", Estado.OK, achados=achados)


CATALOGO = {
    "segredos": segredos,
    "dependencias": dependencias_osv,
    "dependencias-dotnet": dependencias_dotnet,
    "sast": sast,
    "testes": build_e_testes,
}
