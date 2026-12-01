"""A versao que corrige cada pacote vulneravel, e o comando para atualizar (AB#10921, ADR-0032).

O `dotnet list package --vulnerable` diz o pacote, a versao em uso e o aviso, mas nao a versao que corrige.
Quem sabe e a base do OSV. O prumo ja gera o SBOM da solution; aqui o osv-scanner le esse SBOM e, de cada
aviso, sai a versao que corrige.

O osv SO ENRIQUECE os achados do `dotnet list`: nao cria achado, nao muda contagem nem gate. O que ele ve e o
`dotnet list` nao listou vira observacao da etapa.

As funcoes de cima sao puras (sem Docker, sem rede); `aplicar` e a unica que roda ferramenta.
"""
from __future__ import annotations

import re
from pathlib import Path

from .nucleo import Achado, Resultado, docker_disponivel, ler_json, rodar_container

IMG_OSV = "ghcr.io/google/osv-scanner:v1.9.1"      # a mesma da etapa `dependencias`
SBOM = "sbom-dotnet.json"
FERRAMENTA = "dotnet-vulnerable"
CENTRAL = "Directory.Packages.props"


# --------------------------------------------------------------------------- versoes
def ordem(versao: str) -> tuple:
    """Chave para comparar versoes do NuGet: os numeros, e a pre-release antes da versao final.

    `13.0.1` > `13.0.1-beta2` > `13.0.0`. Pedaco que nao e numero conta como 0. Metadado (`+abc`) nao conta.
    """
    sem_meta = (versao or "").strip().split("+", 1)[0]
    numeros, _, pre = sem_meta.partition("-")
    partes = [int(p) if p.isdigit() else 0 for p in numeros.split(".")]
    partes += [0] * (4 - len(partes))
    return (tuple(partes), 0 if pre else 1, pre)


def _mesmo_pacote(afetado: dict, pacote: str, ecossistema: str) -> bool:
    p = afetado.get("package") or {}
    if (p.get("ecosystem") or "").lower() != ecossistema.lower():
        return False
    nome = p.get("name") or ""
    # o NuGet nao diferencia maiuscula de minuscula no nome do pacote
    return nome.lower() == pacote.lower() if ecossistema.lower() == "nuget" else nome == pacote


def versao_que_corrige(aviso: dict, pacote: str, versao: str, ecossistema: str = "NuGet") -> str:
    """A versao que corrige este aviso para quem esta nesta versao. "" quando o aviso nao publicou nenhuma.

    Um aviso tem uma faixa por linha de versao (7.0.0 a 7.0.7, 8.0.0 a 8.0.3...). A resposta e o fim da faixa
    em que a versao em uso esta: quem usa a 7.0.4 recebe a 7.0.7, que e a menor mudanca. Se a versao em uso
    nao cai em faixa nenhuma, vale a menor versao corrigida acima dela.
    """
    atual = ordem(versao)
    corrigidas: list[str] = []
    for afetado in aviso.get("affected") or []:
        if not _mesmo_pacote(afetado, pacote, ecossistema):
            continue
        for faixa in afetado.get("ranges") or []:
            if (faixa.get("type") or "").upper() == "GIT":
                continue
            inicio = None
            for evento in faixa.get("events") or []:
                if "introduced" in evento:
                    inicio = evento["introduced"]
                elif "fixed" in evento:
                    fim = evento["fixed"]
                    corrigidas.append(fim)
                    if inicio is not None and (inicio == "0" or ordem(inicio) <= atual) and atual < ordem(fim):
                        return fim
                    inicio = None
    acima = sorted((c for c in corrigidas if ordem(c) > atual), key=ordem)
    return acima[0] if acima else ""


def tabela_do_osv(dados: dict) -> dict:
    """Do JSON do osv-scanner para {(pacote em minusculas, versao): {identificador do aviso: versao que corrige}}.

    Cada aviso entra pelo identificador e pelos apelidos (o `dotnet list` da o GHSA; outra fonte pode dar o CVE).
    """
    tabela: dict = {}
    for resultado in (dados or {}).get("results") or []:
        for pacote in resultado.get("packages") or []:
            info = pacote.get("package") or {}
            nome, versao, eco = info.get("name") or "", info.get("version") or "", info.get("ecosystem") or ""
            if eco.lower() != "nuget" or not nome:
                continue
            avisos = tabela.setdefault((nome.lower(), versao), {})
            for aviso in pacote.get("vulnerabilities") or []:
                corrige = versao_que_corrige(aviso, nome, versao, eco)
                for ident in [aviso.get("id"), *(aviso.get("aliases") or [])]:
                    if ident:
                        avisos.setdefault(ident, corrige)
    return tabela


# --------------------------------------------------------------------------- o achado
def comando(dados: dict) -> str:
    """O comando que leva o pacote para a versao corrigida. "" com versoes centralizadas ou sem versao."""
    versao = dados.get("atualizarPara")
    if not versao or dados.get("central"):
        return ""
    projeto = dados.get("csproj") or ""
    if " " in projeto:
        projeto = f'"{projeto}"'
    projeto = projeto or "<caminho do .csproj>"
    return f"dotnet add {projeto} package {dados['pacote']} --version {versao}"


