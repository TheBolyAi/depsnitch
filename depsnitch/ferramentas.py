"""Uma funcao por ferramenta. Cada uma recebe o clone e o perfil, e devolve um Resultado.

Contrato de todas: NUNCA levantar excecao. Ferramenta que nao rodou vira Resultado com estado
INDISPONIVEL e o motivo. Numa corrida de horas, perder tudo no minuto 40 porque um container nao
subiu seria pior que o problema que a ferramenta ia achar.

⚠️ Tags PINADAS. Scan que muda de resultado sozinho entre duas execucoes nao serve para comparar.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from . import alcance, brutos, modulo, opengrep, suporte_dotnet
from .nucleo import (
    Achado,
    Alcance,
    Estado,
    Resultado,
    Severidade,
    docker_disponivel,
    na_imagem as nucleo_na_imagem,
    ler_json,
    rodar,
    rodar_container,
    tem_executavel,
)

# 8.30.1 desde 01/12/2026 (ADR-0045): a 8.21.2 nao entendia `[[allowlists]]` no .gitleaks.toml do produto e
# acusava como segredo o que o produto ja tinha revisado e liberado.
IMG_GITLEAKS = "zricethezav/gitleaks:v8.30.1"
IMG_OSV = "ghcr.io/google/osv-scanner:v1.9.1"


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
        # `--report-path -` e a forma documentada de mandar o relatorio para a saida padrao. Com `/dev/stdout` a 8.30.1
        # nao escreve nada, e a etapa (com razao) saia "sem prova de leitura". Medido em 01/12/2026.
        ["detect", "--source", "/alvo", "--report-format", "json", "--report-path", "-", "--no-banner",
         "--redact"],  # SEG-005: o valor do segredo nunca sai do gitleaks
        alvo,
        timeout=perfil.get("timeouts", {}).get("segredos", 1800),
    )
    brutos.guardar("gitleaks.json", s.out, s.codigo,
                   pessoais=("Author", "Email", "Message", "Date"), sigilosas=("Secret", "Match"))
    if s.expirou:
        return Resultado("gitleaks", "segredos", Estado.TIMEOUT, s.duracao_s, s.err)

    dados = ler_json(s.out)
    falta = prova_gitleaks(s.codigo, s.err, dados)
    if falta:
        # ADR-0013: sem prova de leitura o G2 nao pode passar. Medido (MOD-001): imagem inexistente e
        # pasta sem .git saiam "executou, 0"; o gitleaks chega a sair 0 com "failed to scan".
        return Resultado("gitleaks", "segredos", Estado.FALHOU, s.duracao_s, falta)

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
                f"fingerprint {d.get('Fingerprint', '?')} · "
                f"commit {str(d.get('Commit', ''))[:10]} · autor {d.get('Author', '?')} · "
                f"{d.get('Date', '')[:10]}. "
                "⚠️ Remover do codigo NAO revoga a credencial: ela precisa ser rotacionada. "
                "Para baseline ou rotacao, o fingerprint vai no .gitleaksignore com o comentario "
                "na linha de CIMA (na mesma linha o gitleaks nao suprime)."
            ),
        )
        for d in dados
    ]
    nota = _nota_gitleaks(s.err)
    mod = modulo.do_perfil(perfil)
    if mod:
        # O gitleaks le o historico do repositorio inteiro. Na corrida de um modulo ficam os segredos da pasta
        # dele; os outros sao ditos, para ninguem tomar "nenhum segredo aqui" por "nenhum segredo no repositorio".
        todos = len(achados)
        achados = [a for a in achados if modulo.dentro(mod, a.arquivo)]
        if todos != len(achados):
            nota += (f"; {todos - len(achados)} segredo(s) em outras pastas do repositorio nao entram na corrida "
                     f"do modulo {mod}")
    lidos = re.search(r"(\d+) commits scanned", _ANSI.sub("", s.err))
    return Resultado("gitleaks", "segredos", Estado.OK, s.duracao_s, nota, achados,
                     alcance=Alcance("commits", int(lidos[1]) if lidos else None))


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _nota_gitleaks(err: str) -> str:
    m = re.search(r"(\d+) commits scanned", _ANSI.sub("", err))
    return f"{m[1]} commits lidos" if m else ""


def prova_gitleaks(codigo: int, err: str, dados) -> str:
    """Devolve o motivo da FALTA de prova de leitura, ou "" se o gitleaks provou que leu.

    Tres coisas precisam bater (ADR-0013, decisao 3): "N commits scanned" com N > 0 no stderr, stdout
    em JSON (lista) e codigo coerente com o numero de achados (0 sem achado, 1 com achado e
    "leaks found: N" igual ao tamanho da lista). Formato conferido no 8.21.2 (gravacao fx-main).
    """
    limpo = _ANSI.sub("", err or "")
    m = re.search(r"(\d+) commits scanned", limpo)
    erro = next((l.strip() for l in limpo.splitlines() if " ERR " in f" {l} " or "Error" in l), "")
    if not isinstance(dados, list):
        return f"sem prova de leitura: a saida do gitleaks nao e JSON (rc={codigo}). {erro}"[:300]
    if not m or int(m[1]) == 0:
        return f"sem prova de leitura: 'N commits scanned' ausente ou zero (rc={codigo}). {erro}"[:300]
    vaz = re.search(r"leaks found: (\d+)", limpo)
    if codigo == 0 and not dados and "no leaks found" in limpo:
        return ""
    if codigo == 1 and dados and vaz and int(vaz[1]) == len(dados):
        return ""
    return (f"saida incoerente do gitleaks: rc={codigo}, {len(dados)} achados no JSON, "
            f"'{vaz[0] if vaz else 'sem leaks found'}'")[:300]


# --------------------------------------------------------------------------- dependencias
def dependencias_osv(alvo: Path, perfil: dict) -> Resultado:
    ok, motivo = docker_disponivel()
    if not ok:
        return _sem_docker("osv-scanner", "dependencias", motivo)

    s = rodar_container(
        IMG_OSV,
        ["--recursive", "--format", "json", "/alvo" + (f"/{modulo.do_perfil(perfil)}" if modulo.do_perfil(perfil) else "")],
        alvo,
        timeout=perfil.get("timeouts", {}).get("dependencias", 1800),
    )
    brutos.guardar("osv-scanner.json", s.out, s.codigo)
    if s.expirou:
        return Resultado("osv-scanner", "dependencias", Estado.TIMEOUT, s.duracao_s, s.err)

    dados = ler_json(s.out)
    if osv_sem_fontes(s.codigo, s.err, dados):
        # Nao e "ok": num repositorio so .NET sem packages.lock.json o osv nao leu nada (MOD-002).
        return Resultado("osv-scanner", "dependencias", Estado.PULADA, s.duracao_s, (
            "o osv-scanner nao achou arquivo de dependencia que ele leia (lockfile). NuGet sem "
            "packages.lock.json nao e lido por ele; quem cobre e a etapa dependencias-dotnet."))

    falta = prova_osv(s.codigo, s.err, dados)
    if falta:
        # MOD-001: imagem que nao sobe (rc 125) e falta de rede (rc 129) saiam "executou, 0".
        return Resultado("osv-scanner", "dependencias", Estado.FALHOU, s.duracao_s, falta)

    from . import correcao      # aqui, e nao no topo: o modulo de correcao importa este

    achados: list[Achado] = []
    for res in (dados.get("results") or []):
        origem = (res.get("source") or {}).get("path", "")
        for pkg in (res.get("packages") or []):
            info = pkg.get("package") or {}
            # a versao que corrige cada aviso ja vem na resposta: so e lida aqui, sem consultar nada (ADR-0051)
            correcoes = correcao.do_arquivo_de_dependencia(pkg)
            for v in (pkg.get("vulnerabilities") or []):
                dados_do_aviso = dict(correcoes.get(v.get("id"), {}))
                if dados_do_aviso:
                    dados_do_aviso["resumo"] = (v.get("summary") or "")[:400]
                achados.append(
                    Achado(
                        "osv-scanner",
                        "dependencias",
                        _sev_osv(v),
                        f"{info.get('name', '?')} {info.get('version', '')} — {v.get('id', '?')}",
                        arquivo=origem.replace("/alvo/", ""),
                        regra=v.get("id", ""),
                        detalhe=correcao.texto(dados_do_aviso) or (v.get("summary") or "")[:400],
                        dados=dados_do_aviso,
                    )
                )
    lidos = [a.replace("/alvo/", "") for a in _osv_arquivos_lidos(s.err)]
    nota = f"{len(lidos)} arquivo(s) de dependencia lido(s): {', '.join(lidos)}"
    return Resultado("osv-scanner", "dependencias", Estado.OK, s.duracao_s, nota, achados,
                     alcance=Alcance("arquivos de dependencia", len(lidos), lidos=tuple(lidos)))


# "Scanned <arq> file and found N packages" (lockfile) e "Scanned <arq> as <formato> SBOM and found ...".
# O caminho pode ter espaco, por isso nao e \S+.
_OSV_LEU = re.compile(r"^Scanned (?P<arq>.+?) (?:file|as\b.*?) and found \d+ packages?\b", re.MULTILINE)


def _osv_arquivos_lidos(err: str) -> list[str]:
    """Arquivos que o osv-scanner disse ter lido, na ordem do stderr e sem repeticao."""
    return list(dict.fromkeys(m["arq"] for m in _OSV_LEU.finditer(_ANSI.sub("", err or ""))))


def osv_sem_fontes(codigo: int, err: str, dados=None) -> bool:
    """O osv-scanner rodou e nao achou nenhum arquivo de dependencia que ele leia.

    Dois formatos, medidos em 24/11/2026 na v1.9.1 com uma pasta so de `.cs` e `.csproj`:

    - pasta sem `.git`: codigo 128, stdout vazio e "No package sources found" no stderr;
    - repositorio git (o caso de todo clone do depsnitch): codigo 0, `results` vazio e NENHUMA linha
      "Scanned ...". O commit conta como fonte para ele, entao nao ha erro. Era o "executou, 0" do
      piloto, com um Newtonsoft.Json vulneravel no `.csproj`.
    """
    limpo = _ANSI.sub("", err or "")
    if codigo == 128 and "No package sources found" in limpo:
        return True
    return (codigo == 0 and isinstance(dados, dict) and dados.get("results") == []
            and "Scanning dir" in limpo and not _osv_arquivos_lidos(limpo))


def prova_osv(codigo: int, err: str, dados) -> str:
    """Devolve o motivo da FALTA de prova de leitura, ou "" se o osv-scanner provou que leu.

    Tres coisas precisam bater (MOD-001; medido em 24/11/2026 na v1.9.1, ver CONHECIDOS.md): stdout em
    JSON com a lista `results`, ao menos uma linha "Scanned <arquivo> ... and found N package(s)" no
    stderr e codigo coerente com o JSON (0 sem vulnerabilidade, 1 com).
    """
    limpo = _ANSI.sub("", err or "")
    linhas = [l.strip() for l in limpo.splitlines() if l.strip()]
    # a linha que diz o que deu errado; sem ela, a ultima ("See 'docker run --help'" nao explica nada)
    ultima = next((l for l in linhas if re.search(r"error|failed", l, re.IGNORECASE)), linhas[-1] if linhas else "")
    if not isinstance(dados, dict) or not isinstance(dados.get("results"), list):
        return f"sem prova de leitura: a saida do osv-scanner nao e JSON (rc={codigo}). {ultima}"[:300]
    if not _osv_arquivos_lidos(limpo):
        return f"sem prova de leitura: nenhum 'Scanned ... and found N packages' (rc={codigo}). {ultima}"[:300]
    vulneraveis = sum(len(p.get("vulnerabilities") or [])
                      for r in dados["results"] for p in (r.get("packages") or []))
    if (codigo == 0 and vulneraveis == 0) or (codigo == 1 and vulneraveis > 0):
        return ""
    return f"saida incoerente do osv-scanner: rc={codigo} com {vulneraveis} vulnerabilidade(s) no JSON"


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
    brutos.guardar("dotnet-list.txt", s.out, s.codigo)
    if s.expirou:
        return Resultado("dotnet-vulnerable", "dependencias", Estado.TIMEOUT, s.duracao_s, s.err)
    falta = prova_dotnet_list(s.codigo, s.out, s.err)
    if falta:
        return Resultado("dotnet-vulnerable", "dependencias", Estado.FALHOU, s.duracao_s, falta)

    achados = achados_do_dotnet_list(s.out, sln, alvo)
    projetos = _projetos_do_dotnet_list(s.out)
    nota = f"{len(projetos)} projeto(s) conferido(s): {', '.join(projetos)}"
    # Versao do .NET fora de suporte e o mesmo assunto: dependencia que nao recebe mais correcao (ADR-0035).
    mod = modulo.do_perfil(perfil)
    avisos, ilegiveis, desconhecidas = suporte_dotnet.conferir(
        alvo, [c for c in _csprojs(alvo) if modulo.dentro(mod, c.relative_to(alvo).as_posix())])
    falta = suporte_dotnet.observacao(ilegiveis, desconhecidas)
    return Resultado("dotnet-vulnerable", "dependencias", Estado.OK, s.duracao_s, f"{nota}. {falta}" if falta else nota,
                     achados + avisos, alcance=alcance.de_projetos(projetos, alcance.projetos_da_solution(caminho)))


_LINHA_DO_DOTNET_LIST = re.compile(r"^>\s+(?P<pacote>\S+)\s+(?P<versoes>.+?)\s+\S+\s+(?P<url>https?://\S+)$")


def achados_do_dotnet_list(out: str, sln: str, alvo: Path | None = None) -> list[Achado]:
    """Um achado por linha "> Pacote ..." do `dotnet list package --vulnerable`.

    O titulo e a linha inteira, como sempre foi. Em `dados` vao os fatos que a linha e o cabecalho dao: pacote,
    versao resolvida, aviso (o fim da URL), projeto, se a referencia e direta, o `.csproj` e, se houver, o
    arquivo de versoes centralizadas. E com eles que o depsnitch procura a versao que corrige (ADR-0032).
    """
    central = ""
    if alvo is not None:
        central = next((c.relative_to(alvo).as_posix() for c in sorted(alvo.rglob("Directory.Packages.props"))), "")
    achados: list[Achado] = []
    projeto, direto = "", None
    for bruta in (out or "").splitlines():
        linha = bruta.strip()
        if not linha.startswith(">"):
            citado = re.search(r"`([^`]+)`", linha)
            if citado:
                projeto, direto = citado[1], None
            elif re.search(r"transitiv", linha, re.IGNORECASE):
                direto = False
            elif re.search(r"top-level|superior", linha, re.IGNORECASE):
                direto = True
            continue
        dados: dict = {}
        m = _LINHA_DO_DOTNET_LIST.match(linha)
        if m:
            versoes = m["versoes"].split()
            dados = {"pacote": m["pacote"], "versao": versoes[-1], "aviso": m["url"].rstrip("/").rsplit("/", 1)[-1],
                     "projeto": projeto, "direto": direto if direto is not None else len(versoes) > 1}
            if alvo is not None and projeto:
                dados["csproj"] = next((c.relative_to(alvo).as_posix() for c in sorted(alvo.rglob(f"{projeto}.csproj"))), "")
            if central:
                dados["central"] = central
        achados.append(Achado("dotnet-vulnerable", "dependencias", _sev_dotnet_list(linha), linha, arquivo=sln, dados=dados))
    return achados


def _projetos_do_dotnet_list(out: str) -> list[str]:
    """Projetos que o `dotnet list package` citou, na ordem da saida e sem repeticao.

    O nome vem entre crases em ingles e em pt-BR ("Project `Fx` has...", "O projeto `Fx` tem..."),
    conferido nas gravacoes fx-main e F6c.
    """
    return list(dict.fromkeys(re.findall(r"`([^`\r\n]+)`", out or "")))


def prova_dotnet_list(codigo: int, out: str, err: str = "") -> str:
    """Motivo da FALTA de prova de leitura do `dotnet list package --vulnerable`, ou "" se ele provou.

    Duas coisas (MOD-001): codigo 0 e ao menos um projeto citado na saida. Antes o codigo era ignorado, e
    um comando que falhava saia "executou, 0 achados".
    """
    if codigo != 0:
        linhas = [l.strip() for l in ((err or "") + "\n" + (out or "")).splitlines() if l.strip()]
        erro = next((l for l in linhas if "error" in l.lower()), linhas[-1] if linhas else "")
        return f"dotnet list falhou (rc={codigo}): {erro}"[:300] if erro else f"dotnet list falhou (rc={codigo})"
    if not _projetos_do_dotnet_list(out):
        return "sem prova de leitura: dotnet list com rc=0, mas nenhum projeto citado na saida"
    return ""


_SEV_DOTNET_LIST = {
    "critical": Severidade.CRITICA,
    "high": Severidade.ALTA,
    "moderate": Severidade.MEDIA,
    "low": Severidade.BAIXA,
}


def _sev_dotnet_list(linha: str) -> Severidade:
    """Severidade da linha "> Pacote ... Severidade URL" do `dotnet list package --vulnerable`.

    A palavra fica em ingles tambem no SDK em pt-BR (gravacao F6c). Palavra desconhecida ou ausente vira
    ALTA: subestimar e pior que superestimar num relatorio de diagnostico.
    """
    campos = linha.split()
    if len(campos) >= 2 and campos[-1].lower().startswith("http"):
        return _SEV_DOTNET_LIST.get(campos[-2].lower(), Severidade.ALTA)
    return Severidade.ALTA


# --------------------------------------------------------------------------- SAST
REGISTRO_DO_SEMGREP = ("p/", "r/")        # pacotes do registro do semgrep: licenca propria, e o Opengrep nao os le


def regras_do_perfil(alvo: Path, regras: list) -> tuple[list[Path], list[str], str]:
    """(arquivos de regra a mais, pacotes do registro ignorados, erro). As regras do depsnitch entram sempre.

    `sast.regras` lista arquivos ou pastas de regra DENTRO do repositorio, no formato do Opengrep. Nome do registro do
    semgrep (`p/typescript`) e de perfil antigo: sai numa nota, e as regras do depsnitch cobrem o mesmo assunto.
    """
    extras, do_registro = [], []
    for r in regras:
        texto = str(r).strip()
        if texto.startswith(REGISTRO_DO_SEMGREP):
            do_registro.append(texto)
            continue
        caminho = (alvo / texto).resolve()
        if alvo.resolve() not in (caminho, *caminho.parents):
            return [], [], f"sast.regras: '{texto}' fica fora do repositorio; so vale arquivo de regra dentro dele"
        if not caminho.exists():
            return [], [], f"sast.regras: '{texto}' nao existe no repositorio"
        extras.append(caminho)
    return extras, do_registro, ""


def ids_das_regras(arquivos: list[Path]) -> list[str]:
    """Os ids declarados nos arquivos (ou pastas) de regra. Regra que nao se le fica de fora: o opengrep acusa."""
    ids = []
    for arq in arquivos:
        for yml in ([arq] if arq.is_file() else sorted([*arq.rglob("*.yml"), *arq.rglob("*.yaml")])):
            try:
                ids += [str(r["id"]) for r in (yaml.safe_load(yml.read_text(encoding="utf-8")) or {}).get("rules") or []]
            except (OSError, yaml.YAMLError, AttributeError, KeyError, TypeError):
                continue
    return sorted(set(ids), key=len, reverse=True)


def id_da_regra(check_id: str, conhecidos: list[str]) -> str:
    """O id que a regra declara. O opengrep poe na frente o caminho da pasta de regras, com pontos no lugar das barras
    (`Usuarios.fulano.depsnitch.regras_sast.depsnitch.security.x`): isso e caminho da maquina e nao pode sair."""
    for conhecido in conhecidos:                  # o mais longo primeiro
        if check_id == conhecido or check_id.endswith("." + conhecido):
            return conhecido
    return check_id


def caminhos_relativos_do_opengrep(dados, alvo: Path):
    """Os caminhos da resposta do Opengrep (achados, arquivos lidos, erros), relativos ao repositorio e com `/`.
    O depsnitch passa o caminho absoluto (ver `sast`); o que sai no relatorio e nos brutos nao leva a pasta da maquina."""
    if not isinstance(dados, dict):
        return dados
    raiz = str(alvo.resolve())

    def relativo(p):
        if not isinstance(p, str):
            return p
        for base in (raiz, raiz.replace("\\", "/")):
            if p.startswith(base):
                return p[len(base):].replace("\\", "/").lstrip("/")
        return p.replace("\\", "/").removeprefix("./")

    for r in dados.get("results") or []:
        if isinstance(r, dict) and "path" in r:
            r["path"] = relativo(r["path"])
    for e in dados.get("errors") or []:
        if isinstance(e, dict) and "path" in e:
            e["path"] = relativo(e["path"])
    caminhos = dados.get("paths")
    if isinstance(caminhos, dict):
        for chave in ("scanned", "skipped"):
            lista = caminhos.get(chave)
            if isinstance(lista, list):
                caminhos[chave] = [relativo(x) if isinstance(x, str) else
                                   ({**x, "path": relativo(x.get("path"))} if isinstance(x, dict) else x) for x in lista]
    return dados


def bruto_do_opengrep(texto: str, dados, conhecidos: list[str], alvo: Path | None = None) -> str:
    """A resposta do opengrep para a pasta da corrida, sem o caminho da maquina: o id da regra sai limpo, e o caminho
    da pasta de regras do depsnitch (que aparece quando uma regra nao carrega) vira um marcador."""
    if not isinstance(dados, dict):
        return texto
    limpo = json.loads(json.dumps(dados))
    for r in limpo.get("results") or []:
        if isinstance(r, dict) and "check_id" in r:
            r["check_id"] = id_da_regra(str(r["check_id"]), conhecidos)
    for e in limpo.get("errors") or []:
        if isinstance(e, dict) and "rule_id" in e:
            e["rule_id"] = id_da_regra(str(e["rule_id"]), conhecidos)
    saida = json.dumps(limpo, ensure_ascii=False)
    for forma in (str(opengrep.REGRAS).replace("\\", "\\\\"), str(opengrep.REGRAS), opengrep.REGRAS.as_posix()):
        saida = saida.replace(forma, "<regras do depsnitch>")
    if alvo is not None:                               # mensagem de erro que cita o arquivo pelo caminho inteiro
        raiz = alvo.resolve()
        for forma in (str(raiz).replace("\\", "\\\\"), str(raiz), raiz.as_posix()):
            saida = saida.replace(forma, "<repositorio>")
    return saida


def sast(alvo: Path, perfil: dict) -> Resultado:
    """Opengrep com as regras do depsnitch — ⚠️ SO no front (AB#10965, ADR-0063).

    Ate 08/12/2026 era o semgrep com os pacotes do registro dele (`p/typescript`), baixados a cada corrida: licenca que
    nao e aberta e resultado que mudava sem aviso. MEDIDO em 08/12 no OWASP Juice Shop: o semgrep achou 10 dos 18 tipos
    de falha que o projeto sabidamente tem; o Opengrep com as regras do depsnitch achou os 18. No front de um produto
    real, 2 achados e nenhum erro de leitura.

    C# continua fora (ADR-0015): quem le C# e `sast_dotnet`, com o parser do compilador. Regra de C# no perfil e
    recusada, e `.cs` lido so em parte faz a etapa falhar, como antes.
    """
    cfg = perfil.get("sast", {})
    regras = cfg.get("regras") or []
    caminho = cfg.get("caminho", ".")

    de_csharp = [r for r in regras if "csharp" in str(r).lower()]
    if de_csharp:
        return Resultado("opengrep", "sast", Estado.FALHOU, mensagem=(
            f"regra de C# recusada ({', '.join(map(str, de_csharp))}): o C# e coberto pela etapa sast-dotnet, com o "
            "parser do compilador (ADR-0015). Tire a regra do perfil."))
    extras, do_registro, erro = regras_do_perfil(alvo, regras)
    if erro:
        return Resultado("opengrep", "sast", Estado.FALHOU, mensagem=erro)

    programa, motivo = opengrep.obter()
    if programa is None:
        return _sem_docker("opengrep", "sast", motivo)

    args = [str(programa), "scan", "--json", "--quiet", "--taint-intrafile", "--config", str(opengrep.REGRAS)]
    for r in extras:
        args += ["--config", str(r)]
    # Caminho absoluto: com o relativo, o Opengrep 2.1.0 perde parte do rastreio entre funcoes do mesmo arquivo
    # (`--taint-intrafile`), e o resultado dependeria de onde se roda. MEDIDO em 08/12/2026 num front real: o mesmo
    # arquivo deu 1 achado com o caminho relativo e 16 com o absoluto, no Windows e no Linux. Os caminhos da resposta
    # voltam a ser relativos ao repositorio logo abaixo.
    args.append(str((alvo / caminho).resolve()))
    s = rodar(args, cwd=alvo, timeout=perfil.get("timeouts", {}).get("sast", 5400))
    dados = caminhos_relativos_do_opengrep(ler_json(s.out), alvo)
    conhecidos = ids_das_regras([opengrep.REGRAS, *extras])
    brutos.guardar("opengrep.json", bruto_do_opengrep(s.out, dados, conhecidos, alvo), s.codigo)
    if s.expirou:
        return Resultado("opengrep", "sast", Estado.TIMEOUT, s.duracao_s, s.err)

    falta = prova_opengrep(s.codigo, s.err, dados)
    if falta:
        return Resultado("opengrep", "sast", Estado.FALHOU, s.duracao_s, falta)
    regra_quebrada = [e for e in (dados.get("errors") or []) if "rule" in str(e.get("type", "")).lower()
                      or "yaml" in str(e.get("type", "")).lower()]
    if regra_quebrada:
        # regra que nao carrega some em silencio: "0 achados" pareceria aprovacao
        return Resultado("opengrep", "sast", Estado.FALHOU, s.duracao_s,
                         f"regra que o opengrep nao carregou: {str(regra_quebrada[0].get('message', ''))[:200]}")
    if not dados["paths"]["scanned"]:
        return Resultado("opengrep", "sast", Estado.PULADA, s.duracao_s, (
            f"o opengrep nao abriu nenhum arquivo TypeScript ou JavaScript em '{caminho}'. "
            "Confira sast.caminho no perfil, ou tire a etapa se o repositorio nao tem front."))

    # Sem isto, "0 achados" e indistinguivel de "nao consegui ler o codigo".
    caminhos = dados.get("paths") or {}
    erros_parse = sum(1 for e in (dados.get("errors") or []) if "Parsing" in str(e.get("type", "")) or "Syntax" in str(e.get("type", "")))
    nota = f"{len(caminhos.get('scanned') or [])} arquivos lidos"
    if erros_parse:
        nota += f" · ⚠️ {erros_parse} com erro de parsing (achado ausente pode ser cegueira, nao limpeza)"
    if do_registro:
        nota += (f" · {', '.join(do_registro)} no perfil e do registro do semgrep: o depsnitch usa as regras dele "
                 "(ADR-0063); tire do sast.regras")
    cs_cegos = _cs_com_erro_de_parsing(dados)

    vistos, achados = set(), []
    for r in dados.get("results") or []:
        arquivo = str(r.get("path", "")).replace("\\", "/").removeprefix("./")
        linha = (r.get("start") or {}).get("line")
        regra = id_da_regra(r.get("check_id", ""), conhecidos)
        if (regra, arquivo, linha) in vistos:          # o mesmo dado por dois caminhos: um achado so
            continue
        vistos.add((regra, arquivo, linha))
        achados.append(Achado(
            "opengrep",
            "sast",
            {"ERROR": Severidade.ALTA, "WARNING": Severidade.MEDIA, "INFO": Severidade.BAIXA}.get(
                (r.get("extra") or {}).get("severity", ""), Severidade.MEDIA
            ),
            ((r.get("extra") or {}).get("message") or regra or "?")[:180],
            arquivo=arquivo,
            linha=linha,
            regra=regra,
        ))
    if cs_cegos:
        # ADR-0015, d2: os achados lidos ficam, mas a etapa nao pode parecer aprovacao.
        return Resultado("opengrep", "sast", Estado.FALHOU, s.duracao_s, (
            f"{cs_cegos} arquivo(s) .cs lido(s) so em parte: restrinja sast.caminho ao front; o C# e da etapa "
            f"sast-dotnet (ADR-0015). {nota}"), achados)
    return Resultado("opengrep", "sast", Estado.OK, s.duracao_s, nota, achados,
                     alcance=Alcance("arquivos", len(caminhos.get("scanned") or []), falhas_parse=erros_parse))


def prova_opengrep(codigo: int, err: str, dados) -> str:
    """Devolve o motivo da FALTA de prova de leitura, ou "" se o opengrep provou que rodou.

    Duas coisas (MOD-001; o formato do Opengrep e o do semgrep, conferido na 2.1.0): stdout em JSON com a lista
    `paths.scanned`, e codigo 0 ou 1 (o 1 so aparece com `--error`, quando ha achado). Lista vazia nao e
    falta de prova: e "nao abriu nenhum arquivo", que quem chama trata como etapa pulada.
    """
    linhas = [l.strip() for l in _ANSI.sub("", err or "").splitlines() if l.strip()]
    motivo = next((l for l in linhas if re.search(r"error|failed", l, re.IGNORECASE)), linhas[-1] if linhas else "")
    caminhos = dados.get("paths") if isinstance(dados, dict) else None
    if not isinstance(caminhos, dict) or not isinstance(caminhos.get("scanned"), list):
        return f"sem prova de leitura: a saida do opengrep nao e JSON com paths.scanned (rc={codigo}). {motivo}"[:300].rstrip()
    if codigo not in (0, 1):
        return f"opengrep saiu com rc={codigo} apesar do JSON. {motivo}"[:300].rstrip()
    return ""


def _cs_com_erro_de_parsing(dados: dict) -> int:
    """Arquivos `.cs` distintos com erro de parsing na saida do opengrep (ADR-0015).

    O `type` vem como texto ("PartialParsing", "Syntax error") ou lista (["PartialParsing", [...]]),
    conforme a versao; os dois formatos foram vistos em 13/11 (1.97.0 e 1.184.0).
    """
    cegos = {
        str(e.get("path", ""))
        for e in (dados.get("errors") or [])
        if str(e.get("path", "")).lower().endswith(".cs")
        and any(t in str(e.get("type", "")) for t in ("Parsing", "Syntax"))
    }
    return len(cegos)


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

    Por que nao o semgrep: o parser dele nao le C# moderno (ADR-0015). O opengrep 2.1.0 leu C# 12 num exemplo (08/12/2026),
    mas as regras de C# sao as que o .NET mantem; o depsnitch nao tem regras de C# para o opengrep (ADR-0063).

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
    brutos.guardar("build-analisadores.log", s.out, s.codigo)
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
    falta = prova_roslyn(s.codigo, s.out, alvo)
    if falta:
        # ADR-0015, d3 (MOD-001): build que nao compila nao e "0 achados". Os CA lidos antes ficam.
        return Resultado("roslyn", "sast", Estado.FALHOU, s.duracao_s, falta, achados)
    nota = (
        f"analisadores do .NET SDK (parser do Roslyn), AnalysisMode=All · "
        f"{len(achados)} achados em {distintas} regras CA distintas. "
        "AnalysisMode=All liga TUDO, inclusive estilo e microperformance — ordene pela severidade, "
        "nao pelo total."
    )
    return Resultado("roslyn", "sast", Estado.OK, s.duracao_s, nota, achados,
                     alcance=alcance.de_projetos(alcance.projetos_compilados(s.out), alcance.projetos_da_solution(alvo / sln)))


_SAIDA_DE_PROJETO = re.compile(r"^\s*\S.* -> .+\.(dll|exe)\s*$", re.IGNORECASE)


def prova_roslyn(codigo: int, out: str, alvo: Path | None = None) -> str:
    """Motivo da FALTA de prova de leitura do `sast-dotnet`, ou "" se o build provou que compilou.

    Duas coisas (ADR-0015, d3): codigo 0 e ao menos uma linha `Projeto -> ...\\Projeto.dll`. A seta sai
    igual em ingles e em pt-BR (gravacoes fx-main e F6a) e some no build quebrado (F5a).
    """
    linhas = (out or "").splitlines()
    if codigo != 0:
        erro = next((l.strip() for l in linhas if re.search(r": error [A-Z]+\d+", l)), "")
        erro = re.sub(r"\s+\[[^\]]+\]$", "", erro)  # o "[caminho do .csproj]" do fim
        if alvo is not None:  # caminho do clone fora: muda a cada corrida e nao diz nada ao revisor
            erro = erro.replace(str(alvo) + "\\", "").replace(str(alvo) + "/", "")
        return f"build falhou (rc={codigo}): {erro}"[:300] if erro else f"build falhou (rc={codigo})"
    if not any(_SAIDA_DE_PROJETO.match(l) for l in linhas):
        return "sem prova de leitura: build com rc=0, mas nenhum projeto compilado na saida ('X -> X.dll')"
    return ""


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

    MEDIDO em 04/08/2026 num produto real: 5 dos 109 componentes declaram a licenca com o texto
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

    dados = ler_json(arq.read_text(encoding="utf-8", errors="replace"))
    if not isinstance(dados, dict) or dados.get("bomFormat") != "CycloneDX" or not isinstance(dados.get("components", []), list):
        # sem prova de leitura: arquivo que nao e um SBOM nao pode virar "0 componentes"
        return Resultado("cyclonedx-dotnet", "sbom", Estado.FALHOU, s.duracao_s,
                         "sem prova de leitura: o arquivo que o CycloneDX gravou nao e um SBOM CycloneDX legivel")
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
    return Resultado("cyclonedx-dotnet", "sbom", Estado.OK, s.duracao_s, achados=achados, artefatos=[arq],
                     alcance=Alcance("componentes", len(componentes)))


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

    G1 (ADR-0013): a REGRA de cada achado decide o gate (depsnitch/gates.py). Reprova: `build-quebrado`
    (erro de C#) e `teste-vermelho` (TRX com failed > 0). Nao executado: timeout, restore sem rede,
    testhost que nao sobe, TRX ausente ou com 0 executados, projeto do perfil ausente no clone,
    projeto de teste do clone fora do perfil e repositorio .NET sem nenhum projeto de teste.
    """
    cfg = perfil.get("dotnet", {})
    sln = cfg.get("solution")
    if not tem_executavel("dotnet") or not sln or not (alvo / sln).exists():
        return Resultado("dotnet-test", "testes", Estado.PULADA, mensagem="perfil sem dotnet.solution valido")

    b = rodar(["dotnet", "build", str(alvo / sln), "--nologo", "--no-incremental"], cwd=alvo, timeout=2700)
    brutos.guardar("build.log", b.out, b.codigo)
    # Distintos: o mesmo arquivo compila uma vez por TFM/projeto e o warning sai repetido.
    warnings = len({l.strip() for l in b.out.splitlines() if ": warning " in l})
    gasto = b.duracao_s
    achados: list[Achado] = []

    if b.expirou:
        achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA, "Build estourou o tempo",
                              regra="build-nao-executou", detalhe=b.err[-300:]))
        return Resultado("dotnet-test", "testes", Estado.TIMEOUT, b.duracao_s, "build estourou o tempo", achados)
    if b.codigo != 0:
        erros = [l.strip() for l in b.out.splitlines() if re.search(r": error [A-Z]+\d+", l)]
        de_codigo = [e for e in erros if re.search(r": error CS\d+", e)]
        if de_codigo or not erros:
            # sem nenhuma linha de erro reconhecida tambem conta como quebrado: falha fechada
            achados.append(Achado("dotnet-test", "testes", Severidade.CRITICA, "Build falhou",
                                  regra="build-quebrado", detalhe=b.out[-800:]))
            return Resultado("dotnet-test", "testes", Estado.FALHOU, b.duracao_s, "build falhou", achados)
        achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA,
                              "Build nao executou (erro de ambiente, nao de codigo)",
                              regra="build-nao-executou", detalhe=" | ".join(erros[:3])[:600]))
        return Resultado("dotnet-test", "testes", Estado.FALHOU, b.duracao_s,
                         "build nao executou: " + erros[0][-200:], achados)

    achados.append(
        Achado("dotnet-test", "testes", Severidade.INFO, f"Build ok com {warnings} warnings distintos",
               regra="build-ok",
               detalhe=(
                   "Build completo (--no-incremental). So compare este numero com outro tirado do "
                   "mesmo jeito: build incremental omite os warnings dos projetos que nao recompilou."
               ))
    )

    # Sem a chave `test_projects`, roda todo projeto de teste que existe no clone (docs/v1, pagina 4): um
    # projeto novo entra sozinho. Com a chave, vale a lista, e o que ficou fora dela e acusado abaixo.
    no_clone = [p for p in projetos_de_teste(alvo) if modulo.dentro(modulo.do_perfil(perfil), p)]
    declarados = cfg.get("test_projects")
    projetos = list(no_clone) if declarados is None else declarados
    fora = sorted(p for p in no_clone if not any(_mesmo_projeto(p, q) for q in projetos))
    for p in fora:
        achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA,
                              f"Projeto de teste fora do perfil: {p}", arquivo=p, regra="teste-fora-do-perfil",
                              detalhe="Ele nao rodou. Inclua em dotnet.test_projects do perfil."))
    if not projetos and not no_clone:
        mod = modulo.do_perfil(perfil)
        # Na corrida de um modulo, quem nao tem teste e a pasta dele: o repositorio pode ter, em outra pasta.
        onde = f"Modulo {mod} sem nenhum projeto de teste na pasta dele" if mod else "Repositorio .NET sem nenhum projeto de teste"
        achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA, onde, regra="sem-projeto-de-teste",
                              detalhe="O G1 nao tem o que verificar alem do build (ADR-0013, resposta 2-b)."
                              + (" Se os testes deste modulo moram em outra pasta do repositorio, liste-os em"
                                 " dotnet.test_projects com o caminho a partir desta pasta (ex.: ../tests/X); sem a lista,"
                                 " so entram os da pasta do modulo." if mod else "")))

    trx_dir = alvo / ".depsnitch" / "trx"
    limite = perfil.get("timeouts", {}).get("testes", LIMITE_DOS_TESTES)
    for i, proj in enumerate(projetos):
        caminho = alvo / proj
        if not caminho.exists():
            achados.append(Achado("dotnet-test", "testes", Severidade.MEDIA,
                                  f"Projeto de teste do perfil nao existe no clone: {proj}",
                                  regra="teste-ausente-no-clone"))
            continue
        nome_trx = f"depsnitch-{i}.trx"
        pasta_novo = pasta_do_executor_novo(alvo, caminho)
        if pasta_novo is None:
            t = rodar(["dotnet", "test", str(caminho), "--nologo", "--logger", f"trx;LogFileName={nome_trx}",
                       "--results-directory", str(trx_dir)], cwd=alvo, timeout=limite)
            gasto += t.duracao_s
        else:
            t, tempo = rodar_no_executor_novo(caminho, pasta_novo, trx_dir, nome_trx, limite)
            gasto += tempo
        brutos.guardar_arquivo(f"testes-{i}.trx", trx_dir / nome_trx, t.codigo)
        # A saida do executor, sempre: e o unico lugar que diz qual teste ficou parado quando nao ha TRX (AB#10976)
        brutos.guardar(f"testes-{i}.log", (t.out or "") + ("\n" + t.err if t.err else ""), t.codigo)
        achado = _achado_teste(proj, t, trx_dir / nome_trx)
        if t.expirou:
            achado.detalhe = (f"O dotnet test passou de {limite} s e foi interrompido. Algum teste nao termina: a saida do "
                              f"executor esta em brutos/testes.testes-{i}.log. O limite se troca em timeouts.testes.")
        elif achado.regra == "teste-nao-executou" and not (trx_dir / nome_trx).is_file():
            parados = testes_que_nao_terminaram(t.out or t.err or "")
            if parados:
                # o executor rodou os testes e abortou: nao e falta de pacote, e a dica do TRX levaria para o lugar errado
                achado.titulo = f"{proj}: {parados['erro']} teste(s) nao terminaram"
                achado.detalhe = (f"{parados['passaram']} de {parados['total']} passaram, {parados['falharam']} falharam e "
                                  f"{parados['erro']} nao terminaram (o executor abortou depois de {parados['duracao']}). "
                                  f"Algum teste fica parado ou derruba o processo; com mais frequencia quando depende de "
                                  f"servico de fora. A saida do executor esta em brutos/testes.testes-{i}.log.")[:900]
            elif pasta_novo is not None:
                achado.detalhe = (SEM_TRX_NO_EXECUTOR_NOVO + " " + achado.detalhe)[:900]
        achados.append(achado)

    estado = Estado.OK
    if any(a.regra in ("teste-nao-executou", "zero-testes", "teste-ausente-no-clone") for a in achados):
        estado = Estado.FALHOU
    executaram = [a.arquivo for a in achados if a.regra in ("teste-verde", "teste-vermelho")]
    return Resultado("dotnet-test", "testes", estado, gasto,
                     "" if estado is Estado.OK else "nem todo projeto de teste provou execucao", achados,
                     alcance=Alcance("projetos de teste", len(executaram), len(projetos), tuple(executaram), tuple(projetos)))


