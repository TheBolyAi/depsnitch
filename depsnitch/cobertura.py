"""Cobertura de teste (ADR-0059): quanto do codigo do produto os testes exercitam.

A etapa `cobertura` roda os testes mais uma vez, por baixo do coverlet (MIT), que instrumenta os binarios do produto
e conta as linhas executadas. Nada muda no projeto: o coverlet de linha de comando nao pede pacote nenhum no produto,
e funciona com o executor antigo de testes (VSTest) e com o novo (Microsoft.Testing.Platform). Medido em 06/12/2026.

Tres cuidados que explicam o desenho:

- **E uma etapa a parte, e a ultima.** O coverlet troca os binarios do produto por versoes instrumentadas enquanto os
  testes rodam, e desfaz no fim. A etapa de testes (de onde sai o G1) nao passa por ele, e a etapa de estrutura, que le
  esses binarios, ja terminou quando ele comeca.
- **O arquivo gravado e refeito, nao copiado.** O XML que o coverlet escreve tem o caminho da maquina em cada arquivo.
  O `cobertura.xml` da corrida e escrito aqui, so com caminho relativo ao repositorio, juntando os projetos de teste.
- **Sem prova, nao ha numero.** Projeto de teste que nao gravou cobertura fica de fora e e dito; se nenhum gravou, a
  etapa falha. "0% de cobertura" so sai quando o coverlet de fato mediu zero.

Cobertura e uma medida, nao um achado: nenhum gate le, e a nota de Testes do painel nao muda por causa dela.
"""
from __future__ import annotations

import hashlib
import html
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from . import brutos, modulo, nucleo
from .nucleo import Achado, Alcance, Estado, Resultado, Severidade

FERRAMENTA = "coverlet"
PROGRAMA = "coverlet"
PACOTE = "coverlet.console"
ARQUIVO = "cobertura.xml"
PIORES_NA_TELA = 15
NAO_COBRE = (
    "comportamento: linha executada por um teste não é linha conferida por ele",
    "código que não está em nenhum assembly carregado pelos testes",
    "front-end e testes que não são do .NET",
)
COMO_INSTALAR = f"dotnet tool install --global {PACOTE}"


# --------------------------------------------------------------------------- o modelo: o que foi executado
class Medida:
    """A cobertura de varios projetos de teste, somada. Uma linha executada por qualquer um deles conta como coberta."""

    def __init__(self) -> None:
        # assembly -> (classe, arquivo) -> {linha: [vezes, ramos cobertos, ramos]}
        self.classes: dict[str, dict[tuple[str, str], dict[int, list[int]]]] = {}
        # (assembly, classe, arquivo) -> {(metodo, assinatura): linhas}
        self.metodos: dict[tuple[str, str, str], dict[tuple[str, str], set[int]]] = {}
        self.fora_do_repositorio = 0

    def somar(self, assembly: str, classe: str, arquivo: str, linha: int, vezes: int, ramos_cobertos: int, ramos: int) -> None:
        atual = self.classes.setdefault(assembly, {}).setdefault((classe, arquivo), {}).setdefault(linha, [0, 0, 0])
        atual[0] += vezes
        atual[1], atual[2] = max(atual[1], ramos_cobertos), max(atual[2], ramos)

    def do_metodo(self, assembly: str, classe: str, arquivo: str, metodo: str, assinatura: str, linha: int) -> None:
        self.metodos.setdefault((assembly, classe, arquivo), {}).setdefault((metodo, assinatura), set()).add(linha)

    def vazia(self) -> bool:
        return not any(linhas for classes in self.classes.values() for linhas in classes.values())


_CONDICAO = re.compile(r"\((\d+)/(\d+)\)")


def _relativo(fontes: list[str], arquivo: str, clone: Path) -> str | None:
    """O caminho do arquivo dentro do clone, com barra normal. None se ele nao e do repositorio (pacote, arquivo gerado fora)."""
    raiz = clone.resolve().as_posix().rstrip("/") + "/"
    candidatos = [arquivo] + [f.rstrip("/\\") + "/" + arquivo for f in fontes]
    for c in candidatos:
        posix = c.replace("\\", "/")
        if posix.casefold().startswith(raiz.casefold()):
            return posix[len(raiz):]
    return None


