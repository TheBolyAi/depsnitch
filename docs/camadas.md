# Camadas: como declarar as do seu produto

Este guia é para o dev do produto. Em dez minutos você declara as camadas do seu repositório, e o prumo passa a mostrar quanto cada uma depende das outras.

Vale para .NET 6 ou mais novo, com a etapa `estrutura` ligada (ver [`arquitetura.md`](arquitetura.md), "Como ligar").

## Por que declarar

Todo produto tem um desenho combinado: "o domínio não conhece o banco", "a API fala com a aplicação, não com a infraestrutura". Esse combinado costuma morar na cabeça do time ou num diagrama antigo. O código não sabe dele, e ninguém avisa quando um `using` novo o quebra.

O prumo já lê o seu binário e sabe quem usa quem. O que ele não sabe é **o que você chama de camada**. Quando você conta isso a ele, em poucas linhas no `.prumo.yml`:

- o relatório mostra, a cada corrida, quantas ligações existem de uma camada para outra;
- uma dependência no sentido errado aparece com número, em vez de aparecer num code review três meses depois;
- o combinado deixa de ser opinião: está escrito no repositório, versionado, e muda por merge request como o resto do código.

**O que esta versão faz e o que ainda não faz.** Hoje o prumo **mostra** as dependências entre camadas. Ele ainda **não reprova** nada por causa delas. A regra de "dependência proibida" é o próximo passo, e ela precisa das camadas que você vai declarar aqui.

## Passo a passo

### 1. Descubra os nomes que o seu produto usa

Você vai precisar dos nomes dos seus **assemblies** (os projetos, `.csproj`) ou dos seus **namespaces**.

Se você já rodou o prumo uma vez, os nomes estão no relatório: aba **Arquitetura**, cartão "Equilíbrio dos pacotes", nas tabelas "assemblies" e "namespaces" (clique para abrir).

Se ainda não rodou, o nome do assembly é, quase sempre, o nome do arquivo `.csproj` sem a extensão: `Loja.Dominio.csproj` gera o assembly `Loja.Dominio`.

### 2. Escolha: por assembly ou por namespace

| seu produto é assim | declare por | exemplo |
|---|---|---|
| um projeto por camada (`Loja.Dominio.csproj`, `Loja.Infra.csproj`...) | `assemblies` | `assemblies: [Loja.Dominio]` |
| um projeto só, com as camadas em pastas e namespaces | `namespaces` | `namespaces: ["Loja.Dominio.*"]` |
| misturado | os dois, cada camada do jeito que for mais simples | ver o exemplo 3 |

Na dúvida, prefira `assemblies`: é mais difícil errar o nome.

### 3. Escreva o bloco no `.prumo.yml`

Abra o `.prumo.yml` na raiz do seu repositório e acrescente o bloco `arquitetura`. O nome de cada camada é você quem escolhe.

**Exemplo 1: um projeto por camada.**

```yaml
dotnet:
  solution: Loja.sln

arquitetura:
  camadas:
    dominio:
      assemblies: [Loja.Dominio]
    aplicacao:
      assemblies: [Loja.Aplicacao]
    infra:
      assemblies: [Loja.Infra, Loja.Infra.Mensageria]
    api:
      assemblies: [Loja.Api]
```

**Exemplo 2: um projeto só, camadas por namespace.**

```yaml
arquitetura:
  camadas:
    dominio:
      namespaces: ["Loja.Dominio.*"]
    aplicacao:
      namespaces: ["Loja.Aplicacao.*"]
    infra:
      namespaces: ["Loja.Dados.*", "Loja.Integracoes.*"]
    api:
      namespaces: ["Loja.Controllers", "Loja.Filtros"]
```

**Exemplo 3: misturado.**

```yaml
arquitetura:
  camadas:
    dominio:
      assemblies: [Loja.Nucleo]
    api:
      namespaces: ["Loja.Web.Api.*"]
```