def texto(dados: dict) -> str:
    """A correcao em uma frase, para o `envelope.json` e para quem le sem o HTML."""
    if "corrige" not in dados:
        return ""
    usa = f"Em uso: {dados['versao']} (referência {'direta' if dados.get('direto') else 'transitiva'}"
    usa += f", projeto {dados['projeto']})." if dados.get("projeto") else ")."
    if not dados["corrige"]:
        return usa + " O aviso não publicou versão que corrige."
    frase = usa + f" Corrige na {dados['corrige']}."
    alvo = dados.get("atualizarPara") or dados["corrige"]
    if alvo != dados["corrige"]:
        frase += f" Outro aviso do mesmo pacote pede a {alvo}."
    if dados.get("central"):
        return frase + f" Atualizar: em {dados['central']}, trocar a versão de {dados['pacote']} para {alvo}."
    return frase + f" Atualizar: {comando(dados)}"


def marcar(achados: list[Achado], tabela: dict) -> tuple[int, int]:
    """Poe a versao que corrige em cada achado do `dotnet list` que o osv conhece. Devolve (com versao, conhecidos).

    Com mais de um aviso no mesmo pacote do mesmo projeto, `atualizarPara` e a maior das versoes que corrigem:
    um comando so resolve todos.
    """
    conhecidos = []
    for a in achados:
        d = a.dados
        avisos = tabela.get(((d.get("pacote") or "").lower(), d.get("versao") or ""))
        if avisos is None or d.get("aviso") not in avisos:
            continue
        d["corrige"] = avisos[d["aviso"]]
        conhecidos.append(a)
    maior: dict = {}
    for a in conhecidos:
        d = a.dados
        chave = (d.get("projeto"), d["pacote"].lower(), d["versao"])
        if d["corrige"] and (chave not in maior or ordem(d["corrige"]) > ordem(maior[chave])):
            maior[chave] = d["corrige"]
    for a in conhecidos:
        d = a.dados
        d["atualizarPara"] = maior.get((d.get("projeto"), d["pacote"].lower(), d["versao"]), "")
        a.detalhe = texto(d)
    return sum(1 for a in conhecidos if a.dados["corrige"]), len(conhecidos)


def so_no_osv(achados: list[Achado], dados: dict) -> list[str]:
    """Avisos de NuGet que o osv viu no SBOM e o `dotnet list` nao listou, como "Pacote versao (aviso)".

    Um aviso conta como listado se o `dotnet list` o trouxe pelo identificador ou por um apelido dele.
    """
    listados = {((a.dados.get("pacote") or "").lower(), a.dados.get("versao"), a.dados.get("aviso")) for a in achados}
    fora: dict = {}
    for resultado in (dados or {}).get("results") or []:
        for pacote in resultado.get("packages") or []:
            info = pacote.get("package") or {}
            nome, versao = info.get("name") or "", info.get("version") or ""
            if (info.get("ecosystem") or "").lower() != "nuget":
                continue
            for aviso in pacote.get("vulnerabilities") or []:
                nomes = [i for i in [aviso.get("id"), *(aviso.get("aliases") or [])] if i]
                if nomes and not any((nome.lower(), versao, i) in listados for i in nomes):
                    fora[(nome.lower(), ordem(versao), nomes[0])] = f"{nome} {versao} ({nomes[0]})"
    return [fora[k] for k in sorted(fora)]


# --------------------------------------------------------------------------- a consulta
def consultar(pasta_do_sbom: Path, timeout: int = 600) -> tuple[dict | None, str]:
    """Roda o osv-scanner sobre o SBOM da corrida. Devolve (JSON, "") ou (None, motivo)."""
    ok, motivo = docker_disponivel()
    if not ok:
        return None, f"o Docker não está disponível ({motivo})"
    s = rodar_container(IMG_OSV, ["--format", "json", "--sbom", f"/alvo/{SBOM}"], pasta_do_sbom, timeout=timeout)
    if s.expirou:
        return None, "o osv-scanner passou do tempo"
    dados = ler_json(s.out)
    # a mesma prova de leitura da etapa `dependencias`: JSON com `results` e a linha "Scanned ... and found N packages"
    if not isinstance(dados, dict) or not isinstance(dados.get("results"), list) or not re.search(
            r"Scanned .+ and found \d+ packages?", s.err or ""):
        linhas = [l.strip() for l in (s.err or "").splitlines() if l.strip()]
        return None, f"o osv-scanner não leu o SBOM (rc={s.codigo}). {linhas[-1] if linhas else ''}".strip()[:300]
    return dados, ""


def aplicar(resultados: list[Resultado], saida: Path, perfil: dict) -> str:
    """Enriquece os achados do `dotnet list` da corrida. Devolve a observacao (tambem posta na etapa), ou "".

    Nunca muda estado, severidade nem quantidade de achados: so `dados`, `detalhe` e a observacao da etapa.
    """
    etapa = next((r for r in resultados if r.ferramenta == FERRAMENTA), None)
    achados = [a for a in (etapa.achados if etapa else []) if a.dados.get("pacote")]
    if not achados:
        return ""
    if not (saida / SBOM).exists():
        obs = "Versão que corrige: não consultada, porque a etapa sbom não rodou nesta corrida."
    else:
        dados, motivo = consultar(saida, perfil.get("timeouts", {}).get("dependencias", 600))
        if dados is None:
            obs = f"Versão que corrige: não consultada, porque {motivo}."
        else:
            com_versao, _ = marcar(achados, tabela_do_osv(dados))
            obs = (f"Versão que corrige: consultada no OSV a partir do SBOM; {com_versao} de {len(achados)} "
                   "achado(s) com versão corrigida.")
            fora = so_no_osv(achados, dados)
            if fora:
                obs += (f" O OSV tem {len(fora)} aviso(s) que o dotnet list não listou: {', '.join(fora[:8])}"
                        + (f" e mais {len(fora) - 8}" if len(fora) > 8 else "") + ".")
    etapa.mensagem = f"{etapa.mensagem.rstrip('. ')}. {obs}" if etapa.mensagem else obs
    return obs
