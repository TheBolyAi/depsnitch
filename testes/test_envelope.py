"""O envelope (`envelope.json`): o que o schema aceita e recusa, e o que o depsnitch monta.

Duas partes:

1. o schema contra um envelope de exemplo escrito a mao (`fixtures/envelope/mockup.json`, dados
   ficticios): cada caso estraga uma coisa e o schema tem de recusar;
2. o envelope que o depsnitch monta a partir dos resultados das etapas.
"""
from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import depsnitch
from depsnitch import envelope, gates
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade

from .cenarios import CENARIOS, HOJE_FX, PERFIL_FX, apagar, executar

MOCKUP = Path(__file__).resolve().parent / "fixtures" / "envelope" / "mockup.json"
SEVS = ["critica", "alta", "media", "baixa", "nota"]


# =========================================================================== 1. o schema
@pytest.fixture(scope="module")
def exemplo() -> dict:
    env = json.loads(MOCKUP.read_text(encoding="utf-8"))
    env["schemaVersion"] = envelope.VERSAO_DO_SCHEMA
    return env


def _run(env, etapa):
    return next(r for r in env["achados"]["runs"] if r["properties"]["depsnitch/etapa"] == etapa)


def _etapa(env, id_):
    return next(e for e in env["etapas"] if e["id"] == id_)


def _sem_base(env):
    env["corrida"]["linhaDeBase"] = {"origem": "nenhuma", "estado": "semBase",
                                     "motivo": "corrida na branch padrao: nao ha o que comparar"}
    env["resumo"]["porEstadoDeBase"] = None
    for r in env["achados"]["runs"]:
        r["results"] = [x for x in r["results"] if x.get("baselineState") != "absent"]
        for x in r["results"]:
            x.pop("baselineState", None)


def _local(env, etapa):
    return _run(env, etapa)["results"][0]["locations"][0]["physicalLocation"]


ACEITOS = [
    ("OK-1", "o exemplo, como esta", lambda e: None),
    ("OK-2", "o mesmo envelope sem linha de base", _sem_base),
    ("OK-3", "arquivo do repositorio numa pasta chamada Users",
     lambda e: _local(e, "sast-dotnet")["artifactLocation"].update(uri="src/Users/UserController.cs")),
    ("OK-4", "arquivo do repositorio numa pasta chamada home",
     lambda e: _local(e, "sast-front")["artifactLocation"].update(uri="web/pages/home/index.tsx")),
    ("OK-5", "etapa de arquitetura", lambda e: _etapa(e, "segredos").update(categoria="arquitetura")),
    ("OK-6", "versoes da corrida", lambda e: e.update(versoes=[{"nome": "git", "versao": "2.47.0"}])),
]

