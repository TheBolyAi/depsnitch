"""Pontos quentes (AB#10959, ADR-0056): o que deve muito e muda sempre."""
from __future__ import annotations

import os
import subprocess

from depsnitch import etapa_estrutura as EE
from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import mudancas as M

LOG = "\n".join([
    "@@" + "a" * 40, "", "10\t2\tsrc/Loja/Pedido.cs", "1\t1\tsrc/Loja/Cliente.cs", "-\t-\tdocs/logo.png",
    "@@" + "b" * 40, "", "30\t5\tsrc/Loja/Pedido.cs", "3\t0\tREADME.md",
    "@@" + "c" * 40, "", "1\t0\tsrc/Loja/Pedido.cs", "7\t7\tsrc\\Loja\\Limpo.cs",
])


def _tipo(nome: str, arquivo, divida: float, cx=None, linhas: int = 10, gerado: bool = False) -> dict:
    return {"nome": nome, "arquivo": arquivo, "dividaMinutos": divida, "maiorComplexidadeDeFonte": cx, "pontosDeSequencia": linhas, "gerado": gerado}


DOC = {"tipos": [
    _tipo("Loja.Pedido", "src/Loja/Pedido.cs", 120, cx=22, linhas=200), _tipo("Loja.ItemDoPedido", "src/Loja/Pedido.cs", 30, cx=4, linhas=40),
    _tipo("Loja.Cliente", "src/Loja/Cliente.cs", 600, cx=40), _tipo("Loja.Limpo", "src/Loja/Limpo.cs", 0, cx=2),
    _tipo("Loja.Parado", "src/Loja/Parado.cs", 9000, cx=90), _tipo("Loja.Gerado", "src/Loja/Pedido.cs", 500, gerado=True),
    _tipo("Loja.SemArquivo", None, 50),
]}


def test_o_log_vira_mudancas_e_linhas_por_arquivo_sem_ler_autor():
    por_arquivo, commits = M.ler_log(LOG)
    assert commits == 3
    assert por_arquivo["src/Loja/Pedido.cs"] == {"mudancas": 3, "linhas": 48}
    assert por_arquivo["docs/logo.png"] == {"mudancas": 1, "linhas": 0}                 # binario: conta a mudanca, zero linha
    assert por_arquivo["src/Loja/Limpo.cs"] == {"mudancas": 1, "linhas": 14}            # a barra vira a do repositorio
    assert M.ler_log("") == ({}, 0) and M.ler_log(None) == ({}, 0)
    assert "%an" not in " ".join(M.FORMATO_DO_LOG) and "%ae" not in " ".join(M.FORMATO_DO_LOG)


def test_o_ponto_quente_e_o_que_deve_e_muda_e_o_que_so_deve_fica_de_fora():
    linhas = M.pontos_quentes(DOC, M.ler_log(LOG)[0])
    assert [l["arquivo"] for l in linhas] == ["src/Loja/Cliente.cs", "src/Loja/Pedido.cs", "src/Loja/Limpo.cs"]
    pedido = linhas[1]
    assert (pedido["mudancas"], pedido["linhasMexidas"], pedido["dividaMinutos"], pedido["maiorComplexidade"]) == (3, 48, 150, 22)
    assert pedido["tipos"] == 2 and pedido["linhasLogicas"] == 240 and pedido["pontuacao"] == 450    # o gerado nao entra
    assert linhas[0]["pontuacao"] == 600 and linhas[2]["pontuacao"] == 0                             # mexido e sem divida: no fim
    assert "src/Loja/Parado.cs" not in [l["arquivo"] for l in linhas]                                # deve muito, mas ninguem mexe


def test_a_lista_tem_teto_e_a_ordem_nao_depende_da_entrada():
    doc = {"tipos": [_tipo(f"Loja.T{i}", f"src/T{i}.cs", 10) for i in range(50)]}
    por = {f"src/T{i}.cs": {"mudancas": 1, "linhas": 1} for i in range(50)}
    assert len(M.pontos_quentes(doc, por)) == M.QUANTOS and len(M.pontos_quentes(doc, por, quantos=5)) == 5
    assert M.pontos_quentes({"tipos": list(reversed(doc["tipos"]))}, por) == M.pontos_quentes(doc, por)


