"""Tendencia (AB#10917, ADR-0028): o ponto de uma corrida, o arquivo de historico commitado no repositorio do
produto, o registro pela linha de comando e o cartao do relatorio."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from depsnitch import __main__ as M
from depsnitch import etapa_estrutura as E
from depsnitch import historico as H
from depsnitch import nucleo
from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import analise
from depsnitch.nucleo import Estado

ESTRUTURA = json.loads((Path(__file__).parent / "fixtures" / "arq" / "estrutura.json").read_text(encoding="utf-8"))
DOC = analise.analisar(ESTRUTURA)
C1, C2, C3 = "1" * 40, "2" * 40, "3" * 40


def _ponto(commit, data, razao=0.10, nota="C", **outros):
    return {**H.ponto(DOC, commit, data), "razao": razao, "nota": nota, **outros}


def _arquivo(*pontos):
    return json.dumps({"formato": H.FORMATO, "pontos": list(pontos)})


# ------------------------------------------------------------------ o ponto
def test_o_ponto_tem_os_numeros_da_corrida_a_regua_e_nada_de_pessoal():
    p = H.ponto(DOC, C1, "2026-11-30T10:00:00-03:00")
    assert (p["commit"], p["data"], p["nota"], p["razao"]) == (C1, "2026-11-30T10:00:00-03:00", "C", 0.1006)
    assert (p["dividaMinutos"], p["linhasLogicas"], p["ciclosDeNamespace"], p["namespacesEmCiclo"]) == (120, 138, 1, 2)
    assert (p["tipos"], p["metodosAcimaDoLimiar"], p["tiposAcimaDoLimiar"], p["ligacoesProibidas"]) == (23, 0, 0, 0)
    assert p["regua"] == {"limiares": DOC["limiares"], "divida": DOC["divida"]["constantes"], "regrasDeCamada": 0}
    assert set(p) == {"data", "commit", "nota", "regua", *H.NUMEROS}     # nenhum campo a mais: nada de usuario, maquina ou caminho


def test_dois_pontos_tem_a_mesma_regua_so_se_limiares_numeros_e_regras_forem_iguais():
    a = H.ponto(DOC, C1, "2026-01-01")
    assert H.mesma_regua(a, H.ponto(DOC, C2, "2026-02-01"))
    assert not H.mesma_regua(a, H.ponto(analise.analisar(ESTRUTURA, limiares={"parametros": 3}), C2, "2026-02-01"))
    assert not H.mesma_regua(a, H.ponto(analise.analisar(ESTRUTURA, constantes_da_divida={"horasPorDia": 6}), C2, "2026-02-01"))
    camadas = {"d": {"assemblies": [], "namespaces": ["Fx.Nucleo.Dominio"]}, "s": {"assemblies": [], "namespaces": ["Fx.Nucleo.Servicos"]}}
    assert not H.mesma_regua(a, H.ponto(analise.analisar(ESTRUTURA, camadas=camadas, proibido=[("s", "d")]), C2, "2026-02-01"))


# ------------------------------------------------------------------ ler e registrar
def test_sem_arquivo_nao_ha_ponto_e_nao_e_erro():
    assert H.ler(None) == ([], "")


@pytest.mark.parametrize("texto, trecho", [
    ("{ isto nao e json", "nao e JSON valido"),
    ("[]", "nao esta no formato depsnitch-historico/1"),
    ('{"formato": "outro/9", "pontos": []}', "nao esta no formato"),
    ('{"formato": "depsnitch-historico/1"}', "nao tem a lista de pontos"),
    ('{"formato": "depsnitch-historico/1", "pontos": [{"commit": "abc"}]}', "o ponto 1 nao tem commit e data"),
    ('{"formato": "depsnitch-historico/1", "pontos": [{"commit": "abc", "data": "2026-01-01", "razao": "muita"}]}', "o ponto 1 tem numero que nao e numero"),
])
def test_arquivo_que_nao_serve_diz_o_motivo_e_nao_devolve_ponto(texto, trecho):
    pontos, problema = H.ler(texto)
    assert pontos == [] and trecho in problema


def test_os_pontos_saem_do_mais_antigo_para_o_mais_novo():
    pontos, problema = H.ler(_arquivo(_ponto(C2, "2026-03-01"), _ponto(C1, "2026-01-01"), _ponto(C3, "2026-02-01")))
    assert problema == "" and [p["commit"] for p in pontos] == [C1, C3, C2]


def test_registrar_num_repositorio_sem_arquivo_cria_a_serie():
    dados = json.loads(H.registrar(None, _ponto(C1, "2026-01-01")))
    assert dados["formato"] == H.FORMATO and [p["commit"] for p in dados["pontos"]] == [C1]


def test_registrar_o_mesmo_commit_de_novo_troca_o_ponto():
    texto = H.registrar(H.registrar(None, _ponto(C1, "2026-01-01", razao=0.10)), _ponto(C2, "2026-02-01"))
    de_novo = json.loads(H.registrar(texto, _ponto(C1, "2026-01-01", razao=0.08)))
    assert [(p["commit"], p["razao"]) for p in de_novo["pontos"]] == [(C1, 0.08), (C2, 0.10)]


def test_registrar_nao_grava_por_cima_de_arquivo_que_nao_serve():
    with pytest.raises(ValueError, match="nao e JSON valido"):
        H.registrar("{ estragado", _ponto(C1, "2026-01-01"))


def test_o_texto_gravado_e_estavel_e_termina_em_quebra_de_linha():
    a = H.registrar(None, _ponto(C1, "2026-01-01"))
    assert a.endswith("}\n") and H.registrar(a, _ponto(C1, "2026-01-01")) == a      # registrar igual nao muda o arquivo


# ------------------------------------------------------------------ a tendencia que vai para o documento
def test_sem_arquivo_a_tendencia_tem_so_o_ponto_desta_corrida():
    t = H.tendencia(None, DOC, C3, "2026-11-30")
    assert (t["estado"], t["pontos"], t["arquivo"]) == ("semHistorico", [], "depsnitch-historico.json")
    assert t["atual"]["commit"] == C3 and t["atual"]["nota"] == "C"


def test_arquivo_que_nao_serve_deixa_a_tendencia_ilegivel_com_o_motivo():
    t = H.tendencia("{ estragado", DOC, C3, "2026-11-30")
    assert t["estado"] == "ilegivel" and "nao e JSON valido" in t["motivo"] and t["pontos"] == [] and t["atual"]["commit"] == C3


def test_ponto_medido_com_outra_regua_sai_marcado():
    outra = {**_ponto(C1, "2026-01-01"), "regua": {"limiares": {"parametros": 3}, "divida": {}, "regrasDeCamada": 0}}
    t = H.tendencia(_arquivo(outra, _ponto(C2, "2026-02-01")), DOC, C3, "2026-11-30")
    assert t["estado"] == "comHistorico" and [(p["commit"], p["outraRegua"]) for p in t["pontos"]] == [(C1, True), (C2, False)]


# ------------------------------------------------------------------ a etapa le o arquivo do commit analisado
@pytest.fixture
def produto(tmp_path, monkeypatch):
    alvo = tmp_path / "clone" / "alvo"
    alvo.mkdir(parents=True)
    (alvo / "P.sln").write_text("", encoding="utf-8")
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(E, "ler_produto", lambda pasta, perfil, arq: E.Leitura(estrutura=ESTRUTURA, projetos=3))
    monkeypatch.setattr(E, "_commit_e_data", lambda pasta: (C3, "2026-11-30T12:00:00-03:00"))
    return alvo


def _rodar(produto, tmp_path):
    saida = tmp_path / "saida"
    r = E.executar(produto, {"dotnet": {"solution": "P.sln"}}, saida)
    return r, json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))


def test_a_etapa_poe_no_documento_os_pontos_do_arquivo_do_commit(produto, tmp_path):
    (produto / H.ARQUIVO).write_text(_arquivo(_ponto(C1, "2026-01-01"), _ponto(C2, "2026-02-01")), encoding="utf-8")
    r, doc = _rodar(produto, tmp_path)
    assert r.estado is Estado.OK and doc["tendencia"]["estado"] == "comHistorico"
    assert [p["commit"] for p in doc["tendencia"]["pontos"]] == [C1, C2]
    assert (doc["tendencia"]["atual"]["commit"], doc["tendencia"]["atual"]["data"]) == (C3, "2026-11-30T12:00:00-03:00")


def test_repositorio_sem_historico_nao_e_erro(produto, tmp_path):
    r, doc = _rodar(produto, tmp_path)
    assert r.estado is Estado.OK and doc["tendencia"]["estado"] == "semHistorico"


def test_historico_estragado_nao_falha_a_etapa(produto, tmp_path):
    (produto / H.ARQUIVO).write_text("{ estragado", encoding="utf-8")
    r, doc = _rodar(produto, tmp_path)
    assert r.estado is Estado.OK and doc["tendencia"]["estado"] == "ilegivel" and doc["resumo"]["tipos"] == 23


def test_historico_com_bom_e_lido(produto, tmp_path):
    """Arquivo gravado por editor do Windows, com a marca de UTF-8 no comeco."""
    (produto / H.ARQUIVO).write_bytes(b"\xef\xbb\xbf" +_arquivo(_ponto(C1, "2026-01-01")).encode("utf-8"))
    assert _rodar(produto, tmp_path)[1]["tendencia"]["estado"] == "comHistorico"


def test_commit_e_data_vem_do_git(tmp_path):
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=fx", "-c", "user.email=fx@example.invalid", *args], cwd=tmp_path,
                              capture_output=True, text=True, check=True).stdout.strip()
    git("init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("a\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "c1")
    commit, data = E._commit_e_data(tmp_path)
    assert commit == git("rev-parse", "HEAD") and data == git("show", "-s", "--format=%cI", "HEAD") and data[4] == "-"
    assert E._commit_e_data(tmp_path / "nao-existe") == ("", "")
    nucleo.apagar_arvore(tmp_path / ".git")


# ------------------------------------------------------------------ o registro pela linha de comando
def _com_tendencia(commit=C3, data="2026-11-30T12:00:00-03:00"):
    return {**DOC, "tendencia": H.tendencia(None, DOC, commit, data)}


def test_historico_grava_o_ponto_no_repositorio_do_dev_e_diz_para_commitar(tmp_path):
    gravou, o_que = M.registrar_no_historico(tmp_path, _com_tendencia())
    dados = json.loads((tmp_path / H.ARQUIVO).read_text(encoding="utf-8"))
    assert gravou and [p["commit"] for p in dados["pontos"]] == [C3]
    assert f"ponto do commit {C3[:12]} gravado em" in o_que and "git add depsnitch-historico.json" in o_que
    # o arquivo nao tem a pasta do dev, nem nada alem de numeros, commit e data
    assert str(tmp_path) not in (tmp_path / H.ARQUIVO).read_text(encoding="utf-8")


def test_historico_acrescenta_ao_arquivo_que_ja_existe(tmp_path):
    (tmp_path / H.ARQUIVO).write_text(_arquivo(_ponto(C1, "2026-01-01")), encoding="utf-8")
    assert M.registrar_no_historico(tmp_path, _com_tendencia())[0]
    assert [p["commit"] for p in json.loads((tmp_path / H.ARQUIVO).read_text(encoding="utf-8"))["pontos"]] == [C1, C3]


def test_historico_nao_grava_por_cima_de_arquivo_estragado(tmp_path):
    (tmp_path / H.ARQUIVO).write_text("{ estragado", encoding="utf-8")
    gravou, o_que = M.registrar_no_historico(tmp_path, _com_tendencia())
    assert not gravou and "nao e JSON valido" in o_que and "Corrija ou apague o arquivo" in o_que
    assert (tmp_path / H.ARQUIVO).read_text(encoding="utf-8") == "{ estragado"


@pytest.mark.parametrize("doc", [None, {}, {"tendencia": {}}])
def test_sem_o_documento_da_etapa_nao_ha_o_que_registrar(tmp_path, doc):
    gravou, o_que = M.registrar_no_historico(tmp_path, doc)
    assert not gravou and "a etapa estrutura nao terminou" in o_que and not (tmp_path / H.ARQUIVO).exists()


def test_sem_o_commit_analisado_nao_registra(tmp_path):
    assert not M.registrar_no_historico(tmp_path, _com_tendencia(commit="", data=""))[0]


def test_historico_com_perfil_e_recusado_antes_de_clonar(monkeypatch, capsys):
    monkeypatch.setattr(M.sys, "argv", ["depsnitch", "executar", "--perfil", "qualquer", "--historico"])
    monkeypatch.setattr(M, "_corrida_por_perfil", lambda args: (_ for _ in ()).throw(AssertionError("nao pode clonar")))
    with pytest.raises(SystemExit):
        M.main()
    assert "--historico so vale sem --perfil" in capsys.readouterr().err


# ------------------------------------------------------------------ o historico fora do repositorio, para a esteira (AB#154)
def test_com_o_arquivo_de_fora_a_etapa_le_dele_e_nao_do_commitado(produto, tmp_path):
    (produto / H.ARQUIVO).write_text(_arquivo(_ponto(C1, "2026-01-01")), encoding="utf-8")       # o commitado: nao vale
    de_fora = tmp_path / "artefato" / "historico.json"
    de_fora.parent.mkdir()
    de_fora.write_text(_arquivo(_ponto(C2, "2026-02-01")), encoding="utf-8")
    saida = tmp_path / "saida"
    E.executar(produto, {"dotnet": {"solution": "P.sln"}, "historicoArquivo": str(de_fora)}, saida)
    doc = json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))
    assert [p["commit"] for p in doc["tendencia"]["pontos"]] == [C2]
    assert str(tmp_path) not in json.dumps(doc["tendencia"])                                       # o caminho nao vai


def test_arquivo_de_fora_que_ainda_nao_existe_e_a_primeira_corrida(produto, tmp_path):
    saida = tmp_path / "saida"
    E.executar(produto, {"dotnet": {"solution": "P.sln"}, "historicoArquivo": str(tmp_path / "nao-existe.json")}, saida)
    assert json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))["tendencia"]["estado"] == "semHistorico"


def test_gravar_no_arquivo_de_fora_cria_a_pasta_e_nao_pede_commit(tmp_path):
    arquivo = tmp_path / "ci" / "cache" / "historico.json"
    gravou, o_que = M.gravar_ponto(arquivo, _com_tendencia())
    assert gravou and [p["commit"] for p in json.loads(arquivo.read_text(encoding="utf-8"))["pontos"]] == [C3]
    assert "git add" not in o_que and "Faca commit" not in o_que


def test_gravar_no_arquivo_de_fora_acrescenta_e_nao_estraga(tmp_path):
    arquivo = tmp_path / "historico.json"
    arquivo.write_text(_arquivo(_ponto(C1, "2026-01-01")), encoding="utf-8")
    assert M.gravar_ponto(arquivo, _com_tendencia())[0]
    assert [p["commit"] for p in json.loads(arquivo.read_text(encoding="utf-8"))["pontos"]] == [C1, C3]
    arquivo.write_text("{ estragado", encoding="utf-8")
    assert not M.gravar_ponto(arquivo, _com_tendencia())[0] and arquivo.read_text(encoding="utf-8") == "{ estragado"


def test_historico_e_historico_arquivo_juntos_sao_recusados_antes_de_clonar(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(M.sys, "argv", ["depsnitch", "executar", "--historico", "--historico-arquivo", str(tmp_path / "h.json")])
    monkeypatch.setattr(M, "_corrida_do_repositorio", lambda args: (_ for _ in ()).throw(AssertionError("nao pode copiar")))
    with pytest.raises(SystemExit):
        M.main()
    assert "nao os dois" in capsys.readouterr().err


def test_historico_arquivo_vale_tambem_com_perfil(monkeypatch, tmp_path):
    """Na esteira o depsnitch pode rodar com --perfil; o arquivo de fora nao depende do repositorio do dev."""
    visto = {}
    monkeypatch.setattr(M.sys, "argv", ["depsnitch", "executar", "--perfil", "qualquer", "--historico-arquivo", "rel/h.json"])
    monkeypatch.chdir(tmp_path)

    def corrida(args):
        visto["ok"] = True
        raise SystemExit(0)
    monkeypatch.setattr(M, "_corrida_por_perfil", corrida)
    with pytest.raises(SystemExit):
        M.main()
    assert visto == {"ok": True}


# ------------------------------------------------------------------ o cartao do relatorio
def _doc_com(*pontos, atual_razao=0.10):
    doc = {**DOC, "divida": {**DOC["divida"], "razao": atual_razao}}
    doc["tendencia"] = H.tendencia(_arquivo(*pontos) if pontos else None, doc, C3, "2026-11-30T12:00:00-03:00")
    return doc


def test_sem_historico_o_cartao_ensina_a_comecar():
    html = RA.tendencia_html(_doc_com())
    assert "ainda não tem histórico" in html and "python -m depsnitch executar --historico" in html and "<svg" not in html


def test_historico_ilegivel_o_cartao_diz_o_motivo():
    doc = {**DOC, "tendencia": H.tendencia("{ estragado", DOC, C3, "2026-11-30")}
    html = RA.tendencia_html(doc)
    assert "Não consegui ler o histórico" in html and "nao e JSON valido" in html and "<svg" not in html


def test_cartao_desenha_a_serie_e_diz_para_onde_a_divida_foi():
    html = RA.tendencia_html(_doc_com(_ponto(C1, "2026-01-15", razao=0.20, nota="D"), _ponto(C2, "2026-06-15", razao=0.14), atual_razao=0.10))
    assert "<b>Desde 2026-01-15, a razão de dívida desceu: de 20,0% para 10,0%.</b>" in html
    assert html.count("<circle") == 3 and "<polyline class='arq-serie'" in html
    assert "São 2 ponto(s) do <code>depsnitch-historico.json</code> deste repositório, mais esta corrida." in html
    # a tabela vem da mais nova para a mais antiga, com a corrida atual marcada
    assert html.index("esta corrida</span> 2026-11-30") < html.index("2026-06-15<div") < html.index("2026-01-15<div")
    assert "<b>D</b>" in html and "20,0%" in html


def test_cartao_diz_quando_a_divida_subiu_ou_ficou_igual():
    assert "a razão de dívida subiu: de 5,0% para 10,0%." in RA.tendencia_html(_doc_com(_ponto(C1, "2026-01-15", razao=0.05, nota="B")))
    assert "a razão de dívida ficou em 10,0%." in RA.tendencia_html(_doc_com(_ponto(C1, "2026-01-15", razao=0.10)))


def test_ponto_de_outra_regua_e_marcado_e_nao_entra_na_frase():
    outra = {**_ponto(C1, "2026-01-15", razao=0.02, nota="A"), "regua": {"limiares": {"parametros": 9}, "divida": {}, "regrasDeCamada": 0}}
    html = RA.tendencia_html(_doc_com(outra, _ponto(C2, "2026-06-15", razao=0.12)))
    assert "<b>1 ponto(s) foram medidos com outra régua</b>" in html
    assert "<span class='arq-selo arq-aviso'>régua diferente</span> 2026-01-15" in html
    assert "Desde 2026-06-15, a razão de dívida desceu: de 12,0% para 10,0%." in html     # compara com o primeiro da MESMA regua
    assert "class='arq-ponto arq-aviso'" in html


def test_so_com_pontos_de_outra_regua_o_cartao_nao_compara():
    outra = {**_ponto(C1, "2026-01-15"), "regua": {"limiares": {}, "divida": {}, "regrasDeCamada": 0}}
    assert "Ainda não há ponto anterior medido com a mesma régua" in RA.tendencia_html(_doc_com(outra))


def test_o_commit_desta_corrida_ja_registrado_nao_aparece_duas_vezes():
    html = RA.tendencia_html(_doc_com(_ponto(C1, "2026-01-15", razao=0.2), _ponto(C3, "2026-11-30T12:00:00-03:00", razao=0.10)))
    assert html.count("<circle") == 2 and html.count(C3[:12]) == 1 and "São 1 ponto(s)" in html


def test_documento_gravado_antes_da_tendencia_nao_ganha_o_cartao():
    assert RA.tendencia_html(DOC) == "" and "<h3>Tendência</h3>" not in RA.secao(DOC)
    assert "<h3>Tendência</h3>" in RA.secao(_doc_com())


@pytest.mark.skipif(__import__("os").environ.get("DEPSNITCH_TESTE_DOTNET") != "1",
                    reason="precisa do SDK do .NET; rode com DEPSNITCH_TESTE_DOTNET=1")
def test_duas_corridas_com_o_arquivo_de_fora_formam_a_serie(tmp_path):
    """De ponta a ponta, como na esteira (AB#154): a segunda corrida le o ponto que a primeira gravou, e nada vai para o repositorio."""
    import sys
    from testes.fixtures import criar_fx
    r = criar_fx.criar(tmp_path / "fx").repo
    (r / ".depsnitch.yml").write_text("nome: Loja\netapas: [estrutura]\ndotnet:\n  solution: src/Fx/Fx.csproj\n", encoding="utf-8")

    def git(*a):
        subprocess.run(["git", "-C", str(r), "-c", "user.name=fx", "-c", "user.email=fx@x.invalid", *a], check=True, capture_output=True)

    def rodar(n):
        p = subprocess.run([sys.executable, "-m", "depsnitch", "executar", "--repo", str(r), "--saida", str(tmp_path / f"s{n}"),
                            "--historico-arquivo", str(h)], capture_output=True, text=True, encoding="utf-8")
        assert p.returncode == 0, p.stdout + p.stderr
        assert "gravado em" in p.stdout and "git add" not in p.stdout

    h = tmp_path / "artefato" / "historico.json"
    git("add", "-A"); git("commit", "-qm", "cfg")
    rodar(1)
    (r / "leia.txt").write_text("x\n", encoding="utf-8"); git("add", "-A"); git("commit", "-qm", "c2")
    rodar(2)
    assert len(json.loads(h.read_text(encoding="utf-8"))["pontos"]) == 2
    t = json.loads(sorted((tmp_path / "s2").rglob("arquitetura.json"))[-1].read_text(encoding="utf-8"))["tendencia"]
    assert t["estado"] == "comHistorico" and len(t["pontos"]) == 1
    assert not (r / H.ARQUIVO).exists()
