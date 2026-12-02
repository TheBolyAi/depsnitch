"""A base de avisos do OSV guardada na maquina, e o `depsnitch atualizar` (AB#10926, ADR-0037)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from depsnitch import bases as B
from depsnitch import correcao as C
from depsnitch import doutor as D
from depsnitch import ferramentas as F

AGORA = datetime(2026, 11, 30, 22, 0, tzinfo=timezone.utc)
LEU = "Scanned /alvo/sbom-dotnet.json as CycloneDX SBOM and found 217 packages\n"
CARREGOU = "Loaded NuGet local db from /bases/osv-scanner/NuGet/all.zip\n"


def saida(out="", err="", codigo=0, expirou=False):
    return SimpleNamespace(out=out, err=err, codigo=codigo, expirou=expirou, duracao_s=0.1)


def base(onde: Path, quando: datetime | None = AGORA, conteudo: bytes = b"zip", marca: str | None = None) -> Path:
    """Monta uma base na pasta, como o `depsnitch atualizar` deixaria."""
    arq = B.arquivo(onde)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_bytes(conteudo)
    if marca is not None:
        (onde / B.MARCA).write_text(marca, encoding="utf-8")
    elif quando is not None:
        (onde / B.MARCA).write_text(json.dumps({"quando": quando.isoformat(), "ecossistemas": ["NuGet"]}), encoding="utf-8")
    return onde


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    onde = tmp_path / "bases"
    monkeypatch.setenv("DEPSNITCH_BASES", str(onde))
    return onde


# ------------------------------------------------------------------ onde fica
def test_a_pasta_vem_da_variavel_e_sem_ela_fica_ao_lado_do_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("DEPSNITCH_BASES", str(tmp_path / "x"))
    assert B.pasta() == tmp_path / "x"
    monkeypatch.delenv("DEPSNITCH_BASES")
    assert B.pasta().name == "bases" and B.pasta().parent.name == "depsnitch"
    assert B.arquivo(tmp_path).relative_to(tmp_path).as_posix() == "osv-scanner/NuGet/all.zip"


# ------------------------------------------------------------------ o estado da base
def test_base_atualizada_ha_pouco_esta_fresca_e_diz_de_quando_e(tmp_path):
    e = B.estado(base(tmp_path, AGORA - timedelta(hours=3)))
    assert e.existe and e.fresca(AGORA) and e.idade(AGORA) == timedelta(hours=3)
    assert B.descricao(e, AGORA) == f"base local de {B.dia_e_hora(AGORA - timedelta(hours=3))}"


def test_a_base_vale_menos_de_24_horas(tmp_path):
    assert B.estado(base(tmp_path, AGORA - timedelta(hours=23, minutes=59))).fresca(AGORA)
    velha = B.estado(base(tmp_path, AGORA - timedelta(hours=24)))
    assert velha.existe and not velha.fresca(AGORA) and B.descricao(velha, AGORA).endswith("com mais de 24 h")


def test_marca_com_data_no_futuro_nao_e_fresca(tmp_path):
    """Relogio errado ou arquivo mexido a mao: o depsnitch nao confia."""
    assert not B.estado(base(tmp_path, AGORA + timedelta(hours=2))).fresca(AGORA)


@pytest.mark.parametrize("montar", [
    lambda p: None,                                                              # pasta vazia
    lambda p: base(p, quando=None),                                              # arquivo sem a marca
    lambda p: base(p, conteudo=b""),                                             # arquivo vazio
    lambda p: base(p, marca="isto não é json"),
    lambda p: base(p, marca=json.dumps({"quando": "ontem", "ecossistemas": ["NuGet"]})),
    lambda p: base(p, marca=json.dumps({"quando": "2026-11-30T10:00:00", "ecossistemas": ["NuGet"]})),      # sem fuso
    lambda p: base(p, marca=json.dumps({"quando": AGORA.isoformat(), "ecossistemas": ["npm"]})),            # outra base
    lambda p: (p / B.MARCA).parent.mkdir(parents=True, exist_ok=True) or (p / B.MARCA).write_text(
        json.dumps({"quando": AGORA.isoformat(), "ecossistemas": ["NuGet"]}), encoding="utf-8"),            # marca sem o arquivo
])
def test_o_que_o_depsnitch_nao_consegue_ler_conta_como_base_que_nao_existe(tmp_path, montar):
    montar(tmp_path)
    e = B.estado(tmp_path)
    assert not e.existe and not e.fresca(AGORA) and B.descricao(e) == "a base local não existe"


# ------------------------------------------------------------------ os comandos
def test_o_comando_sem_rede_desliga_a_rede_e_monta_a_base_so_para_leitura(tmp_path):
    cmd = B.comando_sem_rede(tmp_path / "bases", tmp_path / "corrida", "sbom-dotnet.json")
    assert cmd[:5] == ["docker", "run", "--rm", "--network", "none"]
    assert f"{(tmp_path / 'bases').as_posix()}:/bases:ro" in cmd and f"{(tmp_path / 'corrida').as_posix()}:/alvo:ro" in cmd
    assert "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/bases" in cmd and F.IMG_OSV in cmd
    assert cmd[-5:] == ["--experimental-offline", "--format", "json", "--sbom", "/alvo/sbom-dotnet.json"]
    assert "--experimental-download-offline-databases" not in cmd


def test_o_comando_de_baixar_monta_a_base_para_escrita_e_tem_rede(tmp_path):
    cmd = B.comando_de_baixar(tmp_path / "bases", tmp_path / "isca")
    assert "--network" not in cmd and f"{(tmp_path / 'bases').as_posix()}:/bases" in cmd
    assert "--experimental-download-offline-databases" in cmd and cmd[-2:] == ["--sbom", "/alvo/isca.json"]


def test_le_do_stderr_quais_bases_o_osv_carregou():
    assert B.carregou(LEU + CARREGOU) == ["NuGet"] and B.carregou(LEU) == [] and B.carregou(None) == []


# ------------------------------------------------------------------ depsnitch atualizar
def _docker(monkeypatch, responde, ok=(True, "27.4.0")):
    rodados = []
    monkeypatch.setattr(B.nucleo, "docker_disponivel", lambda: ok)
    monkeypatch.setattr(B.nucleo, "rodar", lambda cmd, cwd=None, timeout=0: rodados.append(cmd) or responde(cmd))
    return rodados


def test_atualizar_baixa_grava_a_marca_e_diz_onde_ficou(monkeypatch, tmp_path):
    onde = tmp_path / "bases"

    def baixa(cmd):
        isca = Path(next(c for c in cmd if c.endswith(":/alvo:ro"))[:-len(":/alvo:ro")]) / "isca.json"
        assert json.loads(isca.read_text(encoding="utf-8"))["components"][0]["purl"].startswith("pkg:nuget/")     # a isca existe na hora
        base(onde, quando=None, conteudo=b"x" * 2_800_000)
        return saida("{}", LEU + CARREGOU, 0)

    rodados = _docker(monkeypatch, baixa)
    deu, texto = B.atualizar(onde, AGORA)
    assert deu and len(rodados) == 1 and "--experimental-download-offline-databases" in rodados[0]
    assert texto == f"base de avisos atualizada em {B.dia_e_hora(AGORA)}: NuGet, 2.7 MB, em {onde}. Vale por 24 h."
    marca = json.loads((onde / B.MARCA).read_text(encoding="utf-8"))
    assert marca == {"quando": AGORA.isoformat(), "ecossistemas": ["NuGet"], "ferramenta": F.IMG_OSV}
    assert B.estado(onde).fresca(AGORA + timedelta(hours=1))


def test_download_que_nao_prova_que_baixou_nao_grava_a_marca_e_a_base_antiga_fica(monkeypatch, tmp_path):
    onde = base(tmp_path / "bases", AGORA - timedelta(days=3))
    _docker(monkeypatch, lambda cmd: saida("", "Scanned x and found 1 package\nfailed to download: no such host", 127))
    deu, texto = B.atualizar(onde, AGORA)
    assert not deu and "não baixou a base de NuGet (rc=127). failed to download: no such host" in texto
    assert texto.endswith("A base que já existia continua como estava.")
    assert B.estado(onde).quando == AGORA - timedelta(days=3)                 # a marca antiga nao foi tocada


def test_sem_docker_nao_atualiza_e_diz_por_que(monkeypatch, tmp_path):
    rodados = _docker(monkeypatch, lambda cmd: pytest.fail("não era para rodar"), ok=(False, "daemon parado"))
    deu, texto = B.atualizar(tmp_path / "bases", AGORA)
    assert not deu and "o Docker não está disponível (daemon parado)" in texto and rodados == []
    assert not (tmp_path / "bases").exists()                                  # nem a pasta foi criada


def test_o_comando_atualizar_devolve_0_ou_1(monkeypatch, capsys):
    from depsnitch import __main__ as M

    monkeypatch.setattr(M.bases, "atualizar", lambda: (True, "base de avisos atualizada"))
    assert M.cmd_atualizar(SimpleNamespace()) == 0 and "base de avisos atualizada" in capsys.readouterr().out
    monkeypatch.setattr(M.bases, "atualizar", lambda: (False, "não atualizei: sem rede"))
    assert M.cmd_atualizar(SimpleNamespace()) == 1 and "não atualizei: sem rede" in capsys.readouterr().err


# ------------------------------------------------------------------ a conferencia usa a base
def _consulta(monkeypatch, sem_rede=None, pela_rede=None):
    """Troca os dois caminhos da consulta. Devolve a lista do que foi rodado: "sem rede" ou "rede"."""
    rodados = []
    monkeypatch.setattr(C, "docker_disponivel", lambda: (True, "ok"))
    monkeypatch.setattr(C.bases, "conferir_sem_rede", lambda *a, **kw: rodados.append("sem rede") or sem_rede)
    monkeypatch.setattr(C, "rodar_container", lambda *a, **kw: rodados.append("rede") or pela_rede)
    return rodados


def test_com_a_base_fresca_a_conferencia_roda_sem_rede_e_diz_de_quando_e_a_base(monkeypatch, pasta, tmp_path):
    quando = datetime.now(timezone.utc) - timedelta(hours=2)
    base(pasta, quando)
    rodados = _consulta(monkeypatch, sem_rede=saida(json.dumps({"results": []}), LEU + CARREGOU, 0))
    assert C.consultar(tmp_path) == ({"results": []}, "", f"sem rede, base local de {B.dia_e_hora(quando)}")
    assert rodados == ["sem rede"]


def test_sem_base_a_conferencia_vai_pela_rede_e_manda_atualizar(monkeypatch, pasta, tmp_path):
    rodados = _consulta(monkeypatch, pela_rede=saida(json.dumps({"results": []}), LEU, 0))
    assert C.consultar(tmp_path) == ({"results": []}, "", "pela rede, porque a base local não existe: rode `depsnitch atualizar`")
    assert rodados == ["rede"]


def test_com_a_base_velha_a_conferencia_vai_pela_rede_e_diz_a_data_da_base(monkeypatch, pasta, tmp_path):
    quando = datetime.now(timezone.utc) - timedelta(days=2)
    base(pasta, quando)
    rodados = _consulta(monkeypatch, pela_rede=saida(json.dumps({"results": []}), LEU, 0))
    _, _, origem = C.consultar(tmp_path)
    assert origem == f"pela rede, porque a base local é de {B.dia_e_hora(quando)}, com mais de 24 h: rode `depsnitch atualizar`"
    assert rodados == ["rede"]


@pytest.mark.parametrize("resposta, motivo", [
    (saida("", "local comparison failed could not create", 127), "a base local não funcionou (o osv-scanner não leu o SBOM (rc=127). local comparison failed could not create)"),
    (saida(json.dumps({"results": []}), LEU, 0), "a base local não funcionou (o osv-scanner não disse que a carregou)"),
    (saida(expirou=True), "a base local não funcionou (o osv-scanner passou do tempo)"),
])
def test_base_que_nao_funciona_nao_esconde_aviso_a_conferencia_cai_para_a_rede(monkeypatch, pasta, tmp_path, resposta, motivo):
    """Resposta sem rede que nao prova que usou a base nao vale: "0 avisos" de uma base que nao carregou seria mentira."""
    base(pasta, datetime.now(timezone.utc) - timedelta(hours=1))
    achou = {"results": [{"packages": []}]}
    rodados = _consulta(monkeypatch, sem_rede=resposta, pela_rede=saida(json.dumps(achou), LEU, 1))
    assert C.consultar(tmp_path) == (achou, "", f"pela rede, porque {motivo}: rode `depsnitch atualizar`")
    assert rodados == ["sem rede", "rede"]


def test_se_a_rede_tambem_falha_a_consulta_devolve_o_motivo(monkeypatch, pasta, tmp_path):
    _consulta(monkeypatch, pela_rede=saida("", "no such host", 129))
    assert C.consultar(tmp_path) == (None, "o osv-scanner não leu o SBOM (rc=129). no such host", "")


# ------------------------------------------------------------------ no doutor
def test_o_doutor_mostra_a_base_fresca_como_pronta(pasta):
    quando = datetime.now(timezone.utc) - timedelta(hours=1)
    base(pasta, quando)
    item = D.base_de_avisos()
    assert (item.nome, item.estado, item.detalhe) == ("Base de avisos", "pronto", f"base local de {B.dia_e_hora(quando)}")


def test_o_doutor_avisa_base_ausente_ou_velha_e_diz_o_comando(pasta):
    ausente = D.base_de_avisos()
    assert ausente.estado == "aviso" and ausente.detalhe == "a base local não existe" and ausente.resolver.endswith("python -m depsnitch atualizar")
    base(pasta, datetime.now(timezone.utc) - timedelta(days=5))
    assert D.base_de_avisos().estado == "aviso" and "com mais de 24 h" in D.base_de_avisos().detalhe
