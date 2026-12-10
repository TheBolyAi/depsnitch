"""Arquivos que mudam juntos (AB#77): pares de arquivos de codigo, de pastas diferentes, que aparecem no mesmo commit."""
from __future__ import annotations

from depsnitch import etapa_estrutura as EE
from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import mudancas as M
from testes.test_pontos_quentes import _git, _tipo


def _log(*commits: list[str]) -> str:
    linhas = []
    for i, arquivos in enumerate(commits):
        linhas += [f"@@{i:040d}", ""] + [f"1\t1\t{a}" for a in arquivos]
    return "\n".join(linhas)


DOC = {"tipos": [_tipo("Loja.Pedido", "src/Pedidos/Pedido.cs", 60), _tipo("Loja.Reserva", "src/Estoque/Reserva.cs", 0),
                 _tipo("Loja.Item", "src/Pedidos/Item.cs", 0), _tipo("Loja.Gerado", "src/Gerado/Cliente.cs", 0, gerado=True)]}
PEDIDO, RESERVA, ITEM, GERADO = "src/Pedidos/Pedido.cs", "src/Estoque/Reserva.cs", "src/Pedidos/Item.cs", "src/Gerado/Cliente.cs"


def test_cada_commit_vira_a_lista_dos_arquivos_dele():
    assert M.ler_commits(_log([PEDIDO, "README.md"], [], ["src\\Estoque\\Reserva.cs"])) == [[PEDIDO, "README.md"], [], [RESERVA]]


def test_par_de_pastas_diferentes_que_muda_junto_cinco_vezes_entra():
    r = M.mudam_juntos(DOC, M.ler_commits(_log(*[[PEDIDO, RESERVA]] * 5)))
    assert r["pares"] == [{"a": RESERVA, "b": PEDIDO, "juntos": 5, "mudancasA": 5, "mudancasB": 5, "fracao": 1.0}]
    assert (r["total"], r["commitsContados"], r["commitsGrandesIgnorados"]) == (1, 5, 0)


def test_quatro_vezes_nao_basta():
    assert M.mudam_juntos(DOC, M.ler_commits(_log(*[[PEDIDO, RESERVA]] * 4)))["pares"] == []


def test_menos_da_metade_das_mudancas_do_que_muda_menos_nao_entra():
    """Pedido mudou 11 vezes e Reserva 11; juntos, 5: menos da metade das de qualquer um."""
    commits = [[PEDIDO, RESERVA]] * 5 + [[PEDIDO]] * 6 + [[RESERVA]] * 6
    assert M.mudam_juntos(DOC, M.ler_commits(_log(*commits)))["pares"] == []
    # metade das do que muda menos: Reserva mudou 10 (5 junto), Pedido 30 -> entra
    commits = [[PEDIDO, RESERVA]] * 5 + [[PEDIDO]] * 25 + [[RESERVA]] * 5
    assert M.mudam_juntos(DOC, M.ler_commits(_log(*commits)))["pares"][0]["fracao"] == 0.5


def test_mesma_pasta_arquivo_que_nao_e_codigo_e_codigo_gerado_ficam_de_fora():
    commits = [[PEDIDO, ITEM, "docs/LEIAME.md", GERADO]] * 6
    assert M.mudam_juntos(DOC, M.ler_commits(_log(*commits)))["pares"] == []


def test_commit_grande_nao_conta_nem_para_o_par_nem_para_as_mudancas():
    grande = [PEDIDO, RESERVA] + [f"src/Outros/A{i}.cs" for i in range(29)]
    r = M.mudam_juntos(DOC, M.ler_commits(_log(*[grande] * 9, *[[PEDIDO, RESERVA]] * 4)))
    assert r["pares"] == [] and r["commitsGrandesIgnorados"] == 9 and r["commitsContados"] == 4


def test_num_repositorio_de_verdade_o_relatorio_mostra_o_par_e_quantas_vezes(tmp_path):
    """O criterio de aceite do card: dois arquivos de pastas diferentes que mudam juntos em 5 commits."""
    _git(tmp_path, "init", "-q")
    for pasta in ("src/Pedidos", "src/Estoque"):
        (tmp_path / pasta).mkdir(parents=True)
    for i in range(5):
        (tmp_path / PEDIDO).write_text(f"// versao {i}\n", encoding="utf-8", newline="\n")
        (tmp_path / RESERVA).write_text(f"// versao {i}\n", encoding="utf-8", newline="\n")
        _git(tmp_path, "add", "-A")
        _git(tmp_path, "commit", "-q", "-m", f"mudanca {i}")
    pq, mj = EE.historico_do_repositorio(tmp_path, DOC)
    assert pq["estado"] == mj["estado"] == "ok" and mj["commits"] == 5 and mj["historicoParcial"] is False
    assert [(p["a"], p["b"], p["juntos"]) for p in mj["pares"]] == [(RESERVA, PEDIDO, 5)]
    html = RA.mudam_juntos_html({"mudamJuntos": mj})
    assert "Arquivos que mudam juntos" in html and f"{RESERVA}<br>{PEDIDO}" in html and "<td class='num'>5</td>" in html
    assert "t@exemplo.invalid" not in str(mj)            # nenhum autor


def test_fora_de_um_repositorio_git_os_dois_dizem_que_nao_calcularam(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    pq, mj = EE.historico_do_repositorio(tmp_path, DOC)
    assert pq["estado"] == mj["estado"] == "indisponivel" and mj["motivo"]
    assert "Não calculado nesta corrida" in RA.mudam_juntos_html({"mudamJuntos": mj})


def test_cartao_sem_par_explica_a_regra_e_documento_antigo_fica_sem_cartao():
    mj = {"estado": "ok", "janelaMeses": 12, "desde": "2025-12-01", "commits": 40, "historicoParcial": True, "minimo": 5,
          "fracao": 0.5, "maximoPorCommit": 30, "commitsContados": 38, "commitsGrandesIgnorados": 2, "total": 0, "pares": []}
    html = RA.mudam_juntos_html({"mudamJuntos": mj})
    assert "Nenhum par no período" in html and "5 commits ou mais" in html and "2 de 40 ficaram de fora" in html
    assert "incompleto" in html
    assert RA.mudam_juntos_html({}) == ""


def test_cartao_escapa_o_nome_do_arquivo():
    mj = {"estado": "ok", "janelaMeses": 12, "desde": "2025-12-01", "commits": 5, "historicoParcial": False, "minimo": 5, "fracao": 0.5,
          "maximoPorCommit": 30, "commitsContados": 5, "commitsGrandesIgnorados": 0, "total": 1,
          "pares": [{"a": "src/<b>.cs", "b": "web/x.ts", "juntos": 5, "mudancasA": 5, "mudancasB": 5, "fracao": 1.0}]}
    assert "src/&lt;b&gt;.cs" in RA.mudam_juntos_html({"mudamJuntos": mj})