# --------------------------------------------------------------------------- o executor novo de testes (ADR-0043)
EXECUTOR_NOVO = "Microsoft.Testing.Platform"
CODIGO_DE_OPCAO_INVALIDA = 5        # o que o executor novo devolve para opcao que o projeto nao conhece
# Cada familia de teste grava o TRX com uma opcao: o xUnit v3 tem a dele; MSTest e NUnit usam a da extensao da Microsoft.
TRX_DO_XUNIT = ("--report-xunit-trx", "--report-xunit-trx-filename")
TRX_DA_EXTENSAO = ("--report-trx", "--report-trx-filename")
LIMITE_DOS_TESTES = 3600         # segundos por projeto de teste; `timeouts.testes` troca
# O resumo que o executor novo escreve no fim: `total: 110`, `failed: 0`, `succeeded: 110`, `error: 1`, `duration: 17m 49s`
_RESUMO_DO_EXECUTOR = re.compile(r"Test run summary:.*?$(?P<corpo>.*)", re.S | re.M)


def testes_que_nao_terminaram(saida: str) -> dict | None:
    """Os numeros do executor novo quando ele abortou com teste que nao terminou (`error` maior que zero). None se nao for o caso."""
    m = _RESUMO_DO_EXECUTOR.search(saida or "")
    if not m:
        return None
    corpo = m["corpo"]

    def numero(nome: str) -> int:
        achado = re.search(rf"^\s*{nome}:\s*(\d+)", corpo, re.M)
        return int(achado[1]) if achado else 0
    erro = numero("error")
    if not erro:
        return None
    duracao = re.search(r"^\s*duration:\s*(.+?)\s*$", corpo, re.M)
    return {"total": numero("total"), "passaram": numero("succeeded"), "falharam": numero("failed"), "erro": erro,
            "duracao": duracao[1] if duracao else "?"}


