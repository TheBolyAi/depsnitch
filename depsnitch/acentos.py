"""Poe acento nos textos dos gates na hora de desenhar o relatorio (AB#10966).

Os textos dos gates e do veredito nasceram para o terminal e para o `envelope.json`, sem acento, e la continuam assim:
`NAO EXECUTADO` e a frase do veredito sao valores que quem le o JSON ou a saida do terminal pode estar comparando.
O relatorio HTML e para gente ler, e nele o texto sai acentuado. So isto muda: a tela.

A troca e por palavra inteira, de uma lista fechada. Palavra que faz parte de nome de arquivo, de caminho ou de
identificador de codigo (`arquitetura.json`, `Loja.Historico`, `src/relacao`) nao e tocada. Palavra que pode ser duas
coisas ("esta corrida" e "ja esta") so e trocada dentro das expressoes listadas.
"""
from __future__ import annotations

import re

# expressoes primeiro: resolvem as palavras que sozinhas sao ambiguas
_EXPRESSOES = (
    ("ja esta", "já está"), ("ja estava", "já estava"), ("ja estavam", "já estavam"),
    ("inteira esta no", "inteira está no"), ("nao e", "não é"), ("nao ha", "não há"),
    ("valido ate", "válido até"), ("e so isso", "e só isso"),
)
_PALAVRAS = {
    "nao": "não", "ja": "já", "metodo": "método", "metodos": "métodos", "relacao": "relação",
    "verificacao": "verificação", "comparacao": "comparação", "renomeacao": "renomeação", "ligacao": "ligação",
    "ligacoes": "ligações", "execucao": "execução", "historico": "histórico", "possivel": "possível",
    "repositorio": "repositório", "propria": "própria", "codigo": "código", "saida": "saída", "relatorio": "relatório",
    "invalido": "inválido", "valido": "válido", "dependencia": "dependência", "dependencias": "dependências",
    "analise": "análise", "politica": "política", "numero": "número", "tambem": "também", "ultimo": "último",
    "ausente": "ausente",
}
# plural entre parenteses, como os gates escrevem: ligacao(oes), renomeacao(oes)
_PLURAIS = (("ligacao(oes)", "ligação(ões)"), ("renomeacao(oes)", "renomeação(ões)"))

# nao faz parte de nome de arquivo, caminho ou identificador: nada de letra, ponto, barra, hifen ou sublinhado colado
_ANTES = r"(?<![\w./\\\-])"
_DEPOIS = r"(?![\w/\\\-]|\.\w)"


def _caixa(original: str, novo: str) -> str:
    if original.isupper():
        return novo.upper()
    return novo[0].upper() + novo[1:] if original[0].isupper() else novo


def _e_do_texto(achado: str) -> bool:
    """So troca o que esta todo em minuscula ou todo em maiuscula, que e como os gates escrevem.

    Palavra com so a inicial maiuscula pode ser nome do produto: `o namespace Relatorio entrou em ciclo com Historico`
    e o nome de dois namespaces, e nome nao se corrige (revisao de 03/12/2026).
    """
    return achado.islower() or achado.isupper()


def _trocar(texto: str, de: str, para: str) -> str:
    return re.sub(_ANTES + re.escape(de) + _DEPOIS, lambda m: _caixa(m[0], para) if _e_do_texto(m[0]) else m[0], texto, flags=re.IGNORECASE)


def acentuar(texto: str) -> str:
    """O mesmo texto, com acento nas palavras conhecidas. Texto vazio ou None volta como veio."""
    if not texto:
        return texto
    for de, para in _PLURAIS:
        texto = re.sub(_ANTES + re.escape(de), lambda m, p=para: _caixa(m[0], p) if _e_do_texto(m[0]) else m[0], texto, flags=re.IGNORECASE)
    for de, para in _EXPRESSOES:
        texto = _trocar(texto, de, para)
    for de, para in _PALAVRAS.items():
        texto = _trocar(texto, de, para)
    return texto
