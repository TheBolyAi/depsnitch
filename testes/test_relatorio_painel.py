"""O painel por assunto (AB#10951, ADR-0052): a nota e o pior item presente; sem etapa, sem nota."""
from __future__ import annotations

import pytest

from depsnitch import relatorio as R
from depsnitch import relatorio_painel as P
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade

S = Severidade


def _r(ferramenta: str, categoria: str, achados=(), estado: Estado = Estado.OK) -> Resultado:
    return Resultado(ferramenta, categoria, estado, 1.0, "", list(achados))


def _a(ferramenta: str, categoria: str, sev: Severidade, regra: str = "") -> Achado:
    return Achado(ferramenta, categoria, sev, "titulo", regra=regra, arquivo="src/Loja/A.cs")


def _nota(resultados, assunto: str, arquitetura=None, testes=None) -> tuple:
    i = next(x for x in P.notas(resultados, arquitetura, testes) if x["assunto"] == assunto)
    return i["nota"], i["motivo"]


SEGREDOS_LIMPO, CODIGO_LIMPO = _r("gitleaks", "segredos"), _r("roslyn", "sast")


# ------------------------------------------------------------------ Seguranca
@pytest.mark.parametrize("achados, nota, trecho", [
    ([], "A", "nenhum segredo"),
    ([_a("roslyn", "sast", S.BAIXA, "CA1707"), _a("roslyn", "sast", S.ALTA, "CA2007")], "A", "nenhum segredo"),      # estilo nao conta
    ([_a("roslyn", "sast", S.MEDIA, "CA5350")], "B", "1 achado de regra de segurança, nenhum alto ou crítico"),
    ([_a("roslyn", "sast", S.ALTA, "CA3001"), _a("roslyn", "sast", S.ALTA, "CA2100"), _a("roslyn", "sast", S.MEDIA, "CA5350")], "C", "2 achados altos"),
    ([_a("roslyn", "sast", S.CRITICA, "CA3001")], "D", "1 achado crítico"),
])
def test_seguranca_sem_segredo_a_nota_e_o_pior_achado_de_regra_de_seguranca(achados, nota, trecho):
    obtida, motivo = _nota([SEGREDOS_LIMPO, _r("roslyn", "sast", achados)], "Segurança")
    assert obtida == nota and trecho in motivo


def test_seguranca_com_segredo_e_E_mesmo_com_o_codigo_limpo():
    segredos = _r("gitleaks", "segredos", [_a("gitleaks", "segredos", S.CRITICA, "generic-api-key")] * 3)
    assert _nota([segredos, CODIGO_LIMPO], "Segurança") == ("E", "3 segredos fora da lista de aceitos")


def test_seguranca_diz_em_que_se_baseia_e_fica_sem_nota_se_a_etapa_falhou_ou_nao_rodou():
    so_codigo = next(x for x in P.notas([CODIGO_LIMPO]) if x["assunto"] == "Segurança")
    assert so_codigo["nota"] == "A" and "a etapa de segredos não rodou" in so_codigo["base"]
    nota, motivo = _nota([_r("gitleaks", "segredos", estado=Estado.FALHOU), CODIGO_LIMPO], "Segurança")
    assert nota is None and "gitleaks" in motivo and "enganaria" in motivo
    assert _nota([_r("osv-scanner", "dependencias")], "Segurança")[0] is None


# ------------------------------------------------------------------ Dependencias
@pytest.mark.parametrize("sevs, nota", [([], "A"), ([S.BAIXA, S.INFO], "B"), ([S.MEDIA, S.BAIXA], "C"), ([S.ALTA, S.MEDIA], "D"), ([S.CRITICA, S.ALTA], "E")])
def test_dependencias_a_nota_e_o_pior_aviso(sevs, nota):
    r = _r("osv-scanner", "dependencias", [_a("osv-scanner", "dependencias", s, f"GHSA-{i}") for i, s in enumerate(sevs)])
    assert _nota([r], "Dependências")[0] == nota


def test_dependencias_conta_as_duas_ferramentas_e_fica_sem_nota_se_uma_falhou():
    osv = _r("osv-scanner", "dependencias", [_a("osv-scanner", "dependencias", S.MEDIA)])
    dotnet = _r("dotnet-vulnerable", "dependencias", [_a("dotnet-vulnerable", "dependencias", S.ALTA)] * 2)
    assert _nota([osv, dotnet], "Dependências") == ("D", "2 avisos altos em pacote que o produto usa")
    assert _nota([osv, _r("dotnet-vulnerable", "dependencias", estado=Estado.TIMEOUT)], "Dependências")[0] is None


