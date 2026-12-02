"""A versao que corrige cada pacote vulneravel, e o comando para atualizar (AB#10921, ADR-0032)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from depsnitch import correcao as C
from depsnitch import ferramentas as F
from depsnitch import relatorio as R
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade


@pytest.fixture(autouse=True)
def sem_base_local(tmp_path, monkeypatch):
    """Os testes nao podem depender da base que a maquina de quem roda tem ou nao tem."""
    monkeypatch.setenv("DEPSNITCH_BASES", str(tmp_path / "bases-vazias"))


def aviso(ident, pacote, *faixas, apelidos=(), eco="NuGet", tipo="ECOSYSTEM"):
    """Um aviso do OSV. Cada faixa e (introduzida, corrigida); corrigida None = sem versao que corrige."""
    eventos = []
    for inicio, fim in faixas:
        eventos.append({"introduced": inicio})
        if fim:
            eventos.append({"fixed": fim})
    return {"id": ident, "aliases": list(apelidos),
            "affected": [{"package": {"name": pacote, "ecosystem": eco}, "ranges": [{"type": tipo, "events": eventos}]}]}


def osv(*pacotes):
    """O JSON do osv-scanner: pacotes = (nome, versao, [avisos])."""
    return {"results": [{"source": {"path": "/alvo/sbom-dotnet.json", "type": "sbom"},
                         "packages": [{"package": {"name": n, "version": v, "ecosystem": "NuGet"}, "vulnerabilities": a}
                                      for n, v, a in pacotes]}]}


def achado(pacote, versao, ident, projeto="Loja.Api", direto=True, **mais):
    linha = f"> {pacote} {versao} {versao} High https://github.com/advisories/{ident}"
    return Achado("dotnet-vulnerable", "dependencias", Severidade.ALTA, linha, arquivo="Loja.sln",
                  dados={"pacote": pacote, "versao": versao, "aviso": ident, "projeto": projeto, "direto": direto, **mais})


# ------------------------------------------------------------------ comparar versoes
@pytest.mark.parametrize("menor, maior", [
    ("7.0.4", "7.0.7"), ("7.0.7", "8.0.3"), ("4.8.3", "4.8.5"), ("1.9", "1.10"), ("1.10.2", "1.11.0"),
    ("13.0.1-beta2", "13.0.1"), ("13.0.0", "13.0.1-beta2"), ("2.0", "2.0.0.1"),
])
def test_a_ordem_das_versoes_e_numerica_e_a_pre_release_vem_antes(menor, maior):
    assert C.ordem(menor) < C.ordem(maior)


def test_versao_com_e_sem_zeros_no_fim_e_a_mesma_e_o_metadado_nao_conta():
    assert C.ordem("2.0") == C.ordem("2.0.0") == C.ordem("2.0.0+abc123")


# ------------------------------------------------------------------ a versao que corrige
def test_vale_o_fim_da_faixa_em_que_a_versao_em_uso_esta():
    """Quem usa a 7.0.4 recebe a 7.0.7 (menor mudanca), nao a 8.0.3."""
    a = aviso("GHSA-aaaa-bbbb-cccc", "Loja.Banco", ("8.0.0", "8.0.3"), ("4.0.0", "4.0.14"), ("7.0.0", "7.0.7"))
    assert C.versao_que_corrige(a, "Loja.Banco", "7.0.4") == "7.0.7"
    assert C.versao_que_corrige(a, "Loja.Banco", "8.0.1") == "8.0.3"


def test_faixa_que_comeca_no_zero_pega_qualquer_versao_abaixo_da_corrigida():
    a = aviso("GHSA-aaaa-bbbb-cccc", "Loja.Mapa", ("0", "15.1.1"), ("16.0.0", "16.1.1"))
    assert C.versao_que_corrige(a, "Loja.Mapa", "12.0.1") == "15.1.1"


def test_fora_de_toda_faixa_vale_a_menor_corrigida_acima_da_versao_em_uso():
    a = aviso("GHSA-aaaa-bbbb-cccc", "Loja.Banco", ("7.0.0", "7.0.7"), ("8.0.0", "8.0.3"))
    assert C.versao_que_corrige(a, "Loja.Banco", "6.0.0") == "7.0.7"
    assert C.versao_que_corrige(a, "Loja.Banco", "9.0.0") == ""          # ja esta acima de todas


def test_aviso_sem_versao_corrigida_devolve_vazio():
    assert C.versao_que_corrige(aviso("GHSA-aaaa-bbbb-cccc", "Loja.Velho", ("0", None)), "Loja.Velho", "1.0.0") == ""


def test_so_conta_a_faixa_do_mesmo_pacote_e_do_mesmo_ecossistema():
    """Um aviso lista varios pacotes (e o mesmo nome em outro ecossistema): cada um tem a sua versao."""
    a = aviso("GHSA-aaaa-bbbb-cccc", "Loja.Outro", ("0", "9.9.9"))
    a["affected"] += aviso("x", "loja.identidade", ("0", "4.2.1"), eco="npm")["affected"]
    a["affected"] += aviso("x", "Loja.Identidade", ("0", "1.11.4"))["affected"]
    assert C.versao_que_corrige(a, "Loja.Identidade", "1.7.0") == "1.11.4"


def test_o_nome_do_pacote_do_nuget_nao_diferencia_maiuscula():
    a = aviso("GHSA-aaaa-bbbb-cccc", "loja.banco", ("0", "2.0.0"))
    assert C.versao_que_corrige(a, "Loja.Banco", "1.0.0") == "2.0.0"


def test_faixa_de_commit_do_git_nao_e_versao():
    a = aviso("GHSA-aaaa-bbbb-cccc", "Loja.Banco", ("0", "50774cd97099"), tipo="GIT")
    assert C.versao_que_corrige(a, "Loja.Banco", "1.0.0") == ""


def test_a_tabela_acha_o_aviso_pelo_identificador_e_pelos_apelidos():
    dados = osv(("Loja.Banco", "7.0.4", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Banco", ("7.0.0", "7.0.7"), apelidos=["CVE-2024-0001"])]))
    assert C.tabela_do_osv(dados) == {("loja.banco", "7.0.4"): {"GHSA-aaaa-bbbb-cccc": "7.0.7", "CVE-2024-0001": "7.0.7"}}
    assert C.tabela_do_osv({}) == {} and C.tabela_do_osv({"results": []}) == {}


# ------------------------------------------------------------------ o que o dotnet list diz
EN = """
The following sources were used:
   https://api.nuget.org/v3/index.json