Como o nome é lido:

| você escreve | o que entra na camada |
|---|---|
| `assemblies: [Loja.Dominio]` | todos os tipos do assembly `Loja.Dominio`. O nome tem de ser exato |
| `namespaces: ["Loja.Dominio"]` | só os tipos do namespace `Loja.Dominio`. O que está em `Loja.Dominio.Pedidos` **não** entra |
| `namespaces: ["Loja.Dominio.*"]` | os tipos de `Loja.Dominio` **e** de tudo abaixo dele (`Loja.Dominio.Pedidos`, `Loja.Dominio.Pedidos.Itens`...) |

- O `.*` só vale no fim. `Loja.*.Dominio` e `Loja*` não são aceitos.
- Ponha o nome com `.*` entre aspas, como nos exemplos. Sem aspas o YAML pode ler o `*` de outro jeito.
- Uma camada pode ter `assemblies` e `namespaces` ao mesmo tempo: entra o que casar com qualquer um dos dois.
- Projeto de teste não faz parte do produto para o prumo. Não declare camada para ele.

### 4. Faça commit

```powershell
git add .prumo.yml
git commit -m "chore: declara as camadas do produto no prumo"
```

O prumo lê o `.prumo.yml` **do commit**, não o que está só salvo no disco. Sem commit, a mudança não vale.

### 5. Rode e leia o resultado

```powershell
python -m prumo executar --so estrutura
```

Abra o relatório, aba **Arquitetura**, cartão **Camadas**. Ele tem uma linha por camada:

| coluna | o que diz |
|---|---|
| camada | o nome que você deu e como ela foi definida |
| tipos | quantos tipos (classes, interfaces, enums...) caíram nela |
| usa | de quais camadas ela depende. O número entre parênteses é quantas ligações entre tipos existem |
| é usada por | quais camadas dependem dela |

Exemplo de leitura, com números de um produto real:

```
camada      tipos   usa                                        é usada por
dominio       746   —                                          aplicacao (264), infra (691), api (238)
aplicacao      27   dominio (264), infra (1)                   api (20)
infra         241   dominio (691)                              aplicacao (1), api (28)
api            19   dominio (238), aplicacao (20), infra (28)  —
```

O que dá para ver aqui em um minuto:

- `dominio` não usa ninguém. É o esperado: o domínio fica no centro.
- `aplicacao` usa `infra` em **1** ligação. Se o combinado é "aplicação não conhece infraestrutura", existe um ponto furando, e é barato corrigir agora.
- `api` usa `infra` em **28** ligações. Ou o combinado permite, ou há trabalho a planejar.

"Uma ligação" é um tipo de uma camada usando um tipo de outra. Se a classe `PedidoService` usa `PedidoRepositorio` e `ClienteRepositorio`, são duas ligações.

Logo abaixo da tabela o relatório diz quantos tipos ficaram **sem camada**. Isso não é erro: é o que nenhuma camada sua pegou (um `Program`, um utilitário solto). Se o número for alto, falta declarar alguma camada.

Os mesmos dados estão no `arquitetura.json` da corrida:

| onde | o que tem |
|---|---|
| `camadas` | uma linha por camada: `nome`, `tipos`, `usa`, `usadaPor` |
| `dependencias.camadas` | `de`, `para` e `tipos` (o número de ligações) |
| cada item de `tipos` | o campo `camada`, com o nome da camada ou vazio (`null`) |
| `resumo` | `camadas` (quantas) e `tiposSemCamada` |

Para achar **quais** tipos fazem uma ligação que você não esperava, procure no `arquitetura.json` os tipos com `"camada": "aplicacao"` e veja em `estrutura.json` de quem cada um depende. Uma lista pronta com os tipos de cada ligação vem junto com a regra de dependência proibida.

## Deu erro

O prumo prefere parar a seguir com uma declaração que não bate. A mensagem diz o que corrigir.

