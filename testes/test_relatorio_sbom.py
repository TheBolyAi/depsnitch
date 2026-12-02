"""A aba "SBOM e licencas" com o inventario (AB#10947): do CycloneDX da corrida para o resumo e a tela."""
from __future__ import annotations

import json

from depsnitch import envelope as E
from depsnitch import relatorio_do_envelope as RE
from depsnitch import relatorio_sbom as B
from depsnitch.nucleo import Estado, Resultado
from testes.test_envelope import VEREDITO, _corrida, _resultados


def _comp(nome: str, versao: str, licenca=None, escopo: str = "required") -> dict:
    c = {"type": "library", "bom-ref": f"pkg:nuget/{nome}@{versao}", "name": nome, "version": versao, "scope": escopo}
    if licenca is not None:
        c["licenses"] = [{"license": licenca}] if isinstance(licenca, dict) else [{"expression": licenca}]
    return c


SBOM = {
    "bomFormat": "CycloneDX", "specVersion": "1.6",
    "metadata": {"component": {"type": "application", "bom-ref": "Loja@1.0.0", "name": "Loja"}},
    "components": [
        _comp("Loja.Json", "13.0.1", {"id": "MIT"}),
        _comp("Loja.Http", "2.0.0", {"id": "Apache-2.0"}),
        _comp("Loja.Texto", "1.1.0", {"id": "MIT"}),                      # vem por Loja.Json e por Loja.Http
        _comp("Loja.Fundo", "0.9.0", {"name": "Unknown - See URL"}),      # vem por Loja.Texto
        _comp("Loja.Testes.Apoio", "4.0.0", {"id": "MIT"}, escopo="excluded"),
        _comp("Loja.Solto", "1.0.0"),                                     # ninguem aponta para ele, e nao traz licenca
        _comp("Loja.Dupla", "3.0.0", "MIT OR Apache-2.0"),
    ],
    "dependencies": [
        {"ref": "Loja@1.0.0", "dependsOn": ["pkg:nuget/Loja.Json@13.0.1", "pkg:nuget/Loja.Http@2.0.0",
                                            "pkg:nuget/Loja.Testes.Apoio@4.0.0", "pkg:nuget/Loja.Dupla@3.0.0"]},
        {"ref": "pkg:nuget/Loja.Json@13.0.1", "dependsOn": ["pkg:nuget/Loja.Texto@1.1.0"]},
        {"ref": "pkg:nuget/Loja.Http@2.0.0", "dependsOn": ["pkg:nuget/Loja.Texto@1.1.0", "pkg:nuget/Nao.Esta.No.Sbom@1.0.0"]},
        {"ref": "pkg:nuget/Loja.Texto@1.1.0", "dependsOn": ["pkg:nuget/Loja.Fundo@0.9.0", "pkg:nuget/Loja.Json@13.0.1"]},   # com volta
    ],
}
RESUMO = B.resumo_do_sbom(SBOM)
POR_NOME = {c["nome"]: c for c in RESUMO["componentes"]}


def test_resumo_separa_direto_de_transitivo_e_diz_por_onde_o_transitivo_entra():
    assert [n for n, c in POR_NOME.items() if c["direto"]] == ["Loja.Dupla", "Loja.Http", "Loja.Json", "Loja.Testes.Apoio"]
    assert POR_NOME["Loja.Texto"]["via"] == ["Loja.Http", "Loja.Json"] and POR_NOME["Loja.Fundo"]["via"] == ["Loja.Http", "Loja.Json"]
    assert POR_NOME["Loja.Json"]["via"] == []                              # direto nao tem "via", mesmo com o ciclo do grafo
    assert POR_NOME["Loja.Solto"]["direto"] is False and POR_NOME["Loja.Solto"]["via"] == []


def test_resumo_conta_as_licencas_como_o_pacote_declara_e_marca_o_que_e_de_build_ou_teste():
    assert RESUMO["licencas"] == [("MIT", 3), (B.SEM_LICENCA, 1), ("Apache-2.0", 1), ("MIT OR Apache-2.0", 1), ("Unknown - See URL", 1)]
    assert [n for n, c in POR_NOME.items() if c["desenvolvimento"]] == ["Loja.Testes.Apoio"]
    assert B.conhecida("MIT") and not B.conhecida("Unknown - See URL") and not B.conhecida(B.SEM_LICENCA) and not B.conhecida("NOASSERTION")
    assert RESUMO["formato"] == "CycloneDX 1.6" and RESUMO["temGrafo"]


def test_sem_o_grafo_o_resumo_nao_inventa_direto_nem_transitivo():
    r = B.resumo_do_sbom({k: v for k, v in SBOM.items() if k != "dependencies"})
    assert not r["temGrafo"] and all(c["direto"] is None and c["via"] is None for c in r["componentes"])
    h = B.secao(r)
    assert "não traz quem depende de quem" in h and "data-sb-f='direto'" not in h and "diretos: o produto" not in h
    assert h.count("o SBOM não diz") == len(r["componentes"])


