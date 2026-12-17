"""Relatorio em painel: veredito no topo, visao geral em graficos e achados agrupados por regra.

Por que e assim: o relatorio plano anterior passava de 2.800 linhas numa pagina so, numa corrida real
("quilometrico", 12/11/2026). Aqui o veredito vem primeiro, a visao geral resume em graficos, e os
achados ficam em abas por categoria, AGRUPADOS POR REGRA e recolhidos.

Referencias de desenho (o que foi aproveitado de cada uma):
- SonarQube, project overview: o portao no topo e uma secao por condicao que falhou;
- Mend e Semgrep: filtros em cima, depois visao geral, depois achados;
- ZAP Modern: contagem por alerta e por instancia, e o que passou tambem aparece;
- Allure: pagina de abertura com graficos de estado.

Continua AUTOCONTIDO: nenhum CSS, fonte, imagem ou script externo. Os graficos sao HTML e CSS
gerados aqui; o JavaScript embutido so acrescenta abas, busca, filtro e tema. Sem JavaScript
(pre-visualizacao de e-mail e do Teams) a pagina mostra tudo empilhado, com os grupos recolhidos.
Os links (regra, advisory, arquivo no GitLab) sao so `href`: nada e carregado deles.

Visual: tokens do tema do Portal da Arquitetura (ADR-0009, `07-anexos/tokens-backstage.md`).
"""
from __future__ import annotations

import base64
import gzip

import html
import re
from collections import Counter, OrderedDict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from .acentos import acentuar
from . import ajuda, alcance, cobertura, correcao, relatorio_arquitetura, relatorio_dependencias, relatorio_painel, relatorio_sbom, relatorio_testes
from .nucleo import Achado, Estado, Resultado, Severidade

SEVS = ("critica", "alta", "media", "baixa", "info")
ROTULO_SEV = {"critica": "crítica", "alta": "alta", "media": "média", "baixa": "baixa", "info": "info"}
ROTULO_ESTADO = {
    Estado.OK: ("executou", "ok"), Estado.FALHOU: ("falhou", "erro"), Estado.INDISPONIVEL: ("não rodou", "aviso"),
    Estado.TIMEOUT: ("estourou o tempo", "aviso"), Estado.PULADA: ("pulada", "neutro"),
}
ABAS = OrderedDict([
    ("segredos", "Segredos"), ("dependencias", "Dependências"), ("sast", "Código"),
    ("testes", "Build e testes"), ("sbom", "SBOM e licenças"), ("arquitetura", "Arquitetura"),
])


def _e(v) -> str:
    return html.escape(str(v), quote=True) if v is not None else ""


def _duracao(s: float) -> str:
    """Duracao legivel. Com segundos: arredondar para minuto escondia corrida curta atras de '0 min'."""
    return f"{s:.0f} s" if s < 60 else f"{int(s // 60)} min {int(s % 60):02d} s"


def _n(v: int) -> str:
    return f"{v:,}".replace(",", ".")


# --------------------------------------------------------------------------- links
def link_regra(regra: str) -> str:
    """Documentacao publica da regra, quando o identificador diz onde ela mora."""
    if re.fullmatch(r"CA\d{4}", regra):
        return f"https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/{regra.lower()}"
    if regra.startswith("GHSA-"):
        return f"https://github.com/advisories/{regra}"
    if regra.startswith("CVE-"):
        return f"https://nvd.nist.gov/vuln/detail/{regra}"
    if re.fullmatch(r"[A-Za-z]+-\d{4}-[\w-]+", regra):  # outros ids do OSV (PYSEC-, RUSTSEC-, GO-...)
        return f"https://osv.dev/vulnerability/{regra}"
    if regra.startswith("depsnitch."):          # regra do proprio depsnitch (ADR-0063): a mensagem do achado e a explicacao
        return ""
    if "." in regra and " " not in regra and "/" not in regra and len(regra) > 12:  # check_id do semgrep
        return f"https://semgrep.dev/r?q={regra}"
    return ""


def link_arquivo(repo: str, commit: str, arquivo: str, linha) -> str:
    """Arquivo no GitLab, no commit analisado. So para repositorio GitLab por https."""
    if not (repo.startswith("https://") and "gitlab" in (urlsplit(repo).hostname or "") and commit and arquivo):
        return ""
    if len(commit) < 40 or " " in arquivo:
        return ""
    base = re.sub(r"\.git$", "", repo.rstrip("/"))
    caminho = arquivo.replace("\\", "/").lstrip("/")
    return f"{base}/-/blob/{commit}/{caminho}" + (f"#L{linha}" if linha else "")


# --------------------------------------------------------------------------- pecas
def _chip(sev: str) -> str:
    return f"<span class='chip sev-{sev}'>{ROTULO_SEV[sev]}</span>"


def _barra_sev(cont: dict[str, int], total: int | None = None) -> str:
    """Barra empilhada por severidade. Cada segmento tem tooltip; a legenda fica fora."""
    total = total or sum(cont.values())
    if not total:
        return "<div class='barra vazia'></div>"
    segs = "".join(
        f"<span class='seg f-{s}' style='flex:{cont[s]} 1 0' data-dica='{ROTULO_SEV[s]}: {_n(cont[s])}' "
        f"title='{ROTULO_SEV[s]}: {_n(cont[s])}'></span>"
        for s in SEVS if cont.get(s)
    )
    return f"<div class='barra'>{segs}</div>"


def _cont_sev(achados) -> dict[str, int]:
    c = Counter(a.severidade.value for a in achados)
    return {s: c.get(s, 0) for s in SEVS}


def _pior(achados) -> str:
    return min((a.severidade for a in achados), key=lambda s: s.ordem).value if achados else "info"


DETALHES_A_VISTA = 2      # o cartao do gate fica no topo da pagina: detalhe demais empurra os numeros para longe


def _detalhes_do_gate(detalhes: list[str]) -> str:
    """Os detalhes de um gate. Os primeiros ficam a vista; o resto, recolhido, a um clique (visto num produto real:
    um G3 com 96 pontos ocupava tres telas antes do primeiro numero). Nada e cortado: sem JavaScript tambem abre."""
    if not detalhes:
        return ""
    vista = "".join(f"<li>{_e(acentuar(d))}</li>" for d in detalhes[:DETALHES_A_VISTA])
    resto = detalhes[DETALHES_A_VISTA:]
    if not resto:
        return f"<ul class='gate-det'>{vista}</ul>"
    dentro = "".join(f"<li>{_e(acentuar(d))}</li>" for d in resto)
    return (f"<ul class='gate-det'>{vista}</ul><details class='gate-mais'><summary>mais {_n(len(resto))} "
            f"detalhe{'s' if len(resto) != 1 else ''}</summary><ul class='gate-det'>{dentro}</ul></details>")


def _linha_da_comparacao(comparacao: dict | None) -> str:
    """Uma linha sob o veredito: com o que a corrida foi comparada e quantos achados a branch trouxe (AB#155)."""
    linha = (comparacao or {}).get("linhaDeBase") or {}
    conta = (comparacao or {}).get("contagem")
    if linha.get("origem") != "envelope":
        return ""
    if not conta:
        return f"<p class='ver-inc'>Comparação com a principal não feita: {_e(acentuar(linha.get('motivo', '')))}.</p>"
    soma = lambda d: sum((d or {}).values())    # noqa: E731
    graves = conta["novos"]["critica"] + conta["novos"]["alta"]
    texto = (f"Comparado com a principal (commit <code>{_e(linha.get('commit', '')[:12])}</code>): "
             f"<b>{_n(soma(conta['novos']))}</b> achado(s) novo(s) nesta branch"
             + (f", {_n(graves)} crítico(s) ou alto(s)" if graves else "")
             + f"; {_n(soma(conta['existentes']))} já existia(m); {_n(conta['corrigidos'] or 0)} corrigido(s). "
             "Os novos levam a marca <span class='selo-novo'>novo</span> nas abas.")
    if linha.get("estado") == "baseIncompleta":
        texto += f" Comparação incompleta: {_e(acentuar(linha.get('motivo', '')))}."
    return f"<p class='ver-comp'>{texto}</p>"