SEM_TRX_NO_EXECUTOR_NOVO = (
    "O projeto usa o executor novo de testes do .NET (Microsoft.Testing.Platform) e nao gravou o resultado. "
    "Se os testes nao sao xUnit v3, falta o pacote Microsoft.Testing.Extensions.TrxReport no projeto de teste. "
    "Saida do dotnet test:")


def pasta_do_executor_novo(alvo: Path, projeto: Path) -> Path | None:
    """A pasta de onde rodar o `dotnet test` de um projeto que usa o executor novo; None se ele usa o antigo (VSTest).

    Quem decide e o `global.json` mais perto do projeto, subindo ate a raiz do clone, como o SDK faz: so ele vale. Se
    ele diz `test.runner = Microsoft.Testing.Platform`, o SDK 10 recusa a linha de comando antiga, e o comando novo
    tem de rodar de dentro da pasta dele.
    """
    pasta = projeto if projeto.is_dir() else projeto.parent
    for p in [pasta, *pasta.parents]:
        g = p / "global.json"
        if g.is_file():
            dados = ler_json(g.read_text(encoding="utf-8-sig", errors="replace"))
            runner = (dados.get("test") or {}).get("runner") if isinstance(dados, dict) and isinstance(dados.get("test"), dict) else None
            return p if runner == EXECUTOR_NOVO else None
        if p == alvo:
            break
    return None


