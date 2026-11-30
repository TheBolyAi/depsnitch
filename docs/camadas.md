# Camadas: como declarar as do seu produto

Este guia é para o dev do produto. Em dez minutos você declara as camadas do seu repositório, e o prumo passa a mostrar quanto cada uma depende das outras. Com mais cinco, você escreve as dependências que o time proíbe, e o prumo aponta cada lugar que as quebra.

São duas partes, nesta ordem: **declarar as camadas** e depois **proibir uma dependência**.

Vale para .NET 6 ou mais novo, com a etapa `estrutura` ligada (ver [`arquitetura.md`](arquitetura.md), "Como ligar").

## Por que declarar

Todo produto tem um desenho combinado: "o domínio não conhece o banco", "a API fala com a aplicação, não com a infraestrutura". Esse combinado costuma morar na cabeça do time ou num diagrama antigo. O código não sabe dele, e ninguém avisa quando um `using` novo o quebra.

O prumo já lê o seu binário e sabe quem usa quem. O que ele não sabe é **o que você chama de camada**. Quando você conta isso a ele, em poucas linhas no `.prumo.yml`:

- o relatório mostra, a cada corrida, quantas ligações existem de uma camada para outra;
- uma dependência no sentido errado aparece com número, em vez de aparecer num code review três meses depois;
- o combinado deixa de ser opinião: está escrito no repositório, versionado, e muda por merge request como o resto do código.

**O que esta versão faz e o que ainda não faz.** O prumo **mostra** as dependências entre camadas e **aponta** as que quebram uma regra sua. Ele ainda **não reprova** a corrida por causa delas: o bloqueio de merge por arquitetura é um passo futuro.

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

Para saber **quais** tipos fazem uma ligação que você não esperava, proíba essa dependência (próxima seção): o prumo passa a listar cada ligação, com arquivo e linha.

## Proibir uma dependência

Com as camadas declaradas, você pode escrever o combinado do time como regra: "esta camada não pode usar aquela".

### Por que escrever a regra

A tabela de camadas mostra números, mas não sabe quais deles são problema. `aplicacao` usar `infra` em 1 ligação é um desvio ou é o desenho? Só o time sabe. A regra é onde o time diz.

Com a regra escrita:

- o prumo confere a cada corrida e aponta **o tipo e o arquivo** que quebram o combinado;
- uma ligação nova no sentido errado aparece no dia em que foi criada, quando custa minutos para desfazer;
- quem chega no time lê o desenho no `.prumo.yml`, em vez de descobrir por tentativa e erro no code review.

Você escreve **só o que quer barrar**. O que não estiver na lista continua permitido. Por isso dá para começar com uma regra só, a mais importante, e ir acrescentando.

### Passo a passo

**1. Olhe a tabela de camadas do último relatório** e escolha uma dependência que não deveria existir. Comece pela mais clara. A mais comum de todas: o domínio não depende de ninguém.

**2. Acrescente o bloco `proibido`** no `.prumo.yml`, no mesmo nível de `camadas`:

```yaml
arquitetura:
  camadas:
    dominio:
      assemblies: [Loja.Dominio]
    aplicacao:
      assemblies: [Loja.Aplicacao]
    infra:
      assemblies: [Loja.Infra]
    api:
      assemblies: [Loja.Api]
  proibido:
    - de: dominio
      para: [aplicacao, infra, api]     # o domínio não conhece ninguém
    - de: aplicacao
      para: infra                       # a aplicação fala com interfaces, não com o banco
```

Como ler uma regra: **`de` não pode usar `para`**.

| você escreve | o que quer dizer |
|---|---|
| `de: aplicacao` e `para: infra` | nenhum tipo de `aplicacao` pode usar um tipo de `infra` |
| `para: [aplicacao, infra, api]` | vale para cada camada da lista. É o mesmo que escrever três regras |
| `de: [api, aplicacao]` | vale para cada camada da lista |

- A regra tem **sentido**. Proibir `aplicacao` de usar `infra` não proíbe `infra` de usar `aplicacao`. Se quiser os dois, escreva as duas.
- Os nomes em `de` e `para` têm de ser camadas que você declarou em `camadas`, escritos igual.
- "Usar" é qualquer referência que fica no binário: herdar, ter um campo, receber por parâmetro, chamar um método, dar `new`.