def _bloco_veredito(v, repo: str, ref: str, commit: str, comparacao: dict | None = None) -> str:
    if v is None:
        return _linha_da_comparacao(comparacao)
    cartoes = []
    for g in v.gates:
        cls = g.estado.replace(" ", "-")
        det = _detalhes_do_gate(g.detalhes)
        nome = {"G1": "G1 · build e testes", "G2": "G2 · segredos", "G4": "G4 · achados novos"}.get(g.nome, g.nome)
        cartoes.append(
            f"<div class='gate g-{cls}'><div class='gate-topo'><span class='gate-nome'>{_e(nome)}</span>"
            f"<span class='selo s-{cls}'>{_e(acentuar(g.estado))}</span></div>"
            f"<p class='gate-motivo'>{_e(acentuar(g.motivo))}</p>{det}</div>"
        )
    if not v.gates:
        cartoes.append("<div class='gate'><p class='gate-motivo'>Modo relatório: este perfil não declara "
                       "política de portão, então não há gates.</p></div>")
    inc = ""
    if v.incompletas:
        inc = ("<p class='ver-inc'>Etapas de aviso que não terminaram (não bloqueiam): "
               + _e(", ".join(v.incompletas)) + "</p>")
    return (
        f"<section class='veredito cod-{v.codigo}' data-modo='{_e(v.modo)}' data-codigo='{v.codigo}'>"
        f"<div class='ver-frase'><span class='ver-icone' aria-hidden='true'></span>"
        f"<div><div class='ver-titulo'>{_e(acentuar(v.frase))}</div>"
        f"<div class='ver-sub'>código de saída {v.codigo}</div></div></div>"
        f"<div class='gates'>{''.join(cartoes)}</div>{inc}{_linha_da_comparacao(comparacao)}</section>"
    )


def _grupos(achados: list[Achado]) -> list[tuple[str, list[Achado]]]:
    """Agrupa por regra (ou pelo titulo, quando a ferramenta nao da regra). Pior severidade primeiro."""
    g: dict[str, list[Achado]] = OrderedDict()
    for a in achados:
        g.setdefault(a.regra or a.titulo, []).append(a)
    return sorted(g.items(), key=lambda kv: (min(a.severidade.ordem for a in kv[1]), -len(kv[1]), kv[0]))


A_VISTA = 30      # ocorrencias de um grupo que vao como HTML; as outras vao compactadas e abrem com um clique


def pastas_de_teste(resultados: list[Resultado]) -> tuple[str, ...]:
    """As pastas dos projetos de teste da corrida, pelo que a etapa de testes rodou. Vazio sem a etapa."""
    pastas = set()
    for r in resultados:
        if r.categoria != "testes":
            continue
        for a in r.achados:
            p = (a.arquivo or "").replace("\\", "/").strip("/")
            if p.lower().endswith((".csproj", ".fsproj", ".vbproj")):
                p = p.rsplit("/", 1)[0] if "/" in p else ""
            if p:
                pastas.add(p + "/")
    return tuple(sorted(pastas))


def _em_teste(a: Achado, pastas: tuple[str, ...]) -> bool:
    return bool(pastas) and (a.arquivo or "").replace("\\", "/").lstrip("/").startswith(pastas)


def compactar(texto: str) -> str:
    """gzip + base64, para caber num atributo. `mtime=0`: o mesmo texto da sempre o mesmo resultado."""
    return base64.b64encode(gzip.compress(texto.encode("utf-8"), compresslevel=9, mtime=0)).decode("ascii")


def descompactar(dado: str) -> str:
    return gzip.decompress(base64.b64decode(dado)).decode("utf-8")


def _linha(a: Achado, repo: str, commit: str, mostra_titulo: bool, sev_grupo: str = "", em_teste: bool = False) -> str:
    url = link_arquivo(repo, commit, a.arquivo, a.linha)
    local = _e(a.local.replace("\\", "/"))
    onde = f"<a href='{_e(url)}' target='_blank' rel='noopener'>{local}</a>" if url and local else local
    txt = (_e(a.titulo) if mostra_titulo else "") + (
        _correcao_html(a) or (f"<div class='det'>{_e(a.detalhe)}</div>" if a.detalhe else ""))
    novo = a.dados.get("estadoDeBase") == "new"
    marca = (f" data-sev='{a.severidade.value}'" if a.severidade.value != sev_grupo else "") + (" data-t='1'" if em_teste else "") \
        + (" data-novo='1'" if novo else "")
    selo = "<span class='selo-novo' title='a branch trouxe este achado: ele não está na corrida da principal'>novo</span> " if novo else ""
    return f"<tr{marca}><td class='mono onde'>{selo}{onde or '—'}</td><td>{txt}</td></tr>"


def _correcao_html(a: Achado) -> str:
    """Pacote vulneravel com a versao que corrige (ADR-0032): em uso, corrige na, e o comando para copiar.

    Vazio quando o depsnitch nao consultou a versao: ai a linha sai como sempre saiu.
    """
    d = a.dados
    if "corrige" not in d:
        return ""
    if correcao.de_outro_ecossistema(d):
        return _correcao_de_outro_ecossistema(d)
    do_osv = d.get("fonte") == "osv"
    onde = "aviso do OSV, lido do SBOM" if do_osv else (
        f"referência {'direta' if d.get('direto') else 'transitiva'}" + (f" em {_e(d['projeto'])}" if d.get("projeto") else ""))
    cab = f"<b>{_e(d['pacote'])}</b> · em uso <b>{_e(d['versao'])}</b> · {onde}"
    if not d["corrige"]:
        return f"<div class='corr'><p>{cab}</p><p class='corr-sem'>O aviso não publicou versão que corrige. Abra o aviso e veja a alternativa indicada.</p></div>"
    alvo = d.get("atualizarPara") or d["corrige"]
    corrige = f"<p>Corrige na <b class='corr-v'>{_e(d['corrige'])}</b>" + (
        f" · outro aviso do mesmo pacote pede a <b class='corr-v'>{_e(alvo)}</b>: use esta" if alvo != d["corrige"] else "") + "</p>"
    cmd = d.get("comando") or correcao.comando(d)      # lido de um envelope, o comando ja vem pronto
    if d.get("central"):
        como = (f"<p>As versões deste repositório ficam em <code>{_e(d['central'])}</code>: "
                f"troque lá a versão de <code>{_e(d['pacote'])}</code> para <code>{_e(alvo)}</code>.</p>")
    else:
        como = (f"<p class='corr-cmd'><code>{_e(cmd)}</code>"
                f"<button class='copiar-cmd' type='button' data-copiar=\"{_e(cmd)}\" hidden>copiar</button></p>")
    if do_osv:
        nota = ("<p class='corr-nota'>O <code>dotnet list</code> não listou este aviso. O SBOM não diz qual projeto usa o pacote: "
                "ache com <code>dotnet list package --include-transitive</code> e troque o caminho no comando.</p>"
                + (f"<p class='corr-nota'>{_e(d['resumo'])}</p>" if d.get("resumo") else ""))
    elif d.get("direto"):
        nota = ""
    else:
        nota = ("<p class='corr-nota'>Este pacote vem por outro pacote. O comando passa a referenciá-lo direto, "
                "na versão corrigida; se preferir, atualize o pacote que o traz.</p>")
    return f"<div class='corr'><p>{cab}</p>{corrige}{como}{nota}</div>"


def _correcao_de_outro_ecossistema(d: dict) -> str:
    """O bloco de correcao de um pacote que nao e do NuGet (npm, por exemplo). Sem comando: ver `correcao.comando`."""
    cab = f"<b>{_e(d['pacote'])}</b> · em uso <b>{_e(d['versao'])}</b> · pacote do {_e(d['ecossistema'])}, lido do arquivo de dependência"
    resumo = f"<p class='corr-nota'>{_e(d['resumo'])}</p>" if d.get("resumo") else ""
    if not d["corrige"]:
        return (f"<div class='corr'><p>{cab}</p><p class='corr-sem'>O aviso não publicou versão que corrige. "
                f"Abra o aviso e veja a alternativa indicada.</p>{resumo}</div>")
    alvo = d.get("atualizarPara") or d["corrige"]
    corrige = f"<p>Corrige na <b class='corr-v'>{_e(d['corrige'])}</b>" + (
        f" · outro aviso do mesmo pacote pede a <b class='corr-v'>{_e(alvo)}</b>: use esta" if alvo != d["corrige"] else "") + "</p>"
    como = (f"<p class='corr-nota'>Se o pacote está declarado no projeto, troque lá a versão para <code>{_e(alvo)}</code>. "
            "Se ele veio junto com outro pacote (é o mais comum), atualize o pacote que o trouxe. Fixar a versão à força "
            "pode quebrar quem depende dele: em dúvida, leve o caso para a Arquitetura.</p>")
    return f"<div class='corr'><p>{cab}</p>{corrige}{como}{resumo}</div>"