def opcoes_de_trx(projeto: Path) -> list[tuple[str, str]]:
    """As opcoes de TRX a tentar, na ordem. Projeto que referencia o xUnit v3 comeca pela dele; os outros, pela da extensao."""
    csproj = projeto if projeto.is_file() else next(iter(sorted(projeto.glob("*.csproj"))), None)
    texto = ""
    if csproj is not None:
        try:
            texto = csproj.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            texto = ""
    xunit_v3 = re.search(r'Include\s*=\s*"xunit\.v3(\.[\w.]+)?"', texto, re.IGNORECASE) is not None
    return [TRX_DO_XUNIT, TRX_DA_EXTENSAO] if xunit_v3 else [TRX_DA_EXTENSAO, TRX_DO_XUNIT]


def comando_do_executor_novo(projeto: Path, trx_dir: Path, nome_trx: str, opcao: tuple[str, str]) -> list[str]:
    return ["dotnet", "test", "--project", str(projeto), "--results-directory", str(trx_dir), "--no-progress",
            opcao[0], opcao[1], nome_trx]


def rodar_no_executor_novo(projeto: Path, pasta: Path, trx_dir: Path, nome_trx: str, limite: int = 3600):
    """Roda os testes de um projeto no executor novo. Devolve (saida, segundos gastos).

    Tenta a opcao de TRX mais provavel; se o projeto disser que nao a conhece (codigo 5) e nao gravar o arquivo,
    tenta a outra uma vez. Nao ha uma terceira tentativa: sem TRX, o projeto nao provou que executou.
    """
    gasto, t = 0.0, None
    for opcao in opcoes_de_trx(projeto):
        t = rodar(comando_do_executor_novo(projeto, trx_dir, nome_trx, opcao), cwd=pasta, timeout=limite)
        gasto += t.duracao_s
        if (trx_dir / nome_trx).is_file() or t.expirou or t.codigo != CODIGO_DE_OPCAO_INVALIDA:
            break
    return t, gasto


