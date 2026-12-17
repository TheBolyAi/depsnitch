"""`envelope.json` 1.4.0 (AB#10950, ADR-0051): a versao que corrige tambem para o pacote que nao e do NuGet."""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from depsnitch import correcao as C
from depsnitch import envelope as E
from depsnitch import relatorio as R
from depsnitch import relatorio_dependencias as D
from depsnitch import relatorio_do_envelope as RE
from depsnitch.nucleo import Achado, Estado, Resultado, Severidade
from testes.test_envelope import VEREDITO, _corrida

ESQUEMAS = Path(__file__).resolve().parents[1] / "depsnitch" / "schema"


def _aviso(ident: str, pacote: str, *faixas: tuple[str, str], eco: str = "npm") -> dict:
    return {"id": ident, "summary": f"resumo de {ident}", "affected": [{"package": {"name": pacote, "ecosystem": eco}, "ranges": [
        {"type": "SEMVER", "events": [{"introduced": de}, {"fixed": ate}] if ate else [{"introduced": de}]} for de, ate in faixas]}]}


PACOTE = {"package": {"name": "loja-http", "version": "1.16.0", "ecosystem": "npm"}, "vulnerabilities": [
    _aviso("GHSA-aaaa-aaaa-aaaa", "loja-http", ("0", "1.16.3")),
    _aviso("GHSA-bbbb-bbbb-bbbb", "loja-http", ("0", "0.30.0"), ("1.0.0", "1.20.0")),
    _aviso("GHSA-cccc-cccc-cccc", "loja-http", ("0", "")),                   # o aviso nao publicou versao que corrige
]}


# ------------------------------------------------------------------ a conta
def test_cada_aviso_do_arquivo_de_dependencia_ganha_a_versao_que_o_corrige_e_o_pacote_a_que_resolve_todos():
    d = C.do_arquivo_de_dependencia(PACOTE)
    assert {k: (v["corrige"], v["atualizarPara"]) for k, v in d.items()} == {
        "GHSA-aaaa-aaaa-aaaa": ("1.16.3", "1.20.0"), "GHSA-bbbb-bbbb-bbbb": ("1.20.0", "1.20.0"), "GHSA-cccc-cccc-cccc": ("", "")}
    assert all(v["ecossistema"] == "npm" and v["fonte"] == "osv" and (v["pacote"], v["versao"]) == ("loja-http", "1.16.0") for v in d.values())
    assert C.do_arquivo_de_dependencia({"package": {"name": "x", "version": "1.0.0"}, "vulnerabilities": PACOTE["vulnerabilities"]}) == {}


def test_o_texto_e_o_comando_de_outro_ecossistema_nao_falam_de_dotnet():
    d = C.do_arquivo_de_dependencia(PACOTE)["GHSA-aaaa-aaaa-aaaa"]
    assert C.de_outro_ecossistema(d) and not C.de_outro_ecossistema({"ecossistema": "NuGet"}) and not C.de_outro_ecossistema({})
    assert C.comando(d) == ""                                               # sem comando pronto: ver a ADR-0051
    t = C.texto(d)
    assert t.startswith("Em uso: 1.16.0 (pacote do npm, lido do arquivo de dependência). Corrige na 1.16.3. Outro aviso do mesmo pacote pede a 1.20.0.")
    assert "atualize o pacote que o trouxe" in t and "dotnet" not in t and "SBOM" not in t
    assert "não publicou versão que corrige" in C.texto(C.do_arquivo_de_dependencia(PACOTE)["GHSA-cccc-cccc-cccc"])


# ------------------------------------------------------------------ a etapa
def test_a_etapa_do_osv_poe_a_correcao_no_achado_sem_consultar_nada(monkeypatch):
    from depsnitch import ferramentas as F
    saida = json.dumps({"results": [{"source": {"path": "/alvo/web/package-lock.json"}, "packages": [PACOTE]}]})

    class Resposta:
        out, err, codigo, expirou, duracao_s = saida, "Scanned /alvo/web/package-lock.json file and found 1 package", 1, False, 1.0

    monkeypatch.setattr(F, "docker_disponivel", lambda: (True, ""))
    monkeypatch.setattr(F, "rodar_container", lambda *a, **k: Resposta())
    r = F.dependencias_osv(Path("."), {})
    assert r.estado is Estado.OK and len(r.achados) == 3
    primeiro = next(a for a in r.achados if a.regra == "GHSA-aaaa-aaaa-aaaa")
    assert primeiro.dados["atualizarPara"] == "1.20.0" and primeiro.dados["resumo"] == "resumo de GHSA-aaaa-aaaa-aaaa"
    assert primeiro.titulo == "loja-http 1.16.0 — GHSA-aaaa-aaaa-aaaa" and primeiro.detalhe.startswith("Em uso: 1.16.0 (pacote do npm")


