"""O extrator em C# da o mesmo resultado no Linux e no Windows.

O depsnitch roda numa imagem Linux, na maquina do dev e no Kubernetes. A fixture gravada no repositorio
(`testes/fixtures/arq/estrutura.json`) e gerada onde o dev esta, normalmente no Windows. Este teste compila e roda
o extrator num conteiner Linux e exige o mesmo arquivo, byte a byte.

Precisa de Docker e de rede (NuGet), entao so roda a pedido:

    $env:DEPSNITCH_TESTE_LINUX = "1"; .venv\\Scripts\\python -m pytest testes/test_linux.py

A imagem e a do SDK do .NET. Para usar outra: variavel DEPSNITCH_IMAGEM_SDK.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
GRAVADA = RAIZ / "testes" / "fixtures" / "arq" / "estrutura.json"
IMAGEM = os.environ.get("DEPSNITCH_IMAGEM_SDK", "mcr.microsoft.com/dotnet/sdk:10.0.302")

pytestmark = pytest.mark.skipif(os.environ.get("DEPSNITCH_TESTE_LINUX") != "1",
                                reason="defina DEPSNITCH_TESTE_LINUX=1 para rodar (precisa de Docker e de rede)")


def test_extrator_no_linux_grava_o_mesmo_arquivo_que_no_windows(tmp_path):
    p = subprocess.run(
        ["docker", "run", "--rm", "-v", f"{RAIZ.as_posix()}:/src:ro", "-v", f"{tmp_path.as_posix()}:/saida",
         IMAGEM, "sh", "/src/testes/linux/extrair-fixture.sh"],
        capture_output=True, timeout=1200)
    saida = (p.stdout + p.stderr).decode("utf-8", "replace")
    assert p.returncode == 0, saida[-1500:]
    no_linux = (tmp_path / "estrutura.json").read_bytes()
    assert no_linux == GRAVADA.read_bytes(), (
        "o extrator deu resultado diferente no Linux. Se a fixture mudou, regrave com `python -m testes.gravar_estrutura` "
        "antes de rodar este teste.")