def ler_do_coverlet(texto: str, clone: Path, medida: Medida) -> int:
    """Soma em `medida` o que um XML Cobertura do coverlet traz. Devolve quantas classes do repositorio leu.

    Levanta `ET.ParseError` se o texto nao for XML: quem chama trata como "este projeto nao provou cobertura".
    """
    raiz = ET.fromstring(texto)
    fontes = [s.text or "" for s in raiz.iter("source")]
    lidas = 0
    for pacote in raiz.iter("package"):
        assembly = pacote.get("name") or "?"
        for classe in pacote.iter("class"):
            arquivo = _relativo(fontes, classe.get("filename") or "", clone)
            if arquivo is None:
                medida.fora_do_repositorio += 1
                continue
            nome = classe.get("name") or "?"
            lidas += 1
            linhas_da_classe = classe.find("lines")
            for linha in (linhas_da_classe if linhas_da_classe is not None else ()):
                condicao = _CONDICAO.search(linha.get("condition-coverage") or "")
                medida.somar(assembly, nome, arquivo, int(linha.get("number") or 0), int(linha.get("hits") or 0),
                             int(condicao[1]) if condicao else 0, int(condicao[2]) if condicao else 0)
            for metodo in classe.iter("method"):
                for linha in metodo.iter("line"):
                    medida.do_metodo(assembly, nome, arquivo, metodo.get("name") or "?", metodo.get("signature") or "",
                                     int(linha.get("number") or 0))
    return lidas


# --------------------------------------------------------------------------- o arquivo da corrida
def _taxa(cobertas: int, validas: int) -> str:
    # sem nada a medir a taxa e 1, como o coverlet escreve: nao ha linha (ou desvio) que tenha ficado de fora
    return f"{(cobertas / validas) if validas else 1:.4f}".rstrip("0").rstrip(".") or "0"


def _contar(linhas: dict[int, list[int]]) -> tuple[int, int, int, int]:
    return (sum(1 for v in linhas.values() if v[0] > 0), len(linhas),
            sum(v[1] for v in linhas.values()), sum(v[2] for v in linhas.values()))


