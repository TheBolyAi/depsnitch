# 1. Escopo da V1

Definido em 24/11/2026.

## Em uma frase

A V1 analisa um repositório .NET e diz, num relatório só, se ele pode ser mergeado, que riscos de segurança tem e como está a arquitetura. Roda igual na máquina do dev e no Kubernetes.

## Para quem

- **Dev**, antes de abrir o merge request.
- **Revisor**, para decidir o merge.
- **Arquitetura**, para acompanhar a saúde dos produtos.

## O que entra

| Área | O que a V1 faz |
|---|---|
| Gates | G1 (build e testes) e G2 (segredos). Só eles bloqueiam o merge |
| Segurança | dependências vulneráveis, análise estática de C#, SBOM e licenças |
| Arquitetura | dependências, acoplamento, instabilidade, abstração, coesão e ciclos, com os diagramas no relatório: grafo, matriz de dependência e abstração × instabilidade |
| Execução | a mesma imagem de contêiner na máquina do dev e no Kubernetes |
| Confiança | toda etapa prova que leu; o relatório diz com que versões rodou e o que não olhou |

## O que fica para depois

| Item | Por quê |
|---|---|
| Gate de arquitetura e nota de dívida técnica | precisam de linha de base estável; a V1 mostra, ainda não barra |
| Duplicação, hotspots e teste de mutação | complementos; não mudam a decisão de merge |
| Análise de front (TypeScript) | a V1 é só .NET |
| Gancho de pre-push | o G2 já pega segredo no merge request; o gancho atual continua disponível |
| DAST | precisa do produto no ar |
| Publicação como open source | depende de licença e autorização |

## Limites

- Só .NET 6 ou mais novo.
- No Kubernetes o build roda em Linux: projeto com interface Windows (WinForms, WPF) entra como "não se aplica", com o motivo.

## Em aberto

Nada nesta página.