RECUSADOS = [
    ("A1", "etapa falhou sem motivo", lambda e: _etapa(e, "segredos").update(estado="falhou")),
    ("A2", "naoCobre vazio", lambda e: _etapa(e, "iac")["alcance"].update(naoCobre=[])),
    ("A3", "commit do alvo curto", lambda e: e["corrida"]["alvo"].update(commit="a1b2c3d")),
    ("A4", "major desconhecida (2.0.0)", lambda e: e.update(schemaVersion="2.0.0")),
    ("A5", "etapa ok sem alcance", lambda e: _etapa(e, "sast-front").update(alcance=None)),
    # --- dado pessoal
    ("B1", "autor do commit no SARIF do gitleaks",
     lambda e: _run(e, "segredos")["results"][0]["partialFingerprints"].update(author="Fulano de Tal")),
    ("B2", "e-mail do autor em properties",
     lambda e: _run(e, "segredos")["results"][0]["properties"].update(email="fulano@exemplo.invalid")),
    ("B3", "mensagem do commit no SARIF do gitleaks",
     lambda e: _run(e, "segredos")["results"][1]["partialFingerprints"].update(commitMessage="ajuste rapido")),
    ("B4", "data do commit no SARIF do gitleaks (nome nao versionado)",
     lambda e: _run(e, "segredos")["results"][1]["partialFingerprints"].update(date="2026-01-02T03:04:05Z")),
    ("B5", "nome da maquina", lambda e: e["corrida"]["maquina"].update(nome="DESKTOP-EXEMPLO")),
    ("B6", "autor escondido num bloco qualquer (testes)",
     lambda e: e["testes"]["projetos"][0]["falhas"][0].update(autor="Fulano")),
    ("B7", "repositorio como caminho local",
     lambda e: e["corrida"]["alvo"].update(repositorio="E:/Fontes/pedidos-api")),
    ("B8", "repositorio com credencial na URL",
     lambda e: e["corrida"]["alvo"].update(repositorio="https://oauth2:FAKE-token@gitlab.exemplo/x/pedidos-api.git")),  # gitleaks:allow (valor falso de teste)
    ("B9", "uri absoluta num achado",
     lambda e: _local(e, "sast-dotnet")["artifactLocation"].update(
         uri="file:///C:/Users/fulano/src/Pedidos.Infra/Relatorios/RelatorioDeDescontos.cs")),
    ("B10", "caminho de perfil em texto livre (motivo de etapa)",
     lambda e: _etapa(e, "dast").update(motivo="falhou ao ler C:\\Users\\fulano\\AppData\\Local\\zap.log")),
    ("B11", "caminho absoluto em arquivo alterado da cobertura",
     lambda e: e["testes"]["coberturaCodigo"]["linhasAlteradas"]["arquivos"][0].update(
         caminho="/home/fulano/pedidos-api/src/Pedidos.Dominio/Desconto/CalculadoraDeDesconto.cs")),
    ("B12", "pasta de usuario do Linux num texto livre",
     lambda e: _etapa(e, "dast").update(motivo="nao consegui ler /home/fulano/.config/zap.log")),
    ("B13", "pasta de usuario do macOS num texto livre",
     lambda e: _etapa(e, "dast").update(motivo="saida em: /Users/fulano/zap.log")),
    ("B14", "nome da maquina nas versoes",
     lambda e: e.update(versoes=[{"nome": "sistema", "versao": "Windows 11", "hostname": "DESKTOP-EXEMPLO"}])),
    # --- linha de base
    ("C1", "sem base, mas os resultados trazem baselineState",
     lambda e: (e["corrida"].update(linhaDeBase={"origem": "nenhuma", "estado": "semBase", "motivo": "x"}),
                e["resumo"].update(porEstadoDeBase=None))),
    ("C2", "base comparada, mas um resultado sem baselineState",
     lambda e: _run(e, "iac")["results"][0].pop("baselineState")),
    ("C3", "base comparada sem o commit da base", lambda e: e["corrida"]["linhaDeBase"].pop("commit")),
    ("C4", "sem base, mas o resumo traz novos/existentes",
     lambda e: (_sem_base(e), e["resumo"].update(porEstadoDeBase={
         "novos": {s: 0 for s in SEVS}, "existentes": None, "corrigidos": None}))),
    ("C5", "base incompleta sem dizer quais etapas ficaram sem base",
     lambda e: e["corrida"]["linhaDeBase"].update(estado="baseIncompleta", motivo="osv falhou na base")),
    # --- outras regras
    ("D1", "segredo com o trecho casado (snippet), mesmo redigido",
     lambda e: _local(e, "segredos")["region"].update(snippet={"text": "REDACTED"})),
    ("D2", "resumo diz completo com uma etapa incompleta", lambda e: e["resumo"].update(completo=True)),
    ("D3", "imagem de commit nao comprovado sem lacuna declarada",
     lambda e: _etapa(e, "imagem")["alcance"].pop("lacunas")),
    ("D4", "imagem 'comprovada' sem o rotulo de revisao",
     lambda e: _etapa(e, "imagem")["alvo"].update(comprovada=True)),
    ("D5", "id de etapa acentuado",
     lambda e: e["resumo"]["lacunasDeAlcance"][0].update(etapa="dependências")),
    ("D6", "resultado sem fingerprint depsnitch/v1",
     lambda e: _run(e, "sast-front")["results"][0].update(partialFingerprints={})),
    ("D7", "schemaVersion 1.0.0 (rascunho abandonado)", lambda e: e.update(schemaVersion="1.0.0")),
    ("D8", "licenca permitida listada como componente",
     lambda e: e["licencas"]["componentes"][0].update(estado="permitida")),
    ("D9", "mensagem de falha de teste sem truncar (> 1000 caracteres)",
     lambda e: e["testes"]["projetos"][0]["falhas"][0].update(mensagem="x" * 1001)),
    ("D10", "naoCobre vazio na cobertura de testes",
     lambda e: e["testes"]["coberturaCodigo"].update(naoCobre=[])),
    ("D11", "run do SARIF sem depsnitch/etapa", lambda e: _run(e, "iac")["properties"].pop("depsnitch/etapa")),
    ("D12", "gate com estado que nao existe",
     lambda e: e["politica"].update(gates=[{"nome": "G1", "estado": "TALVEZ", "motivo": "x"}])),
    ("D13", "campo desconhecido na raiz", lambda e: e.update(extra=1)),
]


