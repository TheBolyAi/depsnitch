"""O depsnitch como pacote Python (AB#72): `pipx install` deixa o comando `depsnitch` no PATH."""
from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import depsnitch
from depsnitch import etapa_estrutura

RAIZ = Path(__file__).resolve().parents[1]
PROJETO = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))


def test_o_comando_e_a_versao():
    assert PROJETO["project"]["scripts"] == {"depsnitch": "depsnitch.__main__:main"}
    assert PROJETO["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "depsnitch.__version__"}
    # o formato da governanca: AAAA.MM.DD, e .n para a segunda publicacao do mesmo dia
    assert re.fullmatch(r"20\d\d\.(1[0-2]|[1-9])\.([1-9]|[12]\d|3[01])(\.\d+)?", depsnitch.__version__)
    s = subprocess.run([sys.executable, "-m", "depsnitch", "--version"], capture_output=True, text=True, cwd=RAIZ)
    assert s.returncode == 0 and s.stdout.strip() == f"depsnitch {depsnitch.__version__}"


def test_as_dependencias_do_pacote_sao_as_do_requirements():
    """O mesmo depsnitch roda sempre com as mesmas pecas: as versoes fixas sao as mesmas nos dois lugares."""
    requirements = sorted(l.strip() for l in (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines()
                          if l.strip() and not l.startswith("#"))
    assert sorted(PROJETO["project"]["dependencies"]) == requirements


def test_o_pacote_leva_todos_os_arquivos_do_extrator():
    """Arquivo novo no extrator que nao entrar no pyproject.toml some da instalacao, e a etapa estrutura nao compila."""
    listados = PROJETO["tool"]["setuptools"]["data-files"]["share/depsnitch/estrutura/Depsnitch.Estrutura"]
    pasta = RAIZ / "estrutura" / "Depsnitch.Estrutura"
    existentes = sorted(p.relative_to(RAIZ).as_posix() for p in pasta.iterdir() if p.suffix in (".cs", ".csproj"))
    assert sorted(listados) == existentes


def test_no_repositorio_o_extrator_e_o_da_pasta_estrutura():
    assert etapa_estrutura.PROJETO_DO_EXTRATOR == RAIZ / "estrutura" / "Depsnitch.Estrutura"


def test_instalado_o_extrator_e_o_da_pasta_share(tmp_path, monkeypatch):
    """Com pip ou pipx, o codigo do extrator fica em <prefixo>/share/depsnitch/estrutura."""
    instalado = tmp_path / "share" / "depsnitch" / "estrutura" / "Depsnitch.Estrutura"
    instalado.mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(etapa_estrutura, "__file__", str(tmp_path / "site-packages" / "depsnitch" / "etapa_estrutura.py"))
    assert etapa_estrutura._projeto_do_extrator() == instalado