# ------------------------------------------------------------------ Testes
def _resumo(total: int, falharam: int = 0, pulados: int = 0) -> dict:
    return {"projetos": [{"projeto": "Loja.Testes", "total": total, "passaram": total - falharam - pulados, "falharam": falharam,
                          "ignorados": pulados, "duracaoS": 1.0, "falhas": []}], "lentos": [], "pulados": []}


@pytest.mark.parametrize("resumo, nota", [
    (_resumo(100), "A"), (_resumo(100, pulados=1), "B"), (_resumo(100, pulados=5), "B"), (_resumo(100, pulados=6), "C"),
    (_resumo(0), "D"), (None, "D"), (_resumo(100, falharam=1), "E")])
def test_testes_a_nota_sai_do_resumo_dos_testes(resumo, nota):
    assert _nota([_r("dotnet-test", "testes")], "Testes", testes=resumo)[0] == nota


def test_testes_build_quebrado_e_E_mesmo_sem_resumo_e_sem_a_etapa_nao_ha_nota():
    quebrado = _r("dotnet-test", "testes", [_a("dotnet-test", "testes", S.CRITICA, "build-quebrado")])
    assert _nota([quebrado], "Testes")[0] == "E"
    assert _nota([CODIGO_LIMPO], "Testes")[0] is None
    assert _nota([_r("dotnet-test", "testes", estado=Estado.TIMEOUT)], "Testes", testes=_resumo(10))[0] is None


# ------------------------------------------------------------------ Arquitetura
ETAPA_ARQ = _r("depsnitch-estrutura", "arquitetura")


def _doc(nota: str, **comparacao) -> dict:
    return {"divida": {"nota": nota}, "comparacao": {"estado": "comparado", **comparacao} if comparacao is not None else {}}


def test_arquitetura_e_a_nota_de_divida_e_cai_um_degrau_se_a_branch_piorou_o_que_o_g3_olha():
    assert _nota([ETAPA_ARQ], "Arquitetura", _doc("B"))[0] == "B"
    for mudou in ({"ligacoesNovas": 1}, {"namespacesQueEntraramEmCiclo": ["Loja.X"]}, {"metodosQueCruzaramLimiar": 2}, {"tiposQueCruzaramLimiar": 1}):
        assert _nota([ETAPA_ARQ], "Arquitetura", _doc("B", **mudou))[0] == "C", mudou
    assert _nota([ETAPA_ARQ], "Arquitetura", _doc("E", ligacoesNovas=3))[0] == "E"          # nao ha degrau abaixo de E
    nota, motivo = _nota([ETAPA_ARQ], "Arquitetura", _doc("A", namespacesQueEntraramEmCiclo=["a", "b"], metodosQueCruzaramLimiar=1))
    assert nota == "B" and "2 namespaces entraram em ciclo" in motivo and "1 método ou tipo passou de um limiar" in motivo


def test_arquitetura_o_que_so_informa_nao_rebaixa_e_sem_base_a_nota_e_a_da_divida():
    so_informa = _doc("B", tiposNovos=50, ligacoesEntreTiposNovas=200, metodosQuePioraram=4)
    assert _nota([ETAPA_ARQ], "Arquitetura", so_informa)[0] == "B"
    nota, motivo = _nota([ETAPA_ARQ], "Arquitetura", {"divida": {"nota": "C"}, "comparacao": {"estado": "semBase"}})
    assert nota == "C" and "sem comparação" in motivo


def test_arquitetura_sem_o_documento_ou_sem_a_etapa_fica_sem_nota():
    assert _nota([ETAPA_ARQ], "Arquitetura", None)[0] is None and _nota([ETAPA_ARQ], "Arquitetura", {"divida": {}})[0] is None
    assert _nota([CODIGO_LIMPO], "Arquitetura", _doc("A"))[0] is None


# ------------------------------------------------------------------ o painel
def test_higiene_ainda_nao_tem_nota_e_o_painel_diz_por_que():
    assert _nota([CODIGO_LIMPO], "Higiene do repositório") == (None, "o depsnitch ainda não verifica este assunto")


