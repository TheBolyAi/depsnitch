"""A aba Dependencias por pacote (AB#10949): uma linha por pacote, com todos os avisos dele."""
from __future__ import annotations

from depsnitch import relatorio as R
from depsnitch import relatorio_dependencias as D
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade


def _osv(pacote: str, versao: str, aviso: str, sev: Severidade = Severidade.ALTA, arquivo: str = "web/package-lock.json") -> Achado:
    return Achado("osv-scanner", "dependencias", sev, f"{pacote} {versao} — {aviso}", arquivo=arquivo, regra=aviso, detalhe="resumo do aviso")


def _dotnet(linha: str, sev: Severidade = Severidade.ALTA, dados: dict | None = None) -> Achado:
    return Achado("dotnet-vulnerable", "dependencias", sev, linha, arquivo="Loja.sln", regra="", dados=dados or {})


ACHADOS = [
    _osv("loja-http", "1.16.0", "GHSA-aaaa-aaaa-aaaa"),
    _osv("loja-http", "1.16.0", "GHSA-aaaa-aaaa-aaaa", arquivo="web/vendor/x/package-lock.json"),      # o mesmo aviso, outro arquivo
    _osv("loja-http", "1.16.0", "GHSA-bbbb-bbbb-bbbb", Severidade.MEDIA),
    _osv("loja-http", "2.0.0", "GHSA-cccc-cccc-cccc", Severidade.BAIXA),                               # outra versao: outra linha
    _osv("@loja/xml", "0.8.13", "GHSA-dddd-dddd-dddd", Severidade.CRITICA),
    _dotnet("> Loja.Json      12.0.1      12.0.1     High       https://github.com/advisories/GHSA-eeee-eeee-eeee"),
    _dotnet("> Loja.Cripto      9.0.18     Moderate       https://github.com/advisories/GHSA-ffff-ffff-ffff", Severidade.MEDIA,
            {"pacote": "Loja.Cripto", "versao": "9.0.18", "corrige": "9.0.21", "atualizarPara": "9.0.21", "direto": False,
             "central": "Directory.Packages.props"}),
    Achado("osv-scanner", "dependencias", Severidade.MEDIA, "aviso sem pacote no texto", regra="GHSA-gggg-gggg-gggg"),
]
RS = [Resultado("osv-scanner", "dependencias", Estado.OK, 1.0, "", ACHADOS[:5] + ACHADOS[7:]),
      Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, "", ACHADOS[5:7])]
LINHAS, FORA = D.por_pacote(RS)
POR = {(l["pacote"], l["versao"]): l for l in LINHAS}


def test_o_pacote_sai_do_dado_do_titulo_do_osv_ou_da_linha_do_dotnet():
    assert D.pacote_de(ACHADOS[0]) == ("loja-http", "1.16.0") and D.pacote_de(ACHADOS[4]) == ("@loja/xml", "0.8.13")
    assert D.pacote_de(ACHADOS[5]) == ("Loja.Json", "12.0.1")                # direto: pedida e resolvida; vale a resolvida
    assert D.pacote_de(_dotnet("> Loja.Cripto      9.0.18     Moderate       https://x")) == ("Loja.Cripto", "9.0.18")   # transitivo
    assert D.pacote_de(_dotnet("> Loja.Json  [12.0.0, )  12.0.1  Critical  https://x")) == ("Loja.Json", "12.0.1")
    assert D.pacote_de(ACHADOS[7]) is None and D.pacote_de(_osv("?", "", "GHSA-x")) is None
    assert D.pacote_de(_dotnet("> Loja.Json High https://x")) is None        # sem versao antes da gravidade: nao inventa


