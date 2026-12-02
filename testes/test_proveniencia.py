"""Proveniencia da corrida: as versoes que entram no relatorio. So as funcoes de leitura, sem processo."""
from __future__ import annotations

from pathlib import Path

from depsnitch import proveniencia as P
from depsnitch import relatorio as R
from depsnitch.nucleo import Saida


def test_primeira_linha_ignora_linha_em_branco_e_falha_vira_nao_identificado():
    assert P.primeira_linha(Saida(0, "\n  10.0.403  \noutra", "", 0.1)) == "10.0.403"
    assert P.primeira_linha(Saida(1, "10.0.403", "", 0.1)) == P.NAO_IDENTIFICADO
    assert P.primeira_linha(Saida(0, "", "", 0.1)) == P.NAO_IDENTIFICADO


def test_versao_da_ferramenta_dotnet():
    listagem = ("Package Id      Version      Commands\n"
                "---------------------------------------\n"
                "coverlet.console   10.0.1   coverlet\n"
                "cyclonedx          5.5.0    dotnet-CycloneDX\n")
    assert P.versao_da_ferramenta_dotnet(listagem, "CycloneDX") == "5.5.0"
    assert P.versao_da_ferramenta_dotnet(listagem, "nao-instalada") == P.NAO_IDENTIFICADO
    assert P.versao_da_ferramenta_dotnet("", "cyclonedx") == P.NAO_IDENTIFICADO


def test_digest_da_imagem():
    sha = "sha256:" + "a1" * 32
    assert P.digest_da_imagem(Saida(0, f"ghcr.io/google/osv-scanner@{sha}\n", "", 0.1)) == sha
    assert P.digest_da_imagem(Saida(1, "", "No such image", 0.1)) == P.NAO_IDENTIFICADO
    assert P.digest_da_imagem(Saida(0, "<no value>", "", 0.1)) == P.NAO_IDENTIFICADO  # imagem construida local


def test_coletar_so_inclui_as_ferramentas_das_etapas_pedidas(monkeypatch, tmp_path):
    chamadas = []

    def fake(cmd, cwd=None, timeout=0):
        chamadas.append((tuple(cmd), cwd))
        return Saida(0, "1.2.3\n", "", 0.1)
    monkeypatch.setattr(P.nucleo, "rodar", fake)

    nomes = [n for n, _ in P.coletar(tmp_path, tmp_path / "alvo", ["testes"])]
    assert nomes == ["depsnitch", "sistema", "python", "git", "SDK do .NET (no clone)"]
    # o SDK e lido dentro do clone: um global.json do repositorio analisado muda a resposta
    assert (("dotnet", "--version"), tmp_path / "alvo") in chamadas
    assert not any(c[0][0] == "docker" for c in chamadas)

    nomes = [n for n, _ in P.coletar(tmp_path, tmp_path / "alvo", ["segredos", "sbom"])]
    assert nomes == ["depsnitch", "sistema", "python", "git", "SDK do .NET (no clone)", "CycloneDX .NET", "docker", "gitleaks"]


def test_bloco_do_relatorio_escapa_e_some_sem_itens():
    assert R._bloco_proveniencia(None) == "" and R._bloco_proveniencia([]) == ""
    html = R._bloco_proveniencia([("SDK", "10.0.403"), ("<b>x</b>", "<script>")])
    assert "<code>10.0.403</code>" in html
    assert "<script>" not in html and "<b>x</b>" not in html


def test_relatorio_sem_proveniencia_fica_como_antes(tmp_path: Path):
    destino = R.gerar("fx", "main", "0" * 40, [], tmp_path / "r.html", 1.0)
    assert "proveniencia'" not in destino.read_text(encoding="utf-8").split("</style>")[1]
