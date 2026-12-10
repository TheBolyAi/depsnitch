"""Linha de base (AB#10907, ADR-0022): qual e o commit base, o cache do que foi lido dele, e a etapa `estrutura`
gravando a arquitetura da base ao lado da do commit analisado.

Os testes de `descobrir` usam repositorios git de verdade, criados numa pasta temporaria. Os da etapa trocam a
leitura do produto (build e extrator) por uma funcao que devolve a estrutura da fixture.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from depsnitch import etapa_estrutura as E
from depsnitch import linha_de_base as LB
from depsnitch import nucleo
from depsnitch import relatorio_arquitetura as RA
from depsnitch.arquitetura import analise
from depsnitch.arquitetura import camadas as CAM
from depsnitch.linha_de_base import Base
from depsnitch.nucleo import Estado

FIXTURE = Path(__file__).parent / "fixtures" / "arq"
ESTRUTURA = json.loads((FIXTURE / "estrutura.json").read_text(encoding="utf-8"))


def _git(pasta: Path, *args: str) -> str:
    base = ["git", "-c", "user.name=fx", "-c", "user.email=fx@example.invalid", "-c", "core.autocrlf=false"]
    return subprocess.run(base + list(args), cwd=pasta, capture_output=True, text=True, check=True).stdout.strip()


def _commit(pasta: Path, nome: str) -> str:
    (pasta / f"{nome}.txt").write_text(nome + "\n", encoding="utf-8")
    _git(pasta, "add", "-A")
    _git(pasta, "commit", "-q", "-m", nome)
    return _git(pasta, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    raiz = tmp_path / "meu produto"                      # espaco no nome, de proposito
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "main")
    _commit(raiz, "c1")
    yield raiz
    nucleo.apagar_arvore(tmp_path)


# ------------------------------------------------------------------ qual e o commit base
def test_branch_que_saiu_da_main_tem_como_base_o_commit_de_onde_saiu(repo):
    na_main = _commit(repo, "c2")
    _git(repo, "checkout", "-q", "-b", "minha-feature")
    _commit(repo, "f1")
    cabeca = _commit(repo, "f2")
    assert LB.descobrir(repo, cabeca) == Base(commit=na_main, ramo="main")


def test_a_main_andou_depois_a_base_continua_sendo_o_ponto_de_saida(repo):
    saida = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", "minha-feature")
    cabeca = _commit(repo, "f1")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "c2")                                  # a main andou sem a branch
    assert LB.descobrir(repo, cabeca).commit == saida


def test_no_commit_da_branch_principal_nao_ha_base_e_o_motivo_diz_isso(repo):
    base = LB.descobrir(repo, _git(repo, "rev-parse", "HEAD"))
    assert not base and base.ramo == "main"
    assert base.motivo == "o commit analisado ja esta em main: nao ha branch para comparar"


def _copia_de_pasta_que_esta_na_branch(repo: Path, tmp_path: Path, branch: str) -> Path:
    """Clona uma pasta que esta em `branch`: no clone, `origin/HEAD` aponta para essa branch, e nao para a main."""
    _git(repo, "checkout", "-q", branch)
    clone = tmp_path / "copia"
    _git(tmp_path, "clone", "-q", str(repo), str(clone))
    assert _git(clone, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") == f"origin/{branch}"
    return clone


def test_copia_de_pasta_que_ja_esta_na_branch_analisada_compara_com_a_main(repo, tmp_path):
    """AB#10967: `origin/HEAD` do clone e a propria branch analisada; a base tem de ser procurada na main."""
    na_main = _commit(repo, "c2")
    _git(repo, "checkout", "-q", "-b", "feature/tela-nova")
    cabeca = _commit(repo, "f1")
    clone = _copia_de_pasta_que_esta_na_branch(repo, tmp_path, "feature/tela-nova")
    assert LB.descobrir(clone, cabeca) == Base(commit=na_main, ramo="origin/main")