### Erros no arquivo (a corrida nem começa, código 3)

| mensagem | o que aconteceu | como corrigir |
|---|---|---|
| `chaves desconhecidas em arquitetura.camadas.dominio: assembly` | a chave foi escrita no singular | use `assemblies` ou `namespaces`, no plural |
| `arquitetura.camadas.dominio.assemblies tem de ser uma lista de nomes` | faltaram os colchetes | escreva `assemblies: [Loja.Dominio]` |
| `arquitetura.camadas.dominio nao diz o que e a camada` | a camada está sem `assemblies` e sem `namespaces`, ou com a lista vazia | ponha ao menos um nome |
| `'Loja.*' tem '*'. Assembly e pelo nome exato` | `*` em nome de assembly | escreva o nome inteiro, ou troque por `namespaces` |
| `'Loja.*.Dominio' tem '*' fora do lugar` | `*` no meio do nome | o `.*` só vale no fim: `Loja.Dominio.*` |
| `o assembly 'Loja.Nucleo' esta em duas camadas: dominio e aplicacao` | o mesmo assembly foi posto em duas camadas | deixe em uma só |

### Erros que só aparecem depois de ler o produto (a etapa `estrutura` sai **falhou**)

Estes o prumo só descobre depois de compilar e ler o binário. A mensagem aparece no relatório, na etapa `estrutura`.

| mensagem | o que aconteceu | como corrigir |
|---|---|---|
| `camada(s) sem nenhum tipo: dominio. Confira os nomes; os assemblies do produto sao ...` | nenhum tipo casou com a camada. Quase sempre é nome digitado errado | compare com a lista de assemblies que a própria mensagem traz |
| `12 tipo(s) estao nas camadas 'dominio' e 'tudo' ao mesmo tempo: ...` | duas camadas pegam os mesmos tipos. Comum quando uma é por assembly e a outra por um namespace que mora dentro dele | aperte o padrão de uma das duas. A mensagem lista os primeiros tipos |

Por que camada vazia é erro, e não aviso: uma regra sobre uma camada vazia passaria sempre, e você acharia que está protegido sem estar.

Por que tipo em duas camadas é erro: a camada dele dependeria da ordem das linhas do arquivo, e ninguém lembra disso seis meses depois.

## Perguntas comuns

**Preciso pôr todos os tipos em alguma camada?** Não. O que ficar de fora é contado e mostrado, e as dependências dele não entram na tabela.

**Posso ter camadas que não são "em pilha"?** Pode. O prumo não assume ordem nenhuma entre as camadas; ele só conta quem usa quem. A ordem em que você declara é a ordem em que elas aparecem no relatório.

**Código gerado (cliente de serviço, scaffold) entra?** Entra, na camada em que estiver. Outros tipos dependem dele, então ele faz parte do desenho.

**Dependência de biblioteca de terceiros entra?** Não. Camada é sobre o código do seu produto. Usar `EntityFrameworkCore` no domínio não aparece aqui.

**E os "níveis" que o relatório já mostrava?** São coisas diferentes. Nível é o que o prumo mede sozinho no código como ele está. Camada é o que **você diz** que o código deveria ser. A comparação entre os dois é que revela o desvio.

**Mudei o nome de um projeto e a corrida falhou.** É o erro "camada sem nenhum tipo". Atualize o nome no `.prumo.yml` no mesmo merge request da renomeação.

## Para quem mantém o prumo

- Leitura e validação do formato: `prumo/configuracao.py` (`_erros_de_camadas`, `camadas_de_arquitetura`).
- Classificação dos tipos e os dois erros que dependem do produto: `prumo/arquitetura/camadas.py`.
- Linhas de camada e dependências: `prumo/arquitetura/analise.py` (`_camadas`).
- Cartão do relatório: `prumo/relatorio_arquitetura.py` (`camadas_html`).
- Decisão: ADR-0019, nas notas do projeto.
