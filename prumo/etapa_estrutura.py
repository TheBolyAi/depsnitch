"""Etapa `estrutura`: compila o produto, roda o extrator e grava a analise de arquitetura (ADR-0016).

Passos, cada um com a sua prova. Se um falha, a etapa sai FALHOU com o motivo, nunca "ok, 0":

1. build da solution (o extrator le o binario; produto que nao compila nao tem arquitetura a medir);
2. descoberta dos assemblies: cada projeto da solution diz ao MSBuild onde esta a sua DLL;
3. extrator `prumo-estrutura` (C#, em `estrutura/`), compilado na primeira vez;
4. conferencia do que ele gravou e calculo das metricas (`prumo.arquitetura`).

Artefatos, na pasta da corrida: `estrutura.json` (fatos) e `arquitetura.json` (metricas e ciclos).
Esta etapa e de aviso: nao entra em gate. Regras de arquitetura com linha de base sao da Onda 10.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import configuracao, nucleo
from .arquitetura import analise
from .arquitetura.camadas import ErroDeCamadas
from .ferramentas import prova_roslyn
from .nucleo import Achado, Estado, Resultado, Severidade

NOME = "prumo-estrutura"
CATEGORIA = "arquitetura"
PROJETO_DO_EXTRATOR = Path(__file__).resolve().parent.parent / "estrutura" / "Prumo.Estrutura"
_RESUMO = re.compile(r"^prumo-estrutura: (\d+) assemblies, (\d+) tipos, (\d+) dependencias, (\d+) avisos\s*$", re.MULTILINE)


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
    for ciclo in doc["ciclos"]["namespaces"]:
        achados.append(Achado(
            NOME, CATEGORIA, Severidade.MEDIA,
            f"Ciclo entre {len(ciclo)} namespaces: {', '.join(ciclo[:4])}{'...' if len(ciclo) > 4 else ''}",
            regra="ciclo-de-namespace",
            detalhe=("Estes namespaces dependem uns dos outros em circulo: nenhum pode ser entendido, testado ou "
                     "movido sem os outros. Lista completa: " + ", ".join(ciclo))[:900],
        ))
    for regra in doc.get("regrasDeCamada", []):
        if not regra["violacoes"]:
            continue
        exemplos = "; ".join(f"{l['de']} usa {l['para']}" for l in regra["ligacoes"][:3])
        achados.append(Achado(
            NOME, CATEGORIA, Severidade.MEDIA,
            f"Dependencia proibida: a camada {regra['de']} usa a camada {regra['para']} em {regra['violacoes']} ligacao(oes)",
            regra="dependencia-proibida",
            detalhe=(f"O .prumo.yml deste repositorio proibe {regra['de']} de depender de {regra['para']}. "
                     f"Exemplos: {exemplos}{'...' if regra['violacoes'] > 3 else ''}. "
                     "A lista inteira esta em arquitetura.json, campo regrasDeCamada.")[:900],
        ))
    return achados


def executar(alvo: Path, perfil: dict, saida: Path) -> Resultado:
    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not nucleo.tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado(NOME, CATEGORIA, Estado.PULADA, mensagem="perfil sem dotnet.solution valido")
    solution = alvo / sln
    gasto = 0.0
    try:
        # antes do build: limiar errado no perfil nao pode custar meia hora para so entao aparecer
        limiares = configuracao.limiares_de_arquitetura(perfil)
        camadas = configuracao.camadas_de_arquitetura(perfil)
        proibido = configuracao.proibido_de_arquitetura(perfil)
    except configuracao.ErroDeConfiguracao as exc:
        return Resultado(NOME, CATEGORIA, Estado.FALHOU, mensagem=f"perfil invalido: {exc}"[:400])

    def falhou(motivo: str, estado: Estado = Estado.FALHOU) -> Resultado:
        return Resultado(NOME, CATEGORIA, estado, gasto, motivo[:400])

    # 1. build. Incremental de proposito: se outra etapa ja compilou, isto custa segundos.
    b = nucleo.rodar(["dotnet", "build", str(solution), "--nologo"], cwd=alvo,
                     timeout=perfil.get("timeouts", {}).get("estrutura", 2700))
    gasto += b.duracao_s
    if b.expirou:
        return falhou("o build estourou o tempo", Estado.TIMEOUT)
    falta = prova_roslyn(b.codigo, b.out, alvo)
    if falta:
        return falhou(falta)

    # 2. onde esta a DLL de cada projeto
    lista = nucleo.rodar(["dotnet", "sln", str(solution), "list"], cwd=alvo, timeout=120)
    gasto += lista.duracao_s
    projetos = projetos_da_solution(lista.out) if lista.codigo == 0 else []
    if not projetos:
        return falhou(f"sem prova de leitura: 'dotnet sln list' nao devolveu nenhum projeto (rc={lista.codigo})")
    dlls, de_teste, sem_dll = [], set(), []
    for rel in projetos:
        caminho = (solution.parent / rel.replace("\\", "/")).resolve()
        props, duracao = _propriedades_do_projeto(caminho, alvo)
        gasto += duracao
        dll = Path(props.get("TargetPath", "")) if props.get("TargetPath") else None
        if dll is None or not dll.exists():
            sem_dll.append(rel.replace("\\", "/"))
            continue
        dlls.append(dll)
        if props.get("IsTestProject", "").lower() == "true":
            de_teste.add(props.get("AssemblyName") or dll.stem)
    if not dlls:
        return falhou("sem prova de leitura: nenhum projeto da solution tem assembly compilado")

    # 3. extrator
    extrator, motivo, duracao = compilar_extrator()
    gasto += duracao
    if extrator is None:
        return falhou(motivo, Estado.INDISPONIVEL)
    saida.mkdir(parents=True, exist_ok=True)
    arq_lista, arq_estrutura, arq_analise = saida / "estrutura-entrada.txt", saida / "estrutura.json", saida / "arquitetura.json"
    arq_lista.write_text("\n".join(str(d) for d in dlls) + "\n", encoding="utf-8")
    arq_estrutura.unlink(missing_ok=True)
    x = nucleo.rodar(["dotnet", str(extrator), "--raiz", str(alvo), "--saida", str(arq_estrutura), "--lista", str(arq_lista)],
                     cwd=alvo, timeout=1800)
    gasto += x.duracao_s
    arq_lista.unlink(missing_ok=True)
    if x.expirou:
        return falhou("o extrator estourou o tempo", Estado.TIMEOUT)
    estrutura = nucleo.ler_json(arq_estrutura.read_text(encoding="utf-8")) if arq_estrutura.exists() else None
    falta = prova_do_extrator(x.codigo, x.out, estrutura)
    if falta:
        return falhou(f"{falta}. {(x.err or '').strip()[-200:]}".strip())

    # 4. metricas
    try:
        doc = analise.analisar(estrutura, frozenset(de_teste), limiares, camadas, proibido)
    except ErroDeCamadas as exc:
        # Sem saber em que camada cada tipo esta, o documento sairia sem as camadas que o dev pediu: e falha,
        # nao "ok" com um pedaco faltando. O estrutura.json fica na pasta para ele ver os nomes certos.
        return Resultado(NOME, CATEGORIA, Estado.FALHOU, gasto, str(exc)[:400], artefatos=[arq_estrutura])
    doc["naoCobre"] += [f"projeto sem assembly compilado: {p}" for p in sem_dll]
    arq_analise.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    lidos = len(estrutura["assemblies"])
    nota = f"{lidos} de {len(projetos)} projeto(s) lido(s)"
    if de_teste:
        nota += f"; {len(de_teste)} de teste fora das metricas"
    if doc["resumo"]["assembliesSemPdb"]:
        nota += f"; sem PDB: {', '.join(doc['resumo']['assembliesSemPdb'])}"
    if sem_dll:
        # Projeto que nao foi lido e leitura incompleta: nao pode sair como "ok".
        return Resultado(NOME, CATEGORIA, Estado.FALHOU, gasto,
                         f"{nota}. Sem assembly compilado: {', '.join(sem_dll)}"[:400],
                         achados_da_analise(doc), [arq_estrutura, arq_analise])
    return Resultado(NOME, CATEGORIA, Estado.OK, gasto, nota, achados_da_analise(doc), [arq_estrutura, arq_analise])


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
    """Compila o `prumo-estrutura` (incremental) e devolve (DLL, motivo se falhou, segundos).

    Na imagem da Onda 5 ele ja vai compilado; ate la, a primeira corrida numa maquina paga esta compilacao
    e precisa do NuGet para baixar o Mono.Cecil.
    """
    s = nucleo.rodar(["dotnet", "build", str(PROJETO_DO_EXTRATOR), "-c", "Release", "--nologo", "-v", "q"], timeout=900)
    dll = PROJETO_DO_EXTRATOR / "bin" / "Release" / "net8.0" / "prumo-estrutura.dll"
    if s.codigo != 0 or not dll.exists():
        erro = next((l.strip() for l in s.out.splitlines() if ": error " in l), (s.err or s.out).strip()[-200:])
        return None, f"nao consegui compilar o extrator em {PROJETO_DO_EXTRATOR.name} (rc={s.codigo}): {erro}", s.duracao_s
    return dll, "", s.duracao_s