def test_copia_na_propria_branch_sem_main_nem_master_diz_por_que_nao_comparou(tmp_path):
    raiz = tmp_path / "produto"
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "desenvolvimento")
    _commit(raiz, "c1")
    _git(raiz, "checkout", "-q", "-b", "feature/tela-nova")
    cabeca = _commit(raiz, "f1")
    clone = _copia_de_pasta_que_esta_na_branch(raiz, tmp_path, "feature/tela-nova")
    _git(clone, "branch", "-q", "-D", "-r", "origin/desenvolvimento")
    base = LB.descobrir(clone, cabeca)
    assert not base and base.ramo == "origin/feature/tela-nova"
    assert "que o repositorio aponta como branch principal" in base.motivo and "nao achei main nem master" in base.motivo
    nucleo.apagar_arvore(tmp_path)


def test_commit_que_esta_mesmo_na_principal_nao_e_comparado_com_uma_master_antiga(repo):
    """A segunda tentativa so vale quando a branch apontada nao e main nem master: aqui e, e a resposta e 'nao ha o que comparar'."""
    _git(repo, "branch", "-q", "master")                 # uma master velha, parada no primeiro commit
    cabeca = _commit(repo, "c2")
    base = LB.descobrir(repo, cabeca)
    assert not base and base.motivo == "o commit analisado ja esta em main: nao ha branch para comparar"


def test_a_branch_principal_e_a_que_o_remoto_aponta(repo, tmp_path):
    """Com `origin/HEAD`, vale ele, mesmo havendo um `main` local mais novo: e o que o revisor ve no servidor."""
    servidor = tmp_path / "servidor.git"
    _git(tmp_path, "clone", "-q", "--bare", str(repo), str(servidor))
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", str(servidor), str(clone))
    no_servidor = _git(clone, "rev-parse", "origin/main")
    _commit(clone, "local-ainda-nao-enviado")            # main local a frente do servidor
    _git(clone, "checkout", "-q", "-b", "minha-feature")
    cabeca = _commit(clone, "f1")
    assert LB.descobrir(clone, cabeca) == Base(commit=no_servidor, ramo="origin/main")


def test_repositorio_com_master_e_sem_main_usa_master(tmp_path):
    raiz = tmp_path / "antigo"
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "master")
    saida = _commit(raiz, "c1")
    _git(raiz, "checkout", "-q", "-b", "f")
    assert LB.descobrir(raiz, _commit(raiz, "f1")) == Base(commit=saida, ramo="master")
    nucleo.apagar_arvore(tmp_path)


def test_sem_branch_principal_nao_ha_base(tmp_path):
    raiz = tmp_path / "solto"
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "desenvolvimento")
    base = LB.descobrir(raiz, _commit(raiz, "c1"))
    assert not base and base.motivo.startswith("nao achei a branch principal")
    nucleo.apagar_arvore(tmp_path)


def test_historias_sem_ancestral_comum_nao_tem_base(repo):
    _git(repo, "checkout", "-q", "--orphan", "outra-historia")
    base = LB.descobrir(repo, _commit(repo, "o1"))
    assert not base and "nao tem ancestral em comum com main" in base.motivo


# ------------------------------------------------------------------ o cache
@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv(LB.VARIAVEL_DO_CACHE, str(tmp_path / "cache"))
    return tmp_path / "cache"


def test_a_chave_muda_com_o_commit_com_a_solution_e_com_o_extrator():
    a = LB.chave("c1", "Loja.sln", "v1")
    assert a == LB.chave("c1", "Loja.sln", "v1") and len(a) == 32
    assert len({a, LB.chave("c2", "Loja.sln", "v1"), LB.chave("c1", "Outra.sln", "v1"), LB.chave("c1", "Loja.sln", "v2")}) == 4
    assert LB.chave("c1", "src\\Loja.sln", "v1") == LB.chave("c1", "src/Loja.sln", "v1")     # a barra nao muda a chave


def test_o_que_foi_gravado_volta_igual(cache):
    assert LB.ler("k1", lambda d: "") is None                                  # cache vazio
    assert LB.gravar("k1", {"commit": "c1", "estrutura": {"x": 1}})
    assert LB.ler("k1", lambda d: "") == {"formato": LB.FORMATO, "commit": "c1", "estrutura": {"x": 1}}
    assert [p.name for p in cache.iterdir()] == ["k1.json"]                    # sem arquivo provisorio sobrando


@pytest.mark.parametrize("conteudo", ["{ isto nao e json", "[1, 2]", '{"formato": "outro/9", "estrutura": {}}'])
def test_cache_estragado_e_descartado_e_apagado(cache, conteudo):
    cache.mkdir()
    (cache / "k1.json").write_text(conteudo, encoding="utf-8")
    assert LB.ler("k1", lambda d: "") is None and not (cache / "k1.json").exists()


