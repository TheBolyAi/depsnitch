"""Os cenarios congelados pela Onda 0. Cada um roda as funcoes do depsnitch contra a fixture e gera o HTML.

O laco de etapas repete o de `depsnitch/__main__.py:cmd_executar` (o mesmo `try/except` e o sbom por
ultimo), sem o clone e sem a pasta fixa `relatorios/`. O que se congela aqui e a INTERPRETACAO: o que o
depsnitch conclui a partir do que cada ferramenta respondeu.

fx-falhas repete, em memoria, o harness da Fase 1 (`harness_falhas.py`): imagem inexistente (F1-F3),
conteiner sem rede (F4), C# que nao compila (F5) e SDK em pt-BR (F6). Nenhuma linha do depsnitch muda.
"""
from __future__ import annotations

import os
import shutil
import stat
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

from depsnitch import envelope as E
from depsnitch import ferramentas as F
from depsnitch import gates as G
from depsnitch import nucleo as N
from depsnitch import relatorio as R
from depsnitch import relatorio_do_envelope as RE
from depsnitch.nucleo import Estado, Resultado

from .fixtures import criar_fx
from .gravacao import Gravador

RAIZ_TESTES = Path(__file__).resolve().parent
GRAVACOES = RAIZ_TESTES / "gravacoes"

PERFIL_FX = {
    "nome": "fx",
    "repo": {"url": "(fixture gerada)", "ref": "main"},
    "etapas": ["segredos", "dependencias", "dependencias-dotnet", "sast", "sast-dotnet", "testes", "sbom"],
    "dotnet": {"solution": "src/Fx/Fx.csproj", "test_projects": ["tests/Fx.Tests"]},
    "sast": {"caminho": "web/src"},
    "timeouts": {"segredos": 600, "dependencias": 600, "sast": 1200},
    "politica": {"modo": "portao", "regras": ["G1", "G2"]},
}

# Data fixa: o veredito depende do prazo da baseline, e o golden nao pode mudar com o calendario.
HOJE_FX = date(2026, 11, 12)

CENARIOS = ("fx-main", "fx-quebrado-cs", "fx-env-vaza", "fx-falhas")


def apagar(p: Path) -> None:
    """rmtree que nao falha calado nos objetos somente-leitura do git (a causa da SEG-001)."""
    def _tirar_somente_leitura(func, caminho, _exc):
        os.chmod(caminho, stat.S_IWRITE)
        func(caminho)
    if p.exists():
        shutil.rmtree(p, onexc=_tirar_somente_leitura)


def _etapas(alvo: Path, perfil: dict, saida: Path, etapas: list[str]) -> list[Resultado]:
    resultados: list[Resultado] = []
    for etapa in etapas:
        if etapa == "sbom":
            continue
        fn = F.CATALOGO.get(etapa)
        if not fn:
            continue
        try:
            r = fn(alvo, perfil)
        except Exception as exc:  # noqa: BLE001 — igual ao __main__
            r = Resultado(etapa, etapa, Estado.FALHOU, mensagem=f"excecao nao tratada: {exc}")
        resultados.append(r)
    if "sbom" in etapas:
        resultados.append(F.sbom_dotnet(alvo, perfil, saida))
    return resultados


@contextmanager
def _env(**vals):
    antes = {k: os.environ.get(k) for k in vals}
    os.environ.update({k: v for k, v in vals.items() if v is not None})
    for k, v in vals.items():
        if v is None:
            os.environ.pop(k, None)
    try:
        yield
    finally:
        for k, v in antes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _falhas(alvo_main: Path, alvo_q: Path, saida: Path) -> list[Resultado]:
    resultados: list[Resultado] = []

    def caso(rotulo, fn, alvo, **kw):
        r = fn(alvo, PERFIL_FX, **kw)
        r.ferramenta = f"{rotulo} :: {r.ferramenta}"
        resultados.append(r)

    # F1-F2: imagem que nao sobe (tag inexistente): mesmo caminho de um pull barrado pelo proxy
    for const, fn, nome in [("IMG_GITLEAKS", F.segredos, "F1 gitleaks imagem inexistente"),
                            ("IMG_OSV", F.dependencias_osv, "F2 osv imagem inexistente")]:
        antiga = getattr(F, const)
        setattr(F, const, antiga.split(":")[0] + ":0.0.0-nao-existe")
        try:
            caso(nome, fn, alvo_main)
        finally:
            setattr(F, const, antiga)
    # F3: o opengrep nao baixou (sem rede na primeira vez, ou proxy): a etapa diz o motivo, nunca "0 achados"
    obter = F.opengrep.obter
    F.opengrep.obter = lambda: (None, "nao deu para baixar o opengrep 2.1.0 (sem rede). A etapa sast precisa de rede na primeira vez")
    try:
        caso("F3 opengrep sem download", F.sast, alvo_main)
    finally:
        F.opengrep.obter = obter

    # F4: conteiner sem rede (maquina offline, proxy que bloqueia tudo)
    original = F.rodar_container

    def sem_rede(imagem, args, montagem, ponto_montagem="/alvo", timeout=N.TIMEOUT_PADRAO, entrypoint=None):
        cmd = ["docker", "run", "--rm", "--network", "none", "-v", f"{montagem.as_posix()}:{ponto_montagem}:ro",
               "-w", ponto_montagem]
        if entrypoint is not None:
            cmd += ["--entrypoint", entrypoint]
        return N.rodar(cmd + [imagem] + args, timeout=timeout)

    F.rodar_container = sem_rede
    try:
        caso("F4a gitleaks sem rede", F.segredos, alvo_main)
        caso("F4b osv sem rede", F.dependencias_osv, alvo_main)
    finally:
        F.rodar_container = original

    # F5: C# que nao compila
    caso("F5a roslyn com C# quebrado", F.sast_dotnet, alvo_q)
    caso("F5b testes com C# quebrado", F.build_e_testes, alvo_q)
    caso("F5c dotnet-vulnerable com C# quebrado", F.dependencias_dotnet, alvo_q)
    caso("F5d sbom com C# quebrado", F.sbom_dotnet, alvo_q, saida=saida / "sbom-q")

    # F6: SDK com interface em portugues
    with _env(DOTNET_CLI_UI_LANGUAGE="pt-BR"):
        caso("F6a roslyn pt-BR", F.sast_dotnet, alvo_main)
        caso("F6b testes pt-BR", F.build_e_testes, alvo_main)
        caso("F6c dotnet-vulnerable pt-BR", F.dependencias_dotnet, alvo_main)
    return resultados