def test_sem_componente_raiz_declarado_o_direto_sai_das_entradas_do_grafo_que_nao_sao_componente():
    r = B.resumo_do_sbom({**SBOM, "metadata": {}})
    assert {c["nome"] for c in r["componentes"] if c["direto"]} == {"Loja.Json", "Loja.Http", "Loja.Testes.Apoio", "Loja.Dupla"}
    so_componentes = {**SBOM, "metadata": {}, "dependencies": SBOM["dependencies"][1:3]}      # nenhuma entrada de fora
    r = B.resumo_do_sbom(so_componentes)
    assert {c["nome"] for c in r["componentes"] if c["direto"]} == {"Loja.Json", "Loja.Http", "Loja.Fundo", "Loja.Testes.Apoio",
                                                                    "Loja.Solto", "Loja.Dupla"}


def test_o_que_nao_e_sbom_nao_vira_resumo():
    for ruim in (None, [], {}, {"components": []}, {"components": "x"}):
        assert B.resumo_do_sbom(ruim) is None
    assert B.secao(None) == ""


def test_a_secao_mostra_os_numeros_as_licencas_e_a_tabela_com_o_caminho():
    h = B.secao(RESUMO)
    for parte in ("<b>7</b><span>componentes</span>", "<b>4</b><span>diretos: o produto referencia</span>",
                  "<b>3</b><span>transitivos: vieram junto</span>", "<b>1</b><span>só de build ou teste</span>",
                  "<b>3</b><span>licenças diferentes</span>", "<b>2</b><span>sem licença conhecida</span>",
                  "via Loja.Http, Loja.Json", "transitivo, sem caminho no SBOM", "build ou teste", "CycloneDX 1.6"):
        assert parte in h, parte
    assert h.count("<tr data-sb=") == 7 and h.count("<span class=sb-selo>conferir</span>") == 2
    assert "data-sb-tipo='transitivo sem'" in h and "data-sb-tipo='direto dev'" in h


def test_a_secao_escapa_o_que_vem_do_sbom_e_resume_caminho_longo():
    muitos = {**SBOM, "components": [_comp(f"Loja.D{i}", "1.0.0", {"id": "MIT"}) for i in range(5)]
              + [_comp("<img src=x onerror=alert(1)>", "1.0.0", {"name": "<b>lic</b>"})],
              "dependencies": [{"ref": "Loja@1.0.0", "dependsOn": [f"pkg:nuget/Loja.D{i}@1.0.0" for i in range(5)]}]
              + [{"ref": f"pkg:nuget/Loja.D{i}@1.0.0", "dependsOn": ["pkg:nuget/<img src=x onerror=alert(1)>@1.0.0"]} for i in range(5)]}
    h = B.secao(B.resumo_do_sbom(muitos))
    assert "<img" not in h and "<b>lic</b>" not in h and "&lt;img" in h
    assert "via Loja.D0, Loja.D1, Loja.D2 e mais 2" in h and "title='Loja.D0, Loja.D1, Loja.D2, Loja.D3, Loja.D4'" in h


def _envelope() -> dict:
    etapas = [*_resultados()[:2], ("sbom", Resultado("cyclonedx-dotnet", "sbom", Estado.OK, 2.0, "7 componentes"))]
    return E.montar(_corrida(), etapas, VEREDITO, [("depsnitch", "0" * 40)])


def test_o_cartao_entra_na_aba_do_sbom_antes_da_lista_de_achados_e_so_com_o_resumo(tmp_path):
    env = _envelope()
    com = RE.gerar(env, tmp_path / "com.html", sbom=RESUMO).read_text(encoding="utf-8")
    sem = RE.gerar(env, tmp_path / "sem.html").read_text(encoding="utf-8")
    aba = com.split("id='aba-sbom'")[1].split("</section>")[0]
    assert "<div class='cartao largo sbx'>" in aba and aba.index("cartao largo sbx") < aba.index("ferr-barra")
    assert com.count("cartao largo sbx") == 1 and "cartao largo sbx" not in sem
    assert ".sb-tiles" in com and ".sb-tiles" not in sem and "sb-busca" not in sem


def test_relatorio_refeito_le_o_sbom_da_pasta_e_sbom_ilegivel_nao_derruba(tmp_path):
    (tmp_path / E.ARQUIVO).write_text(json.dumps(_envelope()), encoding="utf-8")
    assert "cartao largo sbx" not in RE.refazer(tmp_path)[0].read_text(encoding="utf-8")
    (tmp_path / RE.ARQUIVO_DO_SBOM).write_text(json.dumps(SBOM), encoding="utf-8")
    assert "<b>7</b><span>componentes</span>" in RE.refazer(tmp_path)[0].read_text(encoding="utf-8")
    (tmp_path / RE.ARQUIVO_DO_SBOM).write_text("quebrado", encoding="utf-8")
    assert "cartao largo sbx" not in RE.refazer(tmp_path)[0].read_text(encoding="utf-8")


def test_o_nome_do_arquivo_do_sbom_e_o_mesmo_que_a_etapa_grava():
    from depsnitch import correcao
    assert RE.ARQUIVO_DO_SBOM == correcao.SBOM