def test_cache_que_o_chamador_recusa_e_apagado(cache):
    LB.gravar("k1", {"estrutura": {}})
    assert LB.ler("k1", lambda d: "sem assemblies") is None and not (cache / "k1.json").exists()


def test_a_pasta_do_cache_vem_da_variavel_ou_da_pasta_do_usuario(monkeypatch, tmp_path):
    monkeypatch.setenv(LB.VARIAVEL_DO_CACHE, str(tmp_path / "x"))
    assert LB.pasta_do_cache() == tmp_path / "x"
    monkeypatch.delenv(LB.VARIAVEL_DO_CACHE)
    assert LB.pasta_do_cache().parts[-2:] == ("depsnitch", "linhas-de-base")


def test_a_versao_do_leitor_muda_com_o_fonte_e_nao_com_o_fim_de_linha(tmp_path):
    projeto = tmp_path / "Extrator"
    (projeto / "bin").mkdir(parents=True)
    (projeto / "A.cs").write_bytes(b"class A {}\n")
    (projeto / "Extrator.csproj").write_bytes(b"<Project/>\n")
    (projeto / "bin" / "lixo.cs").write_bytes(b"nao conta")
    v1 = LB.versao_do_leitor(projeto)
    (projeto / "A.cs").write_bytes(b"class A {}\r\n")              # o mesmo fonte, baixado no Windows
    (projeto / "bin" / "lixo.cs").write_bytes(b"mudou")           # saida de build nao e fonte
    assert LB.versao_do_leitor(projeto) == v1
    (projeto / "A.cs").write_bytes(b"class A { int x; }\n")
    assert LB.versao_do_leitor(projeto) != v1


# ------------------------------------------------------------------ na base, camada vazia nao e erro
def test_na_base_a_camada_que_ainda_nao_existe_fica_vazia_em_vez_de_dar_erro():
    tipos = {"A.X": {"assembly": "A", "namespace": "A"}}
    camadas = {"a": {"assemblies": ["A"]}, "nova": {"assemblies": ["AindaNaoExiste"]}, "tambem_a": {"namespaces": ["A"]}}
    with pytest.raises(CAM.ErroDeCamadas):
        CAM.classificar(tipos, camadas)
    assert CAM.classificar(tipos, camadas, exigir=False) == {"A.X": "a"}       # em duas camadas: fica na primeira
    doc = analise.analisar(ESTRUTURA, camadas={"nova": {"assemblies": ["AindaNaoExiste"], "namespaces": []}}, exigir_camadas=False)
    assert doc["camadas"][0]["tipos"] == 0 and doc["resumo"]["tiposSemCamada"] == len(doc["tipos"])


# ------------------------------------------------------------------ a etapa com a base
PERFIL = {"dotnet": {"solution": "P.sln"},
          "arquitetura": {"camadas": {"dominio": {"namespaces": ["Fx.Nucleo.Dominio"]}, "servicos": {"namespaces": ["Fx.Nucleo.Servicos"]}},
                          "proibido": [{"de": "servicos", "para": "dominio"}]}}


@pytest.fixture
def produto(tmp_path, monkeypatch):
    """Uma pasta com a solution, e a leitura do produto trocada pela estrutura da fixture."""
    alvo = tmp_path / "clone" / "alvo"
    alvo.mkdir(parents=True)
    (alvo / "P.sln").write_text("", encoding="utf-8")
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(E, "ler_produto", lambda pasta, perfil, arq: E.Leitura(estrutura=ESTRUTURA, projetos=3, gasto=1.0))
    return alvo


