"""As regras de SAST do depsnitch e o Opengrep que as le (AB#10965, ADR-0063)."""
from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import zipfile
from pathlib import Path

import pytest
import yaml

from depsnitch import nucleo, opengrep

REGRAS = {arq.stem: yaml.safe_load(arq.read_text(encoding="utf-8"))["rules"] for arq in sorted(opengrep.REGRAS.glob("*.yml"))}
TODAS = [r for regras in REGRAS.values() for r in regras]
EXEMPLOS = Path(__file__).resolve().parent / "regras_sast"


# ------------------------------------------------------------------ as regras
def test_as_duas_familias_de_regra_existem_e_os_ids_sao_unicos():
    assert set(REGRAS) == {"servidor", "navegador"}
    ids = [r["id"] for r in TODAS]
    assert len(ids) == len(set(ids)) and len(ids) >= 25


@pytest.mark.parametrize("regra", TODAS, ids=lambda r: r["id"])
def test_toda_regra_e_de_seguranca_diz_o_que_fazer_e_tem_cwe(regra):
    # o ".security." no id e o que faz o relatorio pôr o achado em "seguranca" (ajuda.de_seguranca)
    assert re.fullmatch(r"depsnitch\.security\.[a-z0-9-]+", regra["id"])
    assert regra["severity"] in ("ERROR", "WARNING")
    # Vue e Svelte (AB#81): regra de texto, so nas extensoes do framework; o resto le TypeScript e JavaScript
    assert regra["languages"] == ["typescript", "javascript"] or (
        regra["languages"] == ["regex"] and regra["paths"]["include"] in (["*.vue"], ["*.svelte"]))
    assert len(regra["message"]) > 60 and regra["message"].endswith(".")
    assert regra["metadata"]["category"] == "security" and regra["metadata"]["cwe"].startswith("CWE-")


@pytest.mark.parametrize("regra", TODAS, ids=lambda r: r["id"])
def test_toda_regra_tem_exemplo_que_acha_e_exemplo_que_nao_acha(regra):
    texto = "\n".join(p.read_text(encoding="utf-8") for p in EXEMPLOS.iterdir())
    assert re.search(rf"ruleid:[^\n]*\b{re.escape(regra['id'])}\b", texto), "falta o exemplo que a regra tem de achar"
    assert re.search(rf"ok:[^\n]*\b{re.escape(regra['id'])}\b", texto), "falta o exemplo que a regra nao pode achar"


def test_as_regras_de_servidor_leem_as_mesmas_fontes():
    """O formato nao aceita referencia, entao o bloco de fontes se repete. Aqui ele nao pode divergir."""
    fontes = {yaml.safe_dump(r["pattern-sources"]) for r in REGRAS["servidor"]
              if r.get("mode") == "taint" and r["id"] != "depsnitch.security.zip-slip"}
    assert len(fontes) == 1


def test_regra_de_fluxo_segue_o_dado_entre_funcoes_do_mesmo_arquivo():
    taint = [r for r in TODAS if r.get("mode") == "taint"]
    assert taint and all(r["options"]["taint_intrafile"] is True for r in taint)


# ------------------------------------------------------------------ o opengrep de verdade nos exemplos
def _programa() -> Path:
    exe, motivo = opengrep.localizar()
    if exe is None and os.environ.get("DEPSNITCH_TESTE_OPENGREP") == "1":
        exe, motivo = opengrep.baixar()
    if exe is None:
        pytest.skip(f"{motivo}. Rode `python -m depsnitch atualizar`, ou ligue DEPSNITCH_TESTE_OPENGREP=1")
    return exe


def test_o_opengrep_acha_cada_exemplo_e_so_os_exemplos():
    exe = _programa()
    s = subprocess.run([str(exe), "test", "--taint-intrafile", "--config", str(opengrep.REGRAS), str(EXEMPLOS)],
                       capture_output=True, timeout=600)
    saida = nucleo.decodificar(s.stdout) + nucleo.decodificar(s.stderr)
    assert s.returncode == 0 and "All tests passed" in saida, saida[-3000:]


