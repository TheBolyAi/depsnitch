"""Acento nos textos dos gates, so no relatorio (AB#10966)."""
from __future__ import annotations

import pytest

from depsnitch import gates as G
from depsnitch import relatorio as R
from depsnitch.acentos import acentuar


@pytest.mark.parametrize("sem, com", [
    ("NAO MERGEAR: reprovado", "NÃO MERGEAR: reprovado"),
    ("NAO MERGEAR: verificacao incompleta, veja o motivo em cada gate", "NÃO MERGEAR: verificação incompleta, veja o motivo em cada gate"),
    ("PODE MERGEAR; ver os avisos que nao rodaram", "PODE MERGEAR; ver os avisos que não rodaram"),
    ("NAO EXECUTADO", "NÃO EXECUTADO"), ("NAO SE APLICA", "NÃO SE APLICA"), ("PASSOU", "PASSOU"),
    ("modo relatorio, sem gates: leitura INCOMPLETA", "modo relatório, sem gates: leitura INCOMPLETA"),
    ("3 ligacao(oes) proibida(s) nova(s), 2 metodo(s) ou tipo(s) que passaram de um limiar nesta branch, em relacao ao commit base abc",
     "3 ligação(ões) proibida(s) nova(s), 2 método(s) ou tipo(s) que passaram de um limiar nesta branch, em relação ao commit base abc"),
    ("nenhuma ligacao proibida nova (4 ja existia(m), 0 corrigida(s))", "nenhuma ligação proibida nova (4 já existia(m), 0 corrigida(s))"),
    ("sem linha de base: o commit analisado ja esta em origin/main: nao ha branch para comparar",
     "sem linha de base: o commit analisado já está em origin/main: não há branch para comparar"),
    ("gitleaks leu o historico e nao achou segredo fora do .gitleaksignore", "gitleaks leu o histórico e não achou segredo fora do .gitleaksignore"),
    ("o perfil diz que nao e .NET, mas o clone tem 3 .csproj", "o perfil diz que não é .NET, mas o clone tem 3 .csproj"),
    ("nenhum projeto de teste com prova de execucao (TRX)", "nenhum projeto de teste com prova de execução (TRX)"),
    ("AVISO: nao foi possivel comparar o .gitleaksignore com a branch principal", "AVISO: não foi possível comparar o .gitleaksignore com a branch principal"),
    ("baseline em vigor: 2 segredo(s) legado(s), AB#1234, valido ate 2026-12-31", "baseline em vigor: 2 segredo(s) legado(s), AB#1234, válido até 2026-12-31"),
    ("e mais 5 renomeacao(oes)", "e mais 5 renomeação(ões)"),
    ("tratada como renomeacao, nao reprova: A virou B", "tratada como renomeação, não reprova: A virou B"),
    ("LIMIAR: o metodo Loja.Pedido.Fechar passou de linhas 80 (limiar 60)", "LIMIAR: o método Loja.Pedido.Fechar passou de linhas 80 (limiar 60)"),
    ("a lista inteira esta no arquitetura.json", "a lista inteira está no arquitetura.json"),
    ("a etapa segredos nao rodou nesta corrida", "a etapa segredos não rodou nesta corrida"),
    ("sem prova de leitura: a saida do gitleaks nao e JSON (rc=125)", "sem prova de leitura: a saída do gitleaks não é JSON (rc=125)"),
])
def test_os_textos_que_os_gates_escrevem_saem_acentuados(sem, com):
    assert acentuar(sem) == com


@pytest.mark.parametrize("texto", [
    "NOVA: Loja.Historico.Relacao usa Loja.Dados.Metodo (regra web -> dados) em src/historico/relacao.cs:12",
    "o arquivo relatorio.html e o depsnitch-historico.json",
    "CICLO NOVO: o namespace Loja.Analise entrou em ciclo com Loja.Politica",
    "src\\codigo\\saida.cs e nao_mexer e ja-foi",
    "esta corrida e esta branch",
])
def test_nome_de_arquivo_caminho_e_identificador_nao_sao_tocados(texto):
    assert acentuar(texto) == texto


def test_palavra_so_com_a_inicial_maiuscula_pode_ser_nome_do_produto_e_fica_como_esta():
    """Os gates escrevem em minuscula, ou tudo em maiuscula. `Relatorio` com a inicial maiuscula pode ser um namespace."""
    assert acentuar("Nao rodou. Metodo novo.") == "Nao rodou. Metodo novo."
    assert acentuar("nao rodou. NAO EXECUTADO.") == "não rodou. NÃO EXECUTADO."
    assert acentuar("") == "" and acentuar(None) is None


def test_todo_texto_fixo_dos_gates_fica_sem_palavra_conhecida_sem_acento():
    """As frases do veredito, uma a uma: depois de acentuar, nao sobra `nao`, `verificacao` nem `relatorio`."""
    for modo in ("portao", "relatorio"):
        for codigo in (G.OK, G.REPROVA, G.GATE_NAO_EXECUTADO, G.AVISO_INCOMPLETO):
            try:
                frase = acentuar(G.frase(modo, codigo))
            except KeyError:
                continue
            assert not {"nao", "verificacao", "relatorio"} & set(frase.lower().replace(":", " ").replace(",", " ").split())


# ------------------------------------------------------------------ no relatorio, e so nele
def _veredito():
    gate = G.Gate("G3", G.NAO_EXECUTADO, "sem linha de base: o commit analisado ja esta em main: nao ha branch para comparar",
                  ["e mais 3 ligacao(oes) nova(s); a lista inteira esta no arquitetura.json"])
    return G.Veredito("portao", [gate], ["sbom (falhou)"], G.GATE_NAO_EXECUTADO, G.frase("portao", G.GATE_NAO_EXECUTADO))


def test_o_cartao_do_veredito_sai_acentuado_e_a_classe_de_estilo_continua_a_do_valor_original():
    html = R._bloco_veredito(_veredito(), "", "main", "0" * 40)
    assert "NÃO MERGEAR: verificação incompleta" in html and "<span class='selo s-NAO-EXECUTADO'>NÃO EXECUTADO</span>" in html
    assert "já está em main: não há branch para comparar" in html and "3 ligação(ões) nova(s); a lista inteira está no arquitetura.json" in html
    assert "NAO MERGEAR" not in html and "g-NAO-EXECUTADO" in html


def test_o_valor_que_vai_para_o_envelope_e_para_o_terminal_nao_muda():
    v = _veredito()
    R._bloco_veredito(v, "", "main", "0" * 40)
    assert v.frase == "NAO MERGEAR: verificacao incompleta, veja o motivo em cada gate" and v.gates[0].estado == "NAO EXECUTADO"
    assert G.NAO_EXECUTADO == "NAO EXECUTADO" and G.NAO_SE_APLICA == "NAO SE APLICA"
