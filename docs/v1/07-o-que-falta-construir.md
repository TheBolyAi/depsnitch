# 7. O que falta construir

Estado em 30/11/2026. Esta página muda a cada entrega.

## Já existe

Tudo na `main`, salvo onde diz "aguardando merge".

| O quê | Card |
|---|---|
| Gates G1 e G2, com veredito e códigos de saída | |
| Relatório em painel, com ajuda para o dev em cada achado | AB#10919 |
| Etapas de segredos, dependências, análise de C#, testes e SBOM; toda etapa prova que leu | |
| Versão que corrige e comando pronto em cada pacote vulnerável; aviso que só o OSV conhece vira achado | AB#10921, AB#10922 |
| Extrator de estrutura e métricas de arquitetura, em JSON | AB#10812 |
| Regras de arquitetura no `.prumo.yml`: limiares, camadas, dependência proibida e exceção | AB#10814 |
| Linha de base e gate G3: só reprova o que a branch piorou | AB#10814 |
| Dívida técnica com nota de A a E, e tendência | AB#10814 |
| Aba Arquitetura em seções, grafo legível com muitos projetos e visão de um projeto só | AB#10918, AB#10920 |
| **Item 1:** `.prumo.yml` no repositório do produto | AB#10822 |
| **Item 2:** diagramas de arquitetura no relatório | AB#10813 |
| **Item 3, duas partes:** `envelope.json` em toda corrida, validado contra o schema, e a pasta `brutos/` | AB#10811 |
| **Item 4:** `junit.xml` e aviso de projeto em versão do .NET sem suporte. **Aguardando merge** (branches `10923-junit-xml` e `10924-dotnet-sem-suporte`) | AB#10823 |

## Falta, em ordem

O item 3 foi retomado em 30/11, depois da trilha de arquitetura. Os números de alcance de cada etapa estão prontos (AB#10928, aguardando merge; ver [como ler](../alcance.md)). O relatório já é desenhado a partir do JSON (AB#10930 e AB#10931, este aguardando merge). A faixa do que as ferramentas nunca cobrem está pronta (AB#10932), e o comando para refazer o relatório de uma corrida guardada também (AB#10933, aguardando merge). **Com isso o item 3 fica completo.**

| # | O quê | Tamanho | Depende de fora? | Card |
|---|---|---|---|---|
| 3 | **JSON da corrida** (`envelope.json`): o HTML gerado a partir do JSON, com "o que não foi olhado" antes dos números | grande | não | AB#10811 |
| 5 | **Imagem do prumo:** ferramentas como programas dentro dela, SDK e runtimes com versão fixa | grande | registro de imagens | AB#10824 |
| 6 | **Base de vulnerabilidades local:** falta o volume `prumo-bases` na imagem e a regra da esteira (base velha, etapa sem resultado). O `prumo atualizar` já existe, numa pasta local (AB#10926, aguardando merge) | pequeno | a imagem (item 5) | AB#10825 |
| 7 | **Lançador** para a máquina do dev. O `prumo doutor` já existe, para o jeito de rodar de hoje (AB#10925) | pequeno | o lançador chama a imagem (item 5) | AB#10826 |
| 8 | **Piloto local em contêiner:** um produto, com o resultado comparado ao de hoje | pequeno | um dev com Docker Engine no WSL2 ou Podman | AB#10827 |
| 9 | **Esteira:** modelo de pipeline, instalação do runner, namespace, volume e CronJob | médio | cluster, rede e token do runner | AB#10828 |
| 10 | **Piloto na esteira:** um produto, primeiro só mostrando, depois barrando | pequeno | as respostas da página 5 | AB#10829 |

## Por que nesta ordem

- **3 antes da imagem:** a esteira guarda o JSON de cada job. Construir a imagem antes seria empacotar um formato que vai mudar.
- **9 e 10 por último:** dependem de outras áreas.

## Onde a V1 pode travar

- **Item 5.** Sem registro de imagens não há imagem, e os itens 6, 7 (lançador) e 8 foram desenhados em cima dela.
- **Item 9.** Se não houver cluster, a V1 local sai inteira e a esteira fica esperando. O plano B é um runner numa máquina virtual, com Docker.
- **Item 8.** Se as máquinas dos devs não tiverem como rodar contêiner sem Docker Desktop, o uso local precisa de outra saída.

## Mudou com o calendário

- **Desde 10/11/2026 o .NET 8 e o .NET 9 estão fora de suporte.** Têm suporte o .NET 10 e o .NET 11, os dois até 14/11/2028. A página 3 fala em imagem com "runtimes do 6 ao 9": a lista precisa ser revista quando o item 5 começar.

## Em aberto

- Prazo. Os tamanhos são relativos; não há data porque não sei quanto tempo por semana vai para isto.