Project `Loja.Api` has the following vulnerable packages
   [net8.0]:
   Top-level Package      Requested   Resolved   Severity   Advisory URL
   > Loja.Json            12.0.1      12.0.1     High       https://github.com/advisories/GHSA-aaaa-bbbb-cccc

   Transitive Package     Resolved   Severity   Advisory URL
   > Loja.Banco           7.0.4      Moderate   https://github.com/advisories/GHSA-dddd-eeee-ffff

Project `Loja.Dominio` has the following vulnerable packages
   [net8.0]:
   Transitive Package     Resolved   Severity   Advisory URL
   > Loja.Banco           7.0.4      Moderate   https://github.com/advisories/GHSA-dddd-eeee-ffff
"""
PT = """
O projeto `Loja.Api` tem os pacotes vulneráveis a seguir
   [net8.0]:
   Pacote de Nível Superior      Solicitado   Resolvido   Severidade   URL do aviso
   > Loja.Json                   12.0.1       12.0.1      High         https://github.com/advisories/GHSA-aaaa-bbbb-cccc
   Pacote Transitivo      Resolvido   Severidade   URL do aviso
   > Loja.Banco           7.0.4       Moderate     https://github.com/advisories/GHSA-dddd-eeee-ffff
"""


@pytest.mark.parametrize("saida", [EN, PT])
def test_cada_linha_vira_achado_com_pacote_versao_aviso_projeto_e_se_e_direto(saida):
    achados = F.achados_do_dotnet_list(saida, "Loja.sln")
    json_, banco = achados[0], achados[1]
    assert json_.dados == {"pacote": "Loja.Json", "versao": "12.0.1", "aviso": "GHSA-aaaa-bbbb-cccc", "projeto": "Loja.Api", "direto": True}
    assert banco.dados == {"pacote": "Loja.Banco", "versao": "7.0.4", "aviso": "GHSA-dddd-eeee-ffff", "projeto": "Loja.Api", "direto": False}
    assert json_.severidade is Severidade.ALTA and banco.severidade is Severidade.MEDIA


def test_o_titulo_o_arquivo_e_a_regra_do_achado_continuam_os_de_sempre():
    """O titulo e a linha inteira e a regra fica vazia: e o que agrupa no relatorio e o que identifica no envelope."""
    achados = F.achados_do_dotnet_list(EN, "Loja.sln")
    assert len(achados) == 3 and achados[2].dados["projeto"] == "Loja.Dominio"
    assert achados[0].titulo == "> Loja.Json            12.0.1      12.0.1     High       https://github.com/advisories/GHSA-aaaa-bbbb-cccc"
    assert all(a.arquivo == "Loja.sln" and a.regra == "" and a.detalhe == "" for a in achados)


def test_linha_que_o_depsnitch_nao_entende_continua_achado_so_sem_os_dados():
    achados = F.achados_do_dotnet_list("Project `Loja.Api` has\n   > formato que ninguem previu", "Loja.sln")
    assert len(achados) == 1 and achados[0].dados == {} and achados[0].severidade is Severidade.ALTA


def test_sem_cabecalho_reconhecido_duas_versoes_na_linha_e_referencia_direta():
    solto = ("Projeto `Loja.Api`\n   > Loja.Json 12.0.1 12.0.1 High https://github.com/advisories/GHSA-aaaa-bbbb-cccc\n"
             "   > Loja.Banco 7.0.4 High https://github.com/advisories/GHSA-dddd-eeee-ffff")
    assert [a.dados["direto"] for a in F.achados_do_dotnet_list(solto, "Loja.sln")] == [True, False]


def test_com_o_clone_o_achado_ganha_o_caminho_do_csproj_e_o_arquivo_de_versoes_centralizadas(tmp_path):
    (tmp_path / "src" / "Loja.Api").mkdir(parents=True)
    (tmp_path / "src" / "Loja.Api" / "Loja.Api.csproj").write_text("<Project/>", encoding="utf-8")
    sem = F.achados_do_dotnet_list(EN, "Loja.sln", tmp_path)
    assert sem[0].dados["csproj"] == "src/Loja.Api/Loja.Api.csproj" and "central" not in sem[0].dados
    assert sem[2].dados["csproj"] == ""                                  # o Loja.Dominio nao tem .csproj com esse nome
    (tmp_path / "Directory.Packages.props").write_text("<Project/>", encoding="utf-8")
    assert F.achados_do_dotnet_list(EN, "Loja.sln", tmp_path)[0].dados["central"] == "Directory.Packages.props"


# ------------------------------------------------------------------ marcar os achados
def test_marcar_poe_a_versao_o_comando_e_a_frase_no_achado():
    a = achado("Loja.Banco", "7.0.4", "GHSA-dddd-eeee-ffff", direto=False, csproj="src/Loja.Api/Loja.Api.csproj")
    tabela = C.tabela_do_osv(osv(("Loja.Banco", "7.0.4", [aviso("GHSA-dddd-eeee-ffff", "Loja.Banco", ("7.0.0", "7.0.7"))])))
    assert C.marcar([a], tabela) == (1, 1)
    assert a.dados["corrige"] == a.dados["atualizarPara"] == "7.0.7"
    assert C.comando(a.dados) == "dotnet add src/Loja.Api/Loja.Api.csproj package Loja.Banco --version 7.0.7"
    assert a.detalhe == ("Em uso: 7.0.4 (referência transitiva, projeto Loja.Api). Corrige na 7.0.7. "
                         "Atualizar: dotnet add src/Loja.Api/Loja.Api.csproj package Loja.Banco --version 7.0.7")


def test_dois_avisos_no_mesmo_pacote_o_comando_usa_a_maior_versao():
    um, dois = achado("Loja.Id", "1.7.0", "GHSA-aaaa-aaaa-aaaa"), achado("Loja.Id", "1.7.0", "GHSA-bbbb-bbbb-bbbb")
    outro_projeto = achado("Loja.Id", "1.7.0", "GHSA-aaaa-aaaa-aaaa", projeto="Loja.Dominio")
    tabela = C.tabela_do_osv(osv(("Loja.Id", "1.7.0", [aviso("GHSA-aaaa-aaaa-aaaa", "Loja.Id", ("0", "1.10.2")),
                                                       aviso("GHSA-bbbb-bbbb-bbbb", "Loja.Id", ("0", "1.11.4"))])))
    C.marcar([um, dois, outro_projeto], tabela)
    assert (um.dados["corrige"], um.dados["atualizarPara"]) == ("1.10.2", "1.11.4")
    assert (dois.dados["corrige"], dois.dados["atualizarPara"]) == ("1.11.4", "1.11.4")
    assert "Outro aviso do mesmo pacote pede a 1.11.4." in um.detalhe and "--version 1.11.4" in um.detalhe
    # no outro projeto o dotnet list so listou um aviso, mas o osv conhece os dois para esta versao: o comando e o mesmo
    assert (outro_projeto.dados["corrige"], outro_projeto.dados["atualizarPara"]) == ("1.10.2", "1.11.4")


def test_o_comando_do_achado_do_dotnet_list_conta_o_aviso_que_so_o_osv_ve():
    """Medido no piloto em 30/11: o aviso listado corrigia na 15.1.1, e dois que so o osv via pediam a 15.1.4."""
    a = achado("Loja.Mapa", "12.0.1", "GHSA-aaaa-aaaa-aaaa")
    tabela = C.tabela_do_osv(osv(("Loja.Mapa", "12.0.1", [aviso("GHSA-aaaa-aaaa-aaaa", "Loja.Mapa", ("0", "15.1.1")),
                                                          aviso("GHSA-so-no-osv", "Loja.Mapa", ("0", "15.1.4"))])))
    C.marcar([a], tabela)
    assert (a.dados["corrige"], a.dados["atualizarPara"]) == ("15.1.1", "15.1.4")
    assert C.maior_que_corrige(tabela, "loja.mapa", "12.0.1") == "15.1.4" and C.maior_que_corrige(tabela, "Loja.Mapa", "9.9.9") == ""


def test_aviso_que_o_osv_nao_conhece_deixa_o_achado_como_estava():
    a = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc")
    antes = dict(a.dados)
    assert C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-zzzz-zzzz-zzzz", "Loja.Json", ("0", "13.0.1"))])))) == (0, 0)
    assert C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "13.0.0", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))])))) == (0, 0)
    assert a.dados == antes and a.detalhe == "" and C.texto(a.dados) == ""


def test_aviso_sem_versao_corrigida_diz_isso_e_nao_inventa_comando():
    a = achado("Loja.Velho", "1.0.0", "GHSA-aaaa-bbbb-cccc")
    assert C.marcar([a], C.tabela_do_osv(osv(("Loja.Velho", "1.0.0", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Velho", ("0", None))])))) == (0, 1)
    assert a.dados["corrige"] == "" and C.comando(a.dados) == ""
    assert a.detalhe == "Em uso: 1.0.0 (referência direta, projeto Loja.Api). O aviso não publicou versão que corrige."


def test_com_versoes_centralizadas_nao_ha_comando_ha_onde_trocar():
    a = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc", central="Directory.Packages.props", csproj="src/Loja.Api/Loja.Api.csproj")
    C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]))))
    assert C.comando(a.dados) == ""
    assert a.detalhe.endswith("Atualizar: em Directory.Packages.props, trocar a versão de Loja.Json para 13.0.1.")


def test_o_comando_poe_aspas_em_caminho_com_espaco_e_avisa_quando_nao_achou_o_csproj():
    d = {"pacote": "Loja.Json", "atualizarPara": "13.0.1", "csproj": "Minha Loja/Loja.Api.csproj"}
    assert C.comando(d) == 'dotnet add "Minha Loja/Loja.Api.csproj" package Loja.Json --version 13.0.1'
    assert C.comando({**d, "csproj": ""}) == "dotnet add <caminho do .csproj> package Loja.Json --version 13.0.1"


def test_aviso_que_so_o_osv_ve_vira_achado_e_o_que_o_dotnet_list_listou_nao_duplica():
    """ADR-0033. O do Loja.Banco esta listado pelo apelido: nao entra de novo."""
    so_osv = aviso("GHSA-so-no-osv", "Loja.Json", ("0", "13.0.2"))
    so_osv.update(summary="Estouro de pilha ao ler JSON muito aninhado", database_specific={"severity": "HIGH"})
    dados = osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1")), so_osv]),
                ("Loja.Banco", "7.0.4", [aviso("GHSA-xxxx-xxxx-xxxx", "Loja.Banco", ("0", "7.0.7"), apelidos=["GHSA-dddd-eeee-ffff"])]),
                ("Loja.Mapa", "12.0.1", [aviso("GHSA-mapa-mapa-mapa", "Loja.Mapa", ("0", "15.1.1"))]))
    listados = [achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc"), achado("Loja.Banco", "7.0.4", "GHSA-dddd-eeee-ffff")]
    novos = C.so_no_osv(listados, dados)
    assert [(a.titulo, a.regra, a.severidade) for a in novos] == [
        ("Loja.Json 12.0.1 — GHSA-so-no-osv", "GHSA-so-no-osv", Severidade.ALTA),
        ("Loja.Mapa 12.0.1 — GHSA-mapa-mapa-mapa", "GHSA-mapa-mapa-mapa", Severidade.MEDIA)]      # sem rotulo: media
    assert all(a.ferramenta == "osv-scanner" and a.categoria == "dependencias" and a.arquivo == "" for a in novos)
    assert novos[0].dados == {"pacote": "Loja.Json", "versao": "12.0.1", "aviso": "GHSA-so-no-osv", "fonte": "osv",
                              "corrige": "13.0.2", "atualizarPara": "13.0.2", "resumo": "Estouro de pilha ao ler JSON muito aninhado"}
    assert novos[0].detalhe == ("Em uso: 12.0.1 (aviso do OSV, lido do SBOM; o dotnet list não listou). Corrige na 13.0.2. "
                                "Atualizar: dotnet add <caminho do .csproj> package Loja.Json --version 13.0.2 "
                                "Estouro de pilha ao ler JSON muito aninhado")
    assert C.so_no_osv(listados, {"results": []}) == []


def test_o_comando_do_aviso_do_osv_usa_a_maior_versao_entre_todos_os_avisos_do_pacote():
    """O aviso listado pede a 13.0.5; o que so o osv ve pede a 13.0.2. Um comando so: 13.0.5."""
    dados = osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.5")),
                                         aviso("GHSA-so-no-osv", "Loja.Json", ("0", "13.0.2"))]))
    novo, = C.so_no_osv([achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc")], dados)
    assert (novo.dados["corrige"], novo.dados["atualizarPara"]) == ("13.0.2", "13.0.5")
    assert "Outro aviso do mesmo pacote pede a 13.0.5." in novo.detalhe


def test_aviso_do_osv_sem_versao_corrigida_e_de_outro_ecossistema():
    sem = osv(("Loja.Velho", "1.0.0", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Velho", ("0", None))]))
    novo, = C.so_no_osv([], sem)
    assert novo.dados["corrige"] == "" and novo.dados["atualizarPara"] == "" and "não publicou versão que corrige" in novo.detalhe
    sem["results"][0]["packages"][0]["package"]["ecosystem"] = "npm"
    assert C.so_no_osv([], sem) == []


# ------------------------------------------------------------------ a consulta
def _saida(out="", err="", codigo=0, expirou=False):
    return SimpleNamespace(out=out, err=err, codigo=codigo, expirou=expirou, duracao_s=1.0)


def test_a_consulta_le_o_sbom_da_pasta_da_corrida_com_a_imagem_da_etapa_de_dependencias(tmp_path, monkeypatch):
    chamadas = []
    monkeypatch.setattr(C, "docker_disponivel", lambda: (True, "ok"))
    monkeypatch.setattr(C, "rodar_container", lambda imagem, args, montagem, **kw: chamadas.append((imagem, args, montagem)) or _saida(
        json.dumps({"results": []}), "Scanned /alvo/sbom-dotnet.json as CycloneDX SBOM and found 217 packages", 0))
    assert C.consultar(tmp_path) == ({"results": []}, "", "pela rede, porque a base local não existe: rode `depsnitch atualizar`")
    assert chamadas == [(F.IMG_OSV, ["--format", "json", "--sbom", "/alvo/sbom-dotnet.json"], tmp_path)]
    assert C.IMG_OSV == F.IMG_OSV


@pytest.mark.parametrize("docker, saida, motivo", [
    ((False, "daemon parado"), None, "o Docker não está disponível (daemon parado)"),
    ((True, ""), _saida(expirou=True), "o osv-scanner passou do tempo"),
    ((True, ""), _saida("", "unable to pull image", 125), "o osv-scanner não leu o SBOM (rc=125). unable to pull image"),
    ((True, ""), _saida(json.dumps({"results": []}), "nada lido", 0), "o osv-scanner não leu o SBOM (rc=0). nada lido"),
])
def test_consulta_que_nao_prova_que_leu_devolve_o_motivo(tmp_path, monkeypatch, docker, saida, motivo):
    """A mesma regra da etapa de dependencias: sem "Scanned ... and found N packages", nao leu."""
    monkeypatch.setattr(C, "docker_disponivel", lambda: docker)
    monkeypatch.setattr(C, "rodar_container", lambda *a, **kw: saida)
    assert C.consultar(tmp_path) == (None, motivo, "")


# ------------------------------------------------------------------ aplicar na corrida
def _corrida():
    achados = [achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc"), achado("Loja.Banco", "7.0.4", "GHSA-dddd-eeee-ffff")]
    return [Resultado("dotnet-test", "testes", Estado.OK),
            Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 2.0, "1 projeto(s) conferido(s): Loja.Api", achados)]


DADOS = osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]),
            ("Loja.Mapa", "12.0.1", [aviso("GHSA-mapa-mapa-mapa", "Loja.Mapa", ("0", "15.1.1"))]))


def test_aplicar_enriquece_o_que_o_dotnet_list_listou_e_acrescenta_o_que_so_o_osv_ve(tmp_path, monkeypatch):
    (tmp_path / C.SBOM).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(C, "consultar", lambda pasta, timeout=600: (DADOS, "", "sem rede, base local de 30/11/2026 10:00"))
    resultados = _corrida()
    etapa = resultados[1]
    antes = [(a.titulo, a.severidade, a.arquivo, a.regra) for a in etapa.achados]
    obs = C.aplicar(resultados, tmp_path, {})
    assert obs == ("Conferência no OSV, a partir do SBOM (sem rede, base local de 30/11/2026 10:00): 1 de 2 achado(s) do dotnet list com versão que corrige. "
                   "1 aviso(s) que o dotnet list não listou entraram como achado, com a regra do aviso.")
    assert etapa.mensagem == "1 projeto(s) conferido(s): Loja.Api. " + obs
    # os dois do dotnet list continuam iguais, na frente; o do osv entra no fim
    assert etapa.estado is Estado.OK and [(a.titulo, a.severidade, a.arquivo, a.regra) for a in etapa.achados[:2]] == antes
    assert etapa.achados[0].dados["corrige"] == "13.0.1" and "corrige" not in etapa.achados[1].dados
    assert [(a.titulo, a.ferramenta) for a in etapa.achados[2:]] == [("Loja.Mapa 12.0.1 — GHSA-mapa-mapa-mapa", "osv-scanner")]
    assert resultados[0].achados == []                                   # as outras etapas nao sao tocadas


def test_sem_sbom_ou_sem_consulta_o_achado_sai_como_hoje_e_a_etapa_diz_o_motivo(tmp_path, monkeypatch):
    resultados = _corrida()
    assert C.aplicar(resultados, tmp_path, {}) == "Versão que corrige: não consultada, porque a etapa sbom não rodou nesta corrida."
    (tmp_path / C.SBOM).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(C, "consultar", lambda pasta, timeout=600: (None, "o Docker não está disponível (daemon parado)", ""))
    outra = _corrida()
    assert C.aplicar(outra, tmp_path, {}) == "Conferência no OSV: não foi feita, porque o Docker não está disponível (daemon parado)."
    assert all("corrige" not in a.dados and a.detalhe == "" for r in (resultados[1], outra[1]) for a in r.achados)
    assert len(resultados[1].achados) == len(outra[1].achados) == 2


def test_etapa_sem_achado_tambem_e_conferida_e_ganha_o_que_so_o_osv_ve(tmp_path, monkeypatch):
    (tmp_path / C.SBOM).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(C, "consultar", lambda pasta, timeout=600: (DADOS, "", "sem rede, base local de 30/11/2026 10:00"))
    limpa = [Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, "1 projeto(s) conferido(s): Loja.Api")]
    obs = C.aplicar(limpa, tmp_path, {})
    assert obs.startswith("Conferência no OSV, a partir do SBOM (sem rede, base local de 30/11/2026 10:00): 0 de 0 achado(s)") and "2 aviso(s)" in obs
    assert [a.regra for a in limpa[0].achados] == ["GHSA-aaaa-bbbb-cccc", "GHSA-mapa-mapa-mapa"]


def test_etapa_limpa_e_osv_limpo_nao_ganham_observacao(tmp_path, monkeypatch):
    (tmp_path / C.SBOM).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(C, "consultar", lambda pasta, timeout=600: ({"results": []}, "", "pela rede"))
    limpa = [Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, "1 projeto(s) conferido(s): Loja.Api")]
    assert C.aplicar(limpa, tmp_path, {}) == "" and limpa[0].mensagem == "1 projeto(s) conferido(s): Loja.Api" and limpa[0].achados == []


def test_etapa_que_nao_executou_ou_que_nao_existe_nao_e_conferida(tmp_path, monkeypatch):
    """Etapa que falhou nao pode ganhar achado: pareceria que ela leu o produto."""
    monkeypatch.setattr(C, "consultar", lambda *a, **kw: pytest.fail("não era para consultar"))
    (tmp_path / C.SBOM).write_text("{}", encoding="utf-8")
    for estado in (Estado.FALHOU, Estado.PULADA, Estado.TIMEOUT):
        r = [Resultado("dotnet-vulnerable", "dependencias", estado, 1.0, "motivo")]
        assert C.aplicar(r, tmp_path, {}) == "" and r[0].mensagem == "motivo" and r[0].achados == []
    assert C.aplicar([Resultado("dotnet-test", "testes", Estado.OK)], tmp_path, {}) == ""


def test_sem_sbom_e_sem_achado_nao_ha_o_que_dizer(tmp_path):
    limpa = [Resultado("dotnet-vulnerable", "dependencias", Estado.OK, 1.0, "1 projeto(s) conferido(s): Loja.Api")]
    assert C.aplicar(limpa, tmp_path, {}) == "" and limpa[0].mensagem == "1 projeto(s) conferido(s): Loja.Api"


# ------------------------------------------------------------------ no relatorio
def _marcado(**mais):
    a = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc", csproj="src/Loja.Api/Loja.Api.csproj", **mais)
    C.marcar([a], C.tabela_do_osv(osv(("Loja.Json", "12.0.1", [aviso("GHSA-aaaa-bbbb-cccc", "Loja.Json", ("0", "13.0.1"))]))))
    return a


def test_a_linha_do_achado_mostra_em_uso_corrige_na_e_o_comando_para_copiar():
    html = R._linha(_marcado(), "", "", False)
    assert "<b>Loja.Json</b> · em uso <b>12.0.1</b> · referência direta em Loja.Api" in html
    assert "Corrige na <b class='corr-v'>13.0.1</b>" in html
    cmd = "dotnet add src/Loja.Api/Loja.Api.csproj package Loja.Json --version 13.0.1"
    assert f"<code>{cmd}</code>" in html and f'data-copiar="{cmd}" hidden>copiar</button>' in html
    assert "class='det'" not in html and "corr-nota" not in html          # a frase do envelope nao aparece duas vezes


def test_referencia_transitiva_explica_o_que_o_comando_faz():
    html = R._linha(_marcado(direto=False), "", "", False)
    assert "referência transitiva em Loja.Api" in html and "Este pacote vem por outro pacote." in html


def test_com_versoes_centralizadas_a_linha_diz_onde_trocar_e_nao_tem_comando():
    html = R._linha(_marcado(central="Directory.Packages.props"), "", "", False)
    assert "<code>Directory.Packages.props</code>" in html and "para <code>13.0.1</code>" in html and "dotnet add" not in html


def test_achado_sem_a_consulta_sai_como_sempre_saiu():
    cru = achado("Loja.Json", "12.0.1", "GHSA-aaaa-bbbb-cccc")
    assert R._linha(cru, "", "", False) == R._linha(Achado("dotnet-vulnerable", "dependencias", Severidade.ALTA, cru.titulo, arquivo="Loja.sln"), "", "", False)
    assert "corr" not in R._linha(cru, "", "", False)


def test_o_bloco_escapa_o_que_vem_da_ferramenta_e_nao_carrega_recurso_externo():
    a = achado("Loja<b>", "1.0.0", "GHSA-aaaa-bbbb-cccc", projeto="P<script>", csproj="a'b/P.csproj")
    C.marcar([a], C.tabela_do_osv(osv(("Loja<b>", "1.0.0", [aviso("GHSA-aaaa-bbbb-cccc", "Loja<b>", ("0", "2.0.0"))]))))
    html = R._correcao_html(a)
    assert "Loja&lt;b&gt;" in html and "P&lt;script&gt;" in html and "<script" not in html and "a&#x27;b/P.csproj" in html
    assert "http" not in html and "<a " not in html and "<img" not in html


def test_o_achado_que_veio_do_osv_diz_de_onde_veio_e_nao_inventa_projeto():
    so_osv = aviso("GHSA-so-no-osv", "Loja.Json", ("0", "13.0.2"))
    so_osv["summary"] = "Estouro de pilha <ao> ler JSON"
    novo, = C.so_no_osv([], osv(("Loja.Json", "12.0.1", [so_osv])))
    html = R._linha(novo, "", "", False)
    assert "<b>Loja.Json</b> · em uso <b>12.0.1</b> · aviso do OSV, lido do SBOM" in html and "referência" not in html
    assert "<code>dotnet add &lt;caminho do .csproj&gt; package Loja.Json --version 13.0.2</code>" in html
    assert "O <code>dotnet list</code> não listou este aviso." in html and "Estouro de pilha &lt;ao&gt; ler JSON" in html
    assert "class='det'" not in html
    grupo = R._grupo_html("GHSA-so-no-osv", [novo], "", "")
    assert "href='https://github.com/advisories/GHSA-so-no-osv'" in grupo and "class='ajuda'" in grupo     # link do aviso e a ajuda de pacote