def _rico(texto: str) -> str:
    """Texto do catalogo de ajuda para HTML: escapa tudo, e so entao poe `codigo` e **negrito**."""
    t = _e(texto)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)


def _ajuda_html(a: Achado) -> str:
    """O bloco "o que e, por que importa, como corrigir" de um grupo de achados. Vazio sem entrada no catalogo."""
    aj = ajuda.para(a.categoria, a.regra, a.ferramenta)
    if aj is None:
        return ""
    passos = "".join(f"<li>{_rico(p)}</li>" for p in aj.como)
    ler = (f"<p class='ajuda-ler'>Para ler mais, na documentação do depsnitch: {'; '.join(_rico(x) for x in aj.ler)}.</p>" if aj.ler else "")
    return (f"<div class='ajuda'><div class='ajuda-par'><p><b>O que é.</b> {_rico(aj.o_que)}</p>"
            f"<p><b>Por que importa.</b> {_rico(aj.por_que)}</p></div>"
            f"<div class='ajuda-como'><p><b>Como corrigir.</b></p><ol>{passos}</ol></div>{ler}</div>")


def _grupo_html(chave: str, itens: list[Achado], repo: str, commit: str, testes: tuple[str, ...] = ()) -> str:
    sev = _pior(itens)
    regra = itens[0].regra
    titulos = {a.titulo for a in itens}
    comum = Counter(a.titulo for a in itens).most_common(1)[0][0]
    titulo = comum if len(titulos) == 1 else f"{comum}  (+{len(titulos) - 1} variações da mensagem)"
    url = link_regra(regra)
    rot = f"<a class='regra' href='{_e(url)}' target='_blank' rel='noopener'>{_e(regra)}</a>" if url else (
        f"<span class='regra'>{_e(regra)}</span>" if regra else "")
    arquivos = len({a.arquivo for a in itens if a.arquivo})
    meta = f"{_n(len(itens))} ocorrência{'s' if len(itens) != 1 else ''}" + (
        f" em {_n(arquivos)} arquivo{'s' if arquivos != 1 else ''}" if arquivos else "")
    e_codigo = itens[0].categoria == "sast"
    em_teste = [e_codigo and _em_teste(a, testes) for a in itens]
    n_teste = sum(em_teste)
    if n_teste:
        meta += f" · {_n(n_teste)} em código de teste" if n_teste < len(itens) else " · todas em código de teste"
    n_novos = sum(1 for a in itens if a.dados.get("estadoDeBase") == "new")
    if n_novos:
        meta += f" · <b class='grp-novos'>{_n(n_novos)} nova{'s' if n_novos != 1 else ''} nesta branch</b>"
    seguranca = e_codigo and ajuda.de_seguranca(regra, itens[0].ferramenta)
    feitas = [_linha(a, repo, commit, len(titulos) > 1, sev, t)
              for a, t in sorted(zip(itens, em_teste), key=lambda par: (par[0].arquivo, par[0].linha or 0))]
    linhas, resto = "".join(feitas[:A_VISTA]), ""
    if len(feitas) > A_VISTA:
        # O grupo grande nao vai inteiro para a pagina: o que passa de A_VISTA vai compactado e entra na tabela ao clicar.
        outras = len(feitas) - A_VISTA
        resto = (f"<p class='grp-resto' data-z='{compactar(''.join(feitas[A_VISTA:]))}'>"
                 f"<button type='button' class='acao' data-resto='1' hidden>mostrar as outras {_n(outras)} ocorrências</button> "
                 f"<span class='grp-resto-nota'>Aparecem as {_n(A_VISTA)} primeiras de {_n(len(feitas))}. As outras abrem pelo botão "
                 f"(precisa de JavaScript) e estão todas no <code>envelope.json</code> da corrida.</span></p>")
    busca = _e(" ".join([regra, titulo] + sorted({a.arquivo for a in itens})).lower())
    selo = "<span class='grp-seg'>segurança</span>" if seguranca else ""
    extras = (" data-seg='1'" if seguranca else "") + (" data-so-teste='1'" if n_teste and n_teste == len(itens) else "")
    return (
        f"<details class='grp' data-sev='{sev}'{extras} data-q=\"{busca}\">"
        f"<summary>{_chip(sev)}{rot}{selo}<span class='grp-tit'>{_e(titulo)}</span>"
        f"<span class='grp-meta'>{meta}</span></summary>"
        f"<div class='grp-corpo'>{_ajuda_html(itens[0])}<table><thead><tr><th>onde</th><th>detalhe</th></tr></thead>"
        f"<tbody>{linhas}</tbody></table>{resto}</div></details>"
    )


def resumo_do_codigo(rs: list[Resultado], testes: tuple[str, ...]) -> str:
    """O cartao no topo da aba Codigo: quanto e seguranca, quanto e qualidade e estilo, quanto esta em teste.

    Num produto real, 60 achados de seguranca estavam no meio de 15 mil de estilo. O numero total engana; este
    cartao separa. Vazio quando nao ha achado.
    """
    achados = [a for r in rs for a in r.achados]
    if not achados:
        return ""
    seg = [a for a in achados if ajuda.de_seguranca(a.regra, a.ferramenta)]
    em_teste = sum(1 for a in achados if _em_teste(a, testes))
    por_regra = Counter(a.regra or a.titulo for a in achados)
    regras_seg = len({a.regra for a in seg})

    def tile(valor: str, rotulo: str, classe: str = "") -> str:
        return f"<div class='cod{' ' + classe if classe else ''}'><b>{valor}</b><span>{rotulo}</span></div>"

    tiles = (tile(_n(len(achados)), "achados de análise de código")
             + tile(_n(len(seg)), f"de segurança, em {_n(regras_seg)} regra{'s' if regras_seg != 1 else ''}", "cod-seg" if seg else "")
             + tile(_n(len(achados) - len(seg)), "de qualidade e estilo")
             + (tile(_n(em_teste), "em código de teste") if testes else ""))
    frase = ""
    maiores = por_regra.most_common(4)
    if len(por_regra) > 4 and len(achados) >= 100:
        parte = 100 * sum(n for _, n in maiores) / len(achados)
        frase = (f"<p class='cod-nota'>As 4 regras com mais ocorrências ({', '.join(_e(k) for k, _ in maiores)}) somam "
                 f"<b>{parte:.0f}%</b> do total. Comece pelo que é de segurança: use <b>só segurança</b>, abaixo.</p>")
    sem_teste = "" if testes else ("<p class='cod-nota'>Esta corrida não rodou a etapa de testes: não dá para dizer o que é código de teste.</p>")
    return ("<div class='cartao largo codx'><h3>O que há nesta aba</h3>"
            "<p class='cartao-sub'>O total junta coisas de peso muito diferente. Regra de segurança aponta risco de ataque; "
            "regra de qualidade e estilo aponta manutenção. Código de teste é o que está na pasta de um projeto de teste desta corrida.</p>"
            f"<div class='cod-tiles'>{tiles}</div>{frase}{sem_teste}</div>")



def _alcance_html(r: Resultado) -> str:
    """Quanto a ferramenta leu e, se leu menos do que devia, o que ficou de fora (ADR-0038). So para etapa que executou."""
    if r.estado is not Estado.OK:
        return ""
    quanto = alcance.frase(r.alcance)
    if not quanto:
        return ""
    faltou = alcance.lacunas(r.alcance)
    lista = ("<ul class='ferr-lac'>" + "".join(f"<li>{_e(t)}</li>" for t in faltou) + "</ul>") if faltou else ""
    marca = " <span class='selo e-aviso'>com lacuna</span>" if faltou else ""
    return f"<p class='ferr-alc'><b>Alcance:</b> {_e(quanto)}.{marca}</p>{lista}"


def _lacunas_html(resultados: list[Resultado]) -> str:
    """A faixa do que devia ter sido lido e nao foi: vem antes dos numeros, como a de leitura incompleta."""
    itens = [(r.ferramenta, t) for r in resultados if r.estado is Estado.OK for t in alcance.lacunas(r.alcance)]
    if not itens:
        return ""
    linhas = "".join(f"<li><b>{_e(ferramenta)}:</b> {_e(texto)}</li>" for ferramenta, texto in itens)
    return ("<div class='aviso'><b>Leitura com lacuna.</b> A etapa executou, mas leu menos do que devia:"
            f"<ul class='aviso-lac'>{linhas}</ul>"
            "Ausência de achado no que não foi lido <b>não</b> é ausência de problema.</div>")


