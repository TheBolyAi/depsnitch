"""A versao que corrige cada pacote vulneravel, e o comando para atualizar (AB#10921, ADR-0032).

O `dotnet list package --vulnerable` diz o pacote, a versao em uso e o aviso, mas nao a versao que corrige.
Quem sabe e a base do OSV. O depsnitch ja gera o SBOM da solution; aqui o osv-scanner le esse SBOM e, de cada
aviso, sai a versao que corrige.

O que o `dotnet list` ja listou, o osv so enriquece. O aviso que o osv ve e o `dotnet list` nao listou vira
achado da mesma etapa, marcado como vindo do OSV (AB#10922, ADR-0033). Nenhum gate le achado de dependencia.

As funcoes de cima sao puras (sem Docker, sem rede); `aplicar` e a unica que roda ferramenta.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import bases, ferramentas
from .nucleo import Achado, Estado, Resultado, docker_disponivel, ler_json, rodar, rodar_container

IMG_OSV = ferramentas.IMG_OSV                      # a mesma da etapa `dependencias`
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


def do_arquivo_de_dependencia(pacote: dict) -> dict[str, dict]:
    """Para um pacote do JSON do osv-scanner (lido de um arquivo de dependencia), os dados de correcao de cada aviso.

    Devolve {identificador do aviso: dados}. `corrige` e a versao que corrige aquele aviso para quem esta na versao
    em uso ("" se o aviso nao publicou); `atualizarPara` e a maior entre todos os avisos do pacote, a que resolve
    todos de uma vez. A comparacao de versoes e a mesma do NuGet: numeros, e a pre-release antes da final.
    """
    info = pacote.get("package") or {}
    nome, versao, eco = info.get("name") or "", info.get("version") or "", info.get("ecosystem") or ""
    if not nome or not versao or not eco:
        return {}
    por_aviso = {a.get("id"): versao_que_corrige(a, nome, versao, eco) for a in pacote.get("vulnerabilities") or [] if a.get("id")}
    corrigidas = [c for c in por_aviso.values() if c]
    maior = max(corrigidas, key=ordem) if corrigidas else ""
    return {ident: {"pacote": nome, "versao": versao, "corrige": c, "atualizarPara": maior if c else "", "fonte": "osv",
                    "ecossistema": eco} for ident, c in por_aviso.items()}


# --------------------------------------------------------------------------- o achado
def de_outro_ecossistema(dados: dict) -> bool:
    """O pacote nao e do NuGet? (npm, por exemplo: lido de um arquivo de dependencia pelo osv-scanner.)"""
    eco = str(dados.get("ecossistema") or "")
    return bool(eco) and eco.lower() != "nuget"


def comando(dados: dict) -> str:
    """O comando que leva o pacote para a versao corrigida. "" com versoes centralizadas ou sem versao.

    So para NuGet. Em outro ecossistema o pacote quase sempre veio junto com outro, e um comando pronto o
    transformaria em dependencia direta sem ninguem ter decidido isso: o relatorio explica o caminho em texto.
    """
    versao = dados.get("atualizarPara")
    if not versao or dados.get("central") or de_outro_ecossistema(dados):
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
    if de_outro_ecossistema(dados):
        usa = f"Em uso: {dados['versao']} (pacote do {dados['ecossistema']}, lido do arquivo de dependência)."
        if not dados["corrige"]:
            return usa + " O aviso não publicou versão que corrige."
        alvo = dados.get("atualizarPara") or dados["corrige"]
        frase = usa + f" Corrige na {dados['corrige']}."
        if alvo != dados["corrige"]:
            frase += f" Outro aviso do mesmo pacote pede a {alvo}."
        return frase + (f" Atualizar para a {alvo}: se o pacote está declarado no projeto, troque lá; se veio junto com outro, "
                        "atualize o pacote que o trouxe.")
    if dados.get("fonte") == "osv":
        usa = f"Em uso: {dados['versao']} (aviso do OSV, lido do SBOM; o dotnet list não listou)."
    else:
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


def maior_que_corrige(tabela: dict, pacote: str, versao: str) -> str:
    """A maior versao que corrige entre TODOS os avisos que o osv conhece para este pacote nesta versao.

    E a versao do comando: um comando so resolve todos, inclusive o aviso que o `dotnet list` nao listou.
    """
    corrigidas = [c for c in tabela.get((pacote.lower(), versao), {}).values() if c]
    return max(corrigidas, key=ordem) if corrigidas else ""


def marcar(achados: list[Achado], tabela: dict) -> tuple[int, int]:
    """Poe a versao que corrige em cada achado do `dotnet list` que o osv conhece. Devolve (com versao, conhecidos).

    `corrige` e a versao que corrige o aviso do achado; `atualizarPara` e a do comando (ver `maior_que_corrige`).
    """
    conhecidos = []
    for a in achados:
        d = a.dados
        avisos = tabela.get(((d.get("pacote") or "").lower(), d.get("versao") or ""))
        if avisos is None or d.get("aviso") not in avisos:
            continue
        d["corrige"] = avisos[d["aviso"]]
        d["atualizarPara"] = maior_que_corrige(tabela, d["pacote"], d["versao"]) if d["corrige"] else ""
        a.detalhe = texto(d)
        conhecidos.append(a)
    return sum(1 for a in conhecidos if a.dados["corrige"]), len(conhecidos)


def so_no_osv(achados: list[Achado], dados: dict) -> list[Achado]:
    """Um achado para cada aviso de NuGet que o osv viu no SBOM e o `dotnet list` nao listou (ADR-0033).

    Um aviso conta como listado se o `dotnet list` o trouxe pelo identificador ou por um apelido dele: esse nao
    e duplicado. O SBOM nao diz qual projeto usa o pacote nem se a referencia e direta; o achado nao inventa.
    """
    listados = {((a.dados.get("pacote") or "").lower(), a.dados.get("versao"), a.dados.get("aviso")) for a in achados}
    tabela = tabela_do_osv(dados)
    novos: dict = {}
    for resultado in (dados or {}).get("results") or []:
        for pacote in resultado.get("packages") or []:
            info = pacote.get("package") or {}
            nome, versao = info.get("name") or "", info.get("version") or ""
            if (info.get("ecosystem") or "").lower() != "nuget" or not nome:
                continue
            for aviso in pacote.get("vulnerabilities") or []:
                nomes = [i for i in [aviso.get("id"), *(aviso.get("aliases") or [])] if i]
                if not nomes or any((nome.lower(), versao, i) in listados for i in nomes):
                    continue
                corrige = versao_que_corrige(aviso, nome, versao)
                d = {"pacote": nome, "versao": versao, "aviso": nomes[0], "fonte": "osv", "corrige": corrige,
                     "atualizarPara": maior_que_corrige(tabela, nome, versao) if corrige else ""}
                frase = texto(d)
                d["resumo"] = (aviso.get("summary") or "").strip()[:300]      # o que o aviso diz, nas palavras dele
                novos[(nome.lower(), ordem(versao), nomes[0])] = Achado(
                    "osv-scanner", "dependencias", ferramentas._sev_osv(aviso), f"{nome} {versao} — {nomes[0]}",
                    regra=nomes[0], detalhe=f"{frase} {d['resumo']}".strip(), dados=d)
    return [novos[k] for k in sorted(novos)]


# --------------------------------------------------------------------------- a consulta
def _ler(s) -> tuple[dict | None, str]:
    """A resposta do osv-scanner, com a mesma prova de leitura da etapa `dependencias`: JSON com `results` e a
    linha "Scanned ... and found N packages"."""
    if s.expirou:
        return None, "o osv-scanner passou do tempo"
    dados = ler_json(s.out)
    if not isinstance(dados, dict) or not isinstance(dados.get("results"), list) or not re.search(
            r"Scanned .+ and found \d+ packages?", s.err or ""):
        linhas = [l.strip() for l in (s.err or "").splitlines() if l.strip()]
        return None, f"o osv-scanner não leu o SBOM (rc={s.codigo}). {linhas[-1] if linhas else ''}".strip()[:300]
    return dados, ""


def consultar(pasta_do_sbom: Path, timeout: int = 600) -> tuple[dict | None, str, str]:
    """Roda o osv-scanner sobre o SBOM da corrida. Devolve (JSON, "", de onde veio) ou (None, motivo, "").

    Com a base local fresca, roda SEM rede (ADR-0037). Base velha, ausente ou que nao funcionou: consulta pela
    rede, como sempre, e o "de onde veio" diz isso e manda rodar `depsnitch atualizar`. Aviso nenhum some por causa
    da base: na duvida, a rede.
    """
    ok, motivo = docker_disponivel()
    if not ok:
        return None, f"o Docker não está disponível ({motivo})", ""
    base = bases.estado()
    porque = bases.descricao(base)
    if base.fresca():
        s = rodar(bases.comando_sem_rede(bases.pasta(), pasta_do_sbom, SBOM), timeout=timeout)
        dados, falha = _ler(s)
        if dados is not None and set(bases.ECOSSISTEMAS) <= set(bases.carregou(s.err)):
            return dados, "", f"sem rede, {porque}"
        porque = f"a base local não funcionou ({falha or 'o osv-scanner não disse que a carregou'})"
    s = rodar_container(IMG_OSV, ["--format", "json", "--sbom", f"/alvo/{SBOM}"], pasta_do_sbom, timeout=timeout)
    dados, falha = _ler(s)
    if dados is None:
        return None, falha, ""
    return dados, "", f"pela rede, porque {porque}: rode `depsnitch atualizar`"


def aplicar(resultados: list[Resultado], saida: Path, perfil: dict) -> str:
    """Confere no OSV os pacotes da corrida. Devolve a observacao (tambem posta na etapa), ou "".

    O achado do `dotnet list` so ganha `dados` e `detalhe`: titulo, severidade e regra nao mudam. O aviso que so
    o osv ve entra como achado novo, no fim da lista da mesma etapa. So vale para etapa que executou.
    """
    etapa = next((r for r in resultados if r.ferramenta == FERRAMENTA), None)
    if etapa is None or etapa.estado is not Estado.OK:
        return ""
    achados = [a for a in etapa.achados if a.dados.get("pacote")]
    if not (saida / SBOM).exists():
        if not achados:
            return ""
        obs = "Versão que corrige: não consultada, porque a etapa sbom não rodou nesta corrida."
    else:
        dados, motivo, origem = consultar(saida, perfil.get("timeouts", {}).get("dependencias", 600))
        if dados is None:
            obs = f"Conferência no OSV: não foi feita, porque {motivo}."
        else:
            com_versao, _ = marcar(achados, tabela_do_osv(dados))
            novos = so_no_osv(achados, dados)
            etapa.achados.extend(novos)
            if not achados and not novos:
                return ""
            obs = (f"Conferência no OSV, a partir do SBOM ({origem}): {com_versao} de {len(achados)} achado(s) "
                   "do dotnet list com versão que corrige.")
            if novos:
                obs += f" {len(novos)} aviso(s) que o dotnet list não listou entraram como achado, com a regra do aviso."
    etapa.mensagem = f"{etapa.mensagem.rstrip('. ')}. {obs}" if etapa.mensagem else obs
    return obs
