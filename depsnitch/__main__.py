"""CLI do depsnitch.

    python -m depsnitch executar                      # de dentro do repositorio do produto, que tem um .depsnitch.yml
    python -m depsnitch executar  --repo <pasta> [--so segredos]
    python -m depsnitch executar  --perfil loja  # forma antiga: perfil em perfis/ do depsnitch
    python -m depsnitch plano     --perfil loja
    python -m depsnitch gancho    --instalar "E:/caminho/do/repo"
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
import sys
import time
from datetime import date, datetime
from pathlib import Path

import yaml

from . import __version__
from . import (achados_novos, bases, brutos, cobertura, configuracao, correcao, doutor, envelope, etapa_estrutura, ferramentas, gates, historico, junit, linha_de_base, modulo, opengrep, relatorio_painel, relatorio_testes,
               proveniencia, relatorio, relatorio_do_envelope)
from .nucleo import (Estado, Resultado, apagar_arvore, clonar_commit, clonar_limpo, docker_disponivel, ferramentas_como_programa, na_imagem,
                     permitir_no_ambiente, repositorio_local)

# Codigo 3 = erro do proprio depsnitch (D6 / ADR-0013). sys.exit("texto") sairia com 1, que agora
# significa "gate reprovado": um perfil inexistente nunca pode parecer reprovacao.
ERRO_DEPSNITCH = gates.ERRO_DEPSNITCH


def _erro(msg: str) -> "NoReturn":  # noqa: F821
    print(msg, file=sys.stderr)
    raise SystemExit(ERRO_DEPSNITCH)

RAIZ = Path(__file__).resolve().parent.parent

# Etapas que gravam artefato na pasta da corrida: recebem o diretorio de saida e rodam depois das outras,
# na ordem do perfil. A `estrutura` vem por ultimo de proposito: reaproveita o build que as outras fizeram.
COM_ARTEFATO = {"sbom": ferramentas.sbom_dotnet, "estrutura": etapa_estrutura.executar, "cobertura": cobertura.executar}
# A cobertura e sempre a ultima: o coverlet troca os binarios do produto enquanto mede, e a estrutura le esses binarios.
POR_ULTIMO = ("cobertura",)


def caminho_do_perfil(nome: str) -> Path:
    """`loja` e `perfis/loja.yml` do depsnitch; um nome terminado em `.yml` ou `.yaml` e o caminho de um arquivo.

    O caminho existe para perfil que nao pode ficar no repositorio do depsnitch (o de um produto interno, por exemplo).
    """
    if nome.lower().endswith((".yml", ".yaml")):
        return Path(nome).expanduser()
    return RAIZ / "perfis" / f"{nome}.yml"


def rotulo_do_perfil(nome: str) -> str:
    """O nome que a corrida leva: o do perfil, sem pasta e sem extensao."""
    return caminho_do_perfil(nome).stem


def carregar_perfil(nome: str) -> dict:
    caminho = caminho_do_perfil(nome)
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
            estado = "DESCONHECIDA — a corrida nao comeca com ela"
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


@dataclass
class Corrida:
    """O que muda entre as duas formas de chamar o depsnitch; daqui para a frente a corrida e uma so."""
    rotulo: str               # nome no relatorio e na pasta da corrida
    perfil: dict
    alvo: Path                # a copia limpa que sera analisada
    commit: str
    ref: str
    repo: str                 # URL para os links do relatorio, sem credencial
    relatorios: Path          # onde a pasta da corrida e o HTML sao gravados
    base: linha_de_base.Base = linha_de_base.Base()   # o commit com que a corrida se compara
    raiz_local: Path | None = None    # o repositorio do dev (sem --perfil): onde o --historico grava


def _corrida_por_perfil(args) -> Corrida:
    """Forma antiga: `--perfil <nome>`, com o perfil em `perfis/` do depsnitch e o clone pela URL do perfil."""
    p = carregar_perfil(args.perfil)
    if args.repo:
        p["repo"]["url"] = args.repo
    if args.ref:
        p["repo"]["ref"] = args.ref
    ref = p["repo"].get("ref", "main")
    print(f"[depsnitch] clonando {p['repo']['url']} ({ref})...")
    try:
        alvo, commit = clonar_limpo(p["repo"]["url"], ref)
    except RuntimeError as exc:
        _erro(f"[depsnitch] {exc}")
    # O clone por URL traz `origin/HEAD`: a branch principal e a do remoto.
    return Corrida(rotulo_do_perfil(args.perfil), p, alvo, commit, ref, gates.url_sem_credencial(p["repo"]["url"]),
                   Path(args.saida) if args.saida else RAIZ / "relatorios", linha_de_base.descobrir(alvo, commit))


SAIDA_NA_IMAGEM = Path("/saida")


def saida_padrao() -> Path:
    """Onde o relatorio fica quando ninguem diz. Na imagem, a pasta que quem chamou montou: o resto morre com o conteiner."""
    return SAIDA_NA_IMAGEM if na_imagem() else Path.home() / "depsnitch" / "relatorios"


def _corrida_do_repositorio(args) -> Corrida:
    """Forma da V1: sem `--perfil`. Analisa o repositorio da pasta atual (ou de `--repo`), no que esta
    commitado, com a configuracao lida do `.depsnitch.yml` desse mesmo commit (docs/v1, pagina 4)."""
    if args.ref:
        _erro("[depsnitch] --ref so vale com --perfil. Sem perfil, o depsnitch analisa o commit em que o repositorio esta.")
    pasta = Path(args.repo or ".").resolve()
    try:
        local = repositorio_local(pasta)
        if local.nao_commitados:
            print(f"[depsnitch] AVISO: {local.nao_commitados} arquivo(s) com alteracao nao commitada. "
                  "Eles NAO entram na analise: o depsnitch olha o que esta commitado.", file=sys.stderr)
        print(f"[depsnitch] copiando {local.raiz.name} no commit {local.commit[:12]}"
              f"{' (' + local.branch + ')' if local.branch else ''}...")
        alvo = clonar_commit(local.raiz, local.commit)
    except RuntimeError as exc:
        _erro(f"[depsnitch] {exc}")

    # Monorepo (ADR-0044): vale o `.depsnitch.yml` mais perto de onde o depsnitch foi chamado. Procurado na COPIA, que so
    # tem o que esta commitado: `.depsnitch.yml` de modulo ainda nao commitado nao existe para o depsnitch.
    try:
        relativa = pasta.relative_to(local.raiz.resolve())
    except ValueError:
        relativa = Path(".")
    mod = modulo.achar(alvo, alvo / relativa)
    arquivo = alvo / mod / configuracao.ARQUIVO
    try:
        texto = arquivo.read_text(encoding="utf-8") if arquivo.exists() else None
        perfil = modulo.aplicar(configuracao.ler(texto, frozenset(ferramentas.CATALOGO) | frozenset(COM_ARTEFATO)), mod)
    except (configuracao.ErroDeConfiguracao, UnicodeDecodeError) as exc:
        modulos = modulo.outros(alvo) if texto is None else []
        apagar_arvore(alvo.parent)
        dica = (f"\n[depsnitch] Este repositorio tem {configuracao.ARQUIVO} em {len(modulos)} pasta(s): {', '.join(modulos)}. "
                "Entre numa delas, ou passe --repo com o caminho dela: o depsnitch roda uma vez por modulo.") if modulos else ""
        _erro(f"[depsnitch] {exc}{dica}")
    if mod:
        print(f"[depsnitch] modulo {mod}: vale o {configuracao.ARQUIVO} dessa pasta; a corrida olha so o que esta dentro dela.")
    rotulo = str(perfil.get("nome") or modulo.rotulo(local.raiz.name, mod))
    # A base e procurada no repositorio do dev, e nao na copia: e la que `origin/HEAD` aponta para a branch
    # principal. Na copia, `origin` e a pasta do dev, e `origin/HEAD` seria a branch em que ele esta.
    return Corrida(rotulo, perfil, alvo, local.commit, local.branch or "(sem branch)",
                   gates.url_sem_credencial(local.origem),
                   Path(args.saida) if args.saida else saida_padrao(),
                   linha_de_base.descobrir(local.raiz, local.commit), local.raiz / mod)


def _frase_da_comparacao(env: dict) -> str:
    """A linha do terminal sobre a comparacao com a principal (AB#155)."""
    linha, conta = env["corrida"]["linhaDeBase"], env["resumo"].get("porEstadoDeBase")
    if not conta:
        return f"comparacao com a principal: nao feita ({linha.get('motivo', '')})"
    soma = lambda d: sum(d.values())    # noqa: E731
    texto = (f"comparado com a principal (commit {linha.get('commit', '')[:12]}): {soma(conta['novos'])} achado(s) novo(s), "
             f"{soma(conta['existentes'])} que ja existiam, {conta['corrigidos']} corrigido(s)")
    return texto + (f"; incompleta: {linha['motivo']}" if linha["estado"] == "baseIncompleta" else "")


def registrar_no_historico(raiz: Path, arquitetura: dict | None, notas: list[dict] | None = None) -> tuple[bool, str]:
    """Grava o ponto desta corrida no `depsnitch-historico.json` do repositorio do dev. Devolve (gravou, o que dizer)."""
    return gravar_ponto(raiz / historico.ARQUIVO, arquitetura, notas, lembrar_do_commit=True)


def gravar_ponto(arquivo: Path, arquitetura: dict | None, notas: list[dict] | None = None,
                 lembrar_do_commit: bool = False) -> tuple[bool, str]:
    """Grava o ponto desta corrida num arquivo de historico: o do repositorio (`--historico`) ou um de fora dele
    (`--historico-arquivo`, para a esteira, AB#154). Devolve (gravou, o que dizer).

    Nao grava quando a etapa `estrutura` nao deixou o documento (nao ha o que registrar), nem quando o arquivo
    que ja existe nao serve: gravar por cima apagaria a serie de alguem.
    """
    atual = (arquitetura or {}).get("tendencia", {}).get("atual")
    if not atual or not atual.get("commit"):
        return False, "nao registrei o ponto: a etapa estrutura nao terminou, ou nao consegui ler o commit analisado"
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        texto = arquivo.read_text(encoding="utf-8-sig") if arquivo.exists() else None
        # o ponto leva tambem a nota de cada assunto desta corrida (as mesmas do envelope), para a tendencia delas
        arquivo.write_text(historico.registrar(texto, historico.com_assuntos(atual, notas)), encoding="utf-8", newline="\n")
    except ValueError as exc:
        return False, f"nao registrei o ponto: {exc}. Corrija ou apague o arquivo, e rode de novo"
    except (OSError, UnicodeDecodeError) as exc:
        return False, f"nao registrei o ponto: nao consegui ler ou gravar {arquivo}: {exc}"
    feito = f"ponto do commit {atual['commit'][:12]} gravado em {arquivo}"
    return True, (f"{feito}. Faca commit desse arquivo: git add {historico.ARQUIVO}" if lembrar_do_commit else f"{feito}.")


def cmd_executar(args) -> int:
    if args.historico and args.perfil:
        _erro("[depsnitch] --historico so vale sem --perfil: o ponto e gravado no repositorio em que voce esta.")
    arquivo_do_historico = getattr(args, "historico_arquivo", None)
    if args.historico and arquivo_do_historico:
        _erro("[depsnitch] use --historico (o arquivo commitado no repositorio) ou --historico-arquivo (um arquivo fora dele), nao os dois.")
    historico_de_fora = Path(arquivo_do_historico).resolve() if arquivo_do_historico else None
    inicio = time.monotonic()  # a copia do repositorio conta: e parte do tempo que o dev espera (DES-001 c)
    comecou_em = datetime.now().astimezone()
    c = _corrida_por_perfil(args) if args.perfil else _corrida_do_repositorio(args)
    if historico_de_fora:
        c.perfil["historicoArquivo"] = str(historico_de_fora)    # a etapa estrutura le a tendencia dele (AB#154)
    try:
        return _rodar_a_corrida(args, c, inicio, comecou_em)
    finally:
        # Em qualquer saida, inclusive erro interno e Ctrl+C: o clone tem o historico inteiro (SEG-001).
        _limpar_o_clone(c.alvo, args.manter_clone)


def _limpar_o_clone(alvo: Path, manter: bool) -> None:
    if manter:
        print(f"[depsnitch] clone mantido em {alvo}")
    elif not apagar_arvore(alvo.parent):
        # SEG-001: o clone tem o historico inteiro, com os segredos dele. Sobra tem de ser dita.
        print(f"[depsnitch] AVISO: nao consegui apagar o clone em {alvo.parent}. Apague a pasta a mao: "
              "ela tem o historico do repositorio.", file=sys.stderr)


def variaveis_pedidas(da_linha_de_comando, do_perfil) -> list[str]:
    """Os nomes que quem roda liberou, em maiuscula, sem repeticao. `DEPSNITCH_*` nunca: e onde mora o token."""
    nomes = [n.strip() for item in (da_linha_de_comando or []) for n in str(item).split(",")] + [str(n) for n in (do_perfil or [])]
    return list(dict.fromkeys(n.upper() for n in nomes if n.strip() and not n.strip().upper().startswith("DEPSNITCH_")))


def etapas_desconhecidas(etapas: list[str]) -> list[str]:
    return [e for e in etapas if e not in ferramentas.CATALOGO and e not in COM_ARTEFATO]


def _rodar_a_corrida(args, c: Corrida, inicio: float, comecou_em: datetime) -> int:
    clone_s = time.monotonic() - inicio
    p, alvo, commit = c.perfil, c.alvo, c.commit
    etapas = [args.so] if args.so else p.get("etapas", [])
    estranhas = etapas_desconhecidas(etapas)
    if estranhas:
        # Etapa que nao existe nao pode ser pulada em silencio: `--so segredo` (sem o s) terminaria "leitura completa".
        conhecidas = ", ".join(sorted([*ferramentas.CATALOGO, *COM_ARTEFATO]))
        _erro(f"[depsnitch] etapa desconhecida: {', '.join(estranhas)}. As que existem: {conhecidas}")
    # AB#10979: so quem roda libera variavel para o build e os testes: pela linha de comando, ou pelo perfil (que fica
    # no repositorio do depsnitch). O `.depsnitch.yml` do produto nao pode: a configuracao dele recusa a chave.
    liberadas = variaveis_pedidas(args.permitir_ambiente, (p.get("ambiente") or {}).get("permitir") if args.perfil else None)
    permitir_no_ambiente(liberadas)
    if liberadas:
        print(f"[depsnitch] variaveis liberadas para o build e os testes do produto: {', '.join(liberadas)}")
    print(f"[depsnitch] clone em {alvo} · commit {commit}")

    # UM carimbo, com SEGUNDOS, calculado no inicio e reusado no HTML la embaixo.
    # ⚠️ Dois defeitos aconteceram aqui em 04/08. (1) Sem segundos, duas corridas no mesmo minuto
    # gravavam no MESMO arquivo e a segunda apagava a primeira sem avisar — perdi a medicao da main
    # comparando os dois lados de um merge. (2) Chamar datetime.now() de novo na hora de escrever o
    # HTML dava a ele um nome diferente do da pasta de artefatos sempre que a corrida cruzava o
    # minuto, que e o caso normal: por isso nenhuma pasta batia com o seu relatorio.
    carimbo = f"{datetime.now():%Y%m%d-%H%M%S}"
    saida_artefatos = c.relatorios / f"{c.rotulo}-{carimbo}"
    resultados: list[Resultado] = []
    feitas: list[str] = []    # a etapa de cada Resultado, na mesma ordem: o envelope liga os dois pelo nome
    respostas: list[tuple[str, list[brutos.Bruto]]] = []    # o que cada ferramenta respondeu, por etapa
    brutos.recolher()         # nada de uma corrida anterior no mesmo processo

    for etapa in etapas:
        if etapa in COM_ARTEFATO:
            continue  # tratada abaixo, tem assinatura propria (precisa do diretorio de saida)
        fn = ferramentas.CATALOGO.get(etapa)
        if not fn:
            print(f"[depsnitch] etapa desconhecida, ignorando: {etapa}")
            continue
        print(f"[depsnitch] {etapa}...", end="", flush=True)
        try:
            r = fn(alvo, p)
        except Exception as exc:  # noqa: BLE001 — nenhuma ferramenta pode derrubar a corrida
            r = Resultado(etapa, etapa, Estado.FALHOU, mensagem=f"excecao nao tratada: {exc}")
        resultados.append(r)
        feitas.append(etapa)
        respostas.append((etapa, brutos.recolher()))
        print(f" {r.estado.value}, {len(r.achados)} achados, {r.duracao_s:.0f}s")

    # So `etapas`: quando nao ha --so ele ja E a lista do perfil. Olhar tambem para o perfil aqui
    # fazia o sbom rodar mesmo com `--so testes`, que e justamente o oposto do que --so pede.
    for etapa in sorted((e for e in etapas if e in COM_ARTEFATO), key=lambda e: e in POR_ULTIMO):
        print(f"[depsnitch] {etapa}...", end="", flush=True)
        try:
            extra = {"base": c.base} if etapa == "estrutura" else {}
            r = COM_ARTEFATO[etapa](alvo, p, saida_artefatos, **extra)
        except Exception as exc:  # noqa: BLE001 — nenhuma ferramenta pode derrubar a corrida
            r = Resultado(etapa, etapa, Estado.FALHOU, mensagem=f"excecao nao tratada: {exc}")
        resultados.append(r)
        feitas.append(etapa)
        respostas.append((etapa, brutos.recolher()))
        print(f" {r.estado.value}, {len(r.achados)} achados, {r.duracao_s:.0f}s")

    # Depois do sbom, que e de onde a versao que corrige sai. So enriquece: nao muda achado nem gate (ADR-0032).
    try:
        obs = correcao.aplicar(resultados, saida_artefatos, p)
    except Exception as exc:  # noqa: BLE001 — a correcao e um extra: nunca derruba a corrida
        obs = f"Versão que corrige: não consultada (erro: {exc})."
    if obs:
        print(f"[depsnitch] {obs}")

    veredito = avaliar_corrida(p, resultados, alvo, base=c.base)
    pasta_dos_brutos = brutos.gravar(saida_artefatos, respostas, envelope.Limpador(alvo))
    try:
        arquivo_junit, trx_ilegiveis = junit.gravar(saida_artefatos, respostas, envelope.Limpador(alvo))
    except Exception as exc:  # noqa: BLE001 - o junit.xml e uma saida a mais: nunca derruba a corrida
        arquivo_junit, trx_ilegiveis = None, [f"erro ao gerar: {exc}"]
    # Os numeros dos testes saem do junit.xml que acabou de ser gravado: o relatorio e o envelope leem o mesmo arquivo.
    resumo_dos_testes = relatorio_do_envelope.testes_da_pasta(saida_artefatos) if arquivo_junit else None
    # A cobertura tambem: o envelope e o relatorio leem o `cobertura.xml` que a etapa acabou de gravar.
    resumo_da_cobertura = cobertura.da_pasta(saida_artefatos)

    duracao = time.monotonic() - inicio
    destino = c.relatorios / f"{c.rotulo}-{carimbo}.html"
    versoes = proveniencia.coletar(RAIZ, alvo, etapas)
    # O envelope primeiro: o relatorio e desenhado a partir dele, e nao dos dados em memoria (ADR-0040).
    # O que nao esta no JSON nao aparece no HTML; os dois nao tem como discordar.
    da_corrida = envelope.montar(
        envelope.Corrida(saida_artefatos.name, c.rotulo, c.repo, c.ref, commit, comecou_em,
                         datetime.now().astimezone(), duracao, clone_s, alvo),
        list(zip(feitas, resultados)), veredito, versoes, envelope.artefatos_da_pasta(saida_artefatos),
        relatorio_testes.do_envelope(resumo_dos_testes, cobertura.para_o_envelope(resumo_da_cobertura)),
        relatorio_painel.para_o_envelope(relatorio_painel.notas(resultados, _arquitetura_da_corrida(resultados), resumo_dos_testes)))
    # O que a branch trouxe, em relacao ao envelope da principal (AB#155). O G4 le esta marcacao.
    if getattr(args, "comparar_com", None):
        base_env, motivo = achados_novos.ler_base(args.comparar_com)
        achados_novos.comparar(da_corrida, base_env, motivo)
        print(f"[depsnitch] {_frase_da_comparacao(da_corrida)}", file=sys.stdout if base_env else sys.stderr)
    modo, regras = gates.politica(p)
    if modo == "portao" and "G4" in regras:
        veredito = gates.com_gate(veredito, gates.avaliar_g4(da_corrida, gates.minimo_do_g4(p)))
        da_corrida["politica"] = envelope.politica(veredito, envelope.Limpador(alvo))
    relatorio_do_envelope.gerar(da_corrida, destino, _arquitetura_da_corrida(resultados), resumo_dos_testes,
                                relatorio_do_envelope.sbom_da_pasta(saida_artefatos), resumo_da_cobertura)
    codigo = veredito.codigo
    json_da_corrida = None
    try:
        json_da_corrida = envelope.gravar(da_corrida, saida_artefatos)
    except envelope.EnvelopeInvalido as exc:
        # O JSON e a saida que a esteira guarda: corrida sem ele e erro do depsnitch, nunca "aprovado".
        codigo = ERRO_DEPSNITCH
        print(f"[depsnitch] ERRO: o {envelope.ARQUIVO} desta corrida nao passou no schema e NAO foi gravado:", file=sys.stderr)
        for problema in exc.problemas[:20]:
            print(f"[depsnitch]   {problema}", file=sys.stderr)

    print()
    print(f"[depsnitch] relatorio: {destino}")
    if json_da_corrida:
        print(f"[depsnitch] json     : {json_da_corrida}")
    if pasta_dos_brutos:
        print(f"[depsnitch] brutos   : {pasta_dos_brutos}")
    if arquivo_junit:
        print(f"[depsnitch] junit    : {arquivo_junit}")
    if trx_ilegiveis:
        print(f"[depsnitch] AVISO: o junit.xml ficou sem {len(trx_ilegiveis)} resultado(s) de teste que nao deu para ler: "
              f"{', '.join(trx_ilegiveis)}", file=sys.stderr)
    for g in veredito.gates:
        print(f"[depsnitch] {g.nome}: {g.estado} - {g.motivo}")
    print(f"[depsnitch] veredito: {veredito.frase} (codigo {veredito.codigo})")
    if c.perfil.get("historicoArquivo"):
        gravou, o_que = gravar_ponto(Path(c.perfil["historicoArquivo"]), _arquitetura_da_corrida(resultados), da_corrida.get("notas"))
        print(f"[depsnitch] historico: {o_que}", file=sys.stdout if gravou else sys.stderr)
    if args.historico and c.raiz_local:
        gravou, o_que = registrar_no_historico(c.raiz_local, _arquitetura_da_corrida(resultados), da_corrida.get("notas"))
        print(f"[depsnitch] historico: {o_que}", file=sys.stdout if gravou else sys.stderr)
    if codigo != veredito.codigo:
        print(f"[depsnitch] codigo de saida: {codigo} (erro do depsnitch)", file=sys.stderr)
    return codigo


def _arquitetura_da_corrida(resultados: list[Resultado]) -> dict | None:
    """O documento que a etapa `estrutura` gravou nesta corrida, para o relatorio desenhar. None se ela nao rodou."""
    for r in resultados:
        for arq in r.artefatos:
            if arq.name == "arquitetura.json" and arq.exists():
                return json.loads(arq.read_text(encoding="utf-8"))
    return None


def avaliar_corrida(perfil: dict, resultados: list[Resultado], alvo: Path, hoje: date | None = None, base=None):
    """Le o que o veredito precisa do clone e chama a funcao pura de gates."""
    ign = alvo / ".gitleaksignore"
    texto = ign.read_text(encoding="utf-8", errors="replace") if ign.exists() else None
    try:
        alteradas = ferramentas.gitleaksignore_alterado(alvo, base)
    except Exception:  # noqa: BLE001 — sem comparacao vira aviso, nunca derruba o veredito
        alteradas = None
    return gates.avaliar(perfil, resultados, ferramentas.inventario(alvo), gates.ler_gitleaksignore(texto),
                         alteradas, hoje or date.today(), _arquitetura_da_corrida(resultados))


def cmd_gancho(args) -> int:
    repo = Path(args.instalar)
    hooks = repo / ".git" / "hooks"
    if not hooks.exists():
        _erro(f"{repo} nao parece um repositorio git (sem .git/hooks)")

    origem = RAIZ / "ganchos" / "pre-push"
    destino = hooks / "pre-push"
    conteudo = origem.read_text(encoding="utf-8").replace("__DEPSNITCH_RAIZ__", RAIZ.as_posix())
    destino.write_text(conteudo, encoding="utf-8", newline="\n")
    try:
        destino.chmod(0o755)
    except OSError:
        pass
    print(f"gancho instalado em {destino}")
    print("roda so a varredura de segredo. Para pular uma vez: DEPSNITCH_PULAR=1 git push")
    return 0


def cmd_relatorio(args) -> int:
    """Refaz o relatorio de uma corrida guardada. Nao roda ferramenta nenhuma e nao muda o veredito: so desenha."""
    try:
        destino, dados, aviso = relatorio_do_envelope.refazer(Path(args.pasta).resolve(), Path(args.saida).resolve() if args.saida else None)
    except relatorio_do_envelope.CorridaIlegivel as exc:
        print(f"[depsnitch] relatorio: {exc}", file=sys.stderr)
        return ERRO_DEPSNITCH
    if aviso:
        print(f"[depsnitch] AVISO: {aviso}", file=sys.stderr)
    pol, alvo = dados.get("politica") or {}, (dados.get("corrida") or {}).get("alvo") or {}
    print(f"[depsnitch] relatorio: {destino}")
    print(f"[depsnitch] corrida  : {(dados.get('corrida') or {}).get('id', '?')} · commit {str(alvo.get('commit', ''))[:12]} · formato {dados.get('schemaVersion')}")
    print(f"[depsnitch] veredito da corrida: {pol.get('frase', '?')} (codigo {pol.get('codigo', '?')})")
    return 0


def cmd_atualizar(args) -> int:
    print("[depsnitch] atualizar: baixando a base de avisos (usa rede)...")
    deu_certo, o_que = bases.atualizar()
    print(f"[depsnitch] atualizar: {o_que}", file=sys.stdout if deu_certo else sys.stderr)
    if not ferramentas_como_programa():
        # o programa da etapa sast (ADR-0063): baixado uma vez, conferido pelo SHA-256
        exe, motivo = opengrep.obter()
        if exe is None:
            print(f"[depsnitch] atualizar: {motivo}", file=sys.stderr)
            deu_certo = False
        else:
            print(f"[depsnitch] atualizar: opengrep {opengrep.VERSAO} pronto, conferido pelo SHA-256")
    return 0 if deu_certo else 1


def cmd_doutor(args) -> int:
    itens = doutor.conferir(Path(args.repo or ".").resolve())
    print(doutor.texto(itens))
    return doutor.codigo(itens)


def main() -> int:
    ap = argparse.ArgumentParser(prog="depsnitch", description="Analise de solucao contra clone limpo.")
    ap.add_argument("--version", action="version", version=f"depsnitch {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("plano", help="mostra o que seria executado, sem executar")
    a.add_argument("--perfil", required=True)
    a.set_defaults(fn=cmd_plano)

    b = sub.add_parser("executar", help="analisa o repositorio da pasta atual (.depsnitch.yml), ou o de um perfil")
    b.add_argument("--perfil", help="forma antiga: usa perfis/<nome>.yml do depsnitch (ou o caminho de um .yml) e clona pela URL do perfil")
    b.add_argument("--so", help="roda so uma etapa")
    b.add_argument("--repo", help="sem --perfil: pasta do repositorio (padrao: a atual). Com --perfil: sobrescreve repo.url")
    b.add_argument("--ref", help="com --perfil: sobrescreve repo.ref")
    b.add_argument("--saida", help="pasta onde gravar o relatorio (padrao: depsnitch/relatorios na pasta do usuario)")
    b.add_argument("--manter-clone", action="store_true", help="nao apaga o clone ao final")
    b.add_argument("--permitir-ambiente", action="append", metavar="NOME",
                   help="libera uma variavel de ambiente para o build e os testes do produto (pode repetir, ou separar por virgula)")
    b.add_argument("--historico", action="store_true",
                   help="sem --perfil: grava o ponto desta corrida em depsnitch-historico.json, no repositorio (docs/arquitetura.md)")
    b.add_argument("--comparar-com", metavar="ENVELOPE",
                   help="o envelope.json (ou a pasta) da ultima corrida da branch principal: marca cada achado como novo ou ja "
                        "existente, e o G4 reprova pelo que e novo (docs/envelope.md)")
    b.add_argument("--historico-arquivo", metavar="CAMINHO",
                   help="para a esteira: le a tendencia deste arquivo, fora do repositorio, e grava nele o ponto desta corrida "
                        "(no lugar do depsnitch-historico.json commitado; docs/arquitetura.md)")
    b.set_defaults(fn=cmd_executar)

    f = sub.add_parser("relatorio", help="refaz o relatorio de uma corrida guardada, a partir do envelope.json dela")
    f.add_argument("pasta", help="a pasta da corrida (a que tem o envelope.json)")
    f.add_argument("--saida", help="arquivo HTML a gravar (padrao: relatorio.html dentro da pasta da corrida)")
    f.set_defaults(fn=cmd_relatorio)

    e = sub.add_parser("atualizar", help="baixa a base de avisos de vulnerabilidade e o opengrep para a maquina (usa rede)")
    e.set_defaults(fn=cmd_atualizar)

    d = sub.add_parser("doutor", help="confere se a maquina esta pronta para rodar, e diz o que falta")
    d.add_argument("--repo", help="pasta do repositorio a conferir (padrao: a atual)")
    d.set_defaults(fn=cmd_doutor)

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
    except Exception as exc:  # noqa: BLE001 — excecao fora das etapas: erro do depsnitch, nunca "reprovado"
        print(f"[depsnitch] erro interno: {type(exc).__name__}: {exc}", file=sys.stderr)
        return ERRO_DEPSNITCH


if __name__ == "__main__":
    raise SystemExit(main())