@pytest.mark.parametrize("caso", ACEITOS, ids=[c[0] for c in ACEITOS])
def test_schema_aceita(caso, exemplo):
    _, descricao, estragar = caso
    env = copy.deepcopy(exemplo)
    estragar(env)
    assert envelope.validar(env) == [], descricao


@pytest.mark.parametrize("caso", RECUSADOS, ids=[c[0] for c in RECUSADOS])
def test_schema_recusa(caso, exemplo):
    _, descricao, estragar = caso
    env = copy.deepcopy(exemplo)
    estragar(env)
    assert envelope.validar(env), f"o schema aceitou: {descricao}"


def test_a_mensagem_de_recusa_nao_repete_o_valor_recusado(exemplo):
    env = copy.deepcopy(exemplo)
    _etapa(env, "dast")["motivo"] = "falhou ao ler C:\\Users\\fulano\\AppData\\Local\\zap.log"
    problemas = envelope.validar(env)
    assert problemas and all("fulano" not in p for p in problemas)
    assert any(p.startswith("etapas/") for p in problemas)


# =========================================================================== 2. o que o depsnitch monta
CLONE = Path("C:/Users/fulano/AppData/Local/Temp/depsnitch-abc123/alvo")
COMMIT = "0123456789abcdef0123456789abcdef01234567"
VEREDITO = gates.Veredito("relatorio", [], [], 0, "modo relatorio, sem gates: leitura completa")


def _corrida(**troca) -> envelope.Corrida:
    base = dict(id="pedidos-20261126-101500", perfil="pedidos", repositorio="https://git.exemplo.invalid/loja/pedidos.git",
                ref="main", commit=COMMIT, inicio=datetime(2026, 11, 26, 10, 15, 0, tzinfo=timezone.utc),
                fim=datetime(2026, 11, 26, 10, 16, 30, tzinfo=timezone.utc), duracao_s=90.0, clone_s=2.5, clone=CLONE)
    base.update(troca)
    return envelope.Corrida(**base)


def _segredo(linha=10, autor="Fulano de Tal") -> Achado:
    return Achado("gitleaks", "segredos", Severidade.CRITICA, "Segredo detectado: generic-api-key",
                  arquivo="src/Config.cs", linha=linha, regra="generic-api-key",
                  detalhe=(f"fingerprint {COMMIT}:src/Config.cs:generic-api-key:{linha} · commit {COMMIT[:10]} · "
                           f"autor {autor} · 2026-01-02. ⚠️ Remover do codigo NAO revoga a credencial."))


def _resultados() -> list[tuple[str, Resultado]]:
    return [
        ("segredos", Resultado("gitleaks", "segredos", Estado.OK, 1.2, "leu 42 commits", [_segredo()])),
        ("sast-dotnet", Resultado("roslyn", "sast", Estado.OK, 30.0, "3 projetos compilados", [
            Achado("roslyn", "sast", Severidade.ALTA, "SQL montado com entrada do usuario",
                   arquivo=str(CLONE / "src" / "Users" / "Repo Usuarios.cs"), linha=7, regra="CA2100"),
            Achado("roslyn", "sast", Severidade.INFO, "Nota sem arquivo", regra="CA0000"),
        ])),
        ("dependencias", Resultado("osv-scanner", "dependencias", Estado.PULADA, 0.4, "nao achou lockfile")),
        ("sast", Resultado("semgrep", "sast", Estado.INDISPONIVEL, mensagem="daemon do Docker nao respondeu")),
        ("testes", Resultado("dotnet-test", "testes", Estado.FALHOU, 5.0,
                             f"build nao executou: {CLONE}\\src\\App.csproj : erro em C:\\Program Files\\dotnet\\sdk", [
            Achado("dotnet-test", "testes", Severidade.CRITICA, "Build falhou", regra="build-quebrado", detalhe="x" * 3000),
        ])),
        ("estrutura", Resultado("depsnitch-estrutura", "arquitetura", Estado.TIMEOUT, 1800.0, "")),
    ]


