# 5. Como roda no Kubernetes

Definido em 24/11/2026. Descreve a V1; hoje o GitLab não tem runner.

## Em uma frase

O GitLab dispara o depsnitch sozinho. Um runner no cluster sobe um pod com a imagem, roda a mesma análise da máquina do dev, devolve o relatório e apaga o pod.

## Quando dispara

| Disparo | Quando | Para quê | Barra o merge? |
|---|---|---|---|
| **Merge request** | a cada push numa branch com MR aberto | mostrar o veredito antes do merge | sim, se o projeto exigir pipeline verde |
| **Branch principal** | depois de cada merge | guardar o histórico do que entrou | não: o código já entrou |

## O que fica no cluster

Tudo num namespace próprio, `depsnitch-ci`.

| Peça | Fica ligada? | O que faz |
|---|---|---|
| GitLab Runner | sim, 1 pod pequeno | pergunta ao GitLab se há job e cria o pod |
| Pod do job | não, vive minutos | roda a imagem do depsnitch e é apagado no fim |
| Volume `depsnitch-bases` | sim | base de vulnerabilidades; os jobs só leem |
| CronJob `depsnitch atualizar` | roda 1 vez por dia | atualiza a base |

## O que o produto escreve

Dois arquivos na raiz do repositório. O `.depsnitch.yml` é o mesmo da página 4. O outro liga o repositório à esteira:

```yaml
# .gitlab-ci.yml
include:
  - project: arquitetura/depsnitch
    file: esteira/depsnitch.gitlab-ci.yml
```

O que o job faz (imagem, quando dispara, o que guarda) fica no modelo, dentro do repositório do depsnitch. Mudar o modelo vale para todos os produtos de uma vez.

## O caminho de um job

1. O dev faz push; o GitLab cria o pipeline.
2. O runner cria o pod com a imagem do depsnitch, pelo digest.
3. O pod recebe o código do commit, com o histórico completo.
4. O depsnitch roda as etapas, igual à página 4.
5. O relatório e os arquivos da corrida voltam ao GitLab e ficam ligados ao MR.
6. O código de saída vira o resultado do job: 0 e 2 passam; 1, 3 e 4 reprovam.
7. O pod é apagado.

## Segurança

O job compila e testa o código do MR, ou seja, executa código de quem abriu o MR dentro do cluster. Por isso:

- o pod do job não tem permissão nenhuma na API do Kubernetes;
- nenhum contêiner privilegiado, e nenhum Docker dentro do pod;
- a rede do namespace só sai para o GitLab e para o NuGet;
- o job não recebe segredo nenhum;
- a imagem é chamada pelo digest.

## O que pedimos a outras áreas

| Pedido | A quem |
|---|---|
| Namespace `depsnitch-ci` com cota de CPU e memória | infra |
| Um volume persistente de cerca de 5 GB | infra |
| Saída de rede para o GitLab, o NuGet e a fonte da base de vulnerabilidades | infra e segurança |
| Registro de imagens acessível pelo cluster | infra |
| Token de runner no GitLab | time do GitLab |

## Em aberto

Perguntas sem resposta. A página só fecha quando tiverem.

- Existe um cluster Kubernetes disponível para a área? Quem administra?
- O runner entra antes ou depois da migração do GitLab para o servidor novo?
- A edição do GitLab em uso permite exigir pipeline verde para mergear?
- Há registro de imagens no GitLab, ou a infra usa outro?
- A saída para o NuGet passa por proxy? Como o pod se autentica nele?
- Quanto de CPU e memória o job precisa. Ponto de partida a medir no primeiro produto: 2 CPU e 4 GB.