def _achado_teste(proj: str, t, trx: Path) -> Achado:
    if t.expirou:
        return Achado("dotnet-test", "testes", Severidade.MEDIA, f"{proj}: estourou o tempo", arquivo=proj,
                      regra="teste-nao-executou", detalhe=t.err[-300:])
    c = ler_trx(trx)
    if c is None:
        cauda = (t.err or t.out)[-300:]
        return Achado("dotnet-test", "testes", Severidade.MEDIA,
                      f"{proj}: nao executou (sem TRX, rc={t.codigo})", arquivo=proj,
                      regra="teste-nao-executou", detalhe=cauda)
    resumo = (f"{c['passed']}/{c['total']} passaram, {c['failed']} falharam, "
              f"{c['executed']} executados (TRX)")
    if c["failed"] > 0:
        return Achado("dotnet-test", "testes", Severidade.CRITICA, f"{proj}: VERMELHO", arquivo=proj,
                      regra="teste-vermelho", detalhe=resumo)
    if c["executed"] == 0:
        return Achado("dotnet-test", "testes", Severidade.MEDIA, f"{proj}: 0 testes executados", arquivo=proj,
                      regra="zero-testes", detalhe=resumo)
    if t.codigo != 0:
        return Achado("dotnet-test", "testes", Severidade.MEDIA,
                      f"{proj}: rc={t.codigo} com TRX sem falha", arquivo=proj,
                      regra="teste-nao-executou", detalhe=resumo + " · " + (t.err or t.out)[-200:])
    return Achado("dotnet-test", "testes", Severidade.INFO, f"{proj}: verde", arquivo=proj,
                  regra="teste-verde", detalhe=resumo)