def test_o_envelope_montado_passa_no_schema():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO, [("depsnitch", COMMIT), ("sistema", "Windows 11 (AMD64)")])
    assert envelope.validar(env) == []
    assert env["schemaVersion"] == envelope.VERSAO_DO_SCHEMA
    assert env["corrida"]["depsnitch"] == {"versao": depsnitch.__version__, "commit": COMMIT}
    assert [e["id"] for e in env["etapas"]] == ["segredos", "sast-dotnet", "dependencias", "sast", "testes", "estrutura"]


def test_estado_de_cada_etapa_e_o_que_ficou_incompleto():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO)
    estados = {e["id"]: e["estado"] for e in env["etapas"]}
    assert estados == {"segredos": "ok", "sast-dotnet": "ok", "dependencias": "naoExecutada", "sast": "naoExecutada",
                       "testes": "falhou", "estrutura": "timeout"}
    r = env["resumo"]
    assert r["completo"] is False and r["etapasOk"] == 2
    assert [i["id"] for i in r["etapasIncompletas"]] == ["dependencias", "sast", "testes", "estrutura"]
    # etapa que nao disse por que parou nao fica sem motivo: o schema exige, e o leitor precisa
    assert _etapa(env, "estrutura")["motivo"] == envelope.SEM_MOTIVO


def test_etapa_ok_diz_o_que_nao_cobre_e_nao_inventa_numero():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO)
    alcance = _etapa(env, "segredos")["alcance"]
    assert alcance["naoCobre"] and alcance["unidade"] == "commits"
    assert alcance["elegiveis"] is None and alcance["analisados"] is None   # null = nao registrado, nunca zero
    assert _etapa(env, "segredos")["nota"] == "leu 42 commits"
    assert _etapa(env, "testes")["alcance"] is None


def test_segredo_sai_sem_autor_sem_data_e_com_o_commit():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO)
    r = _run(env, "segredos")["results"][0]
    texto = json.dumps(env, ensure_ascii=False)
    assert "Fulano" not in texto and "2026-01-02" not in texto
    assert r["properties"]["depsnitch/commit"] == COMMIT[:10]
    assert r["properties"]["depsnitch/severidade"] == "critica" and r["level"] == "error"
    assert "NAO revoga" in r["properties"]["depsnitch/detalhe"]
    assert "snippet" not in json.dumps(r)


def test_autor_num_formato_que_o_depsnitch_nao_conhece_e_cortado():
    texto, commit = envelope.sem_autor("fingerprint x · commit abcdef1 · autor Fulano de Tal (sem data) resto")
    assert "Fulano" not in texto and commit == "abcdef1"


def test_nenhum_caminho_da_maquina_no_envelope():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO, [("SDK", f"10.0.100 em {CLONE}\\global.json")])
    texto = json.dumps(env, ensure_ascii=False)
    assert "fulano" not in texto and "AppData" not in texto and "Program Files" not in texto
    assert _etapa(env, "testes")["motivo"] == f"build nao executou: src\\App.csproj : erro em {envelope.CAMINHO_LOCAL}"
    # o arquivo dentro do clone vira caminho relativo, com espaco escapado, numa pasta chamada Users
    local = _run(env, "sast-dotnet")["results"][0]["locations"][0]["physicalLocation"]
    assert local == {"artifactLocation": {"uri": "src/Users/Repo%20Usuarios.cs"}, "region": {"startLine": 7}}
    assert "locations" not in _run(env, "sast-dotnet")["results"][1]


