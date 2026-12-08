"""O contrato entre o app de desktop e o depsnitch (AB#11071, ADR-0064).

O app (`app/`) chama `python -m depsnitch` e le as linhas que ele imprime. Os testes em Rust conferem o lado do app;
estes conferem que o depsnitch continua imprimindo o que o app procura, e que ele aceita os argumentos que o app passa.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from depsnitch import nucleo

RAIZ = Path(__file__).resolve().parents[1]
SAIDA_RS = (RAIZ / "app" / "src-tauri" / "src" / "saida.rs").read_text(encoding="utf-8")
MAIN_RS = (RAIZ / "app" / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
MAIN_PY = (RAIZ / "depsnitch" / "__main__.py").read_text(encoding="utf-8")
PREFIXOS = dict(re.findall(r'pub const (PREFIXO_\w+): &str = "(.*?)";', SAIDA_RS))


def test_o_app_le_quatro_linhas_da_saida():
    assert set(PREFIXOS) == {"PREFIXO_RELATORIO", "PREFIXO_JSON", "PREFIXO_CLONE", "PREFIXO_VEREDITO"}


@pytest.mark.parametrize("nome", ["PREFIXO_RELATORIO", "PREFIXO_JSON", "PREFIXO_CLONE", "PREFIXO_VEREDITO"])
def test_o_depsnitch_imprime_cada_linha_que_o_app_procura(nome):
    prefixo = PREFIXOS[nome].replace("\\\\", "\\")
    assert f'print(f"{prefixo}' in MAIN_PY, f"o __main__.py nao imprime mais {prefixo!r}: o app deixaria de achar"


def test_a_linha_do_clone_separa_o_commit_como_o_app_espera():
    assert 'print(f"[depsnitch] clone em {alvo} · commit {commit}")' in MAIN_PY and '" · commit "' in SAIDA_RS


def test_os_argumentos_que_o_app_passa_existem_na_linha_de_comando():
    for sub, opcao in (("executar", "--repo"), ("doutor", "--repo")):
        assert f'"{sub}".into()' in MAIN_RS or f'"{sub}".to_string()' in MAIN_RS
        s = subprocess.run([sys.executable, "-m", "depsnitch", sub, "--help"], cwd=RAIZ, capture_output=True, text=True)
        assert s.returncode == 0 and opcao in s.stdout


def test_o_app_nao_pede_permissao_de_abrir_qualquer_arquivo():
    """Abrir o relatorio e a pasta e feito no Rust, so para a corrida que o app rodou; a tela nao abre caminho nenhum."""
    capacidade = json.loads((RAIZ / "app" / "src-tauri" / "capabilities" / "principal.json").read_text(encoding="utf-8"))
    assert capacidade["permissions"] == ["core:default", "dialog:allow-open"]


def test_as_versoes_do_tauri_sao_fixas():
    cargo = (RAIZ / "app" / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
    for peca in ("tauri", "tauri-build", "tauri-plugin-dialog", "tauri-plugin-opener"):
        assert re.search(rf'^{peca} = (\{{ version = )?"=\d+\.\d+\.\d+"', cargo, re.M), peca
    pacote = json.loads((RAIZ / "app" / "package.json").read_text(encoding="utf-8"))
    assert re.fullmatch(r"\d+\.\d+\.\d+", pacote["devDependencies"]["@tauri-apps/cli"])


def test_o_que_o_depsnitch_chama_nao_abre_janela_de_console(monkeypatch):
    """Chamado pelo app (sem console), cada `dotnet`, `git` ou `docker` abriria uma janela preta no Windows."""
    vistos = {}

    def falso(cmd, **k):
        vistos.update(k)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")
    monkeypatch.setattr(nucleo.subprocess, "run", falso)
    nucleo.rodar(["git", "--version"])
    assert vistos["creationflags"] == nucleo.SEM_JANELA
    assert nucleo.SEM_JANELA == getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_o_app_instalado_nao_mora_na_pasta_do_cache_do_depsnitch():
    """O instalador do Windows usa a pasta LOCALAPPDATA/<productName>. Com "depsnitch", o app e o desinstalador morariam na
    pasta do cache (o opengrep, as linhas de base, a base de avisos)."""
    conf = json.loads((RAIZ / "app" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    assert conf["productName"].strip().lower() != "depsnitch"


def test_a_distribuicao_leva_o_python_e_o_depsnitch_e_so_no_build_dela():
    """Os recursos ficam fora do tauri.conf.json: assim o cargo test e o build de desenvolvimento nao precisam deles."""
    base = json.loads((RAIZ / "app" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    dist = json.loads((RAIZ / "app" / "src-tauri" / "tauri.distribuicao.json").read_text(encoding="utf-8"))
    assert "resources" not in base["bundle"]
    assert dist["bundle"]["resources"] == {"../recursos/python/": "python/", "../recursos/depsnitch/": "depsnitch/"}
    assert "preparar_recursos.py" in dist["build"]["beforeBuildCommand"]


def test_o_python_embutido_tem_versao_e_sha256_fixos():
    texto = (RAIZ / "app" / "preparar_recursos.py").read_text(encoding="utf-8")
    shas = re.findall(r'"(cpython-[^"]+\.tar\.gz)",\s*"([0-9a-f]{64})"', texto)
    assert len(shas) == 2 and all("3.13.18+20261110" in nome for nome, _ in shas)
    assert '"-s", "-m", "pip"' in texto and "PYTHONNOUSERSITE" in texto      # nada do Python do usuario de quem gera


def test_os_programas_do_app_sao_os_mesmos_da_imagem_e_da_linha_de_comando():
    """AB#65: o gitleaks e o osv-scanner do app tem a versao das imagens da linha de comando e o SHA-256 do Dockerfile."""
    from depsnitch import ferramentas as F
    texto = (RAIZ / "app" / "preparar_recursos.py").read_text(encoding="utf-8")
    dockerfile = (RAIZ / "imagem" / "Dockerfile").read_text(encoding="utf-8")
    versao_gitleaks, versao_osv = F.IMG_GITLEAKS.split(":v")[1], F.IMG_OSV.split(":v")[1]
    assert texto.count(f"/v{versao_gitleaks}/gitleaks_{versao_gitleaks}_") == 2 and texto.count(f"/v{versao_osv}/osv-scanner_") == 2
    for nome in ("GITLEAKS", "OSV"):
        sha_linux = re.search(rf"^ARG {nome}_SHA256=([0-9a-f]{{64}})$", dockerfile, re.M)[1]
        assert sha_linux in texto, nome


def test_o_build_de_linux_gera_deb_e_appimage_da_distribuicao_a_partir_do_commit():
    """AB#66: o build de Linux roda num conteiner com a base fixa por digest, clona o commit (a marca da distribuicao sai
    limpa) e usa a mesma configuracao de distribuicao do Windows."""
    dockerfile = (RAIZ / "app" / "linux" / "Dockerfile").read_text(encoding="utf-8")
    gerar = (RAIZ / "app" / "linux" / "gerar.sh").read_text(encoding="utf-8")
    assert re.search(r"^FROM \S+@sha256:[0-9a-f]{64}$", dockerfile, re.M)
    assert "libwebkit2gtk-4.1-dev" in dockerfile
    assert "git clone -q /src /w/repo" in gerar
    assert "--bundles deb,appimage --config src-tauri/tauri.distribuicao.json" in gerar
    assert b"\r" not in (RAIZ / "app" / "linux" / "gerar.sh").read_bytes()    # o bash do conteiner nao aceita CRLF