def ler_trx(caminho: Path) -> dict | None:
    """Contadores do TRX (ResultSummary/Counters). Independe do idioma do SDK (F6b)."""
    import xml.etree.ElementTree as ET

    try:
        raiz = ET.fromstring(caminho.read_bytes())
    except (OSError, ET.ParseError):
        return None
    cont = next((e for e in raiz.iter() if e.tag.endswith("Counters")), None)
    if cont is None:
        return None
    try:
        return {k: int(cont.get(k, "0")) for k in ("total", "executed", "passed", "failed")}
    except ValueError:
        return None


_IGNORAR = {".git", "bin", "obj", "node_modules", ".depsnitch"}


def _csprojs(alvo: Path) -> list[Path]:
    return [p for p in alvo.rglob("*.csproj") if not _IGNORAR.intersection(p.relative_to(alvo).parts)]


def projetos_de_teste(alvo: Path) -> list[str]:
    """Pastas (relativas ao clone) de .csproj que referenciam Microsoft.NET.Test.Sdk.

    Heuristica: projeto de teste que nao referencia o pacote passa despercebido (gates-F1 §2.3).
    """
    achados = []
    for p in _csprojs(alvo):
        try:
            if "Microsoft.NET.Test.Sdk" in p.read_text(encoding="utf-8", errors="replace"):
                achados.append(p.parent.relative_to(alvo).as_posix())
        except OSError:
            continue
    return sorted(set(achados))