**3. Faça commit e rode**, como antes:

```powershell
git add .prumo.yml
git commit -m "chore: proibe a aplicacao de depender da infraestrutura"
python -m prumo executar --so estrutura
```

**4. Leia o resultado.** No relatório, aba **Arquitetura**, cartão **Camadas**, parte "Dependências proibidas". Cada regra aparece com um de dois estados:

| estado | o que quer dizer |
|---|---|
| **cumprida** | o prumo conferiu e não achou nenhuma ligação. A regra aparece mesmo assim, para você saber que ela foi conferida |
| **quebrada** em N ligações | existem N lugares onde um tipo de `de` usa um tipo de `para`. Clique em "Ver as ligações" |

Exemplo de uma regra quebrada:

```
aplicacao não pode usar infra: quebrada em 1 ligação(ões).
  Loja.Aplicacao.FechamentoDePedido usa Loja.Infra.Dados.LojaContext
  src/Loja.Aplicacao/FechamentoDePedido.cs:28
```

A linha diz tudo o que você precisa para agir: **quem** usa (`FechamentoDePedido`), **o que** ele usa (`LojaContext`) e **onde está** o tipo que usa (arquivo e linha em que ele é declarado). Abra o arquivo e procure o nome do tipo usado.

Cada regra quebrada também vira um achado da etapa `estrutura`, de severidade média, na lista de achados do relatório.

### A regra quebrou. E agora?

**A corrida não é reprovada.** Hoje a regra quebrada aparece no relatório e nos achados, e o prumo segue. O bloqueio de merge por regra de arquitetura é um passo futuro.

O que fazer com cada ligação:

| situação | o que fazer |
|---|---|
| é um desvio de verdade | corrija. O caminho mais comum: criar uma interface na camada que usa (ou no domínio), implementar na outra, e injetar |
| são muitas, de código antigo | não tente zerar de uma vez. Mantenha a regra, use a lista como fila de trabalho e não deixe o número subir |
| a ligação é legítima | veja o caso do ponto de montagem, logo abaixo |

**O caso do ponto de montagem.** Quase todo produto tem uma classe que registra a injeção de dependência (`Program`, `Startup`, `DependencyInjectionConfig`). Ela **precisa** conhecer a infraestrutura: é ali que `IRepositorio` vira `RepositorioSql`. Se essa classe está na camada `api`, a regra "`api` não usa `infra`" vai apontar todas as linhas dela.

Hoje não existe um jeito de marcar exceção. O que dá para fazer agora é tirar o ponto de montagem da camada, declarando a `api` só pelos namespaces que são API de verdade:

```yaml
    api:
      namespaces: ["Loja.Api.Controllers.*", "Loja.Api.Filtros.*"]
```

Assim a classe de configuração fica sem camada, e as ligações dela deixam de contar.

### No `arquitetura.json`

| onde | o que tem |
|---|---|
| `regrasDeCamada` | uma linha por regra: `de`, `para`, `violacoes` (quantas ligações quebram), `ligacoes` (a lista) e `ligacoesDeGerados` |
| cada item de `ligacoes` | `de` (o tipo que usa), `para` (o tipo usado), `arquivo` e `linha` do tipo que usa |
| `resumo` | `regrasDeCamada` (quantas regras), `regrasQuebradas` e `ligacoesProibidas` (o total de ligações) |

Uma regra com lista (`para: [a, b]`) vira uma linha para cada par.

`ligacoesDeGerados` conta as ligações que saem de código gerado por ferramenta (cliente de serviço, por exemplo). Elas **não** entram em `violacoes`: ninguém escreveu aquele código, e não há o que corrigir nele.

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
| `arquitetura.proibido, regra 2: camada nao declarada em arquitetura.camadas: infraestrutura (declaradas: dominio, aplicacao, infra, api)` | a regra cita uma camada que não existe, quase sempre por nome diferente do declarado | use um dos nomes que a mensagem lista |
| `arquitetura.proibido, regra 1: de e para sao obrigatorios` | faltou `de` ou `para`, ou um deles está vazio | cada regra precisa dos dois |
| `arquitetura.proibido, regra 1: api aparece em de e em para` | a mesma camada dos dois lados | regra é entre camadas diferentes; dentro de uma camada tudo é permitido |
| `arquitetura.proibido tem de ser uma lista de regras` | faltou o `-` antes de `de:` | cada regra começa com `- de:` |

