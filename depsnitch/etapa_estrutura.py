"""Etapa `estrutura`: compila o produto, roda o extrator e grava a analise de arquitetura (ADR-0016).

Passos, cada um com a sua prova. Se um falha, a etapa sai FALHOU com o motivo, nunca "ok, 0":

1. build da solution (o extrator le o binario; produto que nao compila nao tem arquitetura a medir);
2. descoberta dos assemblies: cada projeto da solution diz ao MSBuild onde esta a sua DLL;
3. extrator `depsnitch-estrutura` (C#, em `estrutura/`), compilado na primeira vez;
4. conferencia do que ele gravou e calculo das metricas (`depsnitch.arquitetura`).

Artefatos, na pasta da corrida: `estrutura.json` (fatos) e `arquitetura.json` (metricas e ciclos).
Esta etapa e de aviso: nao entra em gate. Regras de arquitetura com linha de base sao da Onda 10.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import configuracao, historico, linha_de_base, nucleo
from .arquitetura import analise, codigo, comparacao, mudancas
from .arquitetura.camadas import ErroDeCamadas
from .ferramentas import prova_roslyn
from .linha_de_base import Base
from .nucleo import Achado, Estado, Resultado, Severidade

NOME = "depsnitch-estrutura"
CATEGORIA = "arquitetura"
def _projeto_do_extrator() -> Path:
    """O codigo do extrator: no repositorio (clone, imagem, app), ao lado do pacote; instalado com pip ou pipx (AB#72),
    em <prefixo>/share/depsnitch/estrutura. Sem nenhum dos dois, o do repositorio (a etapa diz que nao achou)."""
    no_repositorio = Path(__file__).resolve().parent.parent / "estrutura" / "Depsnitch.Estrutura"
    instalado = Path(sys.prefix) / "share" / "depsnitch" / "estrutura" / "Depsnitch.Estrutura"
    return no_repositorio if no_repositorio.is_dir() or not instalado.is_dir() else instalado


PROJETO_DO_EXTRATOR = _projeto_do_extrator()
_RESUMO = re.compile(r"^depsnitch-estrutura: (\d+) assemblies, (\d+) tipos, (\d+) dependencias, (\d+) avisos\s*$", re.MULTILINE)


def e_arquivo_de_projeto(caminho: Path) -> bool:
    return caminho.suffix.lower() in (".csproj", ".vbproj", ".fsproj")


def projetos_da_solution(saida_do_sln_list: str) -> list[str]:
    """Caminhos de projeto na saida de `dotnet sln list`. O cabecalho muda com o idioma; os caminhos nao."""
    return [l.strip() for l in saida_do_sln_list.splitlines() if l.strip().lower().endswith((".csproj", ".vbproj", ".fsproj"))]


def ler_propriedades(saida_do_msbuild: str) -> dict[str, str]:
    """Propriedades de `dotnet msbuild -getProperty:A -getProperty:B`, que saem como JSON em `Properties`."""
    dados = nucleo.ler_json(saida_do_msbuild)
    propriedades = dados.get("Properties") if isinstance(dados, dict) else None
    return {k: str(v) for k, v in propriedades.items()} if isinstance(propriedades, dict) else {}


def prova_do_extrator(codigo: int, out: str, estrutura) -> str:
    """Motivo da FALTA de prova de leitura do extrator, ou "" se ele provou que leu.

    Tres coisas: codigo 0; JSON no esquema esperado, com ao menos um assembly e ao menos um tipo; e os numeros
    da linha de resumo do stdout iguais aos contados no JSON. A terceira pega arquivo velho no lugar do novo.
    """
    if codigo != 0:
        return f"o extrator saiu com rc={codigo}"
    if not isinstance(estrutura, dict) or estrutura.get("esquema") != analise.ESQUEMA_DA_ESTRUTURA:
        return "sem prova de leitura: o extrator nao gravou um JSON no esquema esperado"
    assemblies = estrutura.get("assemblies") or []
    tipos = sum(len(a.get("tipos") or []) for a in assemblies)
    dependencias = sum(len(t.get("dependencias") or []) for a in assemblies for t in a.get("tipos") or [])
    if not assemblies or tipos == 0:
        return f"sem prova de leitura: {len(assemblies)} assembly(ies) e {tipos} tipo(s) no JSON"
    m = _RESUMO.search(out or "")
    if not m:
        return "sem prova de leitura: o extrator nao imprimiu a linha de resumo"
    if (int(m[1]), int(m[2]), int(m[3])) != (len(assemblies), tipos, dependencias):
        return (f"saida incoerente do extrator: resumo diz {m[1]} assemblies, {m[2]} tipos e {m[3]} dependencias; "
                f"o JSON tem {len(assemblies)}, {tipos} e {dependencias}")
    return ""


def achados_da_analise(doc: dict) -> list[Achado]:
    """O que a analise tem a dizer sem linha de base: o resumo, os ciclos entre namespaces e as regras de
    camada quebradas."""
    r = doc["resumo"]
    achados = [Achado(
        NOME, CATEGORIA, Severidade.INFO,
        f"{r['assemblies']} assembly(ies), {r['namespaces']} namespace(s), {r['tipos']} tipo(s), {r['metodos']} metodo(s)",
        regra="estrutura-lida",
        detalhe=(f"{r['pontosDeSequencia']} linhas logicas (pontos de sequencia do PDB). "
                 f"{r['ciclosDeNamespace']} ciclo(s) entre namespaces, {r['ciclosDeTipo']} entre tipos. "
                 "Os numeros por assembly, namespace e tipo estao no arquivo arquitetura.json desta corrida."),
    )]
    entraram = set((doc.get("comparacao") or {}).get("namespacesQueEntraramEmCiclo") or [])
    comparado = (doc.get("comparacao") or {}).get("estado") == "comparado"
    for ciclo in doc["ciclos"]["namespaces"]:
        novos = f" ({len(entraram & set(ciclo))} entraram nesta branch)" if comparado and "namespacesQueEntraramEmCiclo" in doc["comparacao"] else ""
        achados.append(Achado(
            NOME, CATEGORIA, Severidade.MEDIA,
            f"Ciclo entre {len(ciclo)} namespaces: {', '.join(ciclo[:4])}{'...' if len(ciclo) > 4 else ''}{novos}",
            regra="ciclo-de-namespace",
            detalhe=("Estes namespaces dependem uns dos outros em circulo: nenhum pode ser entendido, testado ou "
                     "movido sem os outros. Lista completa: " + ", ".join(ciclo))[:900],
        ))
    for regra in doc.get("regrasDeCamada", []):
        if not regra["violacoes"]:
            continue
        exemplos = "; ".join(f"{l['de']} usa {l['para']}" for l in regra["ligacoes"][:3])
        novas = f", {regra['novas']} nova(s) nesta branch" if "novas" in regra else ""
        achados.append(Achado(
            NOME, CATEGORIA, Severidade.MEDIA,
            f"Dependencia proibida: a camada {regra['de']} usa a camada {regra['para']} em {regra['violacoes']} ligacao(oes){novas}",
            regra="dependencia-proibida",
            detalhe=(f"O .depsnitch.yml deste repositorio proibe {regra['de']} de depender de {regra['para']}. "
                     f"Exemplos: {exemplos}{'...' if regra['violacoes'] > 3 else ''}. "
                     "A lista inteira esta em arquitetura.json, campo regrasDeCamada.")[:900],
        ))
    return achados


@dataclass
class Leitura:
    """O que a leitura de um commit devolve: a estrutura, ou o motivo de nao ter lido."""
    estrutura: dict | None = None
    de_teste: set[str] = field(default_factory=set)
    sem_dll: list[str] = field(default_factory=list)
    projetos: int = 0
    gasto: float = 0.0
    estado: Estado = Estado.OK
    motivo: str = ""


def ler_produto(alvo: Path, perfil: dict, arq_estrutura: Path) -> Leitura:
    """Compila a solution em `alvo`, acha os assemblies e roda o extrator, gravando em `arq_estrutura`.

    Serve ao commit analisado e ao commit base: a leitura e a mesma, so muda a pasta.
    """
    solution = alvo / perfil["dotnet"]["solution"]
    r = Leitura()

    def falhou(motivo: str, estado: Estado = Estado.FALHOU) -> Leitura:
        r.estado, r.motivo, r.estrutura = estado, motivo[:400], None
        return r

    # 1. build. Incremental de proposito: se outra etapa ja compilou, isto custa segundos.
    b = nucleo.rodar(["dotnet", "build", str(solution), "--nologo"], cwd=alvo,
                     timeout=perfil.get("timeouts", {}).get("estrutura", 2700))
    r.gasto += b.duracao_s
    if b.expirou:
        return falhou("o build estourou o tempo", Estado.TIMEOUT)
    falta = prova_roslyn(b.codigo, b.out, alvo)
    if falta:
        return falhou(falta)

    # 2. onde esta a DLL de cada projeto
    if e_arquivo_de_projeto(solution):
        # `dotnet.solution` pode ser um arquivo de projeto (o alcance ja trata assim): e um projeto so, e o
        # `dotnet sln` responde "Invalid solution" para ele (AB#10974).
        projetos = [solution.name]
    else:
        lista = nucleo.rodar(["dotnet", "sln", str(solution), "list"], cwd=alvo, timeout=120)
        r.gasto += lista.duracao_s
        projetos = projetos_da_solution(lista.out) if lista.codigo == 0 else []
        if not projetos:
            return falhou(f"sem prova de leitura: 'dotnet sln list' nao devolveu nenhum projeto (rc={lista.codigo})")
    r.projetos = len(projetos)
    dlls = []
    for rel in projetos:
        caminho = (solution.parent / rel.replace("\\", "/")).resolve()
        props, duracao = _propriedades_do_projeto(caminho, alvo)
        r.gasto += duracao
        dll = Path(props.get("TargetPath", "")) if props.get("TargetPath") else None
        if dll is None or not dll.exists():
            r.sem_dll.append(rel.replace("\\", "/"))
            continue
        dlls.append(dll)
        if props.get("IsTestProject", "").lower() == "true":
            r.de_teste.add(props.get("AssemblyName") or dll.stem)
    if not dlls:
        return falhou("sem prova de leitura: nenhum projeto da solution tem assembly compilado")

    # 3. extrator
    extrator, motivo, duracao = compilar_extrator()
    r.gasto += duracao
    if extrator is None:
        return falhou(motivo, Estado.INDISPONIVEL)
    arq_estrutura.parent.mkdir(parents=True, exist_ok=True)
    arq_lista = arq_estrutura.with_name(arq_estrutura.stem + "-entrada.txt")
    arq_lista.write_text("\n".join(str(d) for d in dlls) + "\n", encoding="utf-8")
    arq_estrutura.unlink(missing_ok=True)
    x = nucleo.rodar(["dotnet", str(extrator), "--raiz", str(alvo), "--saida", str(arq_estrutura), "--lista", str(arq_lista)],
                     cwd=alvo, timeout=1800)
    r.gasto += x.duracao_s
    arq_lista.unlink(missing_ok=True)
    if x.expirou:
        return falhou("o extrator estourou o tempo", Estado.TIMEOUT)
    estrutura = nucleo.ler_json(arq_estrutura.read_text(encoding="utf-8")) if arq_estrutura.exists() else None
    falta = prova_do_extrator(x.codigo, x.out, estrutura)
    if falta:
        return falhou(f"{falta}. {(x.err or '').strip()[-200:]}".strip())
    r.estrutura = estrutura
    return r


def _cache_valido(dados: dict) -> str:
    """Motivo de recusar o que veio do cache da linha de base, ou "" se serve."""
    estrutura = dados.get("estrutura")
    if not isinstance(estrutura, dict) or estrutura.get("esquema") != analise.ESQUEMA_DA_ESTRUTURA:
        return "sem estrutura no esquema esperado"
    if not estrutura.get("assemblies") or not isinstance(dados.get("assembliesDeTeste"), list):
        return "incompleto"
    return ""


def estrutura_da_base(alvo: Path, perfil: dict, base: Base) -> tuple[dict | None, str, str, float]:
    """A estrutura do commit base: do cache, ou lida agora numa copia a parte do repositorio.

    Devolve (dados, origem, motivo, segundos). `dados` e `{"estrutura", "assembliesDeTeste"}`; `origem` e
    "cache" ou "calculada"; sem dados, `motivo` diz por que. Nunca levanta: sem linha de base a corrida segue.

    So entra no cache a leitura COMPLETA. Base com projeto sem assembly compilado daria uma comparacao em
    que o tipo "apareceu" na branch sem ter aparecido.
    """
    sln = perfil["dotnet"]["solution"]
    chave = linha_de_base.chave(base.commit, sln, linha_de_base.versao_do_leitor(PROJETO_DO_EXTRATOR))
    dados = linha_de_base.ler(chave, _cache_valido)
    if dados is not None:
        return dados, "cache", "", 0.0

    copia = alvo.parent / "base"
    gasto = 0.0
    try:
        if not nucleo.apagar_arvore(copia):
            return None, "", "nao consegui limpar a pasta da copia do commit base", gasto
        nucleo.rodar(["git", "worktree", "prune"], cwd=alvo, timeout=60)
        w = nucleo.rodar(["git", "worktree", "add", "--detach", "--force", str(copia), base.commit], cwd=alvo, timeout=600)
        gasto += w.duracao_s
        if w.codigo != 0:
            return None, "", f"nao consegui copiar o commit base {base.commit[:12]}: {(w.err or '').strip()[:200]}", gasto
        if not (copia / sln).exists():
            return None, "", f"o commit base {base.commit[:12]} nao tem a solution {sln}", gasto
        leitura = ler_produto(copia, perfil, alvo.parent / "base-estrutura.json")
        gasto += leitura.gasto
        if leitura.estrutura is None:
            return None, "", f"nao consegui ler o commit base {base.commit[:12]}: {leitura.motivo}"[:300], gasto
        if leitura.sem_dll:
            return None, "", (f"leitura incompleta do commit base {base.commit[:12]}: sem assembly compilado em "
                              f"{', '.join(leitura.sem_dll)}")[:300], gasto
        dados = {"commit": base.commit, "solution": sln, "estrutura": leitura.estrutura,
                 "assembliesDeTeste": sorted(leitura.de_teste)}
        linha_de_base.gravar(chave, dados)
        return dados, "calculada", "", gasto
    finally:
        nucleo.apagar_arvore(copia)
        (alvo.parent / "base-estrutura.json").unlink(missing_ok=True)
        nucleo.rodar(["git", "worktree", "prune"], cwd=alvo, timeout=60)


def executar(alvo: Path, perfil: dict, saida: Path, base: Base | None = None) -> Resultado:
    """`base` e o commit com que a corrida se compara (`linha_de_base.descobrir`). Sem ela, ou se a leitura
    dela falhar, a analise do commit sai inteira e o documento diz "sem linha de base", com o motivo."""
    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not nucleo.tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado(NOME, CATEGORIA, Estado.PULADA, mensagem="perfil sem dotnet.solution valido")
    try:
        # antes do build: limiar errado no perfil nao pode custar meia hora para so entao aparecer
        limiares = configuracao.limiares_de_arquitetura(perfil)
        camadas = configuracao.camadas_de_arquitetura(perfil)
        proibido = configuracao.proibido_de_arquitetura(perfil)
        numeros_da_divida = configuracao.divida_de_arquitetura(perfil)
    except configuracao.ErroDeConfiguracao as exc:
        return Resultado(NOME, CATEGORIA, Estado.FALHOU, mensagem=f"perfil invalido: {exc}"[:400])

    arq_estrutura, arq_analise, arq_base = saida / "estrutura.json", saida / "arquitetura.json", saida / "arquitetura-base.json"
    leitura = ler_produto(alvo, perfil, arq_estrutura)
    gasto = leitura.gasto
    if leitura.estrutura is None:
        return Resultado(NOME, CATEGORIA, leitura.estado, gasto, leitura.motivo)
    estrutura, de_teste, sem_dll = leitura.estrutura, leitura.de_teste, leitura.sem_dll

    # 4. metricas
    try:
        doc = analise.analisar(estrutura, frozenset(de_teste), limiares, camadas, proibido,
                               constantes_da_divida=numeros_da_divida)
    except ErroDeCamadas as exc:
        # Sem saber em que camada cada tipo esta, o documento sairia sem as camadas que o dev pediu: e falha,
        # nao "ok" com um pedaco faltando. O estrutura.json fica na pasta para ele ver os nomes certos.
        return Resultado(NOME, CATEGORIA, Estado.FALHOU, gasto, str(exc)[:400], artefatos=[arq_estrutura])
    doc["naoCobre"] += [f"projeto sem assembly compilado: {p}" for p in sem_dll]

    # 5. linha de base: o mesmo calculo, com as mesmas regras, sobre o que o commit base tinha
    saida.mkdir(parents=True, exist_ok=True)
    artefatos = [arq_estrutura, arq_analise]
    arq_base.unlink(missing_ok=True)
    doc_base, estrutura_base, teste_na_base = None, None, frozenset()
    if not base:
        doc["linhaDeBase"] = {"estado": "semBase", "motivo": (base.motivo if base is not None else "") or
                              "esta corrida nao recebeu um commit base"}
    else:
        dados, origem, motivo, duracao = estrutura_da_base(alvo, perfil, base)
        gasto += duracao
        if dados is None:
            from .envelope import Limpador      # aqui, e nao no topo: o envelope importa meio depsnitch
            # o motivo pode trazer o erro de um build ou do git, com caminho da maquina: limpa antes de gravar
            doc["linhaDeBase"] = {"estado": "semBase", "commit": base.commit, "ramo": base.ramo,
                                  "motivo": Limpador(alvo).texto(motivo)}
        else:
            estrutura_base, teste_na_base = dados["estrutura"], frozenset(dados["assembliesDeTeste"])
            doc_base = analise.analisar(dados["estrutura"], frozenset(dados["assembliesDeTeste"]), limiares, camadas, proibido,
                                        exigir_camadas=False, constantes_da_divida=numeros_da_divida)
            arq_base.write_text(json.dumps(doc_base, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
            artefatos.append(arq_base)
            doc["linhaDeBase"] = {"estado": "comBase", "commit": base.commit, "ramo": base.ramo, "origem": origem}
    comparacao.comparar(doc, doc_base)    # sem base, marca "semBase" e nao marca ligacao nenhuma
    # o que mudou no codigo: metodos novos, alterados e removidos, e a API publica que quebrou (ADR-0060)
    doc["mudancasDeCodigo"] = codigo.comparar(estrutura, estrutura_base, frozenset(de_teste), teste_na_base)

    # 6. tendencia: o historico que esta commitado no repositorio do produto, mais o ponto desta corrida
    # Com `--historico-arquivo` (a esteira, AB#154), a serie vem desse arquivo, fora do repositorio, e nao do commitado.
    doc["tendencia"] = historico.tendencia(_texto_do_historico(alvo, str(perfil.get("modulo") or ""), perfil.get("historicoArquivo")),
                                           doc, *_commit_e_data(alvo))

    # 7. do historico do git: os pontos quentes (o que deve muito e muda sempre) e os arquivos que mudam juntos (AB#77).
    # So informam; nenhum gate le.
    doc["pontosQuentes"], doc["mudamJuntos"] = historico_do_repositorio(alvo, doc)
    arq_analise.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    lidos = len(estrutura["assemblies"])
    nota = f"{lidos} de {leitura.projetos} projeto(s) lido(s)"
    if de_teste:
        nota += f"; {len(de_teste)} de teste fora das metricas"
    if doc["resumo"]["assembliesSemPdb"]:
        nota += f"; sem PDB: {', '.join(doc['resumo']['assembliesSemPdb'])}"
    lb = doc["linhaDeBase"]
    nota += (f"; linha de base {lb['commit'][:12]} de {lb['ramo']} ({'do cache' if lb['origem'] == 'cache' else 'lida agora'})"
             if lb["estado"] == "comBase" else f"; sem linha de base: {lb['motivo']}")
    if sem_dll:
        # Projeto que nao foi lido e leitura incompleta: nao pode sair como "ok".
        return Resultado(NOME, CATEGORIA, Estado.FALHOU, gasto,
                         f"{nota}. Sem assembly compilado: {', '.join(sem_dll)}"[:400],
                         achados_da_analise(doc), artefatos)
    return Resultado(NOME, CATEGORIA, Estado.OK, gasto, nota[:400], achados_da_analise(doc), artefatos,
                     alcance=nucleo.Alcance("assemblies", lidos, leitura.projetos))


def pontos_quentes_do_repositorio(alvo: Path, doc: dict) -> dict:
    """So os pontos quentes de `historico_do_repositorio`."""
    return historico_do_repositorio(alvo, doc)[0]


def historico_do_repositorio(alvo: Path, doc: dict) -> tuple[dict, dict]:
    """Le o historico do git dos ultimos meses (um `git log` so) e devolve (pontos quentes, arquivos que mudam juntos).
    Ver `arquitetura/mudancas.py`.

    Nunca derruba a etapa: sem git, sem data ou com erro no `git log`, os dois saem `estado: "indisponivel"` com o motivo.
    """
    _, data = _commit_e_data(alvo)
    inicio = mudancas.desde(data)
    if not inicio:
        fora = {"estado": "indisponivel", "motivo": "nao consegui ler a data do commit analisado"}
        return fora, dict(fora)
    # `core.quotepath=false`: sem isso o git escreve `"src/Relat\303\263rio.cs"`, que nao casa com arquivo nenhum
    s = nucleo.rodar(["git", "-c", "core.quotepath=false", "log", *mudancas.FORMATO_DO_LOG, f"--since={inicio}", "HEAD"], cwd=alvo, timeout=600)
    if s.codigo != 0:
        fora = {"estado": "indisponivel", "motivo": "o git log do repositorio falhou"}
        return fora, dict(fora)
    por_arquivo, commits = mudancas.ler_log(s.out)
    raso = nucleo.rodar(["git", "rev-parse", "--is-shallow-repository"], cwd=alvo, timeout=60).out.strip() == "true"
    periodo = {"estado": "ok", "janelaMeses": mudancas.JANELA_EM_MESES, "desde": inicio, "commits": commits,
               "historicoParcial": raso}
    return ({**periodo, "arquivosAlterados": len(por_arquivo), "arquivos": mudancas.pontos_quentes(doc, por_arquivo)},
            {**periodo, **mudancas.mudam_juntos(doc, mudancas.ler_commits(s.out))})


def _texto_do_historico(alvo: Path, modulo: str = "", de_fora: str | None = None) -> str | None:
    """O `depsnitch-historico.json` do commit analisado, ou None se ainda nao ha. Na corrida de um modulo, o da pasta dele.
    `de_fora` e o arquivo do `--historico-arquivo`: quando vem, e ele que vale, e o commitado nao e lido."""
    arquivo = Path(de_fora) if de_fora else alvo / modulo / historico.ARQUIVO
    try:
        return arquivo.read_text(encoding="utf-8-sig") if arquivo.exists() else None
    except (OSError, UnicodeDecodeError):
        return "ilegivel"   # nao e JSON: o `historico.ler` devolve o motivo, e o relatorio diz


def _commit_e_data(alvo: Path) -> tuple[str, str]:
    """O hash e a data (ISO 8601) do commit analisado. Vazios se `alvo` nao for um repositorio git."""
    if not alvo.is_dir():
        return "", ""
    s = nucleo.rodar(["git", "show", "-s", "--format=%H%n%cI", "HEAD"], cwd=alvo, timeout=60)
    linhas = s.out.split() if s.codigo == 0 else []
    return (linhas[0], linhas[1]) if len(linhas) == 2 else ("", "")


def _propriedades_do_projeto(projeto: Path, alvo: Path) -> tuple[dict[str, str], float]:
    """TargetPath, AssemblyName e IsTestProject de um projeto. Em projeto com varios alvos, usa o primeiro."""
    pedir = ["-getProperty:TargetPath", "-getProperty:AssemblyName", "-getProperty:IsTestProject", "-getProperty:TargetFrameworks"]
    s = nucleo.rodar(["dotnet", "msbuild", str(projeto), "-nologo", *pedir], cwd=alvo, timeout=300)
    props, gasto = ler_propriedades(s.out), s.duracao_s
    varios = [f for f in props.get("TargetFrameworks", "").split(";") if f.strip()]
    if not props.get("TargetPath") and varios:
        s = nucleo.rodar(["dotnet", "msbuild", str(projeto), "-nologo", f"-p:TargetFramework={varios[0].strip()}", *pedir],
                         cwd=alvo, timeout=300)
        props, gasto = ler_propriedades(s.out), gasto + s.duracao_s
    return props, gasto


def compilar_extrator() -> tuple[Path | None, str, float]:
    """Compila o `depsnitch-estrutura` (incremental) e devolve (DLL, motivo se falhou, segundos).

    Na imagem do depsnitch ele ja vai compilado (docs/imagem.md). Fora dela, a primeira corrida numa maquina paga
    esta compilacao e precisa do NuGet para baixar o Mono.Cecil.
    """
    dll = PROJETO_DO_EXTRATOR / "bin" / "Release" / "net8.0" / "depsnitch-estrutura.dll"
    if (nucleo.na_imagem() or nucleo.distribuicao_pronta()) and dll.exists():
        return dll, "", 0.0          # a imagem e o app ja trazem o extrator compilado, do mesmo fonte que esta neles
    s = nucleo.rodar(["dotnet", "build", str(PROJETO_DO_EXTRATOR), "-c", "Release", "--nologo", "-v", "q"], timeout=900)
    if s.codigo != 0 or not dll.exists():
        erro = next((l.strip() for l in s.out.splitlines() if ": error " in l), (s.err or s.out).strip()[-200:])
        return None, f"nao consegui compilar o extrator em {PROJETO_DO_EXTRATOR.name} (rc={s.codigo}): {erro}", s.duracao_s
    return dll, "", s.duracao_s
