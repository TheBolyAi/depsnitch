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
| Gates | G1 (build e testes), G2 (segredos) e G3 (a arquitetura não piorou). Só eles bloqueiam o merge, e só os que o repositório liga |
| Segurança | dependências vulneráveis, análise estática de C#, SBOM e licenças |
| Arquitetura | dependências, acoplamento, instabilidade, abstração, coesão e ciclos, com os diagramas no relatório; regras de camada, dívida técnica com nota de A a E e o que a branch piorou |
| Execução | a mesma imagem de contêiner na máquina do dev e no Kubernetes |
| Confiança | toda etapa prova que leu; o relatório diz com que versões rodou e o que não olhou |

## O que fica para depois

| Item | Por quê |
|---|---|
| Duplicação, hotspots e teste de mutação | complementos; não mudam a decisão de merge |
| Análise de front (TypeScript) | a V1 é só .NET |
| Gancho de pre-push | o G2 já pega segredo no merge request; o gancho atual continua disponível |
| DAST | precisa do produto no ar |
| Publicação como open source | a licença é MIT; falta abrir o repositório e a imagem |

## Limites

- Só .NET 6 ou mais novo.
- No Kubernetes o build roda em Linux: projeto com interface Windows (WinForms, WPF) entra como "não se aplica", com o motivo.

## Em aberto

Nada nesta página.
