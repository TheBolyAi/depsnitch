# `junit.xml`: os testes no merge request

Para quem quer ver, no GitLab, quais testes passaram e quais falharam, sem abrir o relatório do depsnitch.

## O que é

Toda corrida do depsnitch que roda a etapa `testes` grava um arquivo `junit.xml` na pasta da corrida. Ele lista cada teste, com o resultado e o tempo.

**Por que existe.** O `dotnet test` grava o resultado num formato próprio (TRX), que o GitLab não lê. O GitLab lê o formato do JUnit. Com ele, o merge request mostra a aba de testes: quantos passaram, quais falharam e a mensagem de cada falha.

## Onde fica

```text
relatorios\
  loja-20261130-101500.html        o relatório
  loja-20261130-101500\
    junit.xml                      os testes
    envelope.json
    brutos\
```

O terminal diz o caminho no fim da corrida:

```text
[depsnitch] junit    : C:\src\depsnitch\relatorios\loja-20261130-101500\junit.xml
```

## Como ligar no GitLab

No job do `.gitlab-ci.yml` que roda o depsnitch, declare o arquivo como relatório de testes:

```yaml
depsnitch:
  script:
    - depsnitch executar --saida relatorios
  artifacts:
    when: always                       # guarda o arquivo também quando o depsnitch reprova
    paths:
      - relatorios/
    reports:
      junit: relatorios/*/junit.xml
```

Passo a passo:

1. Acrescente o bloco `artifacts` ao job.
2. Mantenha `when: always`. Sem ele o GitLab descarta o arquivo justamente quando um teste falha.
3. Abra um merge request. A lista de testes aparece no resumo do merge request e na aba **Tests** do pipeline.

## O que tem dentro

| no arquivo | o que é |
|---|---|
| um `testsuite` | um projeto de teste (o nome é o do assembly, como `Loja.Testes`) |
| um `testcase` | um teste: a classe, o nome e o tempo em segundos |
| `failure` | o teste falhou: a mensagem e a pilha |
| `error` | o teste não chegou a um resultado: passou do tempo, foi abortado |
| `skipped` | o teste foi pulado |

Os totais de cada `testsuite` são os mesmos contadores que o depsnitch usa no gate `G1`.

## O que não entra, de propósito

O arquivo do `dotnet test` traz o nome da máquina, o usuário e tudo o que os testes escreveram na tela. Nada disso vai para o `junit.xml`. A mensagem e a pilha de uma falha entram, já sem o caminho da máquina: o arquivo aparece como `tests\Pedido.cs:line 7`.

## O executor novo de testes do .NET

A partir do SDK 10, um repositório pode pedir o executor novo de testes, o Microsoft.Testing.Platform, com este trecho no `global.json`:

```json
{ "test": { "runner": "Microsoft.Testing.Platform" } }
```

Com ele, o `dotnet test` muda de linha de comando e o jeito antigo de pedir o resultado deixa de funcionar. **Você não precisa fazer nada:** o depsnitch vê o `global.json` e chama do jeito certo.

O que ele faz, por projeto de teste:

1. Procura o `global.json` mais perto do projeto, subindo até a raiz do repositório. Só o mais perto vale, como no SDK.
2. Se ele pede o executor novo, roda `dotnet test --project <projeto>` de dentro da pasta desse `global.json`.
3. Pede o resultado com a opção do tipo de teste: a do xUnit v3, ou a da extensão da Microsoft (MSTest, NUnit).

Num repositório com vários módulos, cada um pode ter o seu `global.json`: uns no executor novo, outros no antigo. O depsnitch trata projeto por projeto.

**Quando dá errado.** O achado diz "não executou (sem TRX)" e o detalhe fala em Microsoft.Testing.Platform:

| tipo de teste | o que falta | o que fazer |
|---|---|---|
| MSTest ou NUnit | o pacote que grava o resultado | no projeto de teste: `dotnet add package Microsoft.Testing.Extensions.TrxReport` |
| xUnit v3 | nada: ele já sabe gravar | rode `dotnet test --project <projeto>` na pasta do `global.json` e veja o erro |
| xUnit v2 | o v2 não roda no executor novo | suba para o xUnit v3, ou tire o trecho do `global.json` |

## Perguntas comuns

**A corrida não gravou `junit.xml`.** A etapa `testes` não rodou (não está em `etapas`, ou a corrida usou `--so` com outra etapa), ou o `dotnet test` não chegou a gravar resultado. Veja o estado da etapa no relatório.

**O terminal avisou que o `junit.xml` ficou sem um resultado.** O arquivo de resultado de um projeto veio ilegível. Os outros projetos estão no `junit.xml`; o que faltou continua aparecendo no relatório, como teste que não executou.

**O `junit.xml` decide se o merge passa?** Não. Quem decide é o veredito do depsnitch (gate `G1`). O `junit.xml` é só a lista para o GitLab mostrar.

**Um teste aparece como `error` e não como `failure`.** Ele não terminou com "passou" nem com "falhou": estourou o tempo ou foi abortado. O depsnitch nunca conta como aprovado um teste que não provou que passou.

## Os números dos testes no relatório

A aba **Build e testes** do relatório abre com um cartão **Testes**, feito deste mesmo `junit.xml`:

| o que aparece | para que serve |
|---|---|
| cinco números: testes, passaram, falharam, pulados, soma dos tempos | o tamanho da rede de proteção, numa linha |
| uma linha por projeto de teste | ver qual projeto concentra os testes, as falhas e os pulados |
| **Falharam**, com a primeira linha da mensagem | só aparece quando há falha |
| **Os 20 testes mais lentos** (recolhido) | por onde começar quando a etapa de testes demora |
| **Os testes pulados, por motivo** (recolhido) | teste pulado não reprova, mas não protege ninguém. O motivo é o texto que o próprio teste declarou (o `Skip = "..."` do xUnit, por exemplo) |

Três coisas para não ler errado:

1. **A soma dos tempos é a de cada teste.** Com testes em paralelo, o relógio marca menos; o tempo da etapa está na linha da ferramenta, logo abaixo.
2. **O motivo do pulado é texto do seu teste.** Se ele cita um servidor ou uma variável de ambiente, isso aparece no relatório. Não escreva segredo em motivo de `Skip`.
3. **Teste com parâmetros leva os valores no nome.** Nome com mais de 160 caracteres aparece cortado; o inteiro está na dica (passe o mouse) e no `junit.xml`.

No `junit.xml`, o motivo fica em `<skipped message="...">`. Corrida gravada antes desta versão não tem o atributo: o relatório refeito dela mostra os pulados em "sem motivo escrito no resultado".

No `envelope.json`, o bloco `testes` deixa de ser `null` quando a corrida tem testes: traz `projetos`, com `total`, `passaram`, `falharam`, `ignorados`, `duracaoS` e `falhas` de cada um. Os mais lentos e os pulados ficam só no `junit.xml`.

Sem a etapa de testes, não há `junit.xml`, o bloco continua `null` e a aba sai sem o cartão.
