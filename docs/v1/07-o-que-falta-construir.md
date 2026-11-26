# 7. O que falta construir

Estado em 26/11/2026. Esta página muda a cada entrega.

## Já existe

| O quê | Onde está |
|---|---|
| Gates G1 e G2, com veredito e códigos de saída | `main` |
| Relatório em painel | `main` |
| Etapas de segredos, dependências, análise de C#, testes e SBOM | `main` |
| Toda etapa prova que leu | branches, aguardando merge |
| Extrator de estrutura e métricas de arquitetura, em JSON | branch, aguardando merge |
| Versões usadas na corrida, no relatório | branch, aguardando merge |
| **Item 1:** `.prumo.yml` no repositório do produto (AB#10822) | branch `10822-prumo-yml`, aguardando merge |
| **Item 2:** diagramas de arquitetura no relatório (AB#10813) | branch `10813-diagramas`, aguardando merge |
| **Item 3, duas partes:** `envelope.json` em toda corrida, validado contra o schema, e a pasta `brutos/` (AB#10811) | branch `10811-envelope`, aguardando merge |

Oito branches estão enviadas e sem merge request, nesta ordem: `sast-csharp-adr15`, `10818-prova-dependencias`, `10810-onda1-integridade`, `10812-onda8-estrutura`, `docs-v1`, `10822-prumo-yml`, `10813-diagramas`, `10811-envelope`.

## Falta, em ordem

Os itens 1 e 2 foram entregues em 24/11. O item 3 está pela metade: o `envelope.json` sai desde 26/11; a pasta `brutos/` também. Faltam os números de alcance de cada etapa e o HTML gerado a partir do JSON.

Cada item só depende dos que vêm antes dele.

| # | O quê | Tamanho | Depende de fora? | Card |
|---|---|---|---|---|
| 3 | **JSON da corrida** (`envelope.json`), saída crua em `brutos/` e o HTML gerado a partir do JSON, com "o que não foi olhado" antes dos números | grande | não | AB#10811 |
| 4 | **`junit.xml`** e o aviso de produto em .NET sem suporte | pequeno | não | AB#10823 |
| 5 | **Imagem do prumo:** ferramentas como programas dentro dela, SDK 10, runtimes do 6 ao 9, tudo com versão fixa | grande | registro de imagens | AB#10824 |
| 6 | **Base de vulnerabilidades local:** `prumo atualizar` e o volume `prumo-bases` | médio | não | AB#10825 |
| 7 | **Lançador e `prumo doutor`** para a máquina do dev | pequeno | não | AB#10826 |
| 8 | **Piloto local em contêiner:** um produto, com o resultado comparado ao de hoje | pequeno | um dev com Docker Engine no WSL2 ou Podman | AB#10827 |
| 9 | **Esteira:** modelo de pipeline, instalação do runner, namespace, volume e CronJob | médio | cluster, rede e token do runner | AB#10828 |
| 10 | **Piloto na esteira:** um produto, primeiro só mostrando, depois barrando | pequeno | as respostas da página 5 | AB#10829 |

## Por que nesta ordem

- **3 antes da imagem:** a esteira guarda o JSON de cada job. Construir a imagem antes seria empacotar um formato que vai mudar.
- **9 e 10 por último:** dependem de outras áreas. Os itens 1 a 8 andam sem esperar ninguém.

## Onde a V1 pode travar

- **Item 9.** Se não houver cluster, a V1 local sai inteira e a esteira fica esperando. O plano B é um runner numa máquina virtual, com Docker.
- **Item 8.** Se as máquinas dos devs não tiverem como rodar contêiner sem Docker Desktop, o uso local precisa de outra saída.

## Em aberto

- Prazo. Os tamanhos são relativos; não há data porque não sei quanto tempo por semana vai para isto.
