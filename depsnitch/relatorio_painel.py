"""O painel por assunto, no topo da Visao geral: uma nota de A a E para cada assunto, com o motivo.

A regua foi escolhida pelo arquiteto em 01/12/2026 (ADR-0052): **a nota e o pior item presente**. Um segredo vazado
nao some atras de uma media, e qualquer pessoa confere a nota olhando a propria aba.

A nota e so leitura: nao e gate, nao muda veredito, nao muda achado. Quando a etapa que daria a nota nao rodou ou
falhou, o assunto sai SEM nota, com o motivo: nota calculada em cima de etapa que nao leu o codigo seria mentira.
"""
from __future__ import annotations

import html

from . import ajuda
from .nucleo import Estado, Resultado, Severidade, e_medida

NOTAS = "ABCDE"
LIMITE_DE_PULADOS = 0.05      # acima disto, a nota de Testes cai para C


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _n(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def _s(n: int, um: str, muitos: str) -> str:
    return f"{_n(n)} {um if n == 1 else muitos}"


IDS = {"Segurança": "seguranca", "Dependências": "dependencias", "Testes": "testes", "Arquitetura": "arquitetura",
       "Higiene do repositório": "higiene"}


def _assunto(nome: str, aba: str, nota: str | None, motivo: str, base: str = "") -> dict:
    return {"id": IDS[nome], "assunto": nome, "aba": aba, "nota": nota, "motivo": motivo, "base": base}


def para_o_envelope(itens: list[dict]) -> list[dict]:
    """As notas no formato do envelope (campo `notas`, 1.4.0). A aba e detalhe da tela e nao vai."""
    return [{"assunto": i["id"], "nome": i["assunto"], "nota": i["nota"], "motivo": i["motivo"], **({"base": i["base"]} if i["base"] else {})}
            for i in itens]


def do_envelope(notas_do_envelope: list[dict] | None, categorias: set[str]) -> list[dict] | None:
    """As notas lidas de um envelope, de volta para a tela. None quando o envelope nao as traz (corrida antiga).

    `categorias` sao as abas que o relatorio tem: o cartao so aponta para aba que existe.
    """
    if not isinstance(notas_do_envelope, list) or not notas_do_envelope:
        return None
    itens = []
    for n in notas_do_envelope:
        ident = n.get("assunto")
        if ident == "seguranca":
            # segredo manda para a aba de segredos; achado de codigo, para a de codigo
            aba = "sast" if n.get("nota") in ("B", "C", "D") else "segredos"
            aba = aba if aba in categorias else ("sast" if "sast" in categorias else "segredos" if "segredos" in categorias else "")
        else:
            aba = ident if ident in categorias else ""
        itens.append({"id": ident, "assunto": n.get("nome") or ident, "aba": aba, "nota": n.get("nota"),
                      "motivo": n.get("motivo") or "", "base": n.get("base") or ""})
    return itens


def _etapas(resultados: list[Resultado], categorias: tuple[str, ...]) -> tuple[list[Resultado], str]:
    """As etapas das categorias, e o motivo de nao dar nota ("" quando da): nenhuma rodou, ou alguma nao terminou bem."""
    rs = [r for r in resultados if r.categoria in categorias and not e_medida(r)]
    if not rs:
        return rs, "esta corrida não rodou a etapa que dá esta nota"
    ruins = [r.ferramenta for r in rs if r.estado is not Estado.OK]
    if ruins:
        return rs, f"a etapa não terminou bem ({', '.join(ruins)}): sem ela, a nota enganaria"
    return rs, ""


def _seguranca(resultados: list[Resultado]) -> dict:
    rs, sem = _etapas(resultados, ("segredos", "sast"))
    if sem:
        return _assunto("Segurança", "segredos", None, sem)
    segredos = [a for r in rs if r.categoria == "segredos" for a in r.achados]
    codigo = [a for r in rs if r.categoria == "sast" for a in r.achados if ajuda.de_seguranca(a.regra, a.ferramenta)]
    base = "segredos e regras de segurança do código" if {r.categoria for r in rs} == {"segredos", "sast"} else (
        "só segredos: a análise de código não rodou" if all(r.categoria == "segredos" for r in rs) else
        "só regras de segurança do código: a etapa de segredos não rodou")
    if segredos:
        return _assunto("Segurança", "segredos", "E", f"{_s(len(segredos), 'segredo', 'segredos')} fora da lista de aceitos", base)
    if not codigo:
        return _assunto("Segurança", "segredos", "A", "nenhum segredo e nenhum achado de regra de segurança", base)
    pior = min(codigo, key=lambda a: a.severidade.ordem).severidade
    quantos = sum(1 for a in codigo if a.severidade is pior)
    if pior is Severidade.CRITICA:
        return _assunto("Segurança", "sast", "D", f"{_s(quantos, 'achado crítico', 'achados críticos')} em regra de segurança do código", base)
    if pior is Severidade.ALTA:
        return _assunto("Segurança", "sast", "C", f"{_s(quantos, 'achado alto', 'achados altos')} em regra de segurança do código", base)
    return _assunto("Segurança", "sast", "B", f"{_s(len(codigo), 'achado', 'achados')} de regra de segurança, nenhum alto ou crítico", base)


def _dependencias(resultados: list[Resultado]) -> dict:
    rs, sem = _etapas(resultados, ("dependencias",))
    if sem:
        return _assunto("Dependências", "dependencias", None, sem)
    achados = [a for r in rs for a in r.achados]
    if not achados:
        return _assunto("Dependências", "dependencias", "A", "nenhum pacote com aviso")
    pior = min(achados, key=lambda a: a.severidade.ordem).severidade
    quantos = sum(1 for a in achados if a.severidade is pior)
    nota, nome = {Severidade.CRITICA: ("E", ("aviso crítico", "avisos críticos")), Severidade.ALTA: ("D", ("aviso alto", "avisos altos")),
                  Severidade.MEDIA: ("C", ("aviso médio", "avisos médios"))}.get(pior, ("B", ("aviso baixo", "avisos baixos")))
    return _assunto("Dependências", "dependencias", nota, f"{_s(quantos, *nome)} em pacote que o produto usa")


def _testes(resultados: list[Resultado], testes: dict | None) -> dict:
    rs, sem = _etapas(resultados, ("testes",))
    if not rs:
        return _assunto("Testes", "testes", None, sem)
    criticos = [a for r in rs for a in r.achados if a.severidade is Severidade.CRITICA]
    projetos = (testes or {}).get("projetos") or []
    total, falharam = sum(p["total"] for p in projetos), sum(p["falharam"] for p in projetos)
    pulados = sum(p["ignorados"] for p in projetos)
    if criticos or falharam:
        motivo = _s(falharam, "teste falhando", "testes falhando") if falharam else "o build ou os testes falharam"
        return _assunto("Testes", "testes", "E", motivo)
    if sem:
        return _assunto("Testes", "testes", None, sem)
    if not total:
        return _assunto("Testes", "testes", "D", "a etapa rodou e não há teste executado para contar")
    if pulados / total > LIMITE_DE_PULADOS:
        return _assunto("Testes", "testes", "C", f"{_n(pulados)} de {_n(total)} testes pulados: mais de {round(LIMITE_DE_PULADOS * 100)}%")
    if pulados:
        return _assunto("Testes", "testes", "B", f"todos passaram; {_s(pulados, 'teste pulado', 'testes pulados')} de {_n(total)}")
    return _assunto("Testes", "testes", "A", f"os {_n(total)} testes passaram, nenhum pulado")


def piorou(arquitetura: dict) -> list[str]:
    """O que a branch piorou na arquitetura, em relacao ao commit base: o mesmo que o gate G3 olha. Vazio se nada, ou sem comparacao."""
    c = arquitetura.get("comparacao") or {}
    if c.get("estado") != "comparado":
        return []
    partes = []
    if c.get("ligacoesNovas"):
        partes.append(_s(c["ligacoesNovas"], "dependência proibida nova", "dependências proibidas novas"))
    entraram = len(c.get("namespacesQueEntraramEmCiclo") or [])
    if entraram:
        partes.append(_s(entraram, "namespace entrou em ciclo", "namespaces entraram em ciclo"))
    limiar = (c.get("metodosQueCruzaramLimiar") or 0) + (c.get("tiposQueCruzaramLimiar") or 0)
    if limiar:
        partes.append(_s(limiar, "método ou tipo passou de um limiar", "métodos ou tipos passaram de um limiar"))
    return partes


def _arquitetura(resultados: list[Resultado], arquitetura: dict | None) -> dict:
    rs, sem = _etapas(resultados, ("arquitetura",))
    if sem:
        return _assunto("Arquitetura", "arquitetura", None, sem)
    divida = ((arquitetura or {}).get("divida") or {}).get("nota")
    if not isinstance(divida, str) or len(divida) != 1 or divida not in NOTAS:
        return _assunto("Arquitetura", "arquitetura", None, "a corrida não tem a nota de dívida técnica")
    mudou = piorou(arquitetura)
    if not mudou:
        return _assunto("Arquitetura", "arquitetura", divida, f"nota {divida} de dívida técnica; a branch não piorou a arquitetura"
                        if (arquitetura.get("comparacao") or {}).get("estado") == "comparado" else
                        f"nota {divida} de dívida técnica; sem comparação com o commit base")
    nota = NOTAS[min(NOTAS.index(divida) + 1, len(NOTAS) - 1)]
    return _assunto("Arquitetura", "arquitetura", nota, f"nota {divida} de dívida técnica, um degrau abaixo porque a branch piorou: " + "; ".join(mudou))


def notas(resultados: list[Resultado], arquitetura: dict | None = None, testes: dict | None = None) -> list[dict]:
    """A nota de cada assunto: `assunto`, `aba` (para onde o cartao leva), `nota` (A a E, ou None), `motivo` e `base`."""
    return [_seguranca(resultados), _dependencias(resultados), _testes(resultados, testes), _arquitetura(resultados, arquitetura),
            _assunto("Higiene do repositório", "", None, "o depsnitch ainda não verifica este assunto")]


REGUA = (
    ("Segurança", "segredo fora da lista de aceitos", "achado crítico em regra de segurança do código", "achado alto", "só médio ou baixo", "nada"),
    ("Dependências", "aviso crítico", "aviso alto", "aviso médio", "aviso baixo", "nada"),
    ("Testes", "teste falhando ou build quebrado", "nenhum teste executado", "mais de 5% pulados", "algum pulado", "todos passaram"),
    ("Arquitetura", "a nota de dívida técnica, e um degrau abaixo se a branch piorou o que o gate G3 olha", "", "", "", ""),
)


def ponto_anterior(arquitetura: dict | None) -> dict | None:
    """O ponto do historico com que as notas desta corrida se comparam: o mais recente que tem nota por assunto.

    Vem do `arquitetura.json` da corrida, que guarda os pontos do `depsnitch-historico.json` do repositorio. None sem
    historico, ou quando nenhum ponto tem as notas (historico gravado antes de o ponto levar as notas).
    """
    tendencia = (arquitetura or {}).get("tendencia") or {}
    commit = (tendencia.get("atual") or {}).get("commit")
    candidatos = [p for p in tendencia.get("pontos") or [] if isinstance(p.get("assuntos"), dict) and p.get("commit") != commit]
    return candidatos[-1] if candidatos else None


def _dia(data: str) -> str:
    """"2026-11-28T10:00:00-03:00" -> "28/11/2026". O que nao e data ISO sai como veio."""
    partes = str(data)[:10].split("-")
    return f"{partes[2]}/{partes[1]}/{partes[0]}" if len(partes) == 3 and all(p.isdigit() for p in partes) else str(data)


def comparar(item: dict, anterior: dict | None) -> tuple[str, str]:
    """(sinal, frase) da nota de um assunto contra o ponto anterior do historico. ("", "") quando nao ha o que dizer.

    Sinal: "↑" melhorou, "↓" piorou, "=" igual. So compara nota com nota: sem nota agora, ou sem o assunto no
    ponto anterior, nao ha seta.
    """
    if not anterior or not item.get("nota"):
        return "", ""
    antes = (anterior.get("assuntos") or {}).get(item.get("id")) or {}
    quando = _dia(anterior.get("data", ""))
    if item["id"] == "arquitetura" and anterior.get("outraRegua"):
        return "", f"o ponto de {quando} foi medido com outra régua: não dá para comparar"
    era = antes.get("nota")
    if not isinstance(era, str) or len(era) != 1 or era not in NOTAS:
        return "", f"no ponto de {quando} este assunto não tinha nota"
    if era == item["nota"]:
        return "=", f"igual ao ponto de {quando}"
    melhorou = NOTAS.index(item["nota"]) < NOTAS.index(era)
    return ("↑", f"melhorou: era {era} em {quando}") if melhorou else ("↓", f"piorou: era {era} em {quando}")


def secao(resultados: list[Resultado], arquitetura: dict | None = None, testes: dict | None = None,
          prontas: list[dict] | None = None) -> str:
    """O painel. Vazio quando nenhum assunto tem nota (corrida que nao rodou nada disto).

    `prontas` sao as notas ja calculadas, lidas do envelope (`do_envelope`): com elas a tela mostra exatamente o que
    o JSON diz, sem refazer a conta. Sem elas (corrida guardada antes de o envelope ter o campo), a conta e feita aqui.
    """
    itens = prontas if prontas is not None else notas(resultados, arquitetura, testes)
    if not any(i["nota"] for i in itens):
        return ""

    anterior = ponto_anterior(arquitetura)

    def cartao(i: dict) -> str:
        sinal, frase = comparar(i, anterior)
        classe_t = {"↑": " pn-subiu", "↓": " pn-caiu"}.get(sinal, "")
        tend = f"<span class='pn-tend{classe_t}'>{(sinal + ' ') if sinal else ''}{_e(frase)}</span>" if frase else ""
        letra = i["nota"] or "—"
        classe = f"pn-{i['nota'].lower()}" if i["nota"] else "pn-sem"
        rotulo = f"nota {i['nota']}" if i["nota"] else "sem nota"
        corpo = (f"<span class='pn-letra' aria-hidden='true'>{letra}</span><span class='pn-txt'><b>{_e(i['assunto'])}</b>"
                 f"<span class='pn-so-leitor'>: {rotulo}. </span><span class='pn-motivo'>{_e(i['motivo'])}</span>"
                 + (f"<span class='pn-base'>Com base em {_e(i['base'])}.</span>" if i["base"] else "") + tend + "</span>")
        if i["aba"]:
            return f"<a class='pn {classe}' href='#aba-{_e(i['aba'])}' data-aba='{_e(i['aba'])}'>{corpo}</a>"
        return f"<div class='pn {classe}'>{corpo}</div>"

    linhas = "".join(
        f"<tr><th scope='row'>{_e(r[0])}</th>" + (f"<td colspan='5'>{_e(r[1])}</td>" if not r[2] else "".join(f"<td>{_e(c)}</td>" for c in r[1:]))
        + "</tr>" for r in REGUA)
    return (
        "<div class='cartao largo pnx'><h3>Como está o projeto</h3>"
        "<p class='cartao-sub'>Uma nota por assunto, de <b>A</b> (melhor) a <b>E</b>. A nota é o <b>pior item presente</b>: "
        "um problema grave não some atrás de uma média. É leitura, não é gate: quem aprova ou reprova são os gates, acima.</p>"
        f"<div class='pn-grade'>{''.join(cartao(i) for i in itens)}</div>"
        "<details class='pn-regua'><summary>Como cada nota é dada</summary>"
        "<div class='rolavel'><table><thead><tr><th>Assunto</th><th>E</th><th>D</th><th>C</th><th>B</th><th>A</th></tr></thead>"
        f"<tbody>{linhas}</tbody></table></div>"
        + ("<p class='pn-nota'>A linha de comparação de cada cartão (↑ melhorou, ↓ piorou, = igual) usa o ponto mais recente do "
           "<code>depsnitch-historico.json</code> do repositório.</p>" if anterior else
           "<p class='pn-nota'>Para ver se a nota melhorou ou piorou, registre pontos no histórico: <code>python -m depsnitch executar --historico</code>, "
           "na <code>main</code>. A comparação aparece a partir do segundo ponto.</p>") +
        "<p class='pn-nota'>Assunto sem nota: a etapa que daria a nota não rodou nesta corrida, ou não terminou bem. "
        "Nota em cima de etapa que não leu o código enganaria.</p></details></div>")


CSS = r"""
.pnx h3{margin:0 0 4px;font-size:1.05rem;font-weight:700}
.pn-grade{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:12px 0 4px}
.pn{display:flex;gap:12px;align-items:flex-start;background:var(--fundo);border:1px solid var(--borda);border-radius:var(--r2);
padding:12px 14px;min-width:0;color:inherit;text-decoration:none}
a.pn:hover,a.pn:focus-visible{border-color:var(--texto-sutil)}
.pn-letra{flex:none;width:44px;height:44px;border-radius:10px;display:grid;place-items:center;font-size:1.5rem;font-weight:800;
color:#fff;background:var(--texto-sutil)}
.pn-a .pn-letra{background:var(--ok)}.pn-b .pn-letra{background:color-mix(in srgb,var(--ok) 62%,var(--aviso))}
.pn-c .pn-letra{background:var(--aviso)}.pn-d .pn-letra{background:color-mix(in srgb,var(--aviso) 45%,var(--erro))}
.pn-e .pn-letra{background:var(--erro)}.pn-sem .pn-letra{background:var(--trilho);color:var(--texto-sutil)}
.pn-txt{min-width:0;display:block}.pn-txt b{display:block;font-size:.95rem}
.pn-tend{display:block;font-size:.8rem;font-weight:600;color:var(--texto-sutil);margin-top:4px}
.pn-tend.pn-subiu{color:var(--ok)}.pn-tend.pn-caiu{color:var(--erro)}
.pn-motivo,.pn-base{display:block;font-size:.82rem;color:var(--texto-sutil);overflow-wrap:anywhere;margin-top:2px}
.pn-so-leitor{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.pn-regua{margin-top:12px}.pn-regua summary{cursor:pointer;font-size:.86rem;font-weight:600;color:var(--primaria)}
.pn-regua[open]>summary{margin-bottom:8px}.pn-regua table{font-size:.84rem}.pn-regua th[scope=row]{text-transform:none;letter-spacing:0;font-size:.84rem;color:var(--texto)}
.pn-nota{font-size:.84rem;color:var(--texto-sutil);margin:10px 0 0;max-width:92ch}
"""