### Erros que só aparecem depois de ler o produto (a etapa `estrutura` sai **falhou**)

Estes o prumo só descobre depois de compilar e ler o binário. A mensagem aparece no relatório, na etapa `estrutura`.

| mensagem | o que aconteceu | como corrigir |
|---|---|---|
| `camada(s) sem nenhum tipo: dominio. Confira os nomes; os assemblies do produto sao ...` | nenhum tipo casou com a camada. Quase sempre é nome digitado errado | compare com a lista de assemblies que a própria mensagem traz |
| `12 tipo(s) estao nas camadas 'dominio' e 'tudo' ao mesmo tempo: ...` | duas camadas pegam os mesmos tipos. Comum quando uma é por assembly e a outra por um namespace que mora dentro dele | aperte o padrão de uma das duas. A mensagem lista os primeiros tipos |

Por que camada vazia é erro, e não aviso: uma regra sobre uma camada vazia passaria sempre, e você acharia que está protegido sem estar. Pelo mesmo motivo, regra que cita camada não declarada é erro.

Por que tipo em duas camadas é erro: a camada dele dependeria da ordem das linhas do arquivo, e ninguém lembra disso seis meses depois.

## Perguntas comuns

**Preciso pôr todos os tipos em alguma camada?** Não. O que ficar de fora é contado e mostrado, e as dependências dele não entram na tabela.

**Posso ter camadas que não são "em pilha"?** Pode. O prumo não assume ordem nenhuma entre as camadas; ele só conta quem usa quem, e só reclama do que você proibiu. A ordem em que você declara é a ordem em que elas aparecem no relatório.

**Código gerado (cliente de serviço, scaffold) entra?** Entra, na camada em que estiver. Outros tipos dependem dele, então ele faz parte do desenho.

**Dependência de biblioteca de terceiros entra?** Não. Camada é sobre o código do seu produto. Usar `EntityFrameworkCore` no domínio não aparece aqui.

**E os "níveis" que o relatório já mostrava?** São coisas diferentes. Nível é o que o prumo mede sozinho no código como ele está. Camada é o que **você diz** que o código deveria ser. A comparação entre os dois é que revela o desvio.

**Posso dizer o que é permitido, em vez do que é proibido?** Não. A lista é só do que é proibido. Num código que já existe, uma lista de "permitidos" nasceria com dezenas de violações no primeiro dia; a de "proibidos" deixa adotar uma regra por vez.

**A regra quebrada reprova o meu merge?** Hoje não. Ela aparece no relatório e nos achados.

**Tenho uma ligação que é legítima. Como marco exceção?** Ainda não há como. Veja "O caso do ponto de montagem", acima, para o contorno.

**Mudei o nome de um projeto e a corrida falhou.** É o erro "camada sem nenhum tipo". Atualize o nome no `.prumo.yml` no mesmo merge request da renomeação.

## Para quem mantém o prumo

- Leitura e validação do formato: `prumo/configuracao.py` (`_erros_de_camadas`, `camadas_de_arquitetura`).
- Classificação dos tipos, os dois erros que dependem do produto e a conferência das regras: `prumo/arquitetura/camadas.py` (`classificar`, `conferir`).
- Leitura e validação das regras: `prumo/configuracao.py` (`_erros_de_proibido`, `proibido_de_arquitetura`).
- Linhas de camada e dependências: `prumo/arquitetura/analise.py` (`_camadas`).
- Cartão do relatório: `prumo/relatorio_arquitetura.py` (`camadas_html`, `regras_de_camada_html`).
- Achado por regra quebrada: `prumo/etapa_estrutura.py` (`achados_da_analise`).
- Decisões: ADR-0019 (camadas) e ADR-0020 (dependência proibida), nas notas do projeto.