def test_o_periodo_conta_a_partir_do_commit_e_nao_de_hoje():
    assert M.desde("2026-12-01T10:00:00-03:00") == "2025-12-01"
    assert M.desde("2026-03-31T10:00:00-03:00") == "2025-03-28"          # dia que nao existe em todo mes vira 28
    assert M.desde("2026-01-15T00:00:00Z", meses=3) == "2025-10-15"
    assert M.desde("") == "" and M.desde("ontem") == ""


def _git(pasta, *args):
    amb = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@exemplo.invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@exemplo.invalid",
           "GIT_AUTHOR_DATE": "2026-11-20T10:00:00", "GIT_COMMITTER_DATE": "2026-11-20T10:00:00"}
    r = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "core.autocrlf=false", *args], cwd=pasta, capture_output=True, text=True,
                       env={**os.environ, **amb})
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_num_repositorio_de_verdade_a_etapa_le_o_historico_e_cruza_com_a_divida(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "src").mkdir()
    for i in range(3):
        (tmp_path / "src" / "Pedido.cs").write_text(f"// versao {i}\n", encoding="utf-8", newline="\n")
        _git(tmp_path, "add", "-A")
        _git(tmp_path, "commit", "-q", "-m", f"mudanca {i}")
    doc = {"tipos": [_tipo("Loja.Pedido", "src/Pedido.cs", 60, cx=12)]}
    pq = EE.pontos_quentes_do_repositorio(tmp_path, doc)
    assert pq["estado"] == "ok" and pq["commits"] == 3 and pq["janelaMeses"] == 12 and pq["desde"] == "2025-11-20"
    assert pq["historicoParcial"] is False and pq["arquivosAlterados"] == 1
    assert pq["arquivos"] == [{"arquivo": "src/Pedido.cs", "mudancas": 3, "linhasMexidas": 5, "dividaMinutos": 60, "maiorComplexidade": 12,
                               "linhasLogicas": 10, "tipos": 1, "pontuacao": 180}]
    assert "t@exemplo.invalid" not in str(pq)


def test_fora_de_um_repositorio_git_a_etapa_nao_cai_e_diz_que_nao_calculou(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))      # a pasta de teste nao pode herdar um repositorio de cima
    pq = EE.pontos_quentes_do_repositorio(tmp_path, DOC)
    assert pq["estado"] == "indisponivel" and pq["motivo"]
    assert "Não calculado nesta corrida" in RA.pontos_quentes_html({"pontosQuentes": pq})


def _doc_com(arquivos, **mais) -> dict:
    return {"pontosQuentes": {"estado": "ok", "janelaMeses": 12, "desde": "2025-12-01", "commits": 40, "arquivosAlterados": 9,
                              "historicoParcial": False, "arquivos": arquivos, **mais}}


def test_o_cartao_mostra_o_periodo_a_tabela_e_explica_a_ordem():
    h = RA.pontos_quentes_html(_doc_com(M.pontos_quentes(DOC, M.ler_log(LOG)[0])))
    for parte in ("<h3>Pontos quentes</h3>", "desde 2025-12-01", "<b>40</b> commits", "<b>9</b> arquivos alterados",
                  "src/Loja/Cliente.cs", "Ordenado por mudanças vezes dívida", "nenhum nome de autor é lido"):
        assert parte in h, parte
    assert h.index("Cliente.cs") < h.index("Pedido.cs") < h.index("Limpo.cs") and h.count("<tr><td class='arq-nome mono'>") == 3


def test_o_cartao_avisa_historico_incompleto_lista_vazia_e_documento_antigo_fica_sem_cartao():
    assert "clone raso" in RA.pontos_quentes_html(_doc_com([], historicoParcial=True))
    assert "Nenhum arquivo de código do produto mudou no período" in RA.pontos_quentes_html(_doc_com([]))
    assert RA.pontos_quentes_html({}) == "" and RA.pontos_quentes_html({"pontosQuentes": None}) == ""
    so_limpo = [l for l in M.pontos_quentes(DOC, M.ler_log(LOG)[0]) if l["dividaMinutos"] == 0]
    assert "Nenhum dos arquivos que mudaram tem dívida" in RA.pontos_quentes_html(_doc_com(so_limpo))


def test_o_cartao_escapa_o_nome_do_arquivo():
    feio = [{"arquivo": "<img src=x>.cs", "mudancas": 1, "linhasMexidas": 1, "dividaMinutos": 5, "maiorComplexidade": None, "linhasLogicas": 1,
             "tipos": 1, "pontuacao": 5}]
    h = RA.pontos_quentes_html(_doc_com(feio))
    assert "<img" not in h and "&lt;img src=x&gt;.cs" in h
