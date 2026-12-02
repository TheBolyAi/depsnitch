# `depsnitch atualizar`: a base de avisos na sua máquina

Para quem viu, na observação da etapa de dependências, a frase "rode `depsnitch atualizar`", ou quer rodar o depsnitch sem depender da rede para conferir os pacotes.

## O que é

Um comando que baixa a base pública de avisos de vulnerabilidade (OSV) e guarda na sua máquina. Com ela, a conferência dos pacotes do produto roda **sem rede**.

**Por que existe.**

- **Dá o mesmo resultado sem consultar ninguém.** A conferência deixa de enviar a lista de pacotes do produto para fora a cada corrida.
- **É mais previsível.** Duas corridas no mesmo dia usam a mesma base.
- **É como a esteira vai rodar.** No Kubernetes os jobs não terão rede; a base será atualizada uma vez por dia e os jobs só leem.

## Como rodar

```text
python -m depsnitch atualizar
```

Sai assim:

```text
[depsnitch] atualizar: baixando a base de avisos (usa rede)...
[depsnitch] atualizar: base de avisos atualizada em 30/11/2026 22:59: NuGet, 2.7 MB, em C:\Users\voce\AppData\Local\depsnitch\bases. Vale por 24 h.
```

Leva poucos segundos. Precisa do Docker aberto e de rede: é o único comando do depsnitch feito para usar rede.

**Quando rodar:** uma vez por dia, antes da primeira corrida. Se esquecer, nada quebra (veja abaixo).

## O que muda na corrida

A etapa `dependencias-dotnet` confere os pacotes do produto no OSV (é de lá que vêm a versão que corrige e os avisos que o `dotnet list` não lista). A observação da etapa diz de onde veio a resposta:

| a observação diz | o que aconteceu | o que fazer |
|---|---|---|
| `(sem rede, base local de 30/11/2026 22:59)` | usou a base da sua máquina | nada |
| `(pela rede, porque a base local não existe: rode depsnitch atualizar)` | você nunca rodou o `atualizar` nesta máquina | rode, se quiser a conferência sem rede |
| `(pela rede, porque a base local é de 28/11/2026 09:10, com mais de 24 h: ...)` | a base está velha | rode o `atualizar` |
| `(pela rede, porque a base local não funcionou (...): ...)` | a base está lá, mas o leitor não conseguiu usar | rode o `atualizar`; se repetir, avise a Arquitetura |

**Nos quatro casos o resultado é o mesmo.** A base muda de onde a resposta vem, não o que o relatório mostra. Medido: a mesma corrida deu os mesmos achados sem rede e pela rede.

**Base velha não é usada.** Avisos novos saem todo dia; com uma base de três dias o relatório diria "nenhum aviso" para uma falha publicada ontem. Por isso, passou de 24 h, o depsnitch volta a consultar pela rede e avisa.

## Onde a base fica

| sistema | pasta |
|---|---|
| Windows | `%LOCALAPPDATA%\depsnitch\bases` |
| Linux | `~/.cache/depsnitch/bases` |

Para usar outra pasta, defina a variável de ambiente `DEPSNITCH_BASES`.

Dentro dela há o arquivo da base (`osv-scanner/NuGet/all.zip`) e `atualizada.json`, que guarda a data da última atualização que deu certo. É essa data que vale. Pode apagar a pasta inteira a qualquer momento: a próxima corrida vai pela rede.

## Conferir se está em dia

O [`depsnitch doutor`](doutor.md) mostra:

```text
  pronto  Base de avisos: base local de 30/11/2026 22:59
```

ou, sem base ou com base velha, um `aviso` com o comando para atualizar.

## O que a base não cobre

- **O `dotnet list package --vulnerable`** continua consultando a fonte do NuGet pela rede. A base local serve à conferência no OSV.
- **Outros ecossistemas.** A base baixada é a de NuGet. A etapa `dependencias` (que lê lockfile de npm, por exemplo) continua pela rede.
- **A regra da esteira.** Lá, sem rede, base velha vai deixar a etapa sem resultado em vez de consultar fora. Na máquina do dev, hoje, o depsnitch prefere consultar pela rede a deixar de conferir.

## Deu problema

| mensagem | causa | o que fazer |
|---|---|---|
| `não atualizei: o Docker não está disponível` | Docker Desktop fechado | abra e rode de novo |
| `não atualizei: o osv-scanner não baixou a base de NuGet (rc=...)` | quase sempre rede ou proxy | confira a rede e rode de novo. A base que já existia continua como estava |

Quando o `atualizar` falha, o código de saída é `1` e nada do que já estava na pasta é perdido.

## Perguntas comuns

**Preciso rodar o `atualizar` para o depsnitch funcionar?** Não. Sem ele a conferência vai pela rede, como sempre foi.

**O que sai da minha máquina no `atualizar`?** Um pedido de download da base de NuGet. Nenhum dado do seu produto.

**E na corrida pela rede?** Os nomes e as versões dos pacotes do produto, que são públicos. Nenhum código, nenhum nome de projeto.