def test_sem_base_a_analise_sai_inteira_e_diz_por_que_nao_comparou(produto, tmp_path):
    saida = tmp_path / "saida"
    r = E.executar(produto, PERFIL, saida, Base(ramo="main", motivo="o commit analisado ja esta em main: nao ha branch para comparar"))
    doc = json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))
    assert r.estado is Estado.OK and not (saida / "arquitetura-base.json").exists()
    assert doc["linhaDeBase"] == {"estado": "semBase", "motivo": "o commit analisado ja esta em main: nao ha branch para comparar"}
    assert doc["comparacao"] == {"estado": "semBase"}
    assert all("estado" not in l for r in doc["regrasDeCamada"] for l in r["ligacoes"])   # sem base, nada e "novo" nem "existente"
    assert "sem linha de base: o commit analisado ja esta em main" in r.mensagem
    assert [a.name for a in r.artefatos] == ["estrutura.json", "arquitetura.json"]
    # quem chama a etapa sem dizer a base (um teste, uma ferramenta) tambem recebe a analise, sem base
    assert E.executar(produto, PERFIL, saida).estado is Estado.OK


def test_com_base_a_arquitetura_dela_e_gravada_com_as_regras_da_branch(produto, tmp_path, monkeypatch):
    """A base tem um assembly a menos que a branch. As camadas, a regra e os limiares sao os do perfil da branch."""
    na_base = {**ESTRUTURA, "assemblies": [a for a in ESTRUTURA["assemblies"] if a["nome"] != "Fx.Exe"]}
    monkeypatch.setattr(E, "estrutura_da_base", lambda alvo, perfil, base: ({"estrutura": na_base, "assembliesDeTeste": []}, "calculada", "", 2.0))
    saida = tmp_path / "saida"
    r = E.executar(produto, PERFIL, saida, Base(commit="b" * 40, ramo="origin/main"))
    doc = json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))
    base = json.loads((saida / "arquitetura-base.json").read_text(encoding="utf-8"))
    assert r.estado is Estado.OK and r.duracao_s == 3.0                         # o tempo da base entra na conta
    assert doc["linhaDeBase"] == {"estado": "comBase", "commit": "b" * 40, "ramo": "origin/main", "origem": "calculada"}
    assert "linhaDeBase" not in base
    assert base["resumo"]["assemblies"] == doc["resumo"]["assemblies"] - 1
    assert [c["nome"] for c in base["camadas"]] == ["dominio", "servicos"] and base["regrasDeCamada"][0]["de"] == "servicos"
    assert f"linha de base {'b' * 12} de origin/main (lida agora)" in r.mensagem
    assert [a.name for a in r.artefatos] == ["estrutura.json", "arquitetura.json", "arquitetura-base.json"]
    # o commit analisado sai igual ao de uma corrida sem base, a menos do campo novo
    sem = analise.analisar(ESTRUTURA, camadas=doc and E.configuracao.camadas_de_arquitetura(PERFIL),
                           proibido=E.configuracao.proibido_de_arquitetura(PERFIL))
    from depsnitch.arquitetura import comparacao
    assert {k: v for k, v in doc.items() if k not in ("linhaDeBase", "tendencia", "pontosQuentes", "mudamJuntos", "mudancasDeCodigo")} == comparacao.comparar(sem, base)
    # e a comparacao so acrescenta campos: tirando-os, e o documento de uma corrida sem base
    puro = analise.analisar(ESTRUTURA, camadas=E.configuracao.camadas_de_arquitetura(PERFIL),
                            proibido=E.configuracao.proibido_de_arquitetura(PERFIL))
    for r in doc["regrasDeCamada"]:
        r.pop("novas"), r.pop("corrigidas")
        for l in r["ligacoes"]:
            l.pop("estado")
    for item in [*doc["metodos"], *doc["tipos"]]:
        item.pop("cruzou"), item.pop("piorou")
    for t in doc["tipos"]:
        t.pop("novo"), t.pop("usaNovo")               # a comparacao de estrutura (AB#10943) tambem so acrescenta
    assert {k: v for k, v in doc.items() if k not in ("linhaDeBase", "comparacao", "tendencia", "pontosQuentes", "mudamJuntos", "mudancasDeCodigo")} == puro


def test_base_que_nao_deu_para_ler_nao_falha_a_etapa(produto, tmp_path, monkeypatch):
    monkeypatch.setattr(E, "estrutura_da_base", lambda alvo, perfil, base: (None, "", "nao consegui ler o commit base bbbbbbbbbbbb: build com erro", 9.0))
    saida = tmp_path / "saida"
    r = E.executar(produto, PERFIL, saida, Base(commit="b" * 40, ramo="main"))
    doc = json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))
    assert r.estado is Estado.OK and not (saida / "arquitetura-base.json").exists()
    assert doc["linhaDeBase"] == {"estado": "semBase", "commit": "b" * 40, "ramo": "main",
                                  "motivo": "nao consegui ler o commit base bbbbbbbbbbbb: build com erro"}
    assert doc["resumo"]["tipos"] == 23                                         # a analise do commit saiu inteira


