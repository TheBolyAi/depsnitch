"""O relatorio desenhado a partir do `envelope.json` (AB#10931, ADR-0040)."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from depsnitch import alcance as A
from depsnitch import correcao as C
from depsnitch import envelope as E
from depsnitch import gates as G
from depsnitch import relatorio as R
from depsnitch import relatorio_do_envelope as RE
from depsnitch.nucleo import Achado, Alcance, Estado, Resultado, Severidade

from .cenarios import CENARIOS, apagar, executar
from .test_correcao import achado, aviso, osv
from .test_envelope import CLONE, VEREDITO, _corrida, _resultados, _segredo

RAIZ = Path(__file__).resolve().parent.parent


def _env(etapas, veredito=VEREDITO, versoes=None) -> dict:
    return E.montar(_corrida(), etapas, veredito, versoes or [])


def _ida_e_volta(r: Resultado, etapa: str = "sast-dotnet") -> Resultado:
    return RE.ler(_env([(etapa, r)])).resultados[0]


# ------------------------------------------------------------------ a etapa
@pytest.mark.parametrize("estado", [Estado.OK, Estado.FALHOU, Estado.TIMEOUT, Estado.INDISPONIVEL, Estado.PULADA])
def test_o_estado_da_etapa_volta_igual_inclusive_os_dois_que_o_envelope_juntava(estado):
    volta = _ida_e_volta(Resultado("roslyn", "sast", estado, 12.5, "o que a etapa disse"))
    assert (volta.ferramenta, volta.categoria, volta.estado, volta.duracao_s, volta.mensagem) == ("roslyn", "sast", estado, 12.5, "o que a etapa disse")


def test_envelope_1_2_0_sem_o_motivo_de_nao_executar_vira_indisponivel():
    """Arquivo antigo nao diz se a etapa foi pulada: o relatorio mostra o estado que nao promete nada."""
    env = _env([("sast", Resultado("semgrep", "sast", Estado.PULADA, 1.0, "nada a ler"))])
    del env["etapas"][0]["naoExecutadaPor"]
    assert RE.ler(env).resultados[0].estado is Estado.INDISPONIVEL


def test_etapa_sem_motivo_registrado_mostra_a_frase_do_envelope_e_nao_fica_muda():
    assert _ida_e_volta(Resultado("roslyn", "sast", Estado.FALHOU, 1.0, "")).mensagem == E.SEM_MOTIVO


def test_o_alcance_volta_com_os_numeros_e_as_frases_de_lacuna():
    com = _ida_e_volta(Resultado("roslyn", "sast", Estado.OK, 1.0, alcance=A.de_projetos(["Loja.Api"], ["Loja.Api", "Loja.Dominio"])))
    assert (com.alcance.unidade, com.alcance.analisados, com.alcance.elegiveis) == ("projetos", 1, 2)
    assert A.lacunas(com.alcance) == ["o projeto Loja.Dominio devia ter sido lido e não foi"] and A.frase(com.alcance) == "leu 1 de 2 projetos"
    sem = _ida_e_volta(Resultado("semgrep", "sast", Estado.OK, 1.0, alcance=Alcance("arquivos", 40, falhas_parse=3)), "sast")
    assert A.lacunas(sem.alcance) == [] and A.frase(sem.alcance) == "leu 40 arquivos, 3 só em parte"
    # etapa que nao disse quanto leu: volta sem numero e sem frase, mas com o que ela nunca cobre (fatia 3)
    mudo = _ida_e_volta(Resultado("roslyn", "sast", Estado.OK, 1.0)).alcance
    assert (mudo.analisados, mudo.elegiveis) == (None, None) and A.frase(mudo) == "" and A.lacunas(mudo) == []
    assert mudo.nao_cobre == E.DESCRITORES["sast-dotnet"].nao_cobre
    assert _ida_e_volta(Resultado("roslyn", "sast", Estado.FALHOU, 1.0, "build falhou")).alcance is None


# ------------------------------------------------------------------ o que as ferramentas nunca cobrem (AB#10932)
def test_a_faixa_lista_os_limites_de_cada_ferramenta_que_executou_e_vem_antes_dos_numeros(tmp_path):
    etapas = [("segredos", Resultado("gitleaks", "segredos", Estado.OK, 1.0, "leu 42 commits")),
              ("sast-dotnet", Resultado("roslyn", "sast", Estado.OK, 1.0, "3 projetos")),
              ("testes", Resultado("dotnet-test", "testes", Estado.FALHOU, 1.0, "build falhou"))]
    pagina = RE.gerar(_env(etapas), tmp_path / "r.html").read_text(encoding="utf-8")
    faixa = re.search(r"<details class='limites'>.*?</details>", pagina, re.S)[0]
    total = len(E.DESCRITORES["segredos"].nao_cobre) + len(E.DESCRITORES["sast-dotnet"].nao_cobre)
    assert f"<summary>O que as ferramentas desta corrida nunca cobrem ({total})</summary>" in faixa
    assert "<b>gitleaks</b> <span class='limites-cat'>Segredos</span>" in faixa and "<b>roslyn</b> <span class='limites-cat'>Código</span>" in faixa
    for limite in (*E.DESCRITORES["segredos"].nao_cobre, *E.DESCRITORES["sast-dotnet"].nao_cobre):
        assert f"<li>{limite}</li>" in faixa
    # a etapa que falhou nao entra: ela ja esta na faixa de leitura incompleta, que vem antes
    assert "dotnet-test" not in faixa and "comportamento que nenhum teste exercita" not in faixa
    assert pagina.index("Leitura incompleta.") < pagina.index("<details class='limites'>") < pagina.index("class='painel'")
    assert "<details class='limites'>" in faixa and "<details class='limites' open" not in pagina      # recolhida: e igual em toda corrida


def test_sem_etapa_que_executou_nao_ha_faixa_e_desenhado_da_memoria_tambem_nao(tmp_path):
    so_falha = RE.gerar(_env([("testes", Resultado("dotnet-test", "testes", Estado.FALHOU, 1.0, "build falhou"))]), tmp_path / "a.html")
    assert "<details class='limites'>" not in so_falha.read_text(encoding="utf-8")
    assert R._limites_html([Resultado("roslyn", "sast", Estado.OK, 1.0)]) == ""          # sem envelope, a etapa nao traz os limites


def test_os_limites_estao_escritos_para_gente_ler():
    """Passaram a aparecer no relatorio: frase em portugues, com acento, sem ponto final (sao itens de lista)."""
    todos = [t for d in E.DESCRITORES.values() for t in d.nao_cobre]
    assert all(t and not t.endswith(".") and t[0].islower() or t[0] in "CNT" for t in todos)
    juntos = " ".join(todos)
    for sem_acento in ("repositorio", "variaveis", " nao ", "conteiner", "execucao", "reflexao", "injecao", "configuracao", "dependencia criada"):
        assert sem_acento not in juntos, sem_acento


# ------------------------------------------------------------------ o achado
def test_o_achado_volta_com_regra_arquivo_linha_severidade_e_detalhe():
    a = Achado("roslyn", "sast", Severidade.ALTA, "SQL montado com entrada do usuario", arquivo="src/Loja Api/Repo Usuarios.cs",
               linha=7, regra="CA2100", detalhe="o detalhe")
    volta = _ida_e_volta(Resultado("roslyn", "sast", Estado.OK, 1.0, achados=[a])).achados[0]
    assert volta == Achado("roslyn", "sast", Severidade.ALTA, "SQL montado com entrada do usuario", arquivo="src/Loja Api/Repo Usuarios.cs",
                           linha=7, regra="CA2100", detalhe="o detalhe")


@pytest.mark.parametrize("severidade", list(Severidade))
def test_toda_severidade_volta_igual(severidade):
    a = Achado("roslyn", "sast", severidade, "titulo", regra="CA0001")
    assert _ida_e_volta(Resultado("roslyn", "sast", Estado.OK, 1.0, achados=[a])).achados[0].severidade is severidade


def test_achado_sem_regra_e_sem_arquivo_continua_sem():
    volta = _ida_e_volta(Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, achados=[
        Achado("dotnet-vulnerable", "dependencias", Severidade.ALTA, "> Loja.Json 12.0.1 High https://github.com/advisories/GHSA-aaaa-bbbb-cccc")]),
        "dependencias-dotnet").achados[0]
    assert volta.regra == "" and volta.arquivo == "" and volta.linha is None and volta.dados == {}


def test_o_achado_de_outra_ferramenta_dentro_da_etapa_volta_com_a_ferramenta_dele():
    so_osv = aviso("GHSA-so-no-osv", "Loja.Json", ("0", "13.0.2"))
    novo, = C.so_no_osv([], osv(("Loja.Json", "12.0.1", [so_osv])))
    r = Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, achados=[achado("Loja.Banco", "7.0.4", "GHSA-dddd-eeee-ffff"), novo])
    volta = _ida_e_volta(r, "dependencias-dotnet").achados
    assert [a.ferramenta for a in volta] == ["dotnet-vulnerable", "osv-scanner"]


# ------------------------------------------------------------------ a correcao do pacote
def _marcado(**mais) -> Achado:
    a = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc", csproj="src/Loja.Api/Loja.Api.csproj", **mais)
    C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]))))
    return a


def _casos_de_correcao() -> list[Achado]:
    sem_versao = achado("Loja.Velho", "1.0.0", "GHSA-vvvv-vvvv-vvvv")
    C.marcar([sem_versao], C.tabela_do_osv(osv(("Loja.Velho", "1.0.0", [aviso("GHSA-vvvv-vvvv-vvvv", "Loja.Velho", ("0", None))]))))
    so_osv = aviso("GHSA-so-no-osv", "Loja.Json", ("0", "13.0.2"))
    so_osv["summary"] = "Estouro de pilha ao ler JSON"
    do_osv, = C.so_no_osv([], osv(("Loja.Json", "12.0.1", [so_osv])))
    return [_marcado(), _marcado(direto=False), _marcado(central="Directory.Packages.props"), sem_versao, do_osv]


@pytest.mark.parametrize("i", range(5), ids=["direta", "transitiva", "centralizada", "sem versão", "só no OSV"])
def test_o_bloco_de_correcao_sai_igual_desenhado_da_memoria_e_do_envelope(i):
    """O comando, a versao, a referencia e as notas: o que o dev le nao pode mudar por ter passado pelo JSON."""
    original = _casos_de_correcao()[i]
    volta = _ida_e_volta(Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, achados=[original]), "dependencias-dotnet").achados[0]
    assert R._correcao_html(volta) == R._correcao_html(original) != ""


# ------------------------------------------------------------------ veredito, cabecalho e versoes
def test_o_veredito_volta_com_gates_detalhes_e_etapas_incompletas():
    v = G.Veredito("portao", [G.Gate("G1", G.REPROVADO, "tests/Loja.Testes: VERMELHO", ["detalhe um", "detalhe dois"]),
                              G.Gate("G2", "PASSOU", "nenhum segredo")], ["sbom"], 1, "NAO MERGEAR: reprovado")
    volta = RE.ler(_env(_resultados(), v)).veredito
    assert volta == v


def test_o_cabecalho_e_as_versoes_vem_do_envelope():
    l = RE.ler(_env(_resultados(), versoes=[("depsnitch", "0123456789abcdef0123456789abcdef01234567"), ("python", "3.13.1")]))
    assert (l.perfil, l.ref, l.commit, l.repositorio, l.duracao_s) == ("pedidos", "main", "0123456789abcdef0123456789abcdef01234567",
                                                                       "https://git.exemplo.invalid/loja/pedidos.git", 90.0)
    assert l.versoes == [("depsnitch", "0123456789abcdef0123456789abcdef01234567"), ("python", "3.13.1")]


def test_o_mesmo_envelope_da_sempre_o_mesmo_relatorio_menos_a_hora_em_que_foi_gerado(tmp_path):
    env = _env(_resultados())
    um = RE.gerar(copy.deepcopy(env), tmp_path / "um.html").read_text(encoding="utf-8")
    dois = RE.gerar(json.loads(json.dumps(env)), tmp_path / "dois.html").read_text(encoding="utf-8")     # como lido do disco
    sem_hora = lambda t: re.sub(r"gerado em [^<·]+", "", t)      # noqa: E731
    assert sem_hora(um) == sem_hora(dois)


# ------------------------------------------------------------------ o que sai do relatorio, de proposito
def test_autor_e_data_do_commit_do_segredo_nao_aparecem_no_relatorio(tmp_path):
    """Decisao do Daniel em 01/12/2026: o relatorio so mostra o que o envelope tem, e o envelope nunca teve o autor."""
    etapas = [("segredos", Resultado("gitleaks", "segredos", Estado.OK, 1.0, "leu 42 commits", [_segredo(autor="Fulano de Tal")]))]
    pagina = RE.gerar(_env(etapas), tmp_path / "r.html").read_text(encoding="utf-8")
    assert "Fulano" not in pagina and "autor" not in pagina.split("<section class='ferr'")[1]
    assert "fingerprint" in pagina and "commit" in pagina          # o que identifica o segredo continua
    antigo = R.gerar("pedidos", "main", "0" * 40, [etapas[0][1]], tmp_path / "antigo.html", 1.0).read_text(encoding="utf-8")
    assert "Fulano de Tal" in antigo                                # era assim: desenhado da memoria, o autor aparecia


def test_caminho_da_maquina_nao_aparece_no_relatorio(tmp_path):
    etapas = [("testes", Resultado("dotnet-test", "testes", Estado.FALHOU, 5.0, f"build nao executou: {CLONE}\\src\\App.csproj", [
        Achado("dotnet-test", "testes", Severidade.CRITICA, "Build falhou", regra="build-quebrado",
               detalhe=f"{CLONE}\\src\\Loja\\Quebrado.cs(2,40): error CS1026"), ]))]
    pagina = RE.gerar(_env(etapas), tmp_path / "r.html").read_text(encoding="utf-8")
    assert "fulano" not in pagina and "AppData" not in pagina and "src\\Loja\\Quebrado.cs(2,40)" in pagina


# ------------------------------------------------------------------ a corrida de verdade usa este caminho
def test_o_executar_desenha_o_relatorio_a_partir_do_envelope_e_nao_dos_dados_em_memoria():
    fonte = (RAIZ / "depsnitch" / "__main__.py").read_text(encoding="utf-8")
    assert "relatorio_do_envelope.gerar(da_corrida, destino" in fonte
    assert "relatorio.gerar(" not in fonte, "o __main__ voltou a desenhar o relatório direto dos resultados"


@pytest.fixture
def trabalho(tmp_path):
    yield tmp_path
    apagar(tmp_path)


def _partes(html: str) -> list[str]:
    return [p for p in re.split(r"(?<=>)(?=<)", re.sub(r"gerado em [^<·]+", "gerado em X", html)) if p.strip()]


@pytest.mark.parametrize("cenario", CENARIOS)
def test_nos_cenarios_gravados_o_relatorio_do_envelope_so_difere_do_antigo_no_que_foi_decidido(cenario, trabalho):
    """Com as respostas reais das ferramentas: o relatorio novo e o antigo, pedaco por pedaco.

    So quatro diferencas sao aceitas. Tres o teste aplica no antigo antes de comparar: o autor e a data do commit
    do segredo somem; o caminho da maquina some (o mesmo limpador do envelope); e o caminho do arquivo no indice
    de busca passa a usar barra normal. A quarta e a faixa do que as ferramentas nunca cobrem, que so existe no
    relatorio desenhado do envelope: o teste a tira do novo.
    """
    visto = {}
    novo, _ = executar(cenario, trabalho, "reproduzir", ao_terminar=lambda r, v, a: visto.update(r=r, v=v, a=a))
    ref = {"fx-main": "main", "fx-quebrado-cs": "quebrado-cs", "fx-env-vaza": "env-vaza", "fx-falhas": "main"}[cenario]
    antigo = R.gerar(cenario, ref, "0" * 40, visto["r"], trabalho / "antigo.html", 0, veredito=visto["v"], repo="(fixture gerada)")
    limpa = E.Limpador(visto["a"])

    def como_no_envelope(pedaco: str) -> str:
        pedaco = re.sub(r" · autor [^·<]+ · \d{4}-\d{2}-\d{2}\.", ".", pedaco)               # 1. autor e data do commit
        if pedaco.startswith(("<div class='det'>", "<p class='ferr-obs'>", "<td")):
            pedaco = limpa.texto(pedaco)                                                      # 2. caminho da maquina
        return pedaco

    def barra(pedaco: str) -> str:
        return pedaco.replace("\\", "/") if pedaco.startswith("<details class='grp'") else pedaco    # 3. indice de busca

    a = [barra(como_no_envelope(p)) for p in _partes(antigo.read_text(encoding="utf-8"))]
    sem_limites = re.sub(r"<details class='limites'>.*?</details>", "", novo.read_text(encoding="utf-8"), flags=re.S)
    b = [barra(p) for p in _partes(sem_limites)]
    diferentes = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(a) == len(b) and not diferentes, diferentes[:2]


# ------------------------------------------------------------------ o cartao do gate nao empurra os numeros (AB#10939)
def test_gate_com_muitos_detalhes_mostra_os_primeiros_e_recolhe_o_resto_sem_cortar_nada():
    """Visto num produto real em 01/12/2026: um G3 com 96 pontos ocupava tres telas antes do primeiro numero."""
    detalhes = [f"CICLO NOVO: o namespace Loja.N{i} entrou em ciclo" for i in range(96)]
    html = R._detalhes_do_gate(detalhes)
    a_vista, recolhido = html.split("<details class='gate-mais'>")
    assert a_vista.count("<li>") == R.DETALHES_A_VISTA == 2 and "<summary>mais 94 detalhes</summary>" in recolhido
    assert html.count("<li>") == 96 and all(d in html for d in (detalhes[0], detalhes[4], detalhes[95]))      # nada some


def test_gate_com_poucos_detalhes_ou_nenhum_nao_ganha_o_recolhido():
    assert R._detalhes_do_gate([]) == ""
    assert "gate-mais" not in R._detalhes_do_gate(["a", "b"]) and R._detalhes_do_gate(["a"]).count("<li>") == 1
    assert "<summary>mais 1 detalhe</summary>" in R._detalhes_do_gate(["a", "b", "c"])


def test_os_detalhes_do_gate_sao_escapados():
    assert "<script>" not in R._detalhes_do_gate(["<script>x</script>"] * 6) and "&lt;script&gt;" in R._detalhes_do_gate(["<script>x</script>"])
