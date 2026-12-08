"""A etapa `cobertura` (ADR-0059): o que o coverlet mede vira um `cobertura.xml` limpo, um bloco no envelope e um cartao."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from depsnitch import __main__ as M
from depsnitch import cobertura as C
from depsnitch import envelope, ferramentas, gates, nucleo, relatorio_do_envelope, relatorio_painel, relatorio_testes
from depsnitch.nucleo import Estado, Resultado, Saida


def do_coverlet(clone: Path, classes: str, fonte: str | None = None) -> str:
    """Um XML como o coverlet escreve: `source` e a raiz do disco e `filename` e o resto do caminho."""
    raiz = clone.resolve().as_posix()
    fonte = fonte if fonte is not None else raiz.split("/")[0] + "/"
    return f'<?xml version="1.0"?><coverage><sources><source>{fonte}</source></sources><packages>{classes}</packages></coverage>'.replace(
        "{REL}", raiz[len(fonte):].lstrip("/") if raiz.startswith(fonte) else raiz)


PEDIDO = '''<package name="Loja"><classes>
<class name="Loja.Pedido" filename="{REL}/src/Loja/Pedido.cs"><methods>
 <method name="Fechar" signature="()"><lines><line number="10" hits="3" branch="False"/><line number="11" hits="0" branch="True" condition-coverage="50% (1/2)"/></lines></method>
 <method name="Abrir" signature="(System.Int32)"><lines><line number="20" hits="0" branch="False"/></lines></method>
</methods><lines><line number="10" hits="3" branch="False"/><line number="11" hits="0" branch="True" condition-coverage="50% (1/2)"/><line number="20" hits="0" branch="False"/></lines></class>
</classes></package>'''
PEDIDO_DE_OUTRO_TESTE = '''<package name="Loja"><classes>
<class name="Loja.Pedido" filename="{REL}/src/Loja/Pedido.cs"><methods>
 <method name="Abrir" signature="(System.Int32)"><lines><line number="20" hits="2" branch="False"/></lines></method>
</methods><lines><line number="10" hits="0" branch="False"/><line number="11" hits="1" branch="True" condition-coverage="100% (2/2)"/><line number="20" hits="2" branch="False"/></lines></class>
</classes></package>'''
DE_FORA = '<package name="Pacote"><classes><class name="X.Y" filename="/home/outro/.nuget/packages/x/X.cs"><methods/><lines><line number="1" hits="1" branch="False"/></lines></class></classes></package>'


# ------------------------------------------------------------------ ler e somar
def test_le_o_que_o_coverlet_gravou_e_troca_o_caminho_da_maquina_pelo_do_repositorio(tmp_path):
    m = C.Medida()
    assert C.ler_do_coverlet(do_coverlet(tmp_path, PEDIDO), tmp_path, m) == 1
    assert list(m.classes["Loja"]) == [("Loja.Pedido", "src/Loja/Pedido.cs")]
    assert m.classes["Loja"][("Loja.Pedido", "src/Loja/Pedido.cs")] == {10: [3, 0, 0], 11: [0, 1, 2], 20: [0, 0, 0]}


def test_dois_projetos_de_teste_somam_linha_executada_por_qualquer_um_conta(tmp_path):
    m = C.Medida()
    C.ler_do_coverlet(do_coverlet(tmp_path, PEDIDO), tmp_path, m)
    C.ler_do_coverlet(do_coverlet(tmp_path, PEDIDO_DE_OUTRO_TESTE), tmp_path, m)
    linhas = m.classes["Loja"][("Loja.Pedido", "src/Loja/Pedido.cs")]
    assert linhas == {10: [3, 0, 0], 11: [1, 2, 2], 20: [2, 0, 0]}          # o desvio fica com a melhor medida dos dois


def test_classe_de_fora_do_repositorio_nao_entra_e_e_contada(tmp_path):
    m = C.Medida()
    assert C.ler_do_coverlet(do_coverlet(tmp_path, PEDIDO + DE_FORA), tmp_path, m) == 1
    assert "Pacote" not in m.classes and m.fora_do_repositorio == 1


def test_o_que_nao_e_xml_levanta_para_quem_chama_tratar(tmp_path):
    with pytest.raises(ET.ParseError):
        C.ler_do_coverlet("Unable to instrument module", tmp_path, C.Medida())


# ------------------------------------------------------------------ o arquivo da corrida
def _xml(tmp_path, *partes) -> str:
    m = C.Medida()
    for parte in partes:
        C.ler_do_coverlet(do_coverlet(tmp_path, parte), tmp_path, m)
    return C.para_xml(m)


def test_o_arquivo_da_corrida_so_tem_caminho_relativo_e_os_totais_batem(tmp_path):
    texto = _xml(tmp_path, PEDIDO)
    raiz = ET.fromstring(texto)
    assert tmp_path.resolve().as_posix() not in texto and str(tmp_path.resolve()) not in texto
    assert [s.text for s in raiz.iter("source")] == ["."]
    assert (raiz.get("lines-covered"), raiz.get("lines-valid"), raiz.get("branches-covered"), raiz.get("branches-valid")) == ("1", "3", "1", "2")
    assert raiz.get("line-rate") == "0.3333" and raiz.get("branch-rate") == "0.5"
    classe = raiz.find(".//class")
    assert classe.get("filename") == "src/Loja/Pedido.cs" and [m.get("name") for m in classe.iter("method")] == ["Abrir", "Fechar"]
    assert classe.find("lines/line[@number='11']").get("condition-coverage") == "50% (1/2)"


def test_o_mesmo_conteudo_da_sempre_o_mesmo_arquivo(tmp_path):
    assert _xml(tmp_path, PEDIDO, PEDIDO_DE_OUTRO_TESTE) == _xml(tmp_path, PEDIDO, PEDIDO_DE_OUTRO_TESTE)
    assert ET.fromstring(_xml(tmp_path, PEDIDO)).get("timestamp") == "0"            # sem a hora da corrida: nada que mude sozinho


def test_sem_desvio_a_taxa_de_desvio_e_um_como_no_coverlet(tmp_path):
    so_linha = PEDIDO.replace('branch="True" condition-coverage="50% (1/2)"', 'branch="False"')
    assert ET.fromstring(_xml(tmp_path, so_linha)).get("branch-rate") == "1"


def test_o_resumo_sai_do_arquivo_com_os_arquivos_piores_primeiro(tmp_path):
    outra = PEDIDO.replace("Loja.Pedido", "Loja.Cliente").replace("Pedido.cs", "Cliente.cs").replace('hits="0"', 'hits="1"')
    r = C.resumo_do_arquivo(_xml(tmp_path, PEDIDO, outra.replace('<package name="Loja">', '<package name="Loja.Api">')))
    assert r["linhas"] == {"cobertas": 4, "validas": 6} and r["ramos"] == {"cobertas": 2, "validas": 4}
    assert [(p["projeto"], p["linhas"]) for p in r["projetos"]] == [("Loja", {"cobertas": 1, "validas": 3}), ("Loja.Api", {"cobertas": 3, "validas": 3})]
    assert [a["caminho"] for a in r["arquivos"]] == ["src/Loja/Pedido.cs", "src/Loja/Cliente.cs"]
    fechar = next(m for m in r["metodos"] if m["metodo"] == "Fechar" and m["classe"] == "Loja.Pedido")
    assert fechar == {"arquivo": "src/Loja/Pedido.cs", "classe": "Loja.Pedido", "metodo": "Fechar", "linha": 10, "cobertas": 1, "validas": 2}


def test_arquivo_ilegivel_ou_de_outro_formato_nao_tem_resumo(tmp_path):
    assert C.resumo_do_arquivo("isto nao e xml") is None and C.resumo_do_arquivo("<testsuites/>") is None
    assert C.da_pasta(tmp_path) is None


def test_percentual_sem_linha_valida_e_um_traco():
    assert C.percentual({"cobertas": 913, "validas": 1256}) == "72,7%" and C.percentual({"cobertas": 0, "validas": 0}) == "—" and C.percentual(None) == "—"


# ------------------------------------------------------------------ o envelope
def test_o_bloco_do_envelope_passa_no_schema_e_aponta_o_arquivo(tmp_path):
    (tmp_path / C.ARQUIVO).write_text(_xml(tmp_path, PEDIDO), encoding="utf-8", newline="\n")
    resumo = C.da_pasta(tmp_path)
    bloco = C.para_o_envelope(resumo)
    assert bloco["ferramenta"] == "coverlet" and bloco["formato"] == "cobertura" and bloco["linhasAlteradas"] is None
    assert bloco["linhas"] == {"cobertas": 1, "validas": 3} and bloco["porProjeto"] == [{"projeto": "Loja", "linhas": {"cobertas": 1, "validas": 3}}]
    assert bloco["arquivo"]["caminho"] == "cobertura.xml" and len(bloco["arquivo"]["sha256"]) == 64 and bloco["naoCobre"]
    corrida = envelope.Corrida("loja-1", "loja", "", "main", "0" * 40, __import__("datetime").datetime.now().astimezone(),
                               __import__("datetime").datetime.now().astimezone(), 1.0, 0.1, tmp_path)
    r = Resultado("coverlet", "testes", Estado.OK, 1.0, "")
    env = envelope.montar(corrida, [("cobertura", r)], gates.Veredito("relatorio", [], [], 0, ""), testes=relatorio_testes.do_envelope(None, bloco))
    envelope.validar(env)
    assert env["testes"] == {"coberturaCodigo": bloco}
    assert next(e for e in env["etapas"] if e["id"] == "cobertura")["categoria"] == "testes"


def test_sem_teste_e_sem_cobertura_o_bloco_de_testes_continua_vazio():
    assert relatorio_testes.do_envelope(None) is None and relatorio_testes.do_envelope(None, None) is None
    assert C.para_o_envelope(None) is None


# ------------------------------------------------------------------ a medida nao decide nada
TESTES_OK = Resultado("dotnet-test", "testes", Estado.OK, 1.0, "", [
    nucleo.Achado("dotnet-test", "testes", nucleo.Severidade.INFO, "tests/Loja.Testes: verde", regra="teste-verde", arquivo="tests/Loja.Testes",
                  detalhe="3/3 passaram, 0 falharam, 3 executados (TRX)")])
HOJE = __import__("datetime").date(2026, 12, 6)
COB_FALHOU = Resultado("coverlet", "testes", Estado.FALHOU, 1.0, "sem prova de leitura")


def test_o_g1_olha_os_testes_e_nunca_a_medida_de_cobertura():
    perfil = {"dotnet": {"solution": "Loja.sln"}, "politica": {"modo": "portao", "regras": ["G1"]}}
    inventario = {"tem_dotnet": True, "sln": 1, "csproj": 1}
    so_a_medida = gates.avaliar(perfil, [COB_FALHOU], inventario, gates.ler_gitleaksignore(None), None, HOJE)
    assert so_a_medida.gates[0].estado == gates.NAO_EXECUTADO and "testes nao rodou" in so_a_medida.gates[0].motivo
    os_dois = gates.avaliar(perfil, [COB_FALHOU, TESTES_OK], inventario, gates.ler_gitleaksignore(None), None, HOJE)
    assert os_dois.gates[0].estado == gates.PASSOU
    # a medida que nao terminou aparece como aviso incompleto, mesmo com o gate da categoria dela ligado
    assert os_dois.incompletas == ["coverlet (falhou)"] and os_dois.codigo == gates.AVISO_INCOMPLETO


def test_a_nota_de_testes_do_painel_nao_muda_por_causa_da_cobertura():
    resumo = {"projetos": [{"projeto": "Loja.Testes", "total": 3, "passaram": 3, "falharam": 0, "ignorados": 0}]}
    sem = relatorio_painel.notas([TESTES_OK], None, resumo)
    com = relatorio_painel.notas([TESTES_OK, COB_FALHOU], None, resumo)
    assert [(n["assunto"], n["nota"], n["motivo"]) for n in sem] == [(n["assunto"], n["nota"], n["motivo"]) for n in com]
    assert next(n for n in com if n["assunto"] == "Testes")["nota"] == "A"


# ------------------------------------------------------------------ a etapa
def test_a_cobertura_e_sempre_a_ultima_etapa_com_artefato():
    ordem = sorted((e for e in ["cobertura", "sbom", "estrutura"] if e in M.COM_ARTEFATO), key=lambda e: e in M.POR_ULTIMO)
    assert ordem == ["sbom", "estrutura", "cobertura"] and M.etapas_desconhecidas(["cobertura"]) == []


def test_o_comando_instrumenta_o_que_ja_foi_compilado_e_muda_com_o_executor():
    dll, proj, saida = Path("/c/alvo/tests/T/bin/T.dll"), Path("/c/alvo/tests/T/T.csproj"), Path("/tmp/cob/0")
    antigo = C.comando(dll, proj, saida, executor_novo=False)
    novo = C.comando(dll, proj, saida, executor_novo=True)
    assert antigo[0] == "coverlet" and antigo[antigo.index("--targetargs") + 1] == 'test "/c/alvo/tests/T/T.csproj" --no-build --nologo'
    assert novo[novo.index("--targetargs") + 1] == 'test --project "/c/alvo/tests/T/T.csproj" --no-build --no-progress'
    assert antigo[-4:] == ["--format", "cobertura", "--output", "/tmp/cob/0/"]


def _montar(monkeypatch, tmp_path, tem_coverlet=True, grava=PEDIDO, codigo=0):
    (tmp_path / "Loja.sln").write_text("", encoding="utf-8")
    proj = tmp_path / "tests" / "Loja.Testes"
    proj.mkdir(parents=True)
    (proj / "Loja.Testes.csproj").write_text('<Project><ItemGroup><PackageReference Include="Microsoft.NET.Test.Sdk" /></ItemGroup></Project>', encoding="utf-8")
    dll = proj / "Loja.Testes.dll"
    dll.write_bytes(b"x")
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: nome != "coverlet" or tem_coverlet)
    from depsnitch import etapa_estrutura
    monkeypatch.setattr(etapa_estrutura, "_propriedades_do_projeto", lambda csproj, alvo: ({"TargetPath": str(dll)}, 0.0))
    chamados = []

    def rodar(cmd, cwd=None, timeout=0, ambiente=None):
        chamados.append(cmd)
        if cmd[0] == "coverlet" and grava is not None:
            destino = Path(cmd[cmd.index("--output") + 1])
            destino.mkdir(parents=True, exist_ok=True)
            (destino / "coverage.cobertura.xml").write_text(do_coverlet(tmp_path, grava) if grava != "lixo" else "nao e xml", encoding="utf-8")
        return Saida(codigo if cmd[0] == "coverlet" else 0, "", "", 0.1)
    monkeypatch.setattr(nucleo, "rodar", rodar)
    return chamados


PERFIL = {"dotnet": {"solution": "Loja.sln"}}


def test_a_etapa_grava_o_arquivo_limpo_e_diz_o_percentual(monkeypatch, tmp_path):
    chamados = _montar(monkeypatch, tmp_path)
    r = C.executar(tmp_path, PERFIL, tmp_path / "saida")
    assert r.estado is Estado.OK and r.ferramenta == "coverlet" and r.categoria == "testes"
    assert r.achados[0].titulo == "Cobertura de linhas: 33,3% (1 de 3)" and r.artefatos == [tmp_path / "saida" / "cobertura.xml"]
    assert (r.alcance.analisados, r.alcance.elegiveis, r.alcance.lidos) == (1, 1, ("tests/Loja.Testes",))
    assert [c[:2] for c in chamados if c[0] == "dotnet"] == [["dotnet", "build"]] and "--no-incremental" not in chamados[0]
    assert str(tmp_path.resolve()) not in (tmp_path / "saida" / "cobertura.xml").read_text(encoding="utf-8")


def test_sem_o_coverlet_a_etapa_fica_indisponivel_e_diz_como_instalar(monkeypatch, tmp_path):
    _montar(monkeypatch, tmp_path, tem_coverlet=False)
    r = C.executar(tmp_path, PERFIL, tmp_path / "saida")
    assert r.estado is Estado.INDISPONIVEL and "dotnet tool install --global coverlet.console" in r.mensagem


@pytest.mark.parametrize("grava", [None, "lixo", DE_FORA])
def test_projeto_que_nao_provou_cobertura_nao_vira_zero_por_cento(monkeypatch, tmp_path, grava):
    _montar(monkeypatch, tmp_path, grava=grava)
    r = C.executar(tmp_path, PERFIL, tmp_path / "saida")
    assert r.estado is Estado.FALHOU and "sem prova de leitura" in r.mensagem and not (tmp_path / "saida" / "cobertura.xml").exists()
    assert r.alcance.analisados == 0 and r.alcance.elegiveis == 1


def test_teste_que_falha_durante_a_medida_e_dito_porque_a_cobertura_sai_subestimada(monkeypatch, tmp_path):
    _montar(monkeypatch, tmp_path, codigo=2)
    r = C.executar(tmp_path, PERFIL, tmp_path / "saida")
    assert r.estado is Estado.OK and [a.regra for a in r.achados] == ["cobertura-medida", "cobertura-com-teste-falhando"]


def test_sem_solution_ou_sem_projeto_de_teste_a_etapa_e_pulada(monkeypatch, tmp_path):
    monkeypatch.setattr(nucleo, "tem_executavel", lambda nome: True)
    assert C.executar(tmp_path, PERFIL, tmp_path / "s").estado is Estado.PULADA
    (tmp_path / "Loja.sln").write_text("", encoding="utf-8")
    assert C.executar(tmp_path, PERFIL, tmp_path / "s").mensagem == "nao ha projeto de teste para medir cobertura"


# ------------------------------------------------------------------ o relatorio
def test_o_cartao_mostra_os_numeros_os_piores_arquivos_e_o_que_a_medida_nao_diz(tmp_path):
    h = C.secao(C.resumo_do_arquivo(_xml(tmp_path, PEDIDO)))
    for parte in ("<h3>Cobertura de teste</h3>", "<b>33,3%</b>", "<b>1 de 3</b>", "<b>50,0%</b>", "src/Loja/Pedido.cs",
                  "Linha executada não é linha conferida", "Não entra em nenhum gate nem na nota de Testes"):
        assert parte in h, parte
    assert "Atenção" not in h and C.secao(None) == ""
    assert "2 teste(s) falharam nesta corrida" in C.secao(C.resumo_do_arquivo(_xml(tmp_path, PEDIDO)), 2)


def test_o_relatorio_refeito_da_pasta_mostra_a_cobertura_e_sem_o_arquivo_usa_o_envelope(tmp_path):
    (tmp_path / C.ARQUIVO).write_text(_xml(tmp_path, PEDIDO), encoding="utf-8", newline="\n")
    bloco = C.para_o_envelope(C.da_pasta(tmp_path))
    do_envelope = relatorio_do_envelope.cobertura_do_envelope({"testes": {"coberturaCodigo": bloco}})
    assert do_envelope["linhas"] == {"cobertas": 1, "validas": 3} and do_envelope["arquivos"] == []
    assert relatorio_do_envelope.cobertura_do_envelope({"testes": None}) is None
    assert "<b>33,3%</b>" in C.secao(do_envelope) and "arquivos com mais linhas sem teste" not in C.secao(do_envelope)


def test_o_coverlet_tem_versao_fixa_na_imagem():
    docker = (Path(__file__).resolve().parent.parent / "imagem" / "Dockerfile").read_text(encoding="utf-8")
    assert "ARG COVERLET_VERSAO=10.0.1" in docker and 'dotnet tool install --global coverlet.console --version "${COVERLET_VERSAO}"' in docker
    assert json.dumps(sorted(ferramentas.CATALOGO))                     # a etapa nova nao entra no catalogo das etapas simples
    assert "cobertura" not in ferramentas.CATALOGO and "cobertura" in M.COM_ARTEFATO


# ------------------------------------------------------------------ complexo e sem teste (CRAP)
def test_crap_e_a_formula_do_artigo():
    assert C.crap(10, 1.0) == 10 and C.crap(10, 0.0) == 110 and C.crap(20, 0.5) == pytest.approx(70)


def _arq(*metodos):
    return {"metodos": [{"tipo": "Loja.Pedido", "nome": f"{n}()", "assembly": asm, "arquivo": "src/Loja/Pedido.cs", "linha": linha,
                         "gerado": False, "complexidadeDeFonte": c, "complexidadeIl": c, "acima": acima}
                        for n, asm, linha, c, acima in metodos]}


def test_cruza_pela_linha_e_ordena_pelo_crap(tmp_path):
    resumo = C.resumo_do_arquivo(_xml(tmp_path, PEDIDO))          # Fechar: linha 10, 1 de 2 cobertas; Abrir: linha 20, 0 de 1
    arq = _arq(("Fechar", "Loja", 10, 18, ["complexidadeDeFonte"]), ("Abrir", "Loja", 20, 16, ["complexidadeIl"]),
               ("SoGrande", "Loja", 10, 40, ["linhasLogicas"]),                  # acima so de tamanho: nao e "complexo"
               ("Sumido", "Loja", 99, 30, ["complexidadeDeFonte"]),               # assembly medido, linha que nao casa: fora
               ("NaApi", "Loja.Api", 5, 20, ["complexidadeDeFonte"]))             # assembly que nenhum teste carregou
    itens = C.complexos_sem_teste(resumo, arq)
    assert [(i["metodo"], round(i["cobertura"], 2), i["crap"], i["assemblySemTeste"]) for i in itens] == [
        ("NaApi()", 0.0, 420.0, True), ("Abrir()", 0.0, 272.0, False), ("Fechar()", 0.5, 58.5, False)]


def test_metodo_coberto_inteiro_nao_entra_e_sem_medida_nao_ha_lista(tmp_path):
    inteiro = PEDIDO.replace('hits="0"', 'hits="1"').replace("50% (1/2)", "100% (2/2)")
    resumo = C.resumo_do_arquivo(_xml(tmp_path, inteiro))
    assert C.complexos_sem_teste(resumo, _arq(("Fechar", "Loja", 10, 18, ["complexidadeDeFonte"]))) == []
    assert C.complexos_sem_teste(None, _arq()) == [] and C.complexos_sem_teste(resumo, None) == []


def test_o_cartao_mostra_a_lista_quando_ha_arquitetura_e_some_sem_ela(tmp_path):
    resumo = C.resumo_do_arquivo(_xml(tmp_path, PEDIDO))
    arq = _arq(("Fechar", "Loja", 10, 18, ["complexidadeDeFonte"]))
    h = C.secao(resumo, 0, arq)
    assert "<h4>Complexos e com pouco teste</h4>" in h and "Pedido.<b>Fechar</b>" in h and "<b>1</b> estão acima" in h
    assert "Complexos e com pouco teste" not in C.secao(resumo)