def test_uma_linha_por_pacote_e_versao_e_o_mesmo_aviso_em_dois_arquivos_conta_uma_vez():
    assert [(l["pacote"], l["versao"]) for l in LINHAS] == [
        ("@loja/xml", "0.8.13"), ("loja-http", "1.16.0"), ("Loja.Json", "12.0.1"), ("Loja.Cripto", "9.0.18"), ("loja-http", "2.0.0")]
    http = POR[("loja-http", "1.16.0")]
    assert len(http["avisos"]) == 2 and http["arquivos"] == ["web/package-lock.json", "web/vendor/x/package-lock.json"]
    assert http["pior"] is Severidade.ALTA and http["porSeveridade"] == {"critica": 0, "alta": 1, "media": 1, "baixa": 0, "info": 0}
    assert FORA == 1


def test_a_versao_para_atualizar_e_direto_ou_transitivo_so_aparecem_quando_a_corrida_tem_a_correcao():
    cripto, json_ = POR[("Loja.Cripto", "9.0.18")], POR[("Loja.Json", "12.0.1")]
    assert (cripto["atualizarPara"], cripto["ondeTrocar"], cripto["direto"]) == ("9.0.21", "Directory.Packages.props", False)
    assert (json_["atualizarPara"], json_["direto"]) == ("", None)
    # o dado que so existe em memoria (sem `corrige`) nao muda a tela: o relatorio e desenhado do envelope
    so_em_memoria = _dotnet(ACHADOS[5].titulo, dados={"pacote": "Loja.Json", "versao": "12.0.1", "direto": True})
    (linha,), _ = D.por_pacote([Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, "", [so_em_memoria])])
    assert linha["direto"] is None


def test_a_secao_mostra_os_numeros_a_tabela_e_as_duas_notas():
    h = D.secao(RS)
    for parte in ("<b>5</b><span>pacotes com aviso</span>", "<b>6</b><span>avisos diferentes</span>",
                  "<b>3</b><span>pacotes com aviso crítico ou alto</span>", "<b>1</b><span>com a versão para atualizar já indicada</span>",
                  "<b class='mono'>9.0.21</b>", "em Directory.Packages.props", "transitivo · ", "2 arquivos",
                  "1 achado(s) desta aba não dizem de que pacote são", "aparece quando a corrida a conhece. Nos demais"):
        assert parte in h, parte
    assert h.count("<tr data-dp=") == 5 and h.index("@loja/xml") < h.index("loja-http")


def test_sem_achado_de_dependencia_que_diga_o_pacote_nao_ha_cartao():
    assert D.secao([]) == "" and D.secao([Resultado("osv-scanner", "dependencias", Estado.OK, 1.0, "", [ACHADOS[7]])]) == ""
    de_outra_aba = Achado("roslyn", "sast", Severidade.ALTA, "loja-http 1.0.0 — CA0000", regra="CA0000")
    assert D.secao([Resultado("roslyn", "sast", Estado.OK, 1.0, "", [de_outra_aba])]) == ""


def test_a_secao_escapa_o_nome_do_pacote():
    feio = _osv("<img/src=x>", "1.0.0", "GHSA-hhhh-hhhh-hhhh")
    h = D.secao([Resultado("osv-scanner", "dependencias", Estado.OK, 1.0, "", [feio])])
    assert "<img" not in h and "&lt;img/src=x&gt;" in h


def test_no_relatorio_o_cartao_entra_so_na_aba_de_dependencias_antes_da_lista(tmp_path):
    html = R.gerar("loja", "main", "0" * 40, RS, tmp_path / "r.html", 1.0).read_text(encoding="utf-8")
    aba = html.split("id='aba-dependencias'")[1].split("</section>")[0]
    assert html.count("cartao largo dpx") == 1 and aba.index("cartao largo dpx") < aba.index("ferr-barra")
    sem = R.gerar("loja", "main", "0" * 40, [Resultado("gitleaks", "segredos", Estado.OK, 1.0, "")], tmp_path / "s.html", 1.0).read_text(encoding="utf-8")
    assert "dp-tiles" not in sem and "dp-busca" not in sem