# ------------------------------------------------------------------ o binario baixado
@pytest.mark.parametrize("sistema, maquina, esperado", [
    ("Windows", "AMD64", ("windows", "x86_64")), ("Linux", "x86_64", ("linux", "x86_64")),
    ("Linux", "arm64", ("linux", "aarch64")), ("Linux", "aarch64", ("linux", "aarch64")),
    ("Darwin", "arm64", ("darwin", "arm64")), ("Darwin", "x86_64", ("darwin", "x86_64")),
])
def test_a_plataforma_cai_num_binario_da_release(sistema, maquina, esperado):
    assert opengrep.plataforma(sistema, maquina) == esperado and esperado in opengrep.BINARIOS


def test_todo_binario_tem_sha256_e_vem_da_release_oficial():
    assert all(re.fullmatch(r"[0-9a-f]{64}", sha) for _, sha in opengrep.BINARIOS.values())
    assert opengrep.URL.startswith("https://github.com/opengrep/opengrep/releases/download/")


def test_binario_que_nao_bate_com_o_sha256_nao_entra(tmp_path):
    exe, motivo = opengrep.instalar(b"outra coisa", "opengrep_linux_x86", "0" * 64, tmp_path / "og")
    assert exe is None and "SHA-256" in motivo and not (tmp_path / "og").exists()


def test_o_zip_do_windows_vira_a_pasta_com_o_exe_e_as_dlls(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("opengrep/opengrep.exe", b"MZ")
        z.writestr("opengrep/libgmp-10.dll", b"dll")
        z.writestr("../../fora.txt", b"nao pode sair da pasta")
    conteudo = buf.getvalue()
    sha = hashlib.sha256(conteudo).hexdigest()
    exe, motivo = opengrep.instalar(conteudo, "opengrep_windows_x86.zip", sha, tmp_path / "og")
    assert motivo == "" and exe == tmp_path / "og" / "opengrep.exe"
    assert sorted(p.name for p in (tmp_path / "og").iterdir()) == [opengrep.MARCA, "fora.txt", "libgmp-10.dll", "opengrep.exe"]
    assert not (tmp_path / "fora.txt").exists()


def test_so_vale_o_que_foi_conferido(monkeypatch, tmp_path):
    monkeypatch.setenv(opengrep.VARIAVEL, str(tmp_path))
    monkeypatch.delenv(nucleo.VARIAVEL_DA_IMAGEM, raising=False)
    monkeypatch.setattr(opengrep, "plataforma", lambda: ("linux", "x86_64"))
    monkeypatch.setattr(opengrep.sys, "platform", "linux")
    onde = opengrep.pasta()
    assert onde == tmp_path / f"opengrep-{opengrep.VERSAO}"
    assert opengrep.localizar()[0] is None                                   # nada baixado
    onde.mkdir(parents=True)
    (onde / "opengrep").write_bytes(b"x")
    assert opengrep.localizar()[0] is None                                   # binario sem a marca de conferido
    (onde / opengrep.MARCA).write_text(opengrep.BINARIOS[("linux", "x86_64")][1], encoding="utf-8")
    assert opengrep.localizar() == (onde / "opengrep", "")
    (onde / opengrep.MARCA).write_text("0" * 64, encoding="utf-8")           # marca de outra versao
    assert opengrep.localizar()[0] is None


def test_sem_rede_o_motivo_diz_que_a_primeira_vez_precisa_dela(monkeypatch, tmp_path):
    monkeypatch.setenv(opengrep.VARIAVEL, str(tmp_path))

    def sem_rede(*a, **k):
        raise OSError("getaddrinfo failed")
    monkeypatch.setattr(opengrep.urllib.request, "urlopen", sem_rede)
    exe, motivo = opengrep.baixar()
    assert exe is None and "precisa de rede na primeira vez" in motivo and not any(tmp_path.iterdir())