def _limites_html(resultados: list[Resultado]) -> str:
    """O que cada ferramenta que executou nunca cobre, por desenho (ADR-0041). Recolhido: e igual em toda corrida.

    Vem antes dos numeros, com as faixas de leitura incompleta e de lacuna: as tres dizem o que nao foi olhado.
    Etapa que nao executou nao entra aqui; ela ja esta na faixa de leitura incompleta.
    """
    com_limite = [r for r in resultados if r.estado is Estado.OK and r.alcance and r.alcance.nao_cobre]
    if not com_limite:
        return ""
    linhas = "".join(
        f"<li><b>{_e(r.ferramenta)}</b> <span class='limites-cat'>{_e(ABAS.get(r.categoria, r.categoria))}</span>"
        f"<ul>{''.join(f'<li>{_e(t)}</li>' for t in r.alcance.nao_cobre)}</ul></li>" for r in com_limite)
    total = sum(len(r.alcance.nao_cobre) for r in com_limite)
    return (f"<details class='limites'><summary>O que as ferramentas desta corrida nunca cobrem ({total})</summary>"
            "<p>Limites de desenho de cada ferramenta: valem em toda corrida, mesmo quando ela executa e lê tudo. "
            "Nenhum achado nestes pontos <b>não</b> quer dizer que não há problema: quer dizer que ninguém olhou.</p>"
            f"<ul class='limites-lista'>{linhas}</ul></details>")


def _secao_ferramenta(r: Resultado, repo: str, commit: str, testes: tuple[str, ...] = ()) -> str:
    rot, cls = ROTULO_ESTADO[r.estado]
    cont = _cont_sev(r.achados)
    grupos = _grupos(r.achados)
    # "nenhum achado" so vale para quem leu: ferramenta que falhou ou nao rodou nao sabe se ha achado
    leu = r.estado is Estado.OK
    resumo = " · ".join(f"{_n(cont[s])} {ROTULO_SEV[s]}" for s in SEVS if cont[s]) or ("nenhum achado" if leu else "sem leitura")
    corpo = "".join(_grupo_html(k, v, repo, commit, testes) for k, v in grupos) or (
        "<p class='vazio'>Nenhum achado.</p>" if leu else
        "<p class='vazio'>Esta ferramenta não leu o código nesta corrida: não dá para dizer se há achado. O motivo está acima.</p>")
    return (
        f"<section class='ferr' data-ferr='{_e(r.ferramenta)}' data-cat='{_e(r.categoria)}'>"
        f"<header class='ferr-cab'><h3>{_e(r.ferramenta)}</h3><span class='selo e-{cls}'>{rot}</span>"
        f"<span class='ferr-res'>{_e(resumo)} · {len(grupos)} grupo{'s' if len(grupos) != 1 else ''} · {_duracao(r.duracao_s)}</span></header>"
        + (f"<p class='ferr-obs'>{_e(r.mensagem)}</p>" if r.mensagem else "")
        + _alcance_html(r)
        + _barra_sev(cont) + f"<div class='grupos'>{corpo}</div></section>"
    )


def _ranking(titulo: str, itens: list[tuple[str, int, str, str]], sub: str) -> str:
    """Barras horizontais: (rotulo, valor, severidade, url)."""
    if not itens:
        return ""
    maior = max(v for _, v, _, _ in itens)
    linhas = []
    for rot, val, sev, url in itens:
        nome = f"<a href='{_e(url)}' target='_blank' rel='noopener'>{_e(rot)}</a>" if url else _e(rot)
        linhas.append(
            f"<div class='rk'><div class='rk-rot mono' title='{_e(rot)}'>{nome}</div>"
            f"<div class='rk-trilho'><span class='rk-barra f-{sev}' style='width:{max(val / maior * 100, 1.2):.1f}%' "
            f"data-dica='{_e(rot)}: {_n(val)} ({ROTULO_SEV[sev]})'></span></div><div class='rk-val'>{_n(val)}</div></div>"
        )
    return f"<div class='cartao'><h3>{_e(titulo)}</h3><p class='cartao-sub'>{_e(sub)}</p>{''.join(linhas)}</div>"


def _visao_geral(resultados: list[Resultado], repo: str, commit: str) -> str:
    todos = [a for r in resultados for a in r.achados]
    cont = _cont_sev(todos)
    tiles = "".join(
        f"<button class='tile t-{s}' data-ir-sev='{s}' type='button'><span class='tile-n'>{_n(cont[s])}</span>"
        f"<span class='tile-r'><i class='pt f-{s}'></i>{ROTULO_SEV[s]}</span></button>" for s in SEVS
    )
    legenda = "".join(f"<span><i class='pt f-{s}'></i>{ROTULO_SEV[s]}</span>" for s in SEVS)

    # etapas: estado, composicao por severidade, tempo
    maior_t = max((r.duracao_s for r in resultados), default=1) or 1
    linhas = []
    for r in resultados:
        rot, cls = ROTULO_ESTADO[r.estado]
        linhas.append(
            f"<tr><td><a href='#aba-{_e(r.categoria)}' data-aba='{_e(r.categoria)}'><b>{_e(r.ferramenta)}</b></a>"
            f"<div class='det'>{_e(ABAS.get(r.categoria, r.categoria))}</div></td>"
            f"<td><span class='selo e-{cls}'>{rot}</span></td>"
            f"<td class='num'>{_n(len(r.achados))}</td><td class='col-barra'>{_barra_sev(_cont_sev(r.achados))}</td>"
            f"<td class='col-tempo'><div class='rk-trilho'><span class='rk-barra f-tempo' "
            f"style='width:{max(r.duracao_s / maior_t * 100, 1.2):.1f}%' data-dica='{_e(r.ferramenta)}: {_duracao(r.duracao_s)}'></span></div></td>"
            f"<td class='num'>{_duracao(r.duracao_s)}</td></tr>"
        )
    etapas = (
        "<div class='cartao largo'><h3>Etapas</h3><p class='cartao-sub'>Estado de cada ferramenta, composição dos "
        "achados por severidade e tempo gasto. Barra vazia com \"executou\" só é limpeza se a ferramenta provou que leu.</p>"
        f"<div class='legenda'>{legenda}</div><div class='rolavel'><table class='etapas'><thead><tr><th>ferramenta</th><th>estado</th>"
        "<th class='num'>achados</th><th>composição</th><th>tempo</th><th class='num'></th></tr></thead>"
        f"<tbody>{''.join(linhas)}</tbody></table></div></div>"
    )

    # rankings: regras e arquivos com mais achados (so analise de codigo e segredo: e onde ha arquivo)
    com_regra = [a for a in todos if a.regra and a.categoria in ("sast", "segredos")]
    por_regra = Counter(a.regra for a in com_regra)
    sev_regra = {k: _pior([a for a in com_regra if a.regra == k]) for k in por_regra}
    top_regras = [(k, v, sev_regra[k], link_regra(k)) for k, v in por_regra.most_common(10)]
    com_arq = [a for a in todos if a.arquivo and a.categoria in ("sast", "segredos")]
    por_arq = Counter(a.arquivo.replace("\\", "/") for a in com_arq)
    top_arq = []
    for k, v in por_arq.most_common(10):
        itens = [a for a in com_arq if a.arquivo.replace("\\", "/") == k]
        top_arq.append((k, v, _pior(itens), link_arquivo(repo, commit, k, None)))
    graves = [a for a in todos if a.severidade in (Severidade.CRITICA, Severidade.ALTA)]
    por_ferr = Counter((a.ferramenta, a.categoria) for a in graves)
    primeiro = "".join(
        f"<li><a href='#aba-{_e(cat)}' data-aba='{_e(cat)}'><b>{_n(n)}</b> crítica(s) ou alta(s) em <b>{_e(f)}</b></a></li>"
        for (f, cat), n in por_ferr.most_common()
    ) or "<li>Nenhum achado crítico ou alto.</li>"
    olhar = f"<div class='cartao'><h3>O que olhar primeiro</h3><p class='cartao-sub'>Achados críticos e altos, por ferramenta.</p><ul class='lista'>{primeiro}</ul></div>"

    return (
        f"<div class='tiles'>{tiles}</div>"
        f"<div class='cartao largo'><h3>Achados por severidade</h3><p class='cartao-sub'>{_n(len(todos))} achados em "
        f"{len(resultados)} ferramentas. Clique numa severidade acima para filtrar as abas.</p>"
        f"{_barra_sev(cont)}<div class='legenda'>{legenda}</div></div>"
        f"<div class='grade'>{olhar}{_ranking('Regras com mais ocorrências', top_regras, 'Análise de código e segredos. A cor é a severidade da regra.')}"
        f"{_ranking('Arquivos com mais achados', top_arq, 'Onde o trabalho se concentra. O link abre o arquivo no commit analisado.')}</div>"
        f"{etapas}"
    )


