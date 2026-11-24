"""CLI do prumo.

    python -m prumo plano     --perfil agentflow
    python -m prumo executar  --perfil agentflow [--so segredos]
    python -m prumo gancho    --instalar "E:/caminho/do/repo"
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime
from pathlib import Path

import yaml

from . import etapa_estrutura, ferramentas, gates, proveniencia, relatorio
from .nucleo import Estado, Resultado, apagar_arvore, clonar_limpo, docker_disponivel, permitir_no_ambiente

# Codigo 3 = erro do proprio prumo (D6 / ADR-0013). sys.exit("texto") sairia com 1, que agora
# significa "gate reprovado": um perfil inexistente nunca pode parecer reprovacao.
ERRO_PRUMO = gates.ERRO_PRUMO


def _erro(msg: str) -> "NoReturn":  # noqa: F821
    print(msg, file=sys.stderr)
    raise SystemExit(ERRO_PRUMO)

RAIZ = Path(__file__).resolve().parent.parent

# Etapas que gravam artefato na pasta da corrida: recebem o diretorio de saida e rodam depois das outras,
# na ordem do perfil. A `estrutura` vem por ultimo de proposito: reaproveita o build que as outras fizeram.
COM_ARTEFATO = {"sbom": ferramentas.sbom_dotnet, "estrutura": etapa_estrutura.executar}


def carregar_perfil(nome: str) -> dict:
    caminho = RAIZ / "perfis" / f"{nome}.yml"
    if not caminho.exists():
        disponiveis = ", ".join(p.stem for p in (RAIZ / "perfis").glob("*.yml")) or "(nenhum)"
        _erro(f"perfil '{nome}' nao existe. Disponiveis: {disponiveis}")
    perfil = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    problemas = gates.erros_de_politica(perfil)
    if problemas:
        _erro(f"perfil '{nome}' invalido: " + "; ".join(problemas))
    return perfil


def cmd_plano(args) -> int:
    p = carregar_perfil(args.perfil)
    ok, motivo = docker_disponivel()

    print(f"perfil    : {args.perfil}")
    print(f"repo      : {p['repo']['url']}")
    print(f"ref       : {p['repo'].get('ref', 'main')}")
    print(f"docker    : {'ok — ' + motivo if ok else 'INDISPONIVEL — ' + motivo}")
    print()
    print("etapas:")
    for etapa in p.get("etapas", []):
        conhecida = etapa in ferramentas.CATALOGO or etapa in COM_ARTEFATO
        container = etapa in ("segredos", "dependencias", "sast")
        if not conhecida:
            estado = "DESCONHECIDA — vai ser ignorada"
        elif container and not ok:
            estado = "container — NAO vai rodar, Docker fechado"
        elif container:
            estado = "container"
        else:
            estado = "nativo"
        print(f"  - {etapa:22} {estado}")
    if not ok:
        print()
        print("⚠️ Docker Desktop fechado: as etapas em container entram no relatorio como nao executadas.")
    return 0


def cmd_executar(args) -> int:
    p = carregar_perfil(args.perfil)
    if args.repo:
        p["repo"]["url"] = args.repo
    if args.ref:
        p["repo"]["ref"] = args.ref
    etapas = [args.so] if args.so else p.get("etapas", [])
    permitir_no_ambiente((p.get("ambiente") or {}).get("permitir"))

    inicio = time.monotonic()  # o clone conta: e parte do tempo que o dev espera (DES-001 c)
    print(f"[prumo] clonando {p['repo']['url']} ({p['repo'].get('ref', 'main')})...")
    try:
        alvo, commit = clonar_limpo(p["repo"]["url"], p["repo"].get("ref", "main"))
    except RuntimeError as exc:
        _erro(f"[prumo] {exc}")
    print(f"[prumo] clone em {alvo} · commit {commit}")

    # UM carimbo, com SEGUNDOS, calculado no inicio e reusado no HTML la embaixo.
    # ⚠️ Dois defeitos aconteceram aqui em 04/08. (1) Sem segundos, duas corridas no mesmo minuto
    # gravavam no MESMO arquivo e a segunda apagava a primeira sem avisar — perdi a medicao da main
    # comparando os dois lados de um merge. (2) Chamar datetime.now() de novo na hora de escrever o
    # HTML dava a ele um nome diferente do da pasta de artefatos sempre que a corrida cruzava o
    # minuto, que e o caso normal: por isso nenhuma pasta batia com o seu relatorio.
    carimbo = f"{datetime.now():%Y%m%d-%H%M%S}"
    saida_artefatos = RAIZ / "relatorios" / f"{args.perfil}-{carimbo}"
    resultados: list[Resultado] = []

    for etapa in etapas:
        if etapa in COM_ARTEFATO:
            continue  # tratada abaixo, tem assinatura propria (precisa do diretorio de saida)
        fn = ferramentas.CATALOGO.get(etapa)
        if not fn:
            print(f"[prumo] etapa desconhecida, ignorando: {etapa}")
            continue
        print(f"[prumo] {etapa}...", end="", flush=True)
        try:
            r = fn(alvo, p)
        except Exception as exc:  # noqa: BLE001 — nenhuma ferramenta pode derrubar a corrida
            r = Resultado(etapa, etapa, Estado.FALHOU, mensagem=f"excecao nao tratada: {exc}")
        resultados.append(r)
        print(f" {r.estado.value}, {len(r.achados)} achados, {r.duracao_s:.0f}s")

    # So `etapas`: quando nao ha --so ele ja E a lista do perfil. Olhar tambem para o perfil aqui
    # fazia o sbom rodar mesmo com `--so testes`, que e justamente o oposto do que --so pede.
    for etapa in (e for e in etapas if e in COM_ARTEFATO):
        print(f"[prumo] {etapa}...", end="", flush=True)
        try:
            r = COM_ARTEFATO[etapa](alvo, p, saida_artefatos)
        except Exception as exc:  # noqa: BLE001 — nenhuma ferramenta pode derrubar a corrida
            r = Resultado(etapa, etapa, Estado.FALHOU, mensagem=f"excecao nao tratada: {exc}")
        resultados.append(r)
        print(f" {r.estado.value}, {len(r.achados)} achados, {r.duracao_s:.0f}s")

    veredito = avaliar_corrida(p, resultados, alvo)

    duracao = time.monotonic() - inicio
    destino = RAIZ / "relatorios" / f"{args.perfil}-{carimbo}.html"
    relatorio.gerar(args.perfil, p["repo"].get("ref", "main"), commit, resultados, destino, duracao,
                    veredito=veredito, repo=gates.url_sem_credencial(p["repo"]["url"]),
                    proveniencia=proveniencia.coletar(RAIZ, alvo, etapas))

    print()
    print(f"[prumo] relatorio: {destino}")
    for g in veredito.gates:
        print(f"[prumo] {g.nome}: {g.estado} - {g.motivo}")
    print(f"[prumo] veredito: {veredito.frase} (codigo {veredito.codigo})")
    if not args.manter_clone:
        if not apagar_arvore(alvo.parent):
            # SEG-001: o clone tem o historico inteiro, com os segredos dele. Sobra tem de ser dita.
            print(f"[prumo] AVISO: nao consegui apagar o clone em {alvo.parent}. Apague a pasta a mao: "
                  "ela tem o historico do repositorio.", file=sys.stderr)
    else:
        print(f"[prumo] clone mantido em {alvo}")
    return veredito.codigo


def avaliar_corrida(perfil: dict, resultados: list[Resultado], alvo: Path, hoje: date | None = None):
    """Le o que o veredito precisa do clone e chama a funcao pura de gates."""
    ign = alvo / ".gitleaksignore"
    texto = ign.read_text(encoding="utf-8", errors="replace") if ign.exists() else None
    try:
        alteradas = ferramentas.gitleaksignore_alterado(alvo)
    except Exception:  # noqa: BLE001 — sem comparacao vira aviso, nunca derruba o veredito
        alteradas = None
    return gates.avaliar(perfil, resultados, ferramentas.inventario(alvo), gates.ler_gitleaksignore(texto),
                         alteradas, hoje or date.today())


def cmd_gancho(args) -> int:
    repo = Path(args.instalar)
    hooks = repo / ".git" / "hooks"
    if not hooks.exists():
        _erro(f"{repo} nao parece um repositorio git (sem .git/hooks)")

    origem = RAIZ / "ganchos" / "pre-push"
    destino = hooks / "pre-push"
    conteudo = origem.read_text(encoding="utf-8").replace("__PRUMO_RAIZ__", RAIZ.as_posix())
    destino.write_text(conteudo, encoding="utf-8", newline="\n")
    try:
        destino.chmod(0o755)
    except OSError:
        pass
    print(f"gancho instalado em {destino}")
    print("roda so a varredura de segredo. Para pular uma vez: PRUMO_PULAR=1 git push")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="prumo", description="Analise de solucao contra clone limpo.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("plano", help="mostra o que seria executado, sem executar")
    a.add_argument("--perfil", required=True)
    a.set_defaults(fn=cmd_plano)

    b = sub.add_parser("executar", help="clona e roda as etapas do perfil")
    b.add_argument("--perfil", required=True)
    b.add_argument("--so", help="roda so uma etapa")
    b.add_argument("--repo", help="sobrescreve repo.url do perfil (aceita caminho local)")
    b.add_argument("--ref", help="sobrescreve repo.ref do perfil")
    b.add_argument("--manter-clone", action="store_true", help="nao apaga o clone ao final")
    b.set_defaults(fn=cmd_executar)

    c = sub.add_parser("gancho", help="instala o pre-push num repositorio alvo")
    c.add_argument("--instalar", required=True, metavar="CAMINHO")
    c.set_defaults(fn=cmd_gancho)

    args = ap.parse_args()
    for fluxo in (sys.stdout, sys.stderr):  # console do Windows em cp1252 troca acento por "?" (POR-004)
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    try:
        return args.fn(args)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 — excecao fora das etapas: erro do prumo, nunca "reprovado"
        print(f"[prumo] erro interno: {type(exc).__name__}: {exc}", file=sys.stderr)
        return ERRO_PRUMO


if __name__ == "__main__":
    raise SystemExit(main())