@pytest.mark.parametrize("texto, esperado", [
    ("erro em C:\\Users\\Fulano de Tal\\src\\x.cs(3,4): CS1002", "erro em <caminho local>"),
    ("linha 1\nlog em /home/fulano/a b/zap.log\nlinha 3", "linha 1\nlog em <caminho local>\nlinha 3"),
    ('abriu "C:\\Program Files\\dotnet\\sdk" e seguiu', 'abriu "<caminho local>" e seguiu'),
    ("veja https://exemplo.invalid/Users/guia e src/home/index.ts", "veja https://exemplo.invalid/Users/guia e src/home/index.ts"),
    ("regra CA2100: /alvo/src/Repo.cs", "regra CA2100: src/Repo.cs"),
])
def test_limpador_corta_o_caminho_inteiro_mesmo_com_espaco(texto, esperado):
    assert envelope.Limpador(CLONE).texto(texto) == esperado


def test_detalhe_de_teste_e_cortado():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO)
    assert len(_run(env, "testes")["results"][0]["properties"]["depsnitch/detalhe"]) == envelope.LIMITE_DETALHE_DE_TESTE


def test_a_impressao_digital_nao_depende_da_linha():
    a = envelope.resultado_sarif("segredos", _segredo(linha=10), envelope.Limpador(CLONE))
    b = envelope.resultado_sarif("segredos", _segredo(linha=20), envelope.Limpador(CLONE))
    outro = envelope.resultado_sarif("segredos", _segredo(linha=10), envelope.Limpador(CLONE))
    outro_arquivo = _segredo()
    outro_arquivo.arquivo = "src/Outro.cs"
    c = envelope.resultado_sarif("segredos", outro_arquivo, envelope.Limpador(CLONE))
    assert a["partialFingerprints"] == b["partialFingerprints"] == outro["partialFingerprints"]
    assert a["partialFingerprints"] != c["partialFingerprints"]
    assert len(a["partialFingerprints"]["depsnitch/v1"]) == 16


def test_contagem_por_categoria_e_severidade():
    env = envelope.montar(_corrida(), _resultados(), VEREDITO)
    por = env["resumo"]["porCategoria"]
    assert por["segredos"] == {"critica": 1, "alta": 0, "media": 0, "baixa": 0, "nota": 0}
    assert por["sast"] == {"critica": 0, "alta": 1, "media": 0, "baixa": 0, "nota": 1}
    assert por["arquitetura"] == {s: 0 for s in SEVS}      # etapa que nao rodou aparece zerada, e esta nas incompletas
    assert sum(sum(c.values()) for c in por.values()) == sum(len(r["results"]) for r in env["achados"]["runs"])


def test_gates_e_codigo_de_saida_no_envelope():
    veredito = gates.Veredito("portao", [
        gates.Gate("G1", gates.PASSOU, "build ok e testes verdes"),
        gates.Gate("G2", gates.REPROVADO, "1 segredo(s) fora do .gitleaksignore", [f"lido de {CLONE}\\.gitleaksignore"]),
    ], [], gates.REPROVA, "NAO MERGEAR: reprovado")
    env = envelope.montar(_corrida(), _resultados(), veredito)
    p = env["politica"]
    assert envelope.validar(env) == []
    assert p["modo"] == "portao" and p["codigo"] == 1 and p["frase"] == "NAO MERGEAR: reprovado"
    assert [(g["nome"], g["estado"]) for g in p["gates"]] == [("G1", "PASSOU"), ("G2", "REPROVADO")]
    assert p["violacoes"] == [{"regra": "G2", "detalhe": "1 segredo(s) fora do .gitleaksignore"}]
    assert p["gates"][1]["detalhes"] == ["lido de .gitleaksignore"]


def test_imagem_e_versao_da_ferramenta_vem_das_versoes_da_corrida():
    digest = "sha256:" + "ab" * 32
    env = envelope.montar(_corrida(), _resultados(), VEREDITO, [
        ("gitleaks", f"zricethezav/gitleaks:v8.21.2 · {digest}"), ("semgrep", "semgrep/semgrep:1.97.0 · nao identificado")])
    assert envelope.validar(env) == []
    assert _etapa(env, "segredos")["ferramenta"] == {"nome": "gitleaks", "versao": "v8.21.2",
                                                    "imagem": f"zricethezav/gitleaks@{digest}"}
    assert _etapa(env, "sast")["ferramenta"] == {"nome": "semgrep", "versao": None, "imagem": None}
    assert {"nome": "gitleaks", "versao": f"zricethezav/gitleaks:v8.21.2 · {digest}"} in env["versoes"]