def _bloco_proveniencia(itens: list[tuple[str, str]] | None) -> str:
    """Com o que a corrida rodou (REL-001). Sem itens, nao aparece: a ausencia nao pode parecer "tudo certo"."""
    if not itens:
        return ""
    linhas = "".join(f"<tr><th scope='row'>{_e(nome)}</th><td><code>{_e(valor)}</code></td></tr>" for nome, valor in itens)
    return ("<section class='proveniencia' id='proveniencia'><h2>Com o que esta corrida rodou</h2>"
            "<p class='nota'>Duas corridas do mesmo commit só são comparáveis se estas versões forem as mesmas. "
            "Nas imagens, a tag é o que foi pedido e o <code>sha256</code> é o que rodou.</p>"
            f"<table class='prov'><tbody>{linhas}</tbody></table></section>")


def gerar(perfil_nome: str, ref: str, commit: str, resultados: list[Resultado], destino: Path,
          duracao_total_s: float, veredito=None, repo: str = "",
          proveniencia: list[tuple[str, str]] | None = None, arquitetura: dict | None = None,
          testes: dict | None = None, sbom: dict | None = None, notas: list[dict] | None = None,
          comparacao: dict | None = None) -> Path:
    """`testes` e o resumo dos testes da corrida (`relatorio_testes.resumo_do_junit`), se houver; `sbom`, o do
    inventario (`relatorio_sbom.resumo_do_sbom`); `notas`, as do painel ja calculadas (`relatorio_painel.do_envelope`)."""
    por_cat: dict[str, list[Resultado]] = OrderedDict()
    for r in resultados:
        por_cat.setdefault(r.categoria, []).append(r)
    testes_da_corrida = pastas_de_teste(resultados)
    tem_dependencia = any(a.categoria == "dependencias" for r in resultados for a in r.achados)
    abas = [("geral", "Visão geral", None)] + [(c, ABAS.get(c, c), rs) for c, rs in por_cat.items()]

    nav, paineis = [], []
    for cid, rotulo, rs in abas:
        if rs is None:
            # o painel por assunto antes dos numeros: primeiro "como esta", depois "quanto tem"
            cont_txt, corpo = "", relatorio_painel.secao(resultados, arquitetura, testes, notas) + _visao_geral(resultados, repo, commit)
        else:
            n = sum(len(r.achados) for r in rs)
            pior = _pior([a for r in rs for a in r.achados]) if n else "info"
            falhou = any(r.estado is not Estado.OK for r in rs)
            cont_txt = f"<span class='conta c-{pior}{' c-falhou' if falhou else ''}'>{'!' if falhou and not n else _n(n)}</span>"
            corpo = _barra_de_ferramentas(cid, bool(testes_da_corrida)) + "".join(_secao_ferramenta(r, repo, commit, testes_da_corrida) for r in rs)
            if cid == "sast":
                corpo = resumo_do_codigo(rs, testes_da_corrida) + corpo    # o que e seguranca, antes da lista
            if cid == "dependencias":
                corpo = relatorio_dependencias.secao(rs) + corpo           # por pacote, antes da lista por aviso
            if cid == "arquitetura":
                corpo = relatorio_arquitetura.secao(arquitetura) + corpo   # os desenhos antes da lista de achados
            if cid == "testes":
                # os numeros antes da lista de achados; a cobertura, quando a corrida mediu, logo depois dos testes
                falharam = sum(p.get("falharam") or 0 for p in (testes or {}).get("projetos") or [])
                corpo = relatorio_testes.secao(testes) + cobertura.secao((testes or {}).get("cobertura"), falharam, arquitetura) + corpo
            if cid == "sbom":
                corpo = relatorio_sbom.secao(sbom) + corpo                 # o inventario antes da lista de achados
        nav.append(f"<a class='aba' href='#aba-{_e(cid)}' data-aba='{_e(cid)}'>{_e(rotulo)}{cont_txt}</a>")
        paineis.append(f"<section class='painel' id='aba-{_e(cid)}' data-painel='{_e(cid)}'><h2>{_e(rotulo)}</h2>{corpo}</section>")

    nao_rodou = [r for r in resultados if r.estado is not Estado.OK]
    aviso = ""
    if nao_rodou:
        itens = "; ".join(f"<b>{_e(r.ferramenta)}</b> ({_e(r.mensagem or r.estado.value)})" for r in nao_rodou)
        aviso = (f"<div class='aviso'><b>Leitura incompleta.</b> Nem toda ferramenta executou: {itens}. "
                 "Ausência de achado numa categoria que não rodou <b>não</b> é ausência de problema.</div>")
    aviso += _lacunas_html(resultados) + _limites_html(resultados)

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    url_commit = link_arquivo(repo, commit, ".", None).replace("/-/blob/", "/-/commit/").removesuffix("/.") if repo else ""
    commit_html = (f"<a href='{_e(url_commit)}' target='_blank' rel='noopener'>{_e(commit)}</a>" if url_commit else _e(commit))
    corpo = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>depsnitch · {_e(perfil_nome)} · {_e(commit[:8])}</title><style>{CSS}{relatorio_painel.CSS}{relatorio_arquitetura.CSS if arquitetura else ''}{relatorio_testes.CSS if testes else ''}{relatorio_sbom.CSS if sbom else ''}{relatorio_dependencias.CSS if tem_dependencia else ''}</style></head><body>