def test_a_secao_mostra_a_letra_o_motivo_o_caminho_para_a_aba_e_a_regua():
    rs = [_r("gitleaks", "segredos", [_a("gitleaks", "segredos", S.CRITICA)]), CODIGO_LIMPO, _r("osv-scanner", "dependencias"),
          _r("dotnet-test", "testes"), ETAPA_ARQ]
    h = P.secao(rs, _doc("B", ligacoesNovas=1), _resumo(100, pulados=2))
    for parte in ("<a class='pn pn-e' href='#aba-segredos' data-aba='segredos'>", "<a class='pn pn-a' href='#aba-dependencias'",
                  "<a class='pn pn-b' href='#aba-testes'", "<a class='pn pn-c' href='#aba-arquitetura'", "<div class='pn pn-sem'>",
                  "nota E. ", "sem nota. ", "pior item presente", "não é gate", "Como cada nota é dada", "mais de 5% pulados"):
        assert parte in h, parte
    assert h.count("class='pn ") == 5


def test_sem_nenhuma_nota_o_painel_nao_aparece_e_o_que_vem_dos_achados_e_escapado():
    assert P.secao([]) == "" and P.secao([_r("cyclonedx-dotnet", "sbom")]) == ""
    feio = _r("<img src=x>", "segredos", estado=Estado.FALHOU)
    assert "<img" not in P.secao([feio, _r("osv-scanner", "dependencias")])


def test_no_relatorio_o_painel_abre_a_visao_geral_e_so_ela(tmp_path):
    rs = [SEGREDOS_LIMPO, CODIGO_LIMPO, _r("osv-scanner", "dependencias")]
    html = R.gerar("loja", "main", "0" * 40, rs, tmp_path / "r.html", 1.0).read_text(encoding="utf-8")
    geral = html.split("id='aba-geral'")[1].split("</section>")[0]
    assert html.count("cartao largo pnx") == 1 and geral.index("cartao largo pnx") < geral.index("class='tiles'")
    assert ".pn-grade" in html


# ------------------------------------------------------------------ a nota no envelope (AB#10952, ADR-0053)
def _envelope_com_notas(resultados, arquitetura=None, testes=None) -> dict:
    from depsnitch import envelope as E
    from testes.test_envelope import VEREDITO, _corrida
    etapa = {"segredos": "segredos", "sast": "sast-dotnet", "dependencias": "dependencias", "testes": "testes", "arquitetura": "estrutura"}
    return E.montar(_corrida(), [(etapa[r.categoria], r) for r in resultados], VEREDITO, [],
                    notas=P.para_o_envelope(P.notas(resultados, arquitetura, testes)))


def test_o_envelope_leva_a_nota_de_cada_assunto_e_passa_no_schema():
    from depsnitch import envelope as E
    rs = [_r("gitleaks", "segredos", [_a("gitleaks", "segredos", S.CRITICA)]), CODIGO_LIMPO, _r("osv-scanner", "dependencias"),
          _r("dotnet-test", "testes"), ETAPA_ARQ]
    env = _envelope_com_notas(rs, _doc("B", ligacoesNovas=1), _resumo(100, pulados=2))
    assert E.validar(env) == []
    assert [(n["assunto"], n["nota"]) for n in env["notas"]] == [
        ("seguranca", "E"), ("dependencias", "A"), ("testes", "B"), ("arquitetura", "C"), ("higiene", None)]
    seg = env["notas"][0]
    assert seg["nome"] == "Segurança" and seg["motivo"] == "1 segredo fora da lista de aceitos" and "base" in seg
    assert "base" not in env["notas"][1] and "aba" not in seg                 # a aba e detalhe da tela


def test_sem_notas_o_campo_nao_sai_e_o_envelope_continua_valido():
    from depsnitch import envelope as E
    from testes.test_envelope import VEREDITO, _corrida
    env = E.montar(_corrida(), [("segredos", SEGREDOS_LIMPO)], VEREDITO, [])
    assert "notas" not in env and E.validar(env) == []


def test_nota_fora_da_regua_e_recusada_pelo_schema():
    from depsnitch import envelope as E
    env = _envelope_com_notas([SEGREDOS_LIMPO])
    env["notas"][0]["nota"] = "F"
    assert E.validar(env) != []
    env["notas"][0]["nota"] = "A"
    env["notas"][0]["assunto"] = "outro"
    assert E.validar(env) != []