@pytest.mark.parametrize("repo, esperado", [
    ("https://oauth2:tok@git.exemplo.invalid/loja/pedidos.git", "https://git.exemplo.invalid/loja/pedidos.git"),
    ("git@git.exemplo.invalid:loja/pedidos.git", "git@git.exemplo.invalid:loja/pedidos.git"),
    ("E:\\Fontes\\loja\\pedidos", "pedidos"),
    ("/home/fulano/src/pedidos.git/", "pedidos"),
    ("", "rotulo"),
])
def test_repositorio_nunca_sai_como_caminho_local(repo, esperado):
    assert envelope.nome_do_repositorio(repo, "rotulo") == esperado
    env = envelope.montar(_corrida(repositorio=repo, perfil="rotulo"), _resultados(), VEREDITO)
    assert envelope.validar(env) == []


def test_gravar_escreve_o_arquivo_e_recusa_envelope_invalido(tmp_path):
    env = envelope.montar(_corrida(), _resultados(), VEREDITO)
    destino = envelope.gravar(env, tmp_path / "corrida")
    assert destino.name == "envelope.json" and json.loads(destino.read_text(encoding="utf-8")) == env

    invalido = envelope.montar(_corrida(commit="abc123"), _resultados(), VEREDITO)
    with pytest.raises(envelope.EnvelopeInvalido) as erro:
        envelope.gravar(invalido, tmp_path / "outra")
    assert any(p.startswith("corrida/alvo/commit") for p in erro.value.problemas)
    assert not (tmp_path / "outra").exists()


def test_duas_montagens_dos_mesmos_resultados_dao_o_mesmo_envelope():
    assert envelope.montar(_corrida(), _resultados(), VEREDITO) == envelope.montar(_corrida(), _resultados(), VEREDITO)


def test_toda_etapa_do_depsnitch_tem_descritor():
    from depsnitch import __main__ as cli, ferramentas
    assert set(envelope.DESCRITORES) == set(ferramentas.CATALOGO) | set(cli.COM_ARTEFATO)
    for d in envelope.DESCRITORES.values():
        assert d.nao_cobre and d.unidade


# =========================================================================== 3. os cenarios gravados
ETAPA_DA_FERRAMENTA = {"gitleaks": "segredos", "osv-scanner": "dependencias", "dotnet-vulnerable": "dependencias-dotnet",
                       "semgrep": "sast", "opengrep": "sast", "roslyn": "sast-dotnet", "dotnet-test": "testes", "cyclonedx-dotnet": "sbom"}


@pytest.fixture
def trabalho(tmp_path):
    yield tmp_path
    apagar(tmp_path)


@pytest.mark.parametrize("cenario", CENARIOS)
def test_envelope_de_cada_cenario_gravado_passa_no_schema(cenario, trabalho):
    """As respostas reais das ferramentas (gravadas) viram um envelope valido, sem caminho da maquina."""
    visto = {}

    def guardar(resultados, veredito, alvo):
        # no fx-falhas a ferramenta vem como "F1 ... :: gitleaks": o que interessa e o nome depois do "::"
        pares = [(ETAPA_DA_FERRAMENTA[r.ferramenta.split(" :: ")[-1]], r) for r in resultados]
        corrida = _corrida(id=cenario, perfil=cenario, repositorio="(fixture gerada)", clone=alvo)
        visto["env"] = envelope.montar(corrida, pares, veredito)
        visto["achados"] = sum(len(r.achados) for r in resultados)

    executar(cenario, trabalho, "reproduzir", ao_terminar=guardar)
    env = visto["env"]
    assert envelope.validar(env) == []
    texto = json.dumps(env, ensure_ascii=False)
    for pasta in (trabalho, Path.home()):
        assert str(pasta) not in texto and pasta.as_posix() not in texto
    assert sum(len(r["results"]) for r in env["achados"]["runs"]) == visto["achados"]   # nenhum achado some
    assert env["resumo"]["completo"] == (not env["resumo"]["etapasIncompletas"])
