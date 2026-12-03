# 2. Arquitetura da V1

Definido em 24/11/2026.

## Em uma frase

O depsnitch é **uma imagem de contêiner**. Quem a chama muda (o dev ou o GitLab); o que roda dentro é sempre igual.

## As peças

```mermaid
flowchart LR
    subgraph quem[Quem chama]
        dev[Lançador<br>na máquina do dev]
        ci[GitLab Runner<br>no Kubernetes]
    end

    subgraph img[Imagem do depsnitch]
        orq[Orquestrador<br>Python]
        fer[Ferramentas<br>SDK .NET, gitleaks, osv-scanner,<br>CycloneDX, extrator de estrutura]
        orq --> fer
    end

    dev --> img
    ci --> img
    codigo[(Código<br>somente leitura)] --> img
    bases[(Volume depsnitch-bases<br>base de vulnerabilidades)] --> img
    img --> saida[(Pasta da corrida<br>relatório e arquivos)]
```

| Peça | O que faz | Onde vive |
|---|---|---|
| **Lançador** | acha o runtime de contêiner, monta o código e chama a imagem | máquina do dev |
| **GitLab Runner** | recebe o job do GitLab e sobe um pod com a imagem | Kubernetes |
| **Orquestrador** | roda as etapas, confere a prova de leitura, calcula os gates e monta o relatório | imagem |
| **Ferramentas** | fazem a análise. Todas dentro da imagem, com versão fixa | imagem |
| **Volume `depsnitch-bases`** | base de vulnerabilidades, atualizada 1 vez por dia | fora da imagem |
| **Pasta da corrida** | tudo o que a corrida produziu | fora da imagem |

## O caminho de uma corrida

1. A imagem recebe o código **somente para leitura** e faz uma cópia limpa dentro dela.
2. Cada etapa roda a sua ferramenta e guarda a saída crua.
3. O orquestrador confere se a ferramenta provou que leu. Sem prova, a etapa sai "falhou", nunca "ok, 0".
4. As saídas viram um formato só e entram num arquivo JSON da corrida.
5. Os gates são calculados e o relatório HTML é gerado a partir desse JSON.
6. O contêiner termina com o código de saída do veredito e é descartado.

## Regras que a arquitetura garante

- **Nada de rede durante a análise**, a não ser para baixar pacotes NuGet. A base de vulnerabilidades vem do volume.
- **Nada de Docker dentro do contêiner.** As ferramentas rodam como programas comuns.
- **O código analisado nunca é alterado** e não sobra em disco depois da corrida.
- **A imagem é chamada pelo digest**, não por tag: o que foi testado é o que roda.

## Os dois jeitos de rodar

Os dois existem desde 02/12/2026. O da imagem está em [`../imagem.md`](../imagem.md).

| Fora da imagem | Na imagem |
|---|---|
| Python e SDK instalados na máquina | só o runtime de contêiner |
| gitleaks e osv-scanner por `docker run` | programas dentro da imagem |
| clone no `%TEMP%` do Windows | cópia dentro do contêiner, que some com ele |
| osv consulta a internet a cada corrida | base local no volume |

## Onde fica a configuração do produto

Decisão de 24/11: num arquivo `.depsnitch.yml` na raiz do **repositório do produto**. O dev e o job do Kubernetes leem o mesmo arquivo, e mudar a configuração passa por merge request do produto.

## Em aberto

Nada nesta página.