def test_base_no_cache_nao_copia_nem_compila_nada(produto, cache, monkeypatch):
    base = Base(commit="b" * 40, ramo="main")
    chave = LB.chave(base.commit, "P.sln", LB.versao_do_leitor(E.PROJETO_DO_EXTRATOR))
    LB.gravar(chave, {"commit": base.commit, "solution": "P.sln", "estrutura": ESTRUTURA, "assembliesDeTeste": ["Fx.Testes"]})

    def nao_pode_rodar(*args, **kwargs):
        raise AssertionError("com a base no cache, nenhum processo pode ser chamado")
    monkeypatch.setattr(nucleo, "rodar", nao_pode_rodar)
    dados, origem, motivo, gasto = E.estrutura_da_base(produto, PERFIL, base)
    assert (origem, motivo, gasto) == ("cache", "", 0.0)
    assert dados["estrutura"] == ESTRUTURA and dados["assembliesDeTeste"] == ["Fx.Testes"]


def test_cache_sem_estrutura_valida_e_recusado_e_a_base_e_lida_de_novo(produto, cache, monkeypatch):
    base = Base(commit="b" * 40, ramo="main")
    chave = LB.chave(base.commit, "P.sln", LB.versao_do_leitor(E.PROJETO_DO_EXTRATOR))
    LB.gravar(chave, {"estrutura": {"esquema": "outro/9"}, "assembliesDeTeste": []})
    chamadas = []

    def rodar(cmd, cwd=None, timeout=0):
        chamadas.append(cmd[:3])
        return nucleo.Saida(1, "", "fatal: copia recusada no teste", 0.1)
    monkeypatch.setattr(nucleo, "rodar", rodar)
    dados, origem, motivo, _ = E.estrutura_da_base(produto, PERFIL, base)
    assert dados is None and "nao consegui copiar o commit base bbbbbbbbbbbb" in motivo
    assert ["git", "worktree", "add"] in chamadas and not (cache / f"{chave}.json").exists()


def test_leitura_incompleta_da_base_nao_entra_no_cache(produto, cache, monkeypatch):
    """Base com projeto sem assembly compilado: comparar com ela faria o tipo "aparecer" na branch sem ter aparecido."""
    base = Base(commit="b" * 40, ramo="main")

    def rodar(cmd, cwd=None, timeout=0):
        if cmd[:3] == ["git", "worktree", "add"]:
            copia = Path(cmd[5])
            copia.mkdir(parents=True)
            (copia / "P.sln").write_text("", encoding="utf-8")
        return nucleo.Saida(0, "", "", 0.1)
    monkeypatch.setattr(nucleo, "rodar", rodar)
    monkeypatch.setattr(E, "ler_produto", lambda pasta, perfil, arq: E.Leitura(estrutura=ESTRUTURA, sem_dll=["Fx.Novo/Fx.Novo.csproj"], gasto=4.0))
    dados, _, motivo, gasto = E.estrutura_da_base(produto, PERFIL, base)
    assert dados is None and "leitura incompleta do commit base" in motivo and "Fx.Novo/Fx.Novo.csproj" in motivo
    assert gasto >= 4.0 and not cache.exists()
    assert not (produto.parent / "base").exists()                              # a copia do commit base nao fica para tras


def test_base_sem_a_solution_diz_isso(produto, cache, monkeypatch):
    def rodar(cmd, cwd=None, timeout=0):
        if cmd[:3] == ["git", "worktree", "add"]:
            Path(cmd[5]).mkdir(parents=True)                                   # a copia existe, mas sem o P.sln
        return nucleo.Saida(0, "", "", 0.1)
    monkeypatch.setattr(nucleo, "rodar", rodar)
    dados, _, motivo, _ = E.estrutura_da_base(produto, PERFIL, Base(commit="b" * 40, ramo="main"))
    assert dados is None and motivo == "o commit base bbbbbbbbbbbb nao tem a solution P.sln"


