"""O proprio seam: a reproducao nao inventa resposta."""
from __future__ import annotations

import json
import os

import pytest

from depsnitch import ferramentas, nucleo

from .gravacao import MARCA_SEGREDO, Gravador, GravacaoAusente


def _arquivo(tmp_path, chamadas):
    p = tmp_path / "g.json"
    p.write_text(json.dumps({"chamadas": chamadas}), encoding="utf-8")
    return p


def test_chamada_nao_gravada_falha_alto(tmp_path):
    with Gravador(_arquivo(tmp_path, []), "reproduzir", {"ALVO": tmp_path}):
        with pytest.raises(GravacaoAusente, match="docker"):
            ferramentas.rodar(["docker", "info"])


def test_chave_e_o_comando_normalizado_nao_a_posicao(tmp_path):
    alvo = tmp_path / "um alvo com espaço"
    g = Gravador(_arquivo(tmp_path, []), "reproduzir", {"ALVO": alvo})
    k = json.loads(g.chave(["docker", "run", "-v", f"{alvo.as_posix()}:/alvo:ro", "img"]))
    assert k["cmd"][3] == "<ALVO>:/alvo:ro"
    # a mesma chamada, com o caminho em qualquer forma, cai na mesma chave: gravacao do Windows serve no Linux (AB#78)
    assert g.chave(["dotnet", "build", str(alvo / "src" / "Fx.csproj")]) == g.chave(["dotnet", "build", (alvo / "src" / "Fx.csproj").as_posix()])


def test_reproducao_devolve_o_gravado_com_os_caminhos_desta_execucao(tmp_path):
    alvo = tmp_path / "alvo"
    g0 = Gravador(_arquivo(tmp_path, []), "reproduzir", {"ALVO": alvo})
    chave = g0.chave(["dotnet", "build", str(alvo / "x.csproj")])
    p = _arquivo(tmp_path, [{"chave": chave, "codigo": 1, "out": "<ALVO>\\a.cs(1,1): warning CA1: x", "err": "",
                             "duracao_s": 1.0, "expirou": False}])
    with Gravador(p, "reproduzir", {"ALVO": alvo}):
        s = nucleo.rodar(["dotnet", "build", str(alvo / "x.csproj")])
    # no Linux o caminho gravado no Windows volta com "/", como a ferramenta teria escrito ali (AB#78)
    assert s.codigo == 1 and s.out.startswith(str(alvo) + os.sep + "a.cs")


def test_troca_e_desfeita_ao_sair(tmp_path):
    antes = (nucleo.rodar, ferramentas.rodar, nucleo.tem_executavel, ferramentas.tem_executavel)
    with Gravador(_arquivo(tmp_path, []), "reproduzir", {}):
        pass
    assert (nucleo.rodar, ferramentas.rodar, nucleo.tem_executavel, ferramentas.tem_executavel) == antes


def test_gravar_nao_salva_segredo(tmp_path):
    falso = "gh" + "p_" + "A" * 36
    g = Gravador(tmp_path / "s.json", "gravar", {}, [falso])
    g.entradas["x"] = {"chave": "x", "out": g._limpar(f"token={falso}")}
    g.salvar()
    texto = (tmp_path / "s.json").read_text(encoding="utf-8")
    assert falso not in texto and MARCA_SEGREDO in texto
    g.entradas["y"] = {"chave": "y", "out": falso}  # sem _limpar: precisa recusar
    with pytest.raises(AssertionError, match="segredo"):
        g.salvar()
