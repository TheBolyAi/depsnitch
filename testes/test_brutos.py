"""A pasta `brutos/`: a resposta de cada ferramenta, limpa de dado pessoal antes de ir para o disco."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from depsnitch import brutos
from depsnitch.envelope import CAMINHO_LOCAL, Limpador

from .cenarios import CENARIOS, apagar, executar

CLONE = Path("C:/Users/fulano/AppData/Local/Temp/depsnitch-abc123/alvo")
PESSOAIS = ("Author", "Email", "Message", "Date")
SIGILOSAS = ("Secret", "Match")


@pytest.fixture(autouse=True)
def caixa_vazia():
    brutos.recolher()
    yield
    brutos.recolher()


def _gitleaks() -> str:
    return json.dumps([{
        "RuleID": "generic-api-key", "File": "src/Config.cs", "StartLine": 10, "Commit": "0123456789abcdef",
        "Author": "Fulano de Tal", "Email": "fulano@exemplo.invalid", "Message": "ajuste rapido",
        "Date": "2026-01-02T03:04:05Z", "Secret": "valor-que-escapou-do-redact", "Match": "key = REDACTED",
        "Fingerprint": "0123456789abcdef:src/Config.cs:generic-api-key:10",
    }])


def test_guardar_e_recolher_esvazia_a_caixa():
    brutos.guardar("build.log", "ok", 0)
    colhidos = brutos.recolher()
    assert [(b.nome, b.texto, b.codigo) for b in colhidos] == [("build.log", "ok", 0)]
    assert brutos.recolher() == []


def test_gitleaks_sai_sem_autor_email_mensagem_e_data_e_com_o_segredo_redigido():
    limpo = brutos.limpar(brutos.Bruto("gitleaks.json", _gitleaks(), 1, PESSOAIS, SIGILOSAS), Limpador(CLONE))
    achado = json.loads(limpo)[0]
    assert set(achado) == {"RuleID", "File", "StartLine", "Commit", "Secret", "Match", "Fingerprint"}
    assert achado["Secret"] == achado["Match"] == brutos.REDIGIDO
    for proibido in ("Fulano", "exemplo.invalid", "ajuste rapido", "2026-01-02", "valor-que-escapou"):
        assert proibido not in limpo


def test_json_com_campo_pessoal_que_nao_da_para_ler_nao_e_gravado():
    limpo = brutos.limpar(brutos.Bruto("gitleaks.json", 'erro: Author "Fulano de Tal"', 1, PESSOAIS, SIGILOSAS), Limpador(CLONE))
    assert "Fulano" not in limpo and "nao foi gravada" in limpo


def test_json_de_outra_ferramenta_mantem_message_e_date():
    """So o gitleaks perde esses campos: no semgrep e no osv, `message` e a descricao do achado."""
    texto = json.dumps({"results": [{"path": "/alvo/web/src/a.ts", "extra": {"message": "uso de eval"}}],
                        "modified": "2026-01-02", "log": f"{CLONE}\\web\\src\\a.ts"})
    limpo = json.loads(brutos.limpar(brutos.Bruto("semgrep.json", texto, 0), Limpador(CLONE)))
    assert limpo == {"results": [{"path": "web/src/a.ts", "extra": {"message": "uso de eval"}}],
                     "modified": "2026-01-02", "log": "web\\src\\a.ts"}


def test_log_de_build_fica_com_caminho_relativo_e_sem_pasta_do_usuario():
    log = (f"{CLONE}\\src\\App\\Repo.cs(7,9): warning CA2100: revise a consulta [{CLONE}\\src\\App\\App.csproj]\n"
           "  App -> C:\\Users\\Fulano de Tal\\.nuget\\x.dll\n"
           "Build succeeded.\n")
    limpo = brutos.limpar(brutos.Bruto("build.log", log, 0), Limpador(CLONE))
    assert limpo == ("src\\App\\Repo.cs(7,9): warning CA2100: revise a consulta [src\\App\\App.csproj]\n"
                     f"  App -> {CAMINHO_LOCAL}\n"
                     "Build succeeded.\n")


def test_trx_sai_sem_nome_de_maquina_e_sem_usuario():
    trx = ('<TestRun runUser="DOMINIO\\fulano"><UnitTestResult testName="Soma" computerName="DESKTOP-EXEMPLO" '
           f'outcome="Passed" /><UnitTest storage="{str(CLONE).lower()}\\tests\\bin\\t.dll" /></TestRun>')
    limpo = brutos.limpar(brutos.Bruto("testes-0.trx", trx, 0), Limpador(CLONE))
    assert 'computerName=""' in limpo and 'runUser=""' in limpo
    assert 'testName="Soma"' in limpo and 'storage="tests\\bin\\t.dll"' in limpo
    assert "fulano" not in limpo.lower() and "DESKTOP" not in limpo


def test_gravar_escreve_um_arquivo_por_resposta_e_o_indice(tmp_path):
    colhidos = [
        ("segredos", [brutos.Bruto("gitleaks.json", _gitleaks(), 1, PESSOAIS, SIGILOSAS)]),
        ("sbom", []),
        ("testes", [brutos.Bruto("build.log", "Build succeeded.\n", 0), brutos.Bruto("testes-0.trx", "<TestRun />", None)]),
    ]
    pasta = brutos.gravar(tmp_path, colhidos, Limpador(CLONE))
    assert pasta == tmp_path / "brutos"
    assert sorted(p.name for p in pasta.iterdir()) == ["indice.json", "segredos.gitleaks.json", "testes.build.log", "testes.testes-0.trx"]
    assert json.loads((pasta / "indice.json").read_text(encoding="utf-8")) == [
        {"etapa": "segredos", "arquivo": "segredos.gitleaks.json", "codigoSaida": 1},
        {"etapa": "testes", "arquivo": "testes.build.log", "codigoSaida": 0},
        {"etapa": "testes", "arquivo": "testes.testes-0.trx", "codigoSaida": None},
    ]


def test_sem_resposta_nenhuma_a_pasta_nao_e_criada(tmp_path):
    assert brutos.gravar(tmp_path, [("sbom", [])], Limpador(CLONE)) is None
    assert not (tmp_path / "brutos").exists()


def test_arquivo_que_nao_existe_nao_entra(tmp_path):
    brutos.guardar_arquivo("testes-0.trx", tmp_path / "nao-existe.trx", 1)
    assert brutos.recolher() == []


# --------------------------------------------------------------------------- os cenarios gravados
@pytest.fixture
def trabalho(tmp_path):
    yield tmp_path
    apagar(tmp_path)


@pytest.mark.parametrize("cenario", CENARIOS)
def test_brutos_de_cada_cenario_gravado_sem_caminho_da_maquina(cenario, trabalho):
    """As respostas reais das ferramentas (gravadas) vao para brutos/ sem a pasta de ninguem."""
    visto = {}

    def guardar(resultados, veredito, alvo):
        visto["pasta"] = brutos.gravar(trabalho / "corrida", [("etapa", brutos.recolher())], Limpador(alvo))

    executar(cenario, trabalho, "reproduzir", ao_terminar=guardar)
    pasta = visto["pasta"]
    assert pasta is not None
    arquivos = [p for p in pasta.iterdir() if p.name != "indice.json"]
    assert arquivos
    for arq in arquivos:
        texto = arq.read_text(encoding="utf-8")
        for dono in (trabalho, Path.home()):
            assert str(dono) not in texto and dono.as_posix() not in texto, arq.name
        if arq.name.endswith("gitleaks.json") and texto.lstrip().startswith("["):
            for achado in json.loads(texto):
                assert not {"Author", "Email", "Message", "Date"} & set(achado), arq.name


def test_trx_real_sai_sem_o_nome_da_corrida_nem_a_pasta_de_deploy():
    """O formato que o `dotnet test` grava de verdade (corrida de 26/11/2026): o usuario e a maquina vem tambem
    no `name` da corrida e na pasta de deploy, que nao tem nome de atributo que denuncie."""
    trx = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<TestRun id="07bf8fea" name="fulano@DESKTOP-EXEMPLO 2026-11-26 17:06:10" runUser="DOMINIO\\fulano" xmlns="http://x">\n'
           '  <TestSettings name="default" id="e45c">\n'
           '    <Deployment runDeploymentRoot="fulano_DESKTOP-EXEMPLO_2026-11-26_17_06_10" />\n'
           '  </TestSettings>\n'
           '  <Results><UnitTestResult testName="Soma" computerName="DESKTOP-EXEMPLO" outcome="Passed" /></Results>\n'
           '</TestRun>\n')
    limpo = brutos.limpar(brutos.Bruto("testes-0.trx", trx, 0), Limpador(CLONE))
    assert "fulano" not in limpo.lower() and "DESKTOP" not in limpo
    assert '<TestRun id="07bf8fea" name="" runUser=""' in limpo and 'runDeploymentRoot=""' in limpo
    assert '<TestSettings name="default"' in limpo                    # so o name da corrida e apagado
    assert 'testName="Soma"' in limpo and 'outcome="Passed"' in limpo


def test_trx_com_nome_de_teste_parecido_com_caminho_continua_um_xml_que_abre():
    """Visto num produto real em 01/12/2026: dois dos tres TRX guardados nao abriam mais (AB#10946)."""
    import xml.etree.ElementTree as ET
    assert brutos._MARCA == CAMINHO_LOCAL
    trx = ('<?xml version="1.0" encoding="utf-8"?>\n<TestRun id="1"><Results>'
           '<UnitTestResult testName="Loja.Testes.Url(url: &quot;file:///C:/Users/fulano/x.txt&quot;)" outcome="Passed" />'
           '<UnitTestResult testName="Loja.Testes.Fim(entrada: &quot;termina com \\\\servidor\\pasta\\arquivo.txt&quot;)" outcome="Passed" />'
           '</Results></TestRun>')
    limpo = brutos.limpar(brutos.Bruto("testes-0.trx", trx, 0), Limpador(CLONE))
    assert "fulano" not in limpo and "&lt;caminho local&gt;" in limpo and CAMINHO_LOCAL not in limpo
    nomes = [n.get("testName") for n in ET.fromstring(limpo.encode("utf-8")).iter("UnitTestResult")]
    assert len(nomes) == 2 and all(CAMINHO_LOCAL in n for n in nomes)          # lido de volta, a marca e a de sempre


def test_log_de_texto_continua_com_a_marca_de_sempre():
    limpo = brutos.limpar(brutos.Bruto("build.log", "erro em C:/Users/fulano/proj/a.cs", 1), Limpador(CLONE))
    assert CAMINHO_LOCAL in limpo and "&lt;" not in limpo