# ------------------------------------------------------------------ o envelope
def _achado(ident: str) -> Achado:
    dados = {**C.do_arquivo_de_dependencia(PACOTE)[ident], "resumo": f"resumo de {ident}"}
    return Achado("osv-scanner", "dependencias", Severidade.ALTA, f"loja-http 1.16.0 — {ident}", arquivo="web/package-lock.json",
                  regra=ident, detalhe=C.texto(dados), dados=dados)


def _env() -> dict:
    achados = [_achado("GHSA-aaaa-aaaa-aaaa"), _achado("GHSA-cccc-cccc-cccc")]
    return E.montar(_corrida(), [("dependencias", Resultado("osv-scanner", "dependencias", Estado.OK, 1.0, "", achados))], VEREDITO, [])


def test_o_envelope_sai_na_1_4_0_com_o_ecossistema_e_sem_comando():
    env = _env()
    # desde a 1.5.0 (AB#155) o envelope sai na versao nova, que mantem tudo o que a 1.4.0 trouxe
    assert env["schemaVersion"] == E.VERSAO_DO_SCHEMA and E.validar(env) == []
    assert E.validar(env, E.schema_da_versao("1.4.0")) == [] or env["schemaVersion"] != "1.4.0"
    c = env["achados"]["runs"][0]["results"][0]["properties"]["depsnitch/correcao"]
    assert c == {"pacote": "loja-http", "versaoEmUso": "1.16.0", "corrige": "1.16.3", "fonte": "osv", "ecossistema": "npm",
                 "atualizarPara": "1.20.0", "resumo": "resumo de GHSA-aaaa-aaaa-aaaa"}


def test_a_1_4_0_so_acrescenta_um_campo_e_o_schema_1_3_0_continua_no_repositorio():
    novo = json.loads((ESQUEMAS / "envelope-1.4.0.schema.json").read_text(encoding="utf-8"))
    antigo = json.loads((ESQUEMAS / "envelope-1.3.0.schema.json").read_text(encoding="utf-8"))
    campos = lambda s: s["$defs"]["resultado"]["properties"]["properties"]["properties"]["depsnitch/correcao"]["properties"]   # noqa: E731
    assert set(campos(novo)) - set(campos(antigo)) == {"ecossistema"} and set(campos(antigo)) <= set(campos(novo))
    assert campos(novo)["fonte"]["enum"] == campos(antigo)["fonte"]["enum"]
    # um envelope com pacote do npm nao passa no schema antigo (o campo nao existia), e passa no novo
    env = _env()
    assert list(Draft202012Validator(antigo).iter_errors({**env, "schemaVersion": "1.3.0"})) != []
    assert E.schema_da_versao("1.4.0").name == "envelope-1.4.0.schema.json" and E.schema_da_versao("1.3.0").name == "envelope-1.3.0.schema.json"


def test_envelope_1_3_0_guardado_continua_sendo_lido_e_refeito(tmp_path):
    """Corrida antiga: pacote .NET com correcao, sem `ecossistema`. Le como NuGet, como sempre foi."""
    env = _env()
    for r in env["achados"]["runs"][0]["results"]:
        r["properties"]["depsnitch/correcao"].pop("ecossistema")
    env["schemaVersion"] = "1.3.0"
    (tmp_path / E.ARQUIVO).write_text(json.dumps(env), encoding="utf-8")
    html = RE.refazer(tmp_path)[0].read_text(encoding="utf-8")
    assert "aviso do OSV, lido do SBOM" in html and "pacote do npm" not in html


# ------------------------------------------------------------------ a tela
def test_o_relatorio_do_envelope_mostra_o_bloco_do_front_e_a_tabela_por_pacote_ganha_a_versao(tmp_path):
    env = _env()
    html = RE.gerar(env, tmp_path / "r.html").read_text(encoding="utf-8")
    assert "pacote do npm, lido do arquivo de dependência" in html and "outro aviso do mesmo pacote pede a" in html
    blocos = "".join(html.split("<div class='corr'>")[1:3])                 # os dois blocos de correcao (a ajuda geral fica antes)
    assert "atualize o pacote que o trouxe" in blocos and "dotnet add" not in blocos.split("</div>")[0]
    assert all("dotnet" not in R._correcao_html(a) for r in RE.ler(env).resultados for a in r.achados)
    assert "O aviso não publicou versão que corrige" in html
    linhas, fora = D.por_pacote(RE.ler(env).resultados)
    assert fora == 0 and [(l["pacote"], l["versao"], l["atualizarPara"], len(l["avisos"])) for l in linhas] == [("loja-http", "1.16.0", "1.20.0", 2)]
    assert "<b class='mono'>1.20.0</b>" in html


def test_o_bloco_do_front_escapa_o_que_vem_do_aviso():
    a = _achado("GHSA-aaaa-aaaa-aaaa")
    a.dados.update(pacote="<img src=x>", resumo="<script>x</script>", ecossistema="<b>npm</b>")
    h = R._correcao_html(a)
    assert "<img" not in h and "<script>" not in h and "<b>npm</b>" not in h and "&lt;img src=x&gt;" in h