# ------------------------------------------------------------------ o relatorio diz qual foi a base
def test_relatorio_diz_o_commit_base_e_de_onde_veio():
    com = RA.linha_de_base_html({"linhaDeBase": {"estado": "comBase", "commit": "abcdef0123456789", "ramo": "origin/main", "origem": "cache"}})
    assert "<code>abcdef012345</code>" in com and "<code>origin/main</code>" in com and "lida do cache desta máquina" in com
    agora = RA.linha_de_base_html({"linhaDeBase": {"estado": "comBase", "commit": "abcdef0123456789", "ramo": "main", "origem": "calculada"}})
    assert "lida agora, e guardada em cache" in agora


def test_relatorio_sem_base_diz_o_motivo_e_que_nada_foi_comparado():
    html = RA.linha_de_base_html({"linhaDeBase": {"estado": "semBase", "motivo": "o commit analisado ja esta em main: nao ha branch para comparar"}})
    assert "<b>Sem linha de base:</b> o commit analisado ja esta em main" in html and "Nada nesta aba foi comparado" in html
    assert RA.linha_de_base_html({}) == ""                                     # documento gravado antes da linha de base
    doc = {**analise.analisar(ESTRUTURA), "linhaDeBase": {"estado": "semBase", "motivo": "x"}}
    assert "Sem linha de base" in RA.secao(doc)


def test_a_base_e_medida_com_os_mesmos_numeros_da_divida_da_branch(produto, tmp_path, monkeypatch):
    monkeypatch.setattr(E, "estrutura_da_base", lambda alvo, perfil, base: ({"estrutura": ESTRUTURA, "assembliesDeTeste": []}, "cache", "", 0.0))
    perfil = {**PERFIL, "arquitetura": {**PERFIL["arquitetura"], "divida": {"horas_por_dia": 6, "minutos_por_ligacao_proibida": 45}}}
    saida = tmp_path / "saida"
    assert E.executar(produto, perfil, saida, Base(commit="b" * 40, ramo="main")).estado is Estado.OK
    doc = json.loads((saida / "arquitetura.json").read_text(encoding="utf-8"))
    base = json.loads((saida / "arquitetura-base.json").read_text(encoding="utf-8"))
    assert doc["divida"]["constantes"] == base["divida"]["constantes"]
    assert (doc["divida"]["constantes"]["horasPorDia"], doc["divida"]["constantes"]["minutosPorLigacaoProibida"]) == (6, 45)
    assert doc["divida"] == base["divida"]                              # a mesma estrutura, a mesma conta


def test_numero_da_divida_invalido_no_perfil_falha_antes_do_build(tmp_path, monkeypatch):
    (tmp_path / "P.sln").write_text("", encoding="utf-8")
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    monkeypatch.setattr(nucleo, "rodar", lambda *a, **k: (_ for _ in ()).throw(AssertionError("nao pode rodar")))
    r = E.executar(tmp_path, {"dotnet": {"solution": "P.sln"}, "arquitetura": {"divida": {"horas_por_dia": 30}}}, tmp_path / "saida")
    assert r.estado is Estado.FALHOU and "horas_por_dia nao pode passar de 24" in r.mensagem


def test_com_base_o_documento_traz_o_que_mudou_no_codigo(produto, tmp_path, monkeypatch):
    """ADR-0060: a base tem um assembly a menos; os metodos dele saem como novos, e nada sai como alterado."""
    na_base = {**ESTRUTURA, "assemblies": [a for a in ESTRUTURA["assemblies"] if a["nome"] != "Fx.Exe"]}
    monkeypatch.setattr(E, "estrutura_da_base", lambda alvo, perfil, base: ({"estrutura": na_base, "assembliesDeTeste": []}, "calculada", "", 2.0))
    E.executar(produto, PERFIL, tmp_path / "saida", Base(commit="b" * 40, ramo="origin/main"))
    m = json.loads((tmp_path / "saida" / "arquitetura.json").read_text(encoding="utf-8"))["mudancasDeCodigo"]
    assert m["estado"] == "comparado" and m["totais"]["metodosAlterados"] == 0 and m["totais"]["metodosRemovidos"] == 0
    assert m["totais"]["metodosNovos"] > 0 and {i["assembly"] for i in m["metodosNovos"]} == {"Fx.Exe"}