def test_o_relatorio_mostra_a_nota_que_esta_no_envelope_sem_refazer_a_conta(tmp_path):
    from depsnitch import relatorio_do_envelope as RE
    rs = [SEGREDOS_LIMPO, CODIGO_LIMPO, _r("osv-scanner", "dependencias")]
    env = _envelope_com_notas(rs)
    env["notas"][1].update(nota="D", motivo="motivo que só o envelope tem")       # se a tela refizesse a conta, daria A
    html = RE.gerar(env, tmp_path / "r.html").read_text(encoding="utf-8")
    assert "<a class='pn pn-d' href='#aba-dependencias'" in html and "motivo que só o envelope tem" in html


def test_envelope_sem_o_campo_o_relatorio_calcula_e_o_cartao_so_aponta_para_aba_que_existe(tmp_path):
    from depsnitch import relatorio_do_envelope as RE
    rs = [CODIGO_LIMPO, _r("osv-scanner", "dependencias")]
    env = _envelope_com_notas(rs)
    com = RE.gerar(env, tmp_path / "com.html").read_text(encoding="utf-8")
    assert "href='#aba-sast' data-aba='sast'>" in com and "href='#aba-segredos'" not in com     # nao ha aba de segredos
    del env["notas"]
    sem = RE.gerar(env, tmp_path / "sem.html").read_text(encoding="utf-8")
    assert "cartao largo pnx" in sem and "pn pn-a" in sem
    assert P.do_envelope(None, set()) is None and P.do_envelope([], set()) is None


def test_o_motivo_passa_pelo_limpador_do_envelope():
    from depsnitch import envelope as E
    from testes.test_envelope import VEREDITO, _corrida
    c = _corrida()
    notas = [{"assunto": "seguranca", "nome": "Segurança", "nota": None, "motivo": f"falhou em {c.clone}/src/A.cs"}]
    env = E.montar(c, [("segredos", SEGREDOS_LIMPO)], VEREDITO, [], notas=notas)
    assert str(c.clone) not in env["notas"][0]["motivo"]


# ------------------------------------------------------------------ a tendencia das notas (AB#10953, ADR-0054)
def _ponto(commit: str, data: str, **notas) -> dict:
    return {"commit": commit, "data": data, "nota": "B", "assuntos": {k: {"nota": v, "motivo": "m"} for k, v in notas.items()}}


def _com_historico(*pontos, atual: str = "c" * 40) -> dict:
    return {"divida": {"nota": "B"}, "comparacao": {"estado": "semBase"},
            "tendencia": {"estado": "comHistorico", "pontos": list(pontos), "atual": {"commit": atual, "data": "2026-12-01T10:00:00-03:00"}}}


def test_o_ponto_do_historico_leva_a_nota_de_cada_assunto_e_o_arquivo_continua_no_formato_1():
    from depsnitch import historico as H
    notas = P.para_o_envelope(P.notas([SEGREDOS_LIMPO, CODIGO_LIMPO, _r("osv-scanner", "dependencias", [_a("osv-scanner", "dependencias", S.ALTA)])]))
    base = {"commit": "a" * 40, "data": "2026-12-01T10:00:00-03:00", "nota": "B", "razao": 0.07}
    novo = H.com_assuntos(base, notas)
    assert novo["assuntos"]["seguranca"]["nota"] == "A" and novo["assuntos"]["dependencias"]["nota"] == "D"
    assert novo["assuntos"]["testes"]["nota"] is None and "assuntos" not in base            # nao mexe no ponto que recebeu
    assert H.com_assuntos(base, None) is base and H.com_assuntos(base, []) is base
    texto = H.registrar(None, novo)
    pontos, problema = H.ler(texto)
    assert problema == "" and pontos[0]["assuntos"] == novo["assuntos"] and json_formato(texto) == H.FORMATO


def json_formato(texto: str) -> str:
    import json
    return json.loads(texto)["formato"]


def test_historico_antigo_sem_as_notas_continua_valido_e_nota_que_nao_e_nota_e_recusada():
    from depsnitch import historico as H
    antigo = H.registrar(None, {"commit": "a" * 40, "data": "2026-11-20T10:00:00-03:00", "nota": "B"})
    assert H.ler(antigo)[1] == ""
    import json
    for ruim in ({"seguranca": {"nota": "F"}}, {"seguranca": "E"}, ["E"]):
        texto = json.dumps({"formato": H.FORMATO, "pontos": [{"commit": "a" * 40, "data": "2026-11-20", "assuntos": ruim}]})
        assert "nota por assunto que nao e nota" in H.ler(texto)[1]