<header class="cab"><div class="cab-in">
<p class="sobre">depsnitch · verificação do processo</p>
<h1>{_e(perfil_nome)}</h1>
<p class="sub">ref <b>{_e(ref)}</b> · commit <code id="commit">{commit_html}</code>
<button class="copiar" type="button" data-copiar="{_e(commit)}" hidden>copiar</button></p>
<p class="sub mini">{_e(repo)} · gerado em {agora} · execução de {_duracao(duracao_total_s)}</p>
<button class="tema" type="button" hidden aria-label="alternar tema claro e escuro">tema</button>
</div></header>
<nav class="abas" aria-label="seções">{''.join(nav)}</nav>
<main>
{_bloco_veredito(veredito, repo, ref, commit, comparacao)}
{aviso}
{''.join(paineis)}
{_bloco_proveniencia(proveniencia)}
</main>
<footer>Relatório de diagnóstico: mostra tudo o que existe hoje, não só o que mudou. Só os gates bloqueiam o merge;
o resto é aviso. Segredo encontrado não se resolve removendo do código: a credencial precisa ser rotacionada.</footer>
<div id="dica" role="tooltip" hidden></div>
<script>{JS}{relatorio_arquitetura.JS if arquitetura else ''}{relatorio_sbom.JS if sbom else ''}{relatorio_dependencias.JS if tem_dependencia else ''}</script></body></html>"""
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(corpo, encoding="utf-8")
    return destino


_FERRAMENTAS_BARRA = (
    "<div class='ferr-barra' hidden><input type='search' class='busca' placeholder='filtrar por regra, mensagem ou arquivo' "
    "aria-label='filtrar achados'>"
    + "".join(f"<button type='button' class='fsev sev-{s}' data-fsev='{s}' aria-pressed='true'>{ROTULO_SEV[s]}</button>" for s in SEVS)
    + "<button type='button' class='acao' data-abrir='1'>expandir tudo</button>"
      "<button type='button' class='acao' data-abrir='0'>recolher tudo</button>"
      "<span class='ferr-cont' aria-live='polite'></span></div>"
)
_SO_DO_CODIGO = "<button type='button' class='acao alt' data-alt='so-seg' aria-pressed='false'>só segurança</button>"
_SEM_TESTE = "<button type='button' class='acao alt' data-alt='sem-teste' aria-pressed='false'>esconder código de teste</button>"


def _barra_de_ferramentas(cid: str, tem_teste: bool) -> str:
    """A barra de filtro da aba. Na aba Codigo ganha dois botoes: so seguranca, e esconder codigo de teste."""
    if cid != "sast":
        return _FERRAMENTAS_BARRA
    extras = _SO_DO_CODIGO + (_SEM_TESTE if tem_teste else "")
    return _FERRAMENTAS_BARRA.replace("<button type='button' class='acao' data-abrir='1'>", extras + "<button type='button' class='acao' data-abrir='1'>")

CSS = r"""
:root{--cab-fundo:#005B4B;--cab-texto:#fff;--marca:#00776c;
--fundo:#F8F8F8;--superficie:#fff;--texto:#161616;--texto-sutil:#5f5f5f;--borda:#E6E6E6;--primaria:#1F5493;
--ok:#12833a;--aviso:#b25e00;--erro:#c21628;--trilho:#eef0f2;
--chip-perigo-fundo:#ffe2e2;--chip-perigo-texto:#991919;--chip-aviso-fundo:#ffedd5;--chip-aviso-texto:#92310a;
--chip-ok-fundo:#dcfce7;--chip-ok-texto:#116932;--chip-info-fundo:#dbeafe;--chip-info-texto:#173da6;
--chip-neutro-fundo:#eceef1;--chip-neutro-texto:#4a5058;
--f-critica:#d03b3b;--f-alta:#ec835a;--f-media:#fab219;--f-baixa:#7c93b5;--f-info:#b9bec7;--f-tempo:#2a78d6;
--fonte:"Helvetica Neue",Helvetica,Roboto,Arial,sans-serif;--mono:ui-monospace,Menlo,Monaco,Consolas,monospace;
--r1:4px;--r2:8px;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-tema="claro"]){--fundo:#2b2b2b;--superficie:#383838;--texto:#f2f2f2;
--texto-sutil:#c4c4c4;--borda:#565656;--primaria:#9CC9FF;--ok:#71CF88;--aviso:#FFB84D;--erro:#F84C55;--trilho:#4a4a4a;
--chip-perigo-fundo:#300c0c;--chip-perigo-texto:#fca5a5;--chip-aviso-fundo:#302008;--chip-aviso-texto:#fdba74;
--chip-ok-fundo:#042713;--chip-ok-texto:#86efac;--chip-info-fundo:#132049;--chip-info-texto:#a3cfff;
--chip-neutro-fundo:#4a4a4a;--chip-neutro-texto:#dcdcdc;--f-baixa:#8fa6c8;--f-info:#8a8f98;--f-tempo:#3987e5;color-scheme:dark}}
:root[data-tema="escuro"]{--fundo:#2b2b2b;--superficie:#383838;--texto:#f2f2f2;
--texto-sutil:#c4c4c4;--borda:#565656;--primaria:#9CC9FF;--ok:#71CF88;--aviso:#FFB84D;--erro:#F84C55;--trilho:#4a4a4a;
--chip-perigo-fundo:#300c0c;--chip-perigo-texto:#fca5a5;--chip-aviso-fundo:#302008;--chip-aviso-texto:#fdba74;
--chip-ok-fundo:#042713;--chip-ok-texto:#86efac;--chip-info-fundo:#132049;--chip-info-texto:#a3cfff;
--chip-neutro-fundo:#4a4a4a;--chip-neutro-texto:#dcdcdc;--f-baixa:#8fa6c8;--f-info:#8a8f98;--f-tempo:#3987e5;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--fundo);color:var(--texto);font:15px/1.5 var(--fonte)}
a{color:var(--primaria)}.mono{font-family:var(--mono);font-size:.82rem}
.cab{color:var(--cab-texto);background:linear-gradient(120deg,#00352d 0%,#005b4b 48%,#00776c 100%);padding:28px 24px 22px}
.cab-in{max-width:1240px;margin:0 auto;position:relative}
.cab h1{font-size:1.9rem;font-weight:700;margin:0 0 6px;letter-spacing:-.01em}
.cab .sobre{margin:0 0 2px;font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;opacity:.85}
.cab .sub{margin:0 0 4px}.cab .mini{font-size:.82rem;opacity:.85}
.cab code{font-family:var(--mono);font-size:.85rem;background:rgba(255,255,255,.14);padding:2px 6px;border-radius:var(--r1);word-break:break-all}
.cab a{color:inherit}
.copiar,.tema{font:inherit;font-size:.75rem;color:inherit;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.35);
border-radius:var(--r1);padding:2px 8px;cursor:pointer;margin-left:6px}
.tema{position:absolute;right:0;top:0}.copiar:hover,.tema:hover{background:rgba(255,255,255,.26)}
.abas{position:sticky;top:0;z-index:5;display:flex;gap:2px;overflow-x:auto;background:var(--superficie);
border-bottom:1px solid var(--borda);padding:0 max(24px,calc((100% - 1240px)/2))}
.aba{display:flex;align-items:center;gap:8px;padding:12px 14px;text-decoration:none;color:var(--texto-sutil);
font-weight:600;font-size:.9rem;white-space:nowrap;border-bottom:3px solid transparent}
.aba:hover{color:var(--texto)}.aba.ativa{color:var(--texto);border-bottom-color:var(--marca)}
.conta{font-size:.72rem;font-weight:700;padding:1px 7px;border-radius:20px;background:var(--chip-neutro-fundo);color:var(--chip-neutro-texto)}
.conta.c-critica,.conta.c-alta{background:var(--chip-perigo-fundo);color:var(--chip-perigo-texto)}
.conta.c-media{background:var(--chip-aviso-fundo);color:var(--chip-aviso-texto)}
.conta.c-falhou{outline:2px solid var(--aviso)}
main{max-width:1240px;margin:0 auto;padding:20px 24px 40px}
h2{font-size:1.25rem;margin:26px 0 12px}h3{font-size:1rem;margin:0}
.veredito{border-radius:var(--r2);background:var(--superficie);border:1px solid var(--borda);border-left:8px solid var(--texto-sutil);
padding:18px 20px;margin-bottom:16px}
.veredito.cod-0{border-left-color:var(--ok)}.veredito.cod-1{border-left-color:var(--erro)}
.veredito.cod-4,.veredito.cod-2{border-left-color:var(--aviso)}
.ver-frase{display:flex;align-items:center;gap:14px;margin-bottom:14px}
.ver-icone{width:44px;height:44px;border-radius:50%;flex:none;display:grid;place-items:center;font-size:24px;font-weight:700;color:#fff;background:var(--texto-sutil)}
.cod-0 .ver-icone{background:var(--ok)}.cod-0 .ver-icone::before{content:"✓"}
.cod-1 .ver-icone{background:var(--erro)}.cod-1 .ver-icone::before{content:"✕"}
.cod-4 .ver-icone,.cod-2 .ver-icone{background:var(--aviso)}.cod-4 .ver-icone::before,.cod-2 .ver-icone::before{content:"!"}
.ver-titulo{font-size:1.45rem;font-weight:700;line-height:1.2}.ver-sub{color:var(--texto-sutil);font-size:.85rem}
.gates{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.gate{border:1px solid var(--borda);border-radius:var(--r2);padding:12px 14px;background:var(--fundo);min-width:0}
.gate-topo{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px}
.gate-nome{font-weight:700}.gate-motivo{margin:0;font-size:.92rem;overflow-wrap:anywhere}
.gate-det{margin:8px 0 0;padding-left:18px;font-size:.82rem;color:var(--texto-sutil);overflow-wrap:anywhere}
.gate-det li{margin:2px 0}.gate-mais{margin-top:6px;font-size:.82rem}.gate-mais summary{cursor:pointer;color:var(--primaria);font-weight:600}
.ver-inc{margin:12px 0 0;font-size:.85rem;color:var(--texto-sutil)}
.ver-comp{margin:12px 0 0;font-size:.88rem;color:var(--texto)}
.selo-novo{display:inline-block;padding:0 6px;border-radius:999px;font-size:.72rem;font-weight:700;color:var(--superficie);background:var(--aviso);vertical-align:1px}
.grp-novos{color:var(--aviso)}
.selo,.chip{display:inline-block;font-size:.7rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;
padding:2px 8px;border-radius:20px;white-space:nowrap;background:var(--chip-neutro-fundo);color:var(--chip-neutro-texto)}
.s-PASSOU,.e-ok{background:var(--chip-ok-fundo);color:var(--chip-ok-texto)}
.s-REPROVADO,.e-erro{background:var(--chip-perigo-fundo);color:var(--chip-perigo-texto)}
.s-NAO-EXECUTADO,.e-aviso{background:var(--chip-aviso-fundo);color:var(--chip-aviso-texto)}
.sev-critica{background:var(--chip-perigo-fundo);color:var(--chip-perigo-texto);box-shadow:inset 0 0 0 1.5px currentColor}
.sev-alta{background:var(--chip-perigo-fundo);color:var(--chip-perigo-texto)}
.sev-media{background:var(--chip-aviso-fundo);color:var(--chip-aviso-texto)}
.sev-baixa{background:var(--chip-info-fundo);color:var(--chip-info-texto)}
.aviso{border-left:4px solid var(--aviso);background:var(--chip-aviso-fundo);color:var(--chip-aviso-texto);padding:10px 14px;
border-radius:0 var(--r2) var(--r2) 0;margin:0 0 16px;font-size:.9rem}
.tiles{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin-bottom:16px}
.tile{font:inherit;color:inherit;text-align:left;background:var(--superficie);border:1px solid var(--borda);border-radius:var(--r2);
padding:12px 14px;cursor:pointer}
.tile:hover{border-color:var(--texto-sutil)}
.tile-n{display:block;font-size:1.8rem;font-weight:700;line-height:1.1}
.tile-r{font-size:.72rem;text-transform:uppercase;letter-spacing:.05em;color:var(--texto-sutil);display:flex;align-items:center;gap:6px}
.pt{display:inline-block;width:10px;height:10px;border-radius:3px}
.f-critica{background:var(--f-critica)}.f-alta{background:var(--f-alta)}.f-media{background:var(--f-media)}
.f-baixa{background:var(--f-baixa)}.f-info{background:var(--f-info)}.f-tempo{background:var(--f-tempo)}
.cartao{background:var(--superficie);border:1px solid var(--borda);border-radius:var(--r2);padding:18px 20px;min-width:0}
.cartao.largo{margin-bottom:16px}.cartao-sub{margin:2px 0 12px;font-size:.86rem;line-height:1.5;color:var(--texto-sutil)}
.grade{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:16px;margin-bottom:16px}
.barra{display:flex;gap:2px;height:14px;border-radius:4px;overflow:hidden;background:var(--trilho)}
.barra.vazia{height:14px}.seg{min-width:3px;border-radius:2px}.seg:first-child{border-radius:4px 2px 2px 4px}.seg:last-child{border-radius:2px 4px 4px 2px}
.seg:only-child{border-radius:4px}
.legenda{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.78rem;color:var(--texto-sutil);margin-top:8px}
.legenda span{display:flex;align-items:center;gap:6px}
.rk{display:grid;grid-template-columns:minmax(90px,38%) 1fr auto;gap:10px;align-items:center;padding:3px 0}
.rk-rot{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl;text-align:left}
.rk-trilho{height:10px;background:var(--trilho);border-radius:4px}
.rk-barra{display:block;height:10px;border-radius:0 4px 4px 0;min-width:3px}
.rk-val,.num{font-variant-numeric:tabular-nums;text-align:right;font-size:.85rem}
.lista{margin:0;padding-left:18px}.lista li{margin:4px 0}
.rolavel{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:.86rem}
th{text-align:left;font-size:.7rem;text-transform:uppercase;letter-spacing:.05em;color:var(--texto-sutil);font-weight:600;
padding:6px 8px;border-bottom:1px solid var(--borda)}
td{padding:8px 8px;border-bottom:1px solid var(--borda);vertical-align:top}tr:last-child td{border-bottom:none}
.etapas td{vertical-align:middle}.col-barra{width:28%;min-width:120px}.col-tempo{width:16%;min-width:80px}
.det{color:var(--texto-sutil);font-size:.8rem;word-break:break-word}
.corr{font-size:.84rem;line-height:1.5}.corr p{margin:0 0 4px}.corr-v{color:var(--ok,#1a7f37)}
.corr-cmd{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.corr code{font-size:.8rem;overflow-wrap:anywhere}
.corr-nota,.corr-sem{color:var(--texto-sutil);font-size:.8rem}
.copiar-cmd{font:inherit;font-size:.75rem;color:var(--texto);background:var(--superficie);border:1px solid var(--borda);border-radius:var(--r1);padding:1px 8px;cursor:pointer}
.js .copiar-cmd[hidden]{display:inline-block}
.ferr{background:var(--superficie);border:1px solid var(--borda);border-radius:var(--r2);padding:14px 16px;margin-bottom:12px}
.ferr-cab{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:8px}
.ferr-res{color:var(--texto-sutil);font-size:.82rem;margin-left:auto}
.ferr-obs{margin:0 0 8px;font-size:.84rem;color:var(--texto-sutil)}
.limites{margin:0 0 14px;border:1px solid var(--borda);border-radius:var(--r2,8px);background:var(--superficie);padding:8px 14px;font-size:.86rem}
.limites summary{cursor:pointer;font-weight:600}.limites p{margin:8px 0;color:var(--texto-sutil)}
.limites-lista{margin:0;padding-left:18px}.limites-lista>li{margin:6px 0}.limites-lista ul{margin:2px 0 0;padding-left:18px;color:var(--texto-sutil)}
.limites-cat{color:var(--texto-sutil);font-size:.8rem}
.ferr-alc{margin:0 0 8px;font-size:.84rem}.ferr-lac,.aviso-lac{margin:4px 0 8px;padding-left:20px;font-size:.84rem}
.grupos{margin-top:12px}
.grp{border:1px solid var(--borda);border-radius:var(--r1);margin-bottom:6px;background:var(--fundo)}
.grp>summary{display:flex;align-items:center;gap:10px;padding:8px 10px;cursor:pointer;list-style:none}
.grp>summary::-webkit-details-marker{display:none}
.grp>summary::before{content:"▸";color:var(--texto-sutil);flex:none;width:10px}
.grp[open]>summary::before{content:"▾"}
.grp[open]>summary{border-bottom:1px solid var(--borda)}
.regra{font-family:var(--mono);font-size:.8rem;font-weight:600;flex:none;max-width:38%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.grp-tit{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.88rem}
.grp[open] .grp-tit{white-space:normal}
.grp-meta{flex:none;color:var(--texto-sutil);font-size:.78rem;font-variant-numeric:tabular-nums}
.grp-corpo{padding:4px 10px 8px;max-height:600px;overflow:auto;background:var(--superficie)}
.onde{width:44%;word-break:break-all}
.ajuda{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:4px 28px;margin:8px 0 12px;padding:12px 16px;
border-left:4px solid var(--primaria);background:var(--fundo);border-radius:0 var(--r2) var(--r2) 0;font-size:.88rem;line-height:1.5}
.ajuda p{margin:0 0 6px}.ajuda ol{margin:0;padding-left:20px}.ajuda li{margin:0 0 4px}
.ajuda code{font-family:var(--mono);font-size:.82rem;background:var(--superficie);border:1px solid var(--borda);border-radius:3px;padding:0 4px;
overflow-wrap:anywhere}
.ajuda-ler{grid-column:1/-1;margin:6px 0 0!important;padding-top:8px;border-top:1px solid var(--borda);color:var(--texto-sutil);font-size:.82rem}
.vazio{color:var(--texto-sutil);font-style:italic}
.ferr-barra{position:sticky;top:46px;z-index:4;display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:var(--fundo);
padding:8px 0;margin-bottom:6px}
.busca{font:inherit;flex:1 1 260px;min-width:180px;padding:7px 10px;border:1px solid var(--borda);border-radius:var(--r1);
background:var(--superficie);color:var(--texto)}
.fsev,.acao{font:inherit;font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;border:1px solid transparent;
border-radius:20px;padding:4px 10px;cursor:pointer}
.fsev[aria-pressed="false"]{background:transparent;color:var(--texto-sutil);border-color:var(--borda);text-decoration:line-through;box-shadow:none}
.fsev.sev-info{background:var(--chip-neutro-fundo);color:var(--chip-neutro-texto)}
.acao{background:var(--superficie);color:var(--texto);border-color:var(--borda);text-transform:none;letter-spacing:0;font-weight:600}
.ferr-cont{font-size:.8rem;color:var(--texto-sutil);margin-left:auto}
.proveniencia{margin-top:32px;padding-top:16px;border-top:1px solid var(--borda)}
.proveniencia h2{font-size:1rem;margin:0 0 4px}
.proveniencia .nota{color:var(--texto-sutil);font-size:.85rem;margin:0 0 10px}
.prov{border-collapse:collapse;font-size:.85rem}
.prov th{text-align:left;font-weight:600;padding:3px 16px 3px 0;vertical-align:top;white-space:nowrap}
.prov td{padding:3px 0;overflow-wrap:anywhere}
footer{max-width:1240px;margin:0 auto;padding:16px 24px 40px;color:var(--texto-sutil);font-size:.8rem;border-top:1px solid var(--borda)}
#dica{position:fixed;z-index:20;pointer-events:none;background:#161616;color:#fff;font-size:.78rem;padding:4px 8px;border-radius:var(--r1);max-width:320px}
.js .painel{display:none}.js .painel.ativa{display:block}.js .painel>h2{display:none}
/* Com script, a aba ativa e marcada no endereco (#aba-...), e o navegador rola ate o elemento com esse id: a pagina
   abria com o cabecalho e o veredito fora da tela. A margem faz o destino da rolagem ser o topo da pagina. */
.js .painel{scroll-margin-top:100000px}
.js [hidden].ferr-barra,.js .copiar[hidden],.js .tema[hidden]{display:flex}.js .copiar[hidden],.js .tema[hidden]{display:inline-block}
.js main.sub .gates,.js main.sub .ver-inc,.js main.sub .ver-sub{display:none}
.js main.sub .veredito{padding:10px 16px}.js main.sub .ver-frase{margin:0}
.js main.sub .ver-icone{width:28px;height:28px;font-size:16px}.js main.sub .ver-titulo{font-size:1.05rem}
.oculto{display:none!important}
.grp-seg{display:inline-block;border-radius:999px;padding:1px 8px;font-size:.7rem;font-weight:700;white-space:nowrap;margin-right:6px;background:var(--chip-perigo-fundo);color:var(--chip-perigo-texto)}
.grp-resto{margin:8px 0 2px;font-size:.84rem;color:var(--texto-sutil)}.js .grp-resto [hidden][data-resto]{display:inline-block}
.acao.alt[aria-pressed='true']{border-color:var(--texto);font-weight:700;background:var(--fundo)}
.painel.sem-teste tr[data-t]{display:none}
.codx h3{margin:0 0 4px;font-size:1.05rem;font-weight:700}
.cod-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:12px 0 4px}
.cod-tiles .cod{background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);padding:12px 14px;min-width:0}
.cod-tiles .cod b{display:block;font-size:1.6rem;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
.cod-tiles .cod span{display:block;font-size:.8rem;color:var(--texto-sutil);margin-top:2px}
.cod-tiles .cod-seg{border-left:4px solid var(--erro)}.cod-nota{font-size:.86rem;color:var(--texto-sutil);margin:10px 0 0;max-width:92ch}
@media (max-width:760px){.ajuda{grid-template-columns:1fr}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.cab h1{font-size:1.5rem}main{padding:16px}
.abas{padding:0 12px}.ferr-res{margin-left:0;width:100%}.regra{max-width:100%}.grp>summary{flex-wrap:wrap}.tema{position:static;margin:8px 0 0}}
@media print{.abas,.ferr-barra,.copiar,.tema,#dica{display:none!important}.js .painel{display:block}.js .painel>h2{display:block}
.grp-corpo{max-height:none}body{background:#fff}}
"""

JS = r"""
(function(){
var d=document,raiz=d.documentElement;raiz.classList.add('js');
var abas=[].slice.call(d.querySelectorAll('.aba')),paineis=[].slice.call(d.querySelectorAll('.painel'));
// `resto`: o que vem depois da aba no endereco (#aba-arquitetura/explorar/...), lido pelo mapa (AB#67)
function ir(id,rolar,resto){
  if(!d.getElementById('aba-'+id)){id='geral';resto=''}
  abas.forEach(function(a){a.classList.toggle('ativa',a.dataset.aba===id)});
  d.querySelector('main').classList.toggle('sub',id!=='geral');
  paineis.forEach(function(p){p.classList.toggle('ativa',p.dataset.painel===id)});
  if(rolar)window.scrollTo({top:0});
  try{history.replaceState(null,'','#aba-'+id+(resto||''))}catch(e){}
}
d.addEventListener('click',function(ev){
  var a=ev.target.closest('[data-aba]');
  if(a){ev.preventDefault();ir(a.dataset.aba,!a.classList.contains('aba'));return}
  var t=ev.target.closest('[data-ir-sev]');
  if(t){filtroGlobal(t.dataset.irSev);return}
  var c=ev.target.closest('[data-copiar]');
  if(c&&navigator.clipboard){navigator.clipboard.writeText(c.dataset.copiar).then(function(){c.textContent='copiado';
    setTimeout(function(){c.textContent='copiar'},1500)});return}
  if(ev.target.closest('.tema')){var at=raiz.dataset.tema||(matchMedia('(prefers-color-scheme: dark)').matches?'escuro':'claro');
    raiz.dataset.tema=at==='escuro'?'claro':'escuro';return}
  var f=ev.target.closest('.fsev');
  if(f){f.setAttribute('aria-pressed',f.getAttribute('aria-pressed')==='true'?'false':'true');aplicar(f.closest('.painel'));return}
  var al=ev.target.closest('.alt');
  if(al){var pa=al.closest('.painel'),lig=al.getAttribute('aria-pressed')!=='true';al.setAttribute('aria-pressed',lig?'true':'false');
    pa.classList.toggle(al.dataset.alt,lig);aplicar(pa);return}
  var re=ev.target.closest('[data-resto]');
  if(re){abrirResto(re);return}
  var ab=ev.target.closest('[data-abrir]');
  if(ab){var p=ab.closest('.painel'),abrir=ab.dataset.abrir==='1';
    [].forEach.call(p.querySelectorAll('.grp:not(.oculto)'),function(g,i){g.open=abrir&&i<200});}
});
d.addEventListener('input',function(ev){if(ev.target.classList.contains('busca'))aplicar(ev.target.closest('.painel'))});
function aplicar(p){
  var q=(p.querySelector('.busca').value||'').trim().toLowerCase();
  var sev={};[].forEach.call(p.querySelectorAll('.fsev'),function(b){sev[b.dataset.fsev]=b.getAttribute('aria-pressed')==='true'});
  var vis=0,tot=0;
  [].forEach.call(p.querySelectorAll('.grp'),function(g){tot++;
    var ok=sev[g.dataset.sev]!==false&&(!q||g.dataset.q.indexOf(q)>=0)
      &&!(p.classList.contains('so-seg')&&!g.dataset.seg)&&!(p.classList.contains('sem-teste')&&g.dataset.soTeste);
    g.classList.toggle('oculto',!ok);if(ok)vis++});
  [].forEach.call(p.querySelectorAll('.ferr'),function(f){
    f.classList.toggle('oculto',!!f.querySelector('.grp')&&!f.querySelector('.grp:not(.oculto)'))});
  p.querySelector('.ferr-cont').textContent=vis===tot?tot+' grupos':vis+' de '+tot+' grupos';
}
// As ocorrencias que nao foram como HTML: descompacta e poe na tabela do grupo. Uma vez so.
function abrirResto(botao){
  var cx=botao.closest('.grp-resto'),corpo=cx.parentNode.querySelector('tbody'),nota=cx.querySelector('.grp-resto-nota');
  function falhou(){botao.hidden=true;botao.removeAttribute('data-resto');
    nota.textContent='Este navegador não abre o restante aqui. Todas as ocorrências estão no envelope.json da corrida.'}
  if(typeof DecompressionStream==='undefined'){falhou();return}
  botao.disabled=true;
  try{
    var bin=atob(cx.getAttribute('data-z')),u=new Uint8Array(bin.length);
    for(var i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);
    new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text().then(function(t){
      corpo.insertAdjacentHTML('beforeend',t);cx.parentNode.removeChild(cx)},falhou);
  }catch(e){falhou()}
}
function filtroGlobal(s){
  paineis.forEach(function(p){if(!p.querySelector('.fsev'))return;
    [].forEach.call(p.querySelectorAll('.fsev'),function(b){b.setAttribute('aria-pressed',b.dataset.fsev===s?'true':'false')});aplicar(p)});
  var alvo=paineis.filter(function(p){return p.querySelector('.grp[data-sev="'+s+'"]')})[0];
  if(alvo)ir(alvo.dataset.painel,true);
}
paineis.forEach(function(p){if(p.querySelector('.fsev'))aplicar(p)});
var dica=d.getElementById('dica');
d.addEventListener('mousemove',function(ev){var e=ev.target.closest('[data-dica]');
  if(!e){dica.hidden=true;return}
  dica.textContent=e.dataset.dica;dica.hidden=false;
  var x=Math.min(ev.clientX+12,innerWidth-dica.offsetWidth-8),y=ev.clientY+16;
  if(y+dica.offsetHeight>innerHeight)y=ev.clientY-dica.offsetHeight-8;
  dica.style.left=x+'px';dica.style.top=y+'px'});
var tq=/[?&]tema=(claro|escuro)/.exec(location.search);if(tq)raiz.dataset.tema=tq[1];
var h0=(location.hash||'').replace('#aba-',''),b0=h0.indexOf('/');
ir(b0>=0?h0.slice(0,b0):(h0||'geral'),false,b0>=0?h0.slice(b0):'');
setTimeout(function(){window.scrollTo(0,0)},0);
})();
"""