def para_xml(medida: Medida) -> str:
    """O `cobertura.xml` da corrida, no formato Cobertura: so caminho relativo, e sempre na mesma ordem."""
    total = [0, 0, 0, 0]
    raiz = ET.Element("coverage")
    ET.SubElement(ET.SubElement(raiz, "sources"), "source").text = "."
    pacotes = ET.SubElement(raiz, "packages")
    for assembly in sorted(medida.classes):
        do_pacote = [0, 0, 0, 0]
        pacote = ET.SubElement(pacotes, "package", {"name": assembly})
        classes = ET.SubElement(pacote, "classes")
        for (nome, arquivo), linhas in sorted(medida.classes[assembly].items()):
            if not linhas:
                continue
            c, v, rc, r = _contar(linhas)
            do_pacote = [a + b for a, b in zip(do_pacote, (c, v, rc, r))]
            classe = ET.SubElement(classes, "class", {"name": nome, "filename": arquivo, "line-rate": _taxa(c, v), "branch-rate": _taxa(rc, r)})
            metodos = ET.SubElement(classe, "methods")
            for (metodo, assinatura), numeros in sorted(medida.metodos.get((assembly, nome, arquivo), {}).items()):
                do_metodo = {n: linhas[n] for n in numeros if n in linhas}
                mc, mv, mrc, mr = _contar(do_metodo)
                m = ET.SubElement(metodos, "method", {"name": metodo, "signature": assinatura, "line-rate": _taxa(mc, mv), "branch-rate": _taxa(mrc, mr)})
                _linhas_xml(ET.SubElement(m, "lines"), do_metodo)
            _linhas_xml(ET.SubElement(classe, "lines"), linhas)
        pacote.set("line-rate", _taxa(do_pacote[0], do_pacote[1]))
        pacote.set("branch-rate", _taxa(do_pacote[2], do_pacote[3]))
        total = [a + b for a, b in zip(total, do_pacote)]
    for chave, valor in (("line-rate", _taxa(total[0], total[1])), ("branch-rate", _taxa(total[2], total[3])), ("version", "1.9"),
                         ("timestamp", "0"), ("lines-covered", str(total[0])), ("lines-valid", str(total[1])),
                         ("branches-covered", str(total[2])), ("branches-valid", str(total[3]))):
        raiz.set(chave, valor)
    ET.indent(raiz, space=" ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(raiz, encoding="unicode") + "\n"


def _linhas_xml(pai: ET.Element, linhas: dict[int, list[int]]) -> None:
    for numero in sorted(linhas):
        vezes, ramos_cobertos, ramos = linhas[numero]
        atributos = {"number": str(numero), "hits": str(vezes), "branch": "True" if ramos else "False"}
        if ramos:
            atributos["condition-coverage"] = f"{round(100 * ramos_cobertos / ramos)}% ({ramos_cobertos}/{ramos})"
        ET.SubElement(pai, "line", atributos)


def resumo_do_arquivo(texto: str) -> dict | None:
    """O resumo do `cobertura.xml` de uma corrida: totais, por assembly e por arquivo. None se nao for legivel.

    E daqui que saem o bloco do envelope e o cartao do relatorio: os dois leem o mesmo arquivo.
    """
    try:
        raiz = ET.fromstring(texto)
    except ET.ParseError:
        return None
    if raiz.tag != "coverage":
        return None
    projetos, por_arquivo, metodos = [], {}, []
    for pacote in raiz.iter("package"):
        do_pacote = [0, 0, 0, 0]
        for classe in pacote.iter("class"):
            linhas_da_classe = classe.find("lines")
            linhas = {}
            for linha in (linhas_da_classe if linhas_da_classe is not None else ()):
                condicao = _CONDICAO.search(linha.get("condition-coverage") or "")
                linhas[int(linha.get("number") or 0)] = [int(linha.get("hits") or 0), int(condicao[1]) if condicao else 0,
                                                         int(condicao[2]) if condicao else 0]
            contagem = _contar(linhas)
            do_pacote = [a + b for a, b in zip(do_pacote, contagem)]
            arquivo = classe.get("filename") or ""
            soma = por_arquivo.setdefault(arquivo, [0, 0])
            soma[0], soma[1] = soma[0] + contagem[0], soma[1] + contagem[1]
            for metodo in classe.iter("method"):
                numeros = [int(l.get("number") or 0) for l in metodo.iter("line")]
                if numeros:
                    metodos.append({"arquivo": arquivo, "classe": classe.get("name") or "", "metodo": metodo.get("name") or "",
                                    "linha": min(numeros), "cobertas": sum(1 for n in numeros if linhas.get(n, [0])[0] > 0),
                                    "validas": len(numeros)})
        projetos.append({"projeto": pacote.get("name") or "?", "linhas": {"cobertas": do_pacote[0], "validas": do_pacote[1]},
                         "ramos": {"cobertas": do_pacote[2], "validas": do_pacote[3]} if do_pacote[3] else None})
    cobertas, validas = sum(p["linhas"]["cobertas"] for p in projetos), sum(p["linhas"]["validas"] for p in projetos)
    ramos_c = sum(p["ramos"]["cobertas"] for p in projetos if p["ramos"])
    ramos_v = sum(p["ramos"]["validas"] for p in projetos if p["ramos"])
    arquivos = sorted(({"caminho": a, "cobertas": c, "validas": v} for a, (c, v) in por_arquivo.items() if a and v),
                      key=lambda x: (-(x["validas"] - x["cobertas"]), x["caminho"]))
    return {"linhas": {"cobertas": cobertas, "validas": validas},
            "ramos": {"cobertas": ramos_c, "validas": ramos_v} if ramos_v else None,
            "projetos": sorted(projetos, key=lambda p: p["projeto"]), "arquivos": arquivos, "metodos": metodos}


def da_pasta(pasta: Path) -> dict | None:
    """O resumo da cobertura de uma corrida guardada. None se a corrida nao tem o arquivo, ou se ele nao e legivel."""
    arq = pasta / ARQUIVO
    if not arq.is_file():
        return None
    try:
        dados = arq.read_bytes()
    except OSError:
        return None
    resumo = resumo_do_arquivo(dados.decode("utf-8-sig", errors="replace"))
    if resumo is not None:
        resumo["sha256"] = hashlib.sha256(dados).hexdigest()
    return resumo


def para_o_envelope(resumo: dict | None) -> dict | None:
    """O bloco `testes.coberturaCodigo` do envelope, no formato que o schema ja previa. None sem medida."""
    if not resumo:
        return None
    bloco = {
        "ferramenta": FERRAMENTA, "formato": "cobertura", "linhas": dict(resumo["linhas"]), "ramos": resumo["ramos"],
        "porProjeto": [{"projeto": p["projeto"], "linhas": dict(p["linhas"])} for p in resumo["projetos"]],
        "linhasAlteradas": None, "naoCobre": list(NAO_COBRE),
    }
    if resumo.get("sha256"):
        bloco["arquivo"] = {"caminho": ARQUIVO, "sha256": resumo["sha256"]}
    return bloco


# --------------------------------------------------------------------------- a etapa
def comando(dll: Path, projeto: Path, saida: Path, executor_novo: bool) -> list[str]:
    """O coverlet em volta do `dotnet test` de um projeto. `--no-build`: o que e instrumentado e o que ja foi compilado."""
    alvo_do_teste = (f'test --project "{projeto.as_posix()}" --no-build --no-progress' if executor_novo
                     else f'test "{projeto.as_posix()}" --no-build --nologo')
    return [PROGRAMA, str(dll), "--target", "dotnet", "--targetargs", alvo_do_teste, "--format", "cobertura",
            "--output", saida.as_posix().rstrip("/") + "/"]


def _csproj(pasta: Path) -> Path | None:
    if pasta.is_file():
        return pasta
    return next(iter(sorted(pasta.glob("*.csproj"))), None) if pasta.is_dir() else None


def executar(alvo: Path, perfil: dict, saida: Path) -> Resultado:
    from . import etapa_estrutura, ferramentas      # aqui, e nao no topo: os dois importam meio depsnitch

    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not nucleo.tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado(FERRAMENTA, "testes", Estado.PULADA, mensagem="perfil sem dotnet.solution valido")
    if not nucleo.tem_executavel(PROGRAMA):
        return Resultado(FERRAMENTA, "testes", Estado.INDISPONIVEL,
                         mensagem=f"o coverlet nao esta instalado. Para instalar: {COMO_INSTALAR}")

    no_clone = [p for p in ferramentas.projetos_de_teste(alvo) if modulo.dentro(modulo.do_perfil(perfil), p)]
    projetos = list(no_clone) if cfg.get("test_projects") is None else list(cfg["test_projects"])
    if not projetos:
        return Resultado(FERRAMENTA, "testes", Estado.PULADA, mensagem="nao ha projeto de teste para medir cobertura")

    # Incremental de proposito: se a etapa de testes ja compilou, custa segundos; sozinha (`--so cobertura`), compila.
    b = nucleo.rodar(["dotnet", "build", str(alvo / sln), "--nologo"], cwd=alvo, timeout=2700)
    gasto = b.duracao_s
    if b.expirou:
        return Resultado(FERRAMENTA, "testes", Estado.TIMEOUT, gasto, "o build estourou o tempo")
    if b.codigo != 0:
        return Resultado(FERRAMENTA, "testes", Estado.FALHOU, gasto, "o build falhou: sem binario, nao ha o que medir")

    medida, mediram, nao_mediram, com_falha = Medida(), [], [], []
    limite = perfil.get("timeouts", {}).get("cobertura", perfil.get("timeouts", {}).get("testes", 3600))
    with tempfile.TemporaryDirectory(prefix="depsnitch-cob-") as tmp:
        for i, proj in enumerate(projetos):
            csproj = _csproj(alvo / proj)
            if csproj is None:
                nao_mediram.append((proj, "o projeto nao existe no clone"))
                continue
            props, duracao = etapa_estrutura._propriedades_do_projeto(csproj, alvo)
            gasto += duracao
            dll = Path(props["TargetPath"]) if props.get("TargetPath") else None
            if dll is None or not dll.exists():
                nao_mediram.append((proj, "sem binario compilado"))
                continue
            pasta_novo = ferramentas.pasta_do_executor_novo(alvo, alvo / proj)
            destino = Path(tmp) / str(i)
            s = nucleo.rodar(comando(dll, csproj, destino, pasta_novo is not None), cwd=pasta_novo or alvo, timeout=limite)
            gasto += s.duracao_s
            brutos.guardar(f"coverlet-{i}.log", (s.out or "") + (s.err or ""), s.codigo)
            gravado = destino / "coverage.cobertura.xml"
            if s.expirou:
                nao_mediram.append((proj, "passou do tempo"))
                continue
            try:
                lidas = ler_do_coverlet(gravado.read_text(encoding="utf-8-sig", errors="replace"), alvo, medida)
            except (OSError, ET.ParseError):
                nao_mediram.append((proj, f"o coverlet nao gravou a cobertura (rc={s.codigo})"))
                continue
            (mediram if lidas else nao_mediram).append(proj if lidas else (proj, "nenhuma classe do repositorio foi medida"))
            if lidas and s.codigo != 0:
                com_falha.append(proj)       # o `dotnet test` saiu com erro: teste que falha cedo executa menos codigo

    alcance = Alcance("projetos de teste", len(mediram), len(projetos), tuple(mediram), tuple(projetos))
    faltas = "; ".join(f"{p}: {motivo}" for p, motivo in nao_mediram)
    if not mediram or medida.vazia():
        return Resultado(FERRAMENTA, "testes", Estado.FALHOU, gasto,
                         f"sem prova de leitura: nenhum projeto de teste gravou cobertura. {faltas}"[:400], alcance=alcance)

    saida.mkdir(parents=True, exist_ok=True)
    arquivo = saida / ARQUIVO
    arquivo.write_text(para_xml(medida), encoding="utf-8", newline="\n")
    resumo = resumo_do_arquivo(arquivo.read_text(encoding="utf-8"))
    achados = [Achado(FERRAMENTA, "testes", Severidade.INFO,
                      f"Cobertura de linhas: {percentual(resumo['linhas'])} ({resumo['linhas']['cobertas']} de {resumo['linhas']['validas']})",
                      regra="cobertura-medida",
                      detalhe="Linha executada por algum teste. Nao diz se o teste confere o resultado dela."
                      + (f" {medida.fora_do_repositorio} classe(s) de fora do repositorio ficaram de fora." if medida.fora_do_repositorio else ""))]
    for proj in com_falha:
        achados.append(Achado(FERRAMENTA, "testes", Severidade.BAIXA, f"{proj}: os testes falharam enquanto a cobertura era medida",
                              arquivo=proj, regra="cobertura-com-teste-falhando",
                              detalhe="Teste que falha para no meio e executa menos codigo: a cobertura desta corrida esta "
                                      "subestimada. Corrija os testes e meca de novo."))
    for proj, motivo in nao_mediram:
        achados.append(Achado(FERRAMENTA, "testes", Severidade.MEDIA, f"{proj}: cobertura nao medida ({motivo})",
                              arquivo=proj, regra="cobertura-nao-medida",
                              detalhe="O numero de cobertura desta corrida nao inclui o que so este projeto de teste exercita."))
    return Resultado(FERRAMENTA, "testes", Estado.OK, gasto, faltas[:400], achados, [arquivo], alcance)


# --------------------------------------------------------------------------- complexo e sem teste
LIMITE_DO_CRAP = 30            # o corte do artigo original do CRAP: acima dele, mudar o metodo e arriscado
COMPLEXOS_NA_TELA = 15


def crap(complexidade: int, cobertura: float) -> float:
    """CRAP (Savoia e Evans, 2007): `c² × (1 - cobertura)³ + c`. Cresce com a complexidade e com o que falta de teste.

    Metodo com cobertura total vale a propria complexidade; sem teste nenhum, `c² + c`.
    """
    return complexidade ** 2 * (1 - cobertura) ** 3 + complexidade


def complexos_sem_teste(resumo: dict | None, arquitetura: dict | None) -> list[dict]:
    """Os metodos acima do limiar de complexidade, cruzados com a cobertura de cada um, do maior CRAP para o menor.

    O cruzamento e pelo arquivo e pela primeira linha do metodo, que o extrator e o coverlet tiram do mesmo PDB. Metodo
    de assembly que nenhum teste carregou entra com cobertura zero e a marca `assemblySemTeste`: e verdade que nenhum
    teste o executa. Metodo de assembly medido que nao casou com nenhum da cobertura fica de fora: nao ha como dizer.
    Metodo totalmente coberto nao entra: o problema dele e so a complexidade, e isso a aba Arquitetura ja mostra.
    """
    if not resumo or not resumo.get("metodos") or not arquitetura:
        return []
    por_linha = {(m["arquivo"], m["linha"]): m for m in resumo["metodos"]}
    medidos = {p["projeto"] for p in resumo["projetos"]}
    saida = []
    for m in arquitetura.get("metodos") or []:
        if m.get("gerado") or not ({"complexidadeDeFonte", "complexidadeIl"} & set(m.get("acima") or [])):
            continue
        complexidade = m.get("complexidadeDeFonte") or m.get("complexidadeIl") or 0
        coberto = por_linha.get((m.get("arquivo"), m.get("linha")))
        if coberto is not None and coberto["validas"]:
            fracao, sem_assembly = coberto["cobertas"] / coberto["validas"], False
        elif m.get("assembly") not in medidos:
            fracao, sem_assembly = 0.0, True
        else:
            continue
        if fracao >= 1:
            continue
        saida.append({"tipo": m["tipo"], "metodo": m["nome"], "arquivo": m.get("arquivo"), "linha": m.get("linha"),
                      "complexidade": complexidade, "cobertura": fracao, "crap": round(crap(complexidade, fracao), 1),
                      "assemblySemTeste": sem_assembly})
    return sorted(saida, key=lambda x: (-x["crap"], x["tipo"], x["metodo"]))


def _secao_dos_complexos(itens: list[dict]) -> str:
    if not itens:
        return ""
    acima = sum(1 for i in itens if i["crap"] > LIMITE_DO_CRAP)
    linhas = "".join(
        f"<tr><td class='tt-nome' title='{_e(i['tipo'])}.{_e(i['metodo'])}'>{_e(i['tipo'].rsplit('.', 1)[-1])}.<b>{_e(i['metodo'].split('(')[0])}</b>"
        + (f"<br><span class='tt-sub'>{_e(i['arquivo'])}:{i['linha']}</span>" if i.get("arquivo") else "")
        + ("<br><span class='tt-sub'>nenhum teste carrega este assembly</span>" if i["assemblySemTeste"] else "") + "</td>"
        f"<td class='num'>{_n(i['complexidade'])}</td><td class='num'>{_n(100 * i['cobertura'], 0)}%</td>"
        f"<td class='num{' tt-v-erro' if i['crap'] > LIMITE_DO_CRAP else ''}'>{_n(i['crap'], 0)}</td></tr>"
        for i in itens[:COMPLEXOS_NA_TELA])
    resto = f" Aparecem os {COMPLEXOS_NA_TELA} primeiros de {_n(len(itens))}." if len(itens) > COMPLEXOS_NA_TELA else ""
    return ("<h4>Complexos e com pouco teste</h4>"
            f"<p class='tt-nota'>Os métodos acima do limiar de complexidade que os testes não cobrem inteiros, pelo <b>CRAP</b>: "
            f"complexidade² × (1 − cobertura)³ + complexidade. Ele cresce com o que é difícil de entender e com o que falta de teste. "
            f"Acima de {LIMITE_DO_CRAP}, mudar o método é arriscado: <b>{_n(acima)}</b> estão acima.{resto}</p>"
            "<table class='tt-tab'><thead><tr><th>Método</th><th class='num'>Complexidade</th><th class='num'>Cobertura</th>"
            f"<th class='num'>CRAP</th></tr></thead><tbody>{linhas}</tbody></table>")


# --------------------------------------------------------------------------- o cartao do relatorio
def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _n(v: float, casas: int = 0) -> str:
    texto = f"{v:,.{casas}f}"
    return texto.replace(",", "@").replace(".", ",").replace("@", ".")


def percentual(fracao: dict | None) -> str:
    """"72,7%". Sem linha valida nao ha percentual a dizer: sai um traco."""
    if not fracao or not fracao["validas"]:
        return "—"
    return f"{_n(100 * fracao['cobertas'] / fracao['validas'], 1)}%"


def secao(resumo: dict | None, testes_que_falharam: int = 0, arquitetura: dict | None = None) -> str:
    """O cartao da cobertura, na aba de testes. Vazio sem medida.

    `testes_que_falharam` vem do resumo dos testes da mesma corrida: com teste falhando, a cobertura sai subestimada,
    e o cartao diz isso antes dos numeros.
    """
    if not resumo:
        return ""
    aviso = (f"<p class='tt-nota tt-v-aviso'>Atenção: {_n(testes_que_falharam)} teste(s) falharam nesta corrida. Teste que falha para no meio e "
             "executa menos código: a cobertura abaixo está subestimada.</p>" if testes_que_falharam else "")
    linhas, ramos = resumo["linhas"], resumo["ramos"]

    def tile(valor: str, rotulo: str) -> str:
        return f"<div class='tt'><b>{valor}</b><span>{rotulo}</span></div>"

    tiles = (tile(percentual(linhas), "das linhas executadas por algum teste")
             + tile(f"{_n(linhas['cobertas'])} de {_n(linhas['validas'])}", "linhas")
             + (tile(percentual(ramos), "dos desvios (if, switch, ??)") if ramos else "")
             + tile(_n(linhas["validas"] - linhas["cobertas"]), "linhas que nenhum teste executa"))

    def barra(f: dict) -> str:
        largura = 100 * f["cobertas"] / f["validas"] if f["validas"] else 0
        return f"<span class='rk-trilho'><span class='rk-barra f-dado-teste' style='width:{largura:.1f}%'></span></span>"

    projetos = "".join(
        f"<tr><td class='tt-nome'>{_e(p['projeto'])}</td><td class='num'>{percentual(p['linhas'])}</td><td class='tt-barra'>{barra(p['linhas'])}</td>"
        f"<td class='num'>{_n(p['linhas']['cobertas'])}</td><td class='num'>{_n(p['linhas']['validas'])}</td>"
        f"<td class='num'>{percentual(p['ramos'])}</td></tr>" for p in resumo["projetos"])
    tabela = ("<table class='tt-tab'><thead><tr><th>Assembly do produto</th><th class='num'>Linhas</th><th></th><th class='num'>Executadas</th>"
              f"<th class='num'>Total</th><th class='num'>Desvios</th></tr></thead><tbody>{projetos}</tbody></table>")

    piores = [a for a in resumo["arquivos"] if a["validas"] > a["cobertas"]][:PIORES_NA_TELA]
    bloco_piores = ""
    if piores:
        itens = "".join(
            f"<tr><td class='tt-nome'>{_e(a['caminho'])}</td><td class='num'>{_n(a['validas'] - a['cobertas'])}</td>"
            f"<td class='num'>{percentual(a)}</td><td class='tt-barra'>{barra(a)}</td></tr>" for a in piores)
        bloco_piores = (f"<details class='tt-det'><summary>Os {_n(len(piores))} arquivos com mais linhas sem teste</summary>"
                        "<table class='tt-tab'><thead><tr><th>Arquivo</th><th class='num'>Linhas sem teste</th><th class='num'>Cobertura</th><th></th></tr></thead>"
                        f"<tbody>{itens}</tbody></table></details>")
    return (f"<div class='cartao largo ttx'><div class='tt'><h3>Cobertura de teste</h3>"
            "<p class='cartao-sub'>Quanto do código do produto foi <b>executado</b> pelos testes desta corrida. "
            "Linha executada não é linha conferida: o número diz onde não há teste nenhum, não onde o teste é bom.</p>"
            f"{aviso}<div class='tt-tiles'>{tiles}</div>{tabela}{_secao_dos_complexos(complexos_sem_teste(resumo, arquitetura))}{bloco_piores}"
            f"<p class='tt-nota'>A medida é do coverlet. A lista inteira, linha a linha, está em <code>{ARQUIVO}</code>, na pasta da corrida. "
            "Não entra em nenhum gate nem na nota de Testes.</p></div></div>")
