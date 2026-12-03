# 4. Como roda local

Definido em 24/11/2026. Descreve a V1.

**O que já funciona hoje:** o `.depsnitch.yml`, a análise do que está commitado e os projetos de teste achados sozinhos, com `python -m depsnitch executar` de dentro do repositório. Desde 30/11 também o `depsnitch doutor`, na forma de hoje (`python -m depsnitch doutor`, ver [como usar](../doutor.md)). E o `depsnitch atualizar` (`python -m depsnitch atualizar`, ver [como usar](../atualizar.md)), com uma diferença de hoje: com a base velha ou ausente, a conferência consulta pela rede e avisa, em vez de não sair "ok". **O que ainda não:** a imagem e o lançador. Até lá a máquina ainda precisa de Python, SDK e Docker.

## Em uma frase

O dev entra na pasta do repositório e digita `depsnitch`. O relatório abre no fim.

## O que a máquina precisa

| Item | Para quê |
|---|---|
| Docker Engine no WSL2, ou Podman | rodar a imagem. Não precisa de Docker Desktop |
| git | o repositório já está clonado na máquina |
| O lançador do depsnitch | um script, instalado uma vez |

Não precisa de Python nem do SDK do .NET: os dois estão dentro da imagem.

## A configuração fica no repositório do produto

Um arquivo `.depsnitch.yml` na raiz do repositório:

```yaml
dotnet:
  solution: Produto.sln
politica:
  modo: portao        # ou "relatorio": mostra tudo e não barra
  regras: [G1, G2]
```

Mudar esse arquivo passa por merge request do próprio produto. Os projetos de teste não precisam ser listados: o depsnitch encontra todos.

## Os comandos

| Comando | O que faz | Usa rede? |
|---|---|---|
| `depsnitch` | analisa o repositório da pasta atual e abre o relatório | só para pacotes NuGet |
| `depsnitch atualizar` | baixa a base de vulnerabilidades para o volume | sim |
| `depsnitch doutor` | confere se a máquina está pronta e diz o que falta | não |

## O que acontece quando o dev digita `depsnitch`

1. O lançador acha o runtime de contêiner e a imagem, pelo digest.
2. Monta a pasta do repositório **somente para leitura** e o volume da base de vulnerabilidades.
3. Dentro do contêiner, o depsnitch copia o que está **commitado** na branch atual e roda as etapas.
4. O relatório e os arquivos da corrida vão para uma pasta fora do repositório.
5. O terminal mostra o veredito e o caminho do relatório.

## Três coisas que o dev precisa saber

- **O depsnitch analisa o que está commitado.** Alteração não commitada fica de fora, e o terminal avisa quando existe. É o mesmo que o revisor e a esteira vão ver.
- **A primeira corrida do dia pode pedir `depsnitch atualizar`.** Com a base de vulnerabilidades velha, a etapa de dependências não sai "ok": ela avisa a idade da base.
- **O resultado é o mesmo da esteira.** Mesma imagem, mesmas versões, mesmo arquivo de configuração.

## Onde fica o resultado

Fora do repositório, na pasta do usuário: `depsnitch\relatorios\<repositório>-<data>-<hora>\`. O depsnitch nunca escreve dentro do repositório analisado.

## O veredito no terminal

| Código | Quer dizer |
|---|---|
| 0 | pode mergear |
| 1 | não mergear: um gate reprovou |
| 2 | pode mergear, mas alguma verificação de aviso não rodou |
| 3 | erro do próprio depsnitch ou da configuração |
| 4 | não mergear: um gate não rodou; o motivo está no relatório |

## Gancho de pre-push

Decisão de 24/11: **fica fora da V1.** O G2 já pega segredo no merge request, antes do merge. O gancho atual (`ganchos/pre-push`, com Docker) continua disponível para quem quiser.

## Em aberto

- **Como o dev recebe o lançador.** A imagem já existe e está em `ghcr.io`, ainda privada ([`../imagem.md`](../imagem.md)); falta o lançador, que encurta o `docker run` para `depsnitch`.
