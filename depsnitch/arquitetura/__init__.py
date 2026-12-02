"""Analise de arquitetura: metricas e ciclos calculados sobre a estrutura que o extrator leu (ADR-0016).

Divisao de trabalho:

- `estrutura/` (C#) le o IL e grava FATOS: tipos, membros e quem usa quem;
- este pacote (Python) calcula tudo o que e DERIVADO: acoplamento, instabilidade, abstracao, distancia,
  coesao, ciclos, nivel e rank.

Tudo aqui e funcao pura: recebe dados, devolve dados, nao le disco nem roda processo. A leitura do arquivo e a
chamada do extrator ficam em `depsnitch.etapa_estrutura`. Assim cada formula tem um teste com valor calculado a
mao, que roda em milissegundos e sem SDK.

As definicoes e os limiares de partida sao os documentados pelo NDepend (https://www.ndepend.com/docs/code-metrics),
citados no docstring de cada funcao. Onde o depsnitch se afasta, o docstring diz onde e por que.
"""