def test_a_comparacao_usa_o_ponto_mais_recente_que_tem_notas_e_nao_o_do_proprio_commit():
    velho = _ponto("a" * 40, "2026-11-20T10:00:00-03:00", seguranca="C")
    novo = _ponto("b" * 40, "2026-11-28T10:00:00-03:00", seguranca="E")
    sem_notas = {"commit": "d" * 40, "data": "2026-11-30T10:00:00-03:00", "nota": "B"}
    assert P.ponto_anterior(_com_historico(velho, novo, sem_notas))["commit"] == "b" * 40
    assert P.ponto_anterior(_com_historico(velho, novo, atual="b" * 40))["commit"] == "a" * 40
    assert P.ponto_anterior(_com_historico(sem_notas)) is None and P.ponto_anterior(None) is None and P.ponto_anterior({}) is None


@pytest.mark.parametrize("agora, antes, sinal, trecho", [
    ("A", "C", "↑", "melhorou: era C em 28/11/2026"), ("D", "B", "↓", "piorou: era B em 28/11/2026"),
    ("B", "B", "=", "igual ao ponto de 28/11/2026"), ("B", None, "", "não tinha nota"), (None, "B", "", "")])
def test_a_seta_diz_se_a_nota_melhorou_piorou_ou_ficou_igual(agora, antes, sinal, trecho):
    anterior = _ponto("b" * 40, "2026-11-28T10:00:00-03:00", dependencias=antes)
    obtido = P.comparar({"id": "dependencias", "nota": agora}, anterior)
    assert obtido[0] == sinal and trecho in obtido[1]
    assert P.comparar({"id": "dependencias", "nota": agora}, None) == ("", "")


def test_arquitetura_medida_com_outra_regua_nao_ganha_seta_e_os_outros_assuntos_ganham():
    anterior = {**_ponto("b" * 40, "2026-11-28T10:00:00-03:00", arquitetura="A", dependencias="A"), "outraRegua": True}
    assert P.comparar({"id": "arquitetura", "nota": "C"}, anterior) == ("", "o ponto de 28/11/2026 foi medido com outra régua: não dá para comparar")
    assert P.comparar({"id": "dependencias", "nota": "C"}, anterior)[0] == "↓"


def test_o_painel_mostra_a_linha_de_comparacao_e_sem_historico_diz_como_ter():
    rs = [SEGREDOS_LIMPO, CODIGO_LIMPO, _r("osv-scanner", "dependencias", [_a("osv-scanner", "dependencias", S.ALTA)]), ETAPA_ARQ]
    anterior = _ponto("b" * 40, "2026-11-28T10:00:00-03:00", seguranca="C", dependencias="B", arquitetura="B")
    com = P.secao(rs, _com_historico(anterior))
    assert "<span class='pn-tend pn-subiu'>↑ melhorou: era C em 28/11/2026</span>" in com
    assert "<span class='pn-tend pn-caiu'>↓ piorou: era B em 28/11/2026</span>" in com
    assert "<span class='pn-tend'>= igual ao ponto de 28/11/2026</span>" in com and "usa o ponto mais recente" in com
    sem = P.secao(rs, _com_historico())
    assert "pn-tend" not in sem and "python -m depsnitch executar --historico" in sem


def test_registrar_no_historico_grava_o_ponto_com_as_notas(tmp_path):
    import json
    from depsnitch.__main__ import registrar_no_historico
    arquitetura = {"tendencia": {"atual": {"commit": "a" * 40, "data": "2026-12-01T10:00:00-03:00", "nota": "B"}}}
    notas = [{"assunto": "seguranca", "nome": "Segurança", "nota": "E", "motivo": "2 segredos fora da lista de aceitos"}]
    gravou, _ = registrar_no_historico(tmp_path, arquitetura, notas)
    ponto = json.loads((tmp_path / "depsnitch-historico.json").read_text(encoding="utf-8"))["pontos"][0]
    assert gravou and ponto["assuntos"] == {"seguranca": {"nota": "E", "motivo": "2 segredos fora da lista de aceitos"}}
    assert "assuntos" not in arquitetura["tendencia"]["atual"]                               # o documento da corrida nao muda
    gravou, _ = registrar_no_historico(tmp_path, arquitetura)                                # sem notas: o ponto como sempre foi
    assert gravou and "assuntos" not in json.loads((tmp_path / "depsnitch-historico.json").read_text(encoding="utf-8"))["pontos"][0]

