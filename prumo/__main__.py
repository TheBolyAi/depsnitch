"""CLI do prumo.

    python -m prumo plano     --perfil agentflow
    python -m prumo executar  --perfil agentflow [--so segredos]
    python -m prumo gancho    --instalar "E:/caminho/do/repo"
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

from . import ferramentas, relatorio
from .nucleo import Estado, Resultado, clonar_limpo, docker_disponivel

RAIZ = Path(__file__).resolve().parent.parent


def carregar_perfil(nome: str) -> dict:
    caminho = RAIZ / "perfis" / f"{nome}.yml"
    if not caminho.exists():
        disponiveis = ", ".join(p.stem for p in (RAIZ / "perfis").glob("*.yml")) or "(nenhum)"
        sys.exit(f"perfil '{nome}' nao existe. Disponiveis: {disponiveis}")
    return yaml.safe_load(caminho.read_text(encoding="utf-8"))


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
        conhecida = etapa in ferramentas.CATALOGO or etapa == "sbom"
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

    print(f"[prumo] clonando {p['repo']['url']} ({p['repo'].get('ref', 'main')})...")
    try:
        alvo, commit = clonar_limpo(p["repo"]["url"], p["repo"].get("ref", "main"))
    except RuntimeError as exc:
        sys.exit(f"[prumo] {exc}")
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
    inicio = time.monotonic()

    for etapa in etapas:
        if etapa == "sbom":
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
    if "sbom" in etapas:
        print("[prumo] sbom...", end="", flush=True)
        r = ferramentas.sbom_dotnet(alvo, p, saida_artefatos)
        resultados.append(r)
        print(f" {r.estado.value}, {len(r.achados)} achados")

    duracao = time.monotonic() - inicio
    destino = RAIZ / "relatorios" / f"{args.perfil}-{carimbo}.html"
    relatorio.gerar(args.perfil, p["repo"].get("ref", "main"), commit, resultados, destino, duracao)

    print()
    print(f"[prumo] relatorio: {destino}")
    if not args.manter_clone:
        shutil.rmtree(alvo.parent, ignore_errors=True)
    else:
        print(f"[prumo] clone mantido em {alvo}")
    return 0


def cmd_gancho(args) -> int:
    repo = Path(args.instalar)
    hooks = repo / ".git" / "hooks"
    if not hooks.exists():
        sys.exit(f"{repo} nao parece um repositorio git (sem .git/hooks)")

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
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