# No fx-falhas a ferramenta vem como "F1 ... :: gitleaks": a etapa e a da ferramenta depois do "::".
ETAPA_DA_FERRAMENTA = {"gitleaks": "segredos", "osv-scanner": "dependencias", "dotnet-vulnerable": "dependencias-dotnet",
                       "semgrep": "sast", "opengrep": "sast", "roslyn": "sast-dotnet", "dotnet-test": "testes", "cyclonedx-dotnet": "sbom",
                       "depsnitch-estrutura": "estrutura"}
INICIO_FX = datetime(2026, 11, 26, 10, 15, 0, tzinfo=timezone.utc)


def envelope_do_cenario(cenario: str, ref: str, resultados: list[Resultado], veredito, alvo: Path) -> dict:
    """O envelope de um cenario: e dele que o relatorio do golden e desenhado, como numa corrida de verdade."""
    pares = [(ETAPA_DA_FERRAMENTA.get(r.ferramenta.split(" :: ")[-1], "sast"), r) for r in resultados]
    corrida = E.Corrida(cenario, cenario, "(fixture gerada)", ref, "0" * 40, INICIO_FX, INICIO_FX, 0.0, 0.0, alvo)
    return E.montar(corrida, pares, veredito)


def executar(cenario: str, trabalho: Path, modo: str, ao_terminar=None) -> tuple[Path, Gravador]:
    """Monta a fixture em `trabalho`, roda o cenario no modo pedido e devolve (html, gravador).

    `ao_terminar(resultados, veredito, alvo)`, se vier, e chamado com o que o cenario concluiu, antes de o
    HTML ser gerado. Serve para testar outra saida (o envelope) a partir da mesma corrida.
    """
    assert cenario in CENARIOS, cenario
    fx = criar_fx.criar(trabalho)
    saida = trabalho / "saida"
    alvo = trabalho / "alvo"
    caminhos = {"ALVO": alvo, "SAIDA": saida, "FX": fx.repo.parent}
    ref = {"fx-main": "main", "fx-quebrado-cs": "quebrado-cs", "fx-env-vaza": "env-vaza", "fx-falhas": "main"}[cenario]
    criar_fx.checkout(fx, ref, alvo)
    if cenario == "fx-falhas":
        caminhos["ALVO_Q"] = criar_fx.checkout(fx, "quebrado-cs", trabalho / "alvo-q")

    with Gravador(GRAVACOES / f"{cenario}.json", modo, caminhos, fx.segredos) as g:
        if cenario == "fx-falhas":
            resultados = _falhas(alvo, caminhos["ALVO_Q"], saida)
        elif cenario == "fx-env-vaza":
            # SEG-002: o build do repositorio analisado ve o ambiente de quem chamou o depsnitch
            with _env(DEPSNITCH_GIT_TOKEN="FAKE-token-de-teste-0000"):
                resultados = _etapas(alvo, PERFIL_FX, saida, ["testes"])
            lido = fx.espiao.read_text(encoding="utf-8").strip() if fx.espiao.exists() else None
            g.observar("espiao", lido)
        else:
            resultados = _etapas(alvo, PERFIL_FX, saida, PERFIL_FX["etapas"])
        ign = alvo / ".gitleaksignore"
        veredito = G.avaliar(PERFIL_FX, resultados, F.inventario(alvo),
                             G.ler_gitleaksignore(ign.read_text(encoding="utf-8") if ign.exists() else None),
                             F.gitleaksignore_alterado(alvo), HOJE_FX)
        if ao_terminar:
            ao_terminar(resultados, veredito, alvo)
        html = RE.gerar(envelope_do_cenario(cenario, ref, resultados, veredito, alvo), trabalho / f"{cenario}.html")
    return html, g
