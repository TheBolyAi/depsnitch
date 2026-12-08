"""`depsnitch doutor`: confere se a maquina esta pronta para uma corrida, e diz o que falta (AB#10925, ADR-0036).

Sem ele o dev descobre que falta o Docker, o SDK ou uma ferramenta no meio da corrida, uma etapa de cada vez.
Aqui cada coisa de que o depsnitch depende e conferida antes, com o que ela trava e como resolver.

Vale para o jeito de rodar de hoje (`python -m depsnitch executar`, com Python, SDK e Docker na maquina). Quando a
imagem do depsnitch existir (item 5 da V1), a lista encolhe: quase tudo passa a estar dentro dela.

Regras: nao usa rede e nao altera nada na maquina. So le e roda comandos de consulta.
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

from . import bases, configuracao, etapa_estrutura, ferramentas, modulo, nucleo, opengrep, proveniencia

PRONTO, AVISO, FALTA = "pronto", "aviso", "falta"
PYTHON_MINIMO = (3, 11)            # abaixo disso o depsnitch nao foi rodado
PYTHON_TESTADO = (3, 13)           # a versao em que a suite roda
MODULOS = {"yaml": "pyyaml", "jsonschema": "jsonschema"}        # modulo importado -> nome no requirements.txt
ETAPAS_DOTNET = ("dependencias-dotnet", "sast-dotnet", "testes", "sbom", "estrutura")
IMAGENS = (("segredos", "gitleaks", ferramentas.IMG_GITLEAKS), ("dependencias", "osv-scanner", ferramentas.IMG_OSV))


@dataclass
class Item:
    nome: str
    estado: str                 # PRONTO, AVISO ou FALTA
    detalhe: str = ""           # o que foi visto: a versao, o motivo
    trava: tuple[str, ...] = () # as etapas que nao rodam sem isto
    resolver: str = ""          # o que o dev faz


# --------------------------------------------------------------------------- cada conferencia
def python(versao: tuple[int, int, int] | None = None, tem_modulo=None) -> list[Item]:
    v = versao or tuple(sys.version_info[:3])
    tem_modulo = tem_modulo or (lambda m: importlib.util.find_spec(m) is not None)
    texto = ".".join(str(x) for x in v)
    if v[:2] < PYTHON_MINIMO:
        itens = [Item("Python", FALTA, f"{texto}; o depsnitch precisa do {PYTHON_MINIMO[0]}.{PYTHON_MINIMO[1]} ou mais novo",
                      ("todas",), f"instale o Python {PYTHON_TESTADO[0]}.{PYTHON_TESTADO[1]} e recrie o ambiente virtual")]
    elif v[:2] < PYTHON_TESTADO:
        itens = [Item("Python", AVISO, f"{texto}; o depsnitch é testado no {PYTHON_TESTADO[0]}.{PYTHON_TESTADO[1]}", (),
                      f"se algo estranho acontecer, use o Python {PYTHON_TESTADO[0]}.{PYTHON_TESTADO[1]}")]
    else:
        itens = [Item("Python", PRONTO, texto)]
    faltam = [pacote for modulo, pacote in MODULOS.items() if not tem_modulo(modulo)]
    if faltam:
        itens.append(Item("Dependências do Python", FALTA, f"não instalado: {', '.join(faltam)}", ("todas",),
                          "na pasta do depsnitch: pip install -r requirements.txt"))
    else:
        itens.append(Item("Dependências do Python", PRONTO, ", ".join(MODULOS.values())))
    return itens


def git() -> Item:
    if not nucleo.tem_executavel("git"):
        return Item("git", FALTA, "não está no PATH", ("todas",), "instale o git e abra um terminal novo")
    versao = proveniencia.primeira_linha(nucleo.rodar(["git", "--version"], timeout=30)).removeprefix("git version ")
    return Item("git", PRONTO, versao)


def sdks(listagem: str) -> list[str]:
    """As versoes da saida de `dotnet --list-sdks` ("10.0.403 [C:\\...\\sdk]"), na ordem em que vieram."""
    return [linha.split()[0] for linha in listagem.splitlines() if linha.strip() and linha.split()[0][0].isdigit()]


def dotnet() -> Item:
    if not nucleo.tem_executavel("dotnet"):
        return Item("SDK do .NET", FALTA, "dotnet não está no PATH", ETAPAS_DOTNET,
                    "instale o SDK do .NET (o mais novo com suporte) e abra um terminal novo")
    s = nucleo.rodar(["dotnet", "--list-sdks"], timeout=60)
    achados = sdks(s.out) if s.codigo == 0 else []
    if not achados:
        return Item("SDK do .NET", FALTA, "o dotnet está instalado, mas sem SDK (só o runtime)", ETAPAS_DOTNET,
                    "instale o SDK do .NET, não só o runtime")
    return Item("SDK do .NET", PRONTO, ", ".join(achados))


def cyclonedx(tem_dotnet: bool) -> Item:
    if not tem_dotnet:
        return Item("CycloneDX (SBOM)", FALTA, "depende do SDK do .NET", ("sbom",), "resolva o SDK do .NET primeiro")
    s = nucleo.rodar(["dotnet", "tool", "list", "-g"], timeout=60)
    versao = proveniencia.versao_da_ferramenta_dotnet(s.out if s.codigo == 0 else "", "cyclonedx")
    if versao == proveniencia.NAO_IDENTIFICADO:
        return Item("CycloneDX (SBOM)", FALTA, "a ferramenta global não está instalada", ("sbom",),
                    "dotnet tool install --global CycloneDX")
    return Item("CycloneDX (SBOM)", PRONTO, versao)


def coverlet(tem_dotnet: bool) -> Item:
    """So para a etapa `cobertura`, que e opcional: sem ele e aviso, nao falta."""
    if not tem_dotnet:
        return Item("coverlet (cobertura)", AVISO, "depende do SDK do .NET", ("cobertura",), "resolva o SDK do .NET primeiro")
    s = nucleo.rodar(["dotnet", "tool", "list", "-g"], timeout=60)
    versao = proveniencia.versao_da_ferramenta_dotnet(s.out if s.codigo == 0 else "", "coverlet.console")
    if versao == proveniencia.NAO_IDENTIFICADO or not nucleo.tem_executavel("coverlet"):
        return Item("coverlet (cobertura)", AVISO, "a ferramenta global não está instalada", ("cobertura",),
                    "só se for usar a etapa cobertura: dotnet tool install --global coverlet.console")
    return Item("coverlet (cobertura)", PRONTO, versao)


def extrator(tem_dotnet: bool, dll: Path | None = None) -> Item:
    dll = dll or etapa_estrutura.PROJETO_DO_EXTRATOR / "bin" / "Release" / "net8.0" / "depsnitch-estrutura.dll"
    if not tem_dotnet:
        return Item("Extrator de estrutura", FALTA, "depende do SDK do .NET", ("estrutura",), "resolva o SDK do .NET primeiro")
    if dll.is_file():
        return Item("Extrator de estrutura", PRONTO, "já compilado")
    return Item("Extrator de estrutura", AVISO, "ainda não compilado", (),
                "nada a fazer: a primeira corrida da etapa estrutura compila (precisa do NuGet uma vez)")


def docker() -> list[Item]:
    em_conteiner = tuple(etapa for etapa, _, _ in IMAGENS)
    if nucleo.ferramentas_como_programa():
        onde = "na imagem do depsnitch" if nucleo.na_imagem() else "no app de desktop"
        return [Item(f"Programa {nome}", PRONTO, proveniencia.versao_do_programa(nome)) if nucleo.tem_executavel(nome) else
                Item(f"Programa {nome}", AVISO, f"não veio {onde}", (etapa,),
                     "use a versão mais nova da imagem ou do app; ou rode o depsnitch pela linha de comando, com Docker")
                for etapa, nome, _ in IMAGENS]
    ok, motivo = nucleo.docker_disponivel()
    if not ok:
        como = ("instale o Docker" if "PATH" in motivo else "abra o Docker Desktop e espere ele dizer que está rodando")
        return [Item("Docker", FALTA, motivo, em_conteiner + ("a versão que corrige os pacotes",), como)]
    itens = [Item("Docker", PRONTO, motivo)]
    for etapa, nome, imagem in IMAGENS:
        tem = nucleo.rodar(["docker", "image", "inspect", "--format", "{{.Id}}", imagem], timeout=30).codigo == 0
        itens.append(Item(f"Imagem do {nome}", PRONTO, imagem) if tem else
                     Item(f"Imagem do {nome}", AVISO, f"{imagem} não está na máquina", (),
                          f"a primeira corrida da etapa {etapa} baixa (precisa de rede). Para baixar já: docker pull {imagem}"))
    return itens


def programa_opengrep() -> Item:
    """O Opengrep da etapa sast (ADR-0063): nao roda em conteiner. Fora da imagem, vem baixado e conferido no cache."""
    exe, motivo = opengrep.localizar()
    if exe is not None:
        return Item("Programa opengrep", PRONTO, f"opengrep {opengrep.VERSAO}")
    if nucleo.ferramentas_como_programa():
        return Item("Programa opengrep", AVISO, motivo, ("sast",), "use a versão mais nova da imagem ou do app")
    return Item("Programa opengrep", AVISO, motivo, (),
                "nada a fazer: a primeira corrida da etapa sast baixa (precisa de rede). Para baixar já: python -m depsnitch atualizar")


def base_de_avisos() -> Item:
    """A base local do OSV (ADR-0037). Ausente ou velha e aviso: a conferencia cai para a rede."""
    e = bases.estado()
    if e.fresca():
        return Item("Base de avisos", PRONTO, bases.descricao(e))
    return Item("Base de avisos", AVISO, bases.descricao(e), (),
                "a conferência dos pacotes consulta pela rede. Para rodar sem rede: python -m depsnitch atualizar")


def repositorio(pasta: Path) -> list[Item]:
    """O repositorio da pasta atual: e git? tem `.depsnitch.yml`? ele e valido? a solution existe?

    Le o arquivo da pasta. O `executar` usa o que esta COMMITADO: por isso o aviso quando ha alteracao por commitar.
    """
    try:
        local = nucleo.repositorio_local(pasta)
    except RuntimeError:
        return [Item("Repositório", AVISO, f"{pasta} não é um repositório git", (),
                     "rode o depsnitch doutor de dentro do repositório do produto para conferir o .depsnitch.yml")]
    mod = modulo.achar(local.raiz, pasta)
    arquivo = local.raiz / mod / configuracao.ARQUIVO
    if not arquivo.is_file():
        modulos = modulo.outros(local.raiz)
        if modulos:
            return [Item(configuracao.ARQUIVO, FALTA, f"não existe na raiz de {local.raiz.name}, que tem módulos: {', '.join(modulos)}",
                         ("todas",), "o depsnitch roda uma vez por módulo: entre na pasta de um deles, ou passe --repo com o caminho dela")]
        return [Item(configuracao.ARQUIVO, FALTA, f"não existe em {local.raiz.name}", ("todas",),
                     "crie o .depsnitch.yml na raiz do repositório (modelo: perfis/_modelo-dotnet.yml do depsnitch) e commite")]
    conhecidas = configuracao.ETAPAS_CONHECIDAS
    try:
        perfil = modulo.aplicar(configuracao.ler(arquivo.read_text(encoding="utf-8"), conhecidas), mod)
    except (configuracao.ErroDeConfiguracao, UnicodeDecodeError) as exc:
        return [Item(configuracao.ARQUIVO, FALTA, str(exc), ("todas",), "corrija o arquivo e commite")]
    onde = f"do módulo {mod}; " if mod else ""
    itens = [Item(configuracao.ARQUIVO, PRONTO, f"{onde}válido; etapas: {', '.join(perfil.get('etapas', []))}")]
    sln = (perfil.get("dotnet") or {}).get("solution")
    if sln and not (local.raiz / sln).is_file():
        itens.append(Item("Solution", FALTA, f"{sln} não existe no repositório", ETAPAS_DOTNET,
                          "corrija dotnet.solution no .depsnitch.yml"))
    elif sln:
        itens.append(Item("Solution", PRONTO, sln))
    if local.nao_commitados:
        itens.append(Item("Alterações não commitadas", AVISO, f"{local.nao_commitados} arquivo(s)", (),
                          "o depsnitch analisa o que está commitado: commite antes de rodar, ou o que você mudou fica de fora"))
    return itens


# --------------------------------------------------------------------------- tudo junto
def conferir(pasta: Path) -> list[Item]:
    itens = [*python(), git()]
    sdk = dotnet()
    tem_dotnet = sdk.estado == PRONTO
    itens += [sdk, cyclonedx(tem_dotnet), coverlet(tem_dotnet), extrator(tem_dotnet), *docker(), programa_opengrep(), base_de_avisos()]
    if any(i.nome == "git" and i.estado == PRONTO for i in itens):
        itens += repositorio(pasta)
    return itens


def codigo(itens: list[Item]) -> int:
    """0 quando nada falta (aviso nao reprova); 1 quando falta algo."""
    return 1 if any(i.estado == FALTA for i in itens) else 0


def texto(itens: list[Item]) -> str:
    linhas = ["[depsnitch] doutor: conferindo a máquina (sem usar rede, sem alterar nada)", ""]
    for i in itens:
        linhas.append(f"  {i.estado:<7} {i.nome}" + (f": {i.detalhe}" if i.detalhe else ""))
        if i.trava:
            linhas.append(f"          sem isto não roda: {', '.join(i.trava)}")
        if i.resolver:
            linhas.append(f"          o que fazer: {i.resolver}")
    faltas = sum(1 for i in itens if i.estado == FALTA)
    avisos = sum(1 for i in itens if i.estado == AVISO)
    linhas.append("")
    if faltas:
        linhas.append(f"[depsnitch] doutor: falta(m) {faltas} item(ns)" + (f" e há {avisos} aviso(s)" if avisos else "")
                      + ". Resolva o que está marcado como \"falta\" e rode de novo.")
    elif avisos:
        linhas.append(f"[depsnitch] doutor: a máquina está pronta, com {avisos} aviso(s).")
    else:
        linhas.append("[depsnitch] doutor: a máquina está pronta.")
    return "\n".join(linhas)