def _mesmo_projeto(no_clone: str, do_perfil: str) -> bool:
    a = no_clone.strip("/").replace("\\", "/")
    b = do_perfil.strip("/").replace("\\", "/")
    if b.endswith(".csproj"):
        b = b.rsplit("/", 1)[0] if "/" in b else ""
    return a == b


def inventario(alvo: Path) -> dict:
    """O que o clone tem de .NET. Decide se o G1 se aplica (ADR-0013, decisao 4)."""
    sln = [p for p in alvo.rglob("*.sln") if not _IGNORAR.intersection(p.relative_to(alvo).parts)]
    csproj = _csprojs(alvo)
    return {"tem_dotnet": bool(sln or csproj), "sln": len(sln), "csproj": len(csproj)}


def gitleaksignore_alterado(alvo: Path, base_da_corrida=None) -> list[str] | None:
    """Linhas do .gitleaksignore que esta ref muda em relacao ao ponto em que saiu da branch principal.

    None quando nao da para saber. Resposta 3-a da Fase 3: o mesmo MR pode trazer o segredo e a linha que o
    ignora, e o revisor precisa ver isso no topo.

    `base_da_corrida` e a linha de base que a corrida ja achou (`linha_de_base.Base`). Sem ela, a comparacao e
    com o `origin/HEAD` do clone, o que so serve no clone por URL: na copia de um repositorio local, `origin/HEAD`
    e a branch em que a pasta de origem esta, a comparacao sairia vazia, e a linha que ignora um segredo novo
    passaria sem ninguem ver (revisao de 03/12/2026).
    """
    if base_da_corrida is not None:
        if base_da_corrida.commit:
            base = base_da_corrida.commit
        elif "ja esta em" in (base_da_corrida.motivo or "") and "nao achei main nem master" not in base_da_corrida.motivo:
            return []                    # o commit e da propria branch principal: nao ha o que comparar
        else:
            return None
    else:
        p = rodar(["git", "rev-parse", "--abbrev-ref", "origin/HEAD"], cwd=alvo, timeout=60)
        principal = p.out.strip()
        if p.codigo != 0 or not principal or principal == "origin/HEAD":
            return None
        mb = rodar(["git", "merge-base", "HEAD", principal], cwd=alvo, timeout=60)
        base = mb.out.strip()
        if mb.codigo != 0 or not base:
            return None
    d = rodar(["git", "diff", "--unified=0", base, "HEAD", "--", ".gitleaksignore"], cwd=alvo, timeout=60)
    if d.codigo != 0:
        return None
    return [l for l in d.out.splitlines()
            if (l.startswith("+") and not l.startswith("+++")) or (l.startswith("-") and not l.startswith("---"))]


CATALOGO = {
    "segredos": segredos,
    "dependencias": dependencias_osv,
    "dependencias-dotnet": dependencias_dotnet,
    "sast": sast,
    "sast-dotnet": sast_dotnet,
    "testes": build_e_testes,
}
