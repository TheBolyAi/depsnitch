# Camadas: como declarar as do seu produto

Este guia é para o dev do produto. Em dez minutos você declara as camadas do seu repositório, e o depsnitch passa a mostrar quanto cada uma depende das outras. Com mais cinco, você escreve as dependências que o time proíbe, e o depsnitch aponta cada lugar que as quebra.

São três partes, nesta ordem: **declarar as camadas**, **proibir uma dependência** e **barrar o merge** com o gate `G3`. Dentro da segunda está como **abrir uma exceção** para o tipo que precisa quebrar a regra.

Vale para .NET 6 ou mais novo, com a etapa `estrutura` ligada (ver [`arquitetura.md`](arquitetura.md), "Como ligar").

## Por que declarar

Todo produto tem um desenho combinado: "o domínio não conhece o banco", "a API fala com a aplicação, não com a infraestrutura". Esse combinado costuma morar na cabeça do time ou num diagrama antigo. O código não sabe dele, e ninguém avisa quando um `using` novo o quebra.

O depsnitch já lê o seu binário e sabe quem usa quem. O que ele não sabe é **o que você chama de camada**. Quando você conta isso a ele, em poucas linhas no `.depsnitch.yml`:

- o relatório mostra, a cada corrida, quantas ligações existem de uma camada para outra;
- uma dependência no sentido errado aparece com número, em vez de aparecer num code review três meses depois;
- o combinado deixa de ser opinião: está escrito no repositório, versionado, e muda por merge request como o resto do código.

**O que esta versão faz.** O depsnitch **mostra** as dependências entre camadas, **aponta** as que quebram uma regra sua e, se você ligar o gate `G3`, **reprova** a corrida da branch que cria uma nova. Sem o gate, ele só mostra.

## Passo a passo

### 1. Descubra os nomes que o seu produto usa

Você vai precisar dos nomes dos seus **assemblies** (os projetos, `.csproj`) ou dos seus **namespaces**.

Se você já rodou o depsnitch uma vez, os nomes estão no relatório: aba **Arquitetura**, cartão "Equilíbrio dos pacotes", nas tabelas "assemblies" e "namespaces" (clique para abrir).

Se ainda não rodou, o nome do assembly é, quase sempre, o nome do arquivo `.csproj` sem a extensão: `Loja.Dominio.csproj` gera o assembly `Loja.Dominio`.

### 2. Escolha: por assembly ou por namespace

| seu produto é assim | declare por | exemplo |
|---|---|---|
| um projeto por camada (`Loja.Dominio.csproj`, `Loja.Infra.csproj`...) | `assemblies` | `assemblies: [Loja.Dominio]` |
| um projeto só, com as camadas em pastas e namespaces | `namespaces` | `namespaces: ["Loja.Dominio.*"]` |
| misturado | os dois, cada camada do jeito que for mais simples | ver o exemplo 3 |

Na dúvida, prefira `assemblies`: é mais difícil errar o nome.

### 3. Escreva o bloco no `.depsnitch.yml`

Abra o `.depsnitch.yml` na raiz do seu repositório e acrescente o bloco `arquitetura`. O nome de cada camada é você quem escolhe.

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
- Projeto de teste não faz parte do produto para o depsnitch. Não declare camada para ele.

### 4. Faça commit

```powershell
git add .depsnitch.yml
git commit -m "chore: declara as camadas do produto no depsnitch"
```

O depsnitch lê o `.depsnitch.yml` **do commit**, não o que está só salvo no disco. Sem commit, a mudança não vale.

### 5. Rode e leia o resultado

```powershell
python -m depsnitch executar --so estrutura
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

Para saber **quais** tipos fazem uma ligação que você não esperava, proíba essa dependência (próxima seção): o depsnitch passa a listar cada ligação, com arquivo e linha.

## Proibir uma dependência

Com as camadas declaradas, você pode escrever o combinado do time como regra: "esta camada não pode usar aquela".

### Por que escrever a regra

A tabela de camadas mostra números, mas não sabe quais deles são problema. `aplicacao` usar `infra` em 1 ligação é um desvio ou é o desenho? Só o time sabe. A regra é onde o time diz.

Com a regra escrita:

- o depsnitch confere a cada corrida e aponta **o tipo e o arquivo** que quebram o combinado;
- uma ligação nova no sentido errado aparece no dia em que foi criada, quando custa minutos para desfazer;
- quem chega no time lê o desenho no `.depsnitch.yml`, em vez de descobrir por tentativa e erro no code review.

Você escreve **só o que quer barrar**. O que não estiver na lista continua permitido. Por isso dá para começar com uma regra só, a mais importante, e ir acrescentando.

### Passo a passo

**1. Olhe a tabela de camadas do último relatório** e escolha uma dependência que não deveria existir. Comece pela mais clara. A mais comum de todas: o domínio não depende de ninguém.

**2. Acrescente o bloco `proibido`** no `.depsnitch.yml`, no mesmo nível de `camadas`:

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
git add .depsnitch.yml
git commit -m "chore: proibe a aplicacao de depender da infraestrutura"
python -m depsnitch executar --so estrutura
```

**4. Leia o resultado.** No relatório, aba **Arquitetura**, cartão **Camadas**, parte "Dependências proibidas". Cada regra aparece com um de dois estados:

| estado | o que quer dizer |
|---|---|
| **cumprida** | o depsnitch conferiu e não achou nenhuma ligação. A regra aparece mesmo assim, para você saber que ela foi conferida |
| **quebrada** em N ligações | existem N lugares onde um tipo de `de` usa um tipo de `para`. Clique em "Ver as ligações" |

Exemplo de uma regra quebrada:

```
aplicacao não pode usar infra: quebrada em 1 ligação(ões).
  Loja.Aplicacao.FechamentoDePedido usa Loja.Infra.Dados.LojaContext
  src/Loja.Aplicacao/FechamentoDePedido.cs:28
```

A linha diz tudo o que você precisa para agir: **quem** usa (`FechamentoDePedido`), **o que** ele usa (`LojaContext`) e **onde está** o tipo que usa (arquivo e linha em que ele é declarado). Abra o arquivo e procure o nome do tipo usado.

Cada regra quebrada também vira um achado da etapa `estrutura`, de severidade média, na lista de achados do relatório.

### O que a sua branch mudou

Num produto que já existe, a lista de uma regra quebrada mistura duas coisas: o que **você** acabou de criar e o que **já estava lá** quando você chegou. Só a primeira é sua para resolver agora.

O depsnitch separa as duas sozinho. Ele compara a sua branch com o commit de onde ela saiu da principal (a linha de base; ver [`arquitetura.md`](arquitetura.md), "Linha de base") e marca cada ligação:

| marca | o que quer dizer | o que fazer |
|---|---|---|
| **nova** | a ligação não existia no commit base. Foi esta branch que criou | desfaça antes de abrir o merge request, ou declare a exceção, com o motivo |
| *(sem marca)* existente | já existia no commit base. A branch herdou | nada agora. É dívida antiga, e não é culpa desta branch |
| **corrigida** | existia no commit base e não existe mais | nada. É o que a branch consertou; aparece para ser visto |

Você não precisa fazer nada para ligar a comparação. Ela acontece sempre que o depsnitch consegue achar o commit base.

**Como aparece no relatório**, na parte "Dependências proibidas":

```
1 de 1 regra(s) quebrada(s). Esta branch criou 1 ligação(ões) proibida(s) e corrigiu 0.
Outras 1 já existiam no commit base.

aplicacao não pode usar infra: quebrada em 2 ligação(ões). 1 nova(s) nesta branch, 1 já existia(m).
  [nova] Loja.Aplicacao.RelatorioDeVendas usa Loja.Infra.Dados.LojaContext
         src/Loja.Aplicacao/RelatorioDeVendas.cs:12
         Loja.Aplicacao.FechamentoDePedido usa Loja.Infra.Dados.LojaContext
         src/Loja.Aplicacao/FechamentoDePedido.cs:28
```

As novas vêm primeiro. Se a frase for "Nenhuma é desta branch: todas já existiam", a sua branch não piorou nada naquela regra.

**Quando não há comparação.** Se o relatório disser "Sem linha de base, não dá para dizer quais ligações são desta branch", nenhuma ligação sai marcada. Acontece, por exemplo, quando você roda na própria branch principal. O depsnitch prefere não marcar a dizer que tudo é novo (culparia a branch pelo que ela herdou) ou que nada é novo (esconderia o que ela criou).

**Três coisas que podem surpreender:**

- **Renomear um tipo** que quebra uma regra dá uma ligação nova e uma corrigida. Para o binário, o tipo com outro nome é outro tipo. O total de violações não muda.
- **Mover o tipo de arquivo ou de pasta**, sem mudar o namespace, não cria ligação nova.
- **Criar a regra na própria branch** não torna tudo novo. A base é medida com as regras da sua branch: o que já quebrava a regra antes sai como existente.

**Marcar não é reprovar.** Para a corrida ser reprovada pelas novas, ligue o gate `G3` (mais abaixo neste guia).

No `arquitetura.json`:

| onde | o que tem |
|---|---|
| cada item de `ligacoes` | `estado`: `nova` ou `existente`. O campo não existe quando não houve comparação |
| cada linha de `regrasDeCamada` | `novas` (quantas) e `corrigidas` (a lista, com `de` e `para`) |
| `comparacao` | `estado` (`comparado` ou `semBase`) e os totais: `ligacoesNovas`, `ligacoesExistentes`, `ligacoesCorrigidas` |

### A regra quebrou. E agora?

**Sem o gate `G3`, a corrida não é reprovada:** a regra quebrada aparece no relatório e nos achados, e o depsnitch segue. Com o gate ligado, reprova a ligação que a branch criou; veja "Barrar o merge: o gate G3".

O que fazer com cada ligação:

| situação | o que fazer |
|---|---|
| é um desvio de verdade | corrija. O caminho mais comum: criar uma interface na camada que usa (ou no domínio), implementar na outra, e injetar |
| são muitas, de código antigo | não tente zerar de uma vez. Mantenha a regra e use a lista como fila de trabalho. O depsnitch marca como **nova** a que cada branch cria, então dá para não deixar o número subir |
| a ligação é legítima | declare uma exceção, com o motivo. Veja "Abrir uma exceção", logo abaixo |

### Abrir uma exceção

Às vezes um tipo **precisa** quebrar a regra, e isso faz parte do desenho.

O caso clássico é o **ponto de montagem**: a classe que registra a injeção de dependência (`Program`, `Startup`, `InjecaoDeDependencia`). É ali que `IRepositorio` vira `RepositorioSql`, então ela tem de conhecer a infraestrutura. Se ela mora na camada `api`, a regra "`api` não usa `infra`" aponta todas as linhas dela, e a lista de violações vira ruído que esconde o desvio de verdade.

**Por que declarar a exceção, em vez de afrouxar a regra.** Sem exceção você teria duas saídas ruins: apagar a regra (e perder a proteção para todos os outros tipos da camada) ou conviver com uma lista de violações que ninguém mais lê. Com a exceção, a regra continua valendo para a camada inteira, menos para aquele tipo, e o motivo fica escrito ao lado dela.

**Passo a passo:**

**1. Copie o nome completo do tipo** como ele aparece no relatório, em "Ver as ligações" da regra quebrada. É o nome antes da palavra "usa":

```
Loja.Api.Configuracao.InjecaoDeDependencia usa Loja.Infra.Dados.LojaContext
└────────────── copie isto ──────────────┘
```

Copie inteiro, com o namespace. Se o nome vier com o assembly entre parênteses, como `Program (Loja.Api)`, copie assim mesmo, com os parênteses.

**2. Acrescente `exceto` dentro da regra**, com o tipo e o motivo:

```yaml
  proibido:
    - de: api
      para: infra
      exceto:
        - tipo: Loja.Api.Configuracao.InjecaoDeDependencia
          motivo: ponto de montagem da injeção de dependência
```

- `tipo` é **o tipo que usa**, o que está na camada `de`. Não é o tipo usado.
- `motivo` é **obrigatório**. Sem ele o depsnitch não aceita o arquivo. Escreva para quem vai ler daqui a um ano: "ponto de montagem da injeção de dependência" serve; "legado" ou "depois a gente vê" não diz nada.
- Um tipo por exceção, pelo nome exato. Não há `*`: se um namespace inteiro precisa de exceção, a regra é que está errada, ou a camada foi declarada larga demais.
- A exceção vale só para a regra em que está escrita. O mesmo tipo continua sujeito às outras regras.

**3. Faça commit e rode.** A exceção entra por merge request, como qualquer código: é ali que o time revisa o motivo.

**4. Confira no relatório.** A regra passa a mostrar a exceção, o motivo e quantas ligações ela cobre:

```
api não pode usar infra: cumprida, 28 ligação(ões), todas em exceção.
  Exceção: Loja.Api.Configuracao.InjecaoDeDependencia, 28 ligação(ões).
  Motivo: ponto de montagem da injeção de dependência
```

As ligações em exceção saem da contagem de violações. A regra só fica "quebrada" se sobrar ligação de outro tipo.

**Exceção "sem uso".** Se a exceção não cobre nenhuma ligação, o relatório a marca como **sem uso**. Acontece em três casos:

| caso | o que fazer |
|---|---|
| o tipo foi corrigido e não quebra mais a regra | apague a exceção do `.depsnitch.yml` |
| o tipo foi apagado ou renomeado | apague, ou atualize o nome |
| o nome foi digitado errado | corrija. Você vai notar porque as violações do tipo continuam aparecendo |

Exceção sem uso não quebra a corrida. Consertar o código nunca deve fazer o depsnitch falhar.

**Quando não usar exceção:**

- para calar uma violação que é desvio de verdade. Se o motivo que você consegue escrever é "ainda não deu tempo", é dívida, não exceção: deixe a violação aparecendo;
- para dez tipos da mesma camada. Aí o combinado mudou: reescreva a regra, ou divida a camada.

### No `arquitetura.json`

| onde | o que tem |
|---|---|
| `regrasDeCamada` | uma linha por regra: `de`, `para`, `violacoes` (quantas ligações quebram), `ligacoes` (a lista), `excecoes`, `ligacoesEmExcecao` e `ligacoesDeGerados` |
| cada item de `excecoes` | `tipo`, `motivo` e `ligacoes` (quantas ela cobre; zero quer dizer sem uso) |
| cada item de `ligacoes` | `de` (o tipo que usa), `para` (o tipo usado), `arquivo` e `linha` do tipo que usa |
| `resumo` | `regrasDeCamada` (quantas regras), `regrasQuebradas`, `ligacoesProibidas` (o total de ligações que quebram), `excecoesDeCamada`, `excecoesSemUso` e `ligacoesEmExcecao` |

Uma regra com lista (`para: [a, b]`) vira uma linha para cada par, e as exceções da regra valem em todos eles.

A conta fecha: `violacoes` + `ligacoesEmExcecao` + `ligacoesDeGerados` é o total de ligações entre as duas camadas.

`ligacoesDeGerados` conta as ligações que saem de código gerado por ferramenta (cliente de serviço, por exemplo). Elas **não** entram em `violacoes`: ninguém escreveu aquele código, e não há o que corrigir nele.

## Barrar o merge: o gate G3

Até aqui o depsnitch mostra. Com o gate `G3` ele **barra**: a corrida sai reprovada quando a branch piora a arquitetura. Ele olha três coisas:

- **dependência proibida nova**, pelas regras que você declarou em `proibido`;
- **namespace que entrou em ciclo**, que não depende de regra nenhuma ([`arquitetura.md`](arquitetura.md), "Ciclo novo");
- **método ou tipo que passou de um limiar** nesta branch ([`arquitetura.md`](arquitetura.md), "Limiar: o que a sua branch mudou").

### Por que ligar

Relatório que ninguém é obrigado a ler vira ruído em poucas semanas. O gate transforma o combinado em algo que o merge request não atravessa.

O `G3` foi desenhado para ser ligado num produto que **já tem** violações:

- ele reprova só o que **a branch criou**;
- o que já existia no commit base não reprova ninguém, por pior que seja;
- então dá para ligar hoje, sem zerar a dívida antes, e a dívida para de crescer a partir de agora.

### Passo a passo

**1. Declare as camadas e as regras** em `arquitetura.proibido` (as duas partes anteriores deste guia). O gate funciona sem elas, mas aí confere só os ciclos entre namespaces e os limiares.

**2. Confira que a etapa `estrutura` roda.** Se o seu `.depsnitch.yml` não tem a chave `etapas`, ela já roda. Se tem, `estrutura` precisa estar na lista.

**3. Ponha `G3` na política:**

```yaml
politica:
  modo: portao
  regras: [G1, G2, G3]
```

Se você ainda não usa gate nenhum, pode começar só com `regras: [G3]`.

**4. Faça commit e rode numa branch**, não na principal:

```powershell
git add .depsnitch.yml
git commit -m "chore: liga o gate de arquitetura"
python -m depsnitch executar
```

**5. Leia o veredito** no fim do terminal e no topo do relatório:

```
[depsnitch] G3: REPROVADO - 1 ligacao(oes) proibida(s) nova(s) nesta branch, em relacao ao commit base 1a2b3c4d5e6f
[depsnitch] veredito: NAO MERGEAR: reprovado (codigo 1)
```

### O que cada estado quer dizer, e o que fazer

| estado | quando | o que fazer |
|---|---|---|
| **PASSOU** | a branch não criou nenhuma ligação proibida, não pôs nenhum namespace em ciclo e não fez nenhum método ou tipo passar de um limiar. O que já existia não conta, e o que só piorou também não | nada. O motivo diz quantas já existiam e quantas a branch corrigiu |
| **REPROVADO** (código 1) | a branch criou ao menos uma ligação proibida, pôs ao menos um namespace em ciclo, ou fez ao menos um método ou tipo passar de um limiar | o cartão do gate lista cada uma. Ligação (`NOVA:`): desfaça a dependência, ou declare a exceção com o motivo. Ciclo (`CICLO NOVO:`): corte uma das setas; veja [`arquitetura.md`](arquitetura.md), "Ciclo novo". Limiar (`LIMIAR:`): o cartão diz o número e o limiar; divida o método ou o tipo até voltar para baixo. Não há exceção para ciclo nem para limiar |
| **NÃO EXECUTADO** (código 4) | o depsnitch não conseguiu comparar | leia o motivo no cartão. A tabela abaixo traz os casos |

Motivos de **NÃO EXECUTADO**. Os textos abaixo estão como saem no terminal e no `envelope.json`, sem acento; no cartão do relatório são os mesmos, acentuados:

| o motivo diz | o que aconteceu | o que fazer |
|---|---|---|
| `sem linha de base: o commit analisado ja esta em origin/main` | você rodou na própria branch principal | rode na sua branch. Na principal não há o que comparar |
| `sem linha de base: o commit analisado ja esta em origin/<branch>, que o repositorio aponta como branch principal...` | o repositório veio de uma pasta que estava na própria branch analisada, e a principal não se chama `main` nem `master` | rode `git remote set-head origin -a` no repositório de origem |
| `sem linha de base: nao consegui ler o commit base ...` | o commit de onde a branch saiu não compila | atualize a branch com a principal (merge ou rebase), para a base ser um commit que compila |
| `sem linha de base: nao achei a branch principal` | o repositório não tem `origin/HEAD`, `main` nem `master` | rode `git remote set-head origin -a` |
| `a etapa estrutura nao rodou nesta corrida` | `estrutura` não está em `etapas`, ou você usou `--so` com outra etapa | ponha `estrutura` na lista, ou rode sem `--so` |
| `estrutura falhou: ...` | o build quebrou, ou as camadas não batem com o produto | corrija o que a mensagem diz |

**Não executado nunca vira aprovado.** Se o depsnitch não conseguiu comparar, ele não sabe se a branch piorou, e diz isso.

### Renomear não reprova

Renomear um tipo que já quebrava a regra aparece na comparação como uma ligação nova e uma corrigida: para o binário, o tipo com outro nome é outro tipo. Reprovar por isso seria punir quem só arrumou um nome.

Por isso o gate casa as duas: a ligação nova que tem, **na mesma regra**, uma corrigida com **o mesmo tipo usado** é tratada como renomeação. O gate passa e avisa:

```
tratada como renomeacao, nao reprova: Loja.Aplicacao.Fechamento virou Loja.Aplicacao.FechamentoDePedido
(os dois usam Loja.Infra.Dados.LojaContext)
```

Cada corrigida cobre uma nova só. E o tipo usado tem de ser o mesmo: tirar a ligação com `LojaContext` não dá o direito de criar uma com `FilaDeMensagens`.

### Perguntas comuns

**Liguei o G3 e tenho 200 violações antigas. Vou ser reprovado?** Não. Só pelas que a sua branch criar.

**Corrigi uma violação antiga. Aparece?** Aparece: o motivo do gate conta as corrigidas, e o relatório lista cada uma.

**Criei a regra e liguei o gate na mesma branch. Reprova tudo?** Não. A base é medida com a regra da sua branch: o que já quebrava antes é existente, não novo.

**Preciso mesmo de uma ligação que quebra a regra.** Declare a exceção, com o motivo ("Abrir uma exceção", acima). Ela entra no mesmo merge request, e o revisor vê.

**Posso deixar o G3 desligado e só olhar o relatório?** Pode. Sem `G3` em `politica.regras`, nada muda: a regra quebrada continua aparecendo como achado.

**O gate olha ciclo entre namespaces?** Olha. O namespace que entra em ciclo na sua branch reprova, mesmo sem regra declarada. O ciclo que já existia não.

**E limiar de complexidade, tamanho ou parâmetros?** Também. Reprova o método ou tipo que estava no limiar ou abaixo e passou dele nesta branch. O que já estava acima e só piorou aparece marcado, e não reprova.

**Mexi num método enorme e fui reprovado.** Só se você fez ele passar de um limiar de que ele ainda não passava (por exemplo, o sexto parâmetro). Se ele só ficou maior no que já era grande, o gate marca "piorou" e passa.

**O limiar padrão é apertado demais para o meu produto.** Troque no `.depsnitch.yml` ([`arquitetura.md`](arquitetura.md), "Trocar os limiares"). O gate usa os limiares da sua branch.

**Posso abrir exceção para um ciclo ou para um limiar?** Não. A exceção é das regras de dependência proibida.

## Deu erro

O depsnitch prefere parar a seguir com uma declaração que não bate. A mensagem diz o que corrigir.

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
| `arquitetura.proibido, regra 1, excecao 1: falta motivo` | a exceção está sem `motivo`, ou com ele vazio | escreva por que aquele tipo pode quebrar a regra |
| `regra 1, excecao 1: falta tipo` | a exceção está sem `tipo` | ponha o nome completo do tipo que usa |
| `'Loja.Api.*' tem '*'. Excecao e para um tipo, pelo nome completo` | `*` no nome do tipo | uma exceção por tipo; se são muitos, reveja a regra |
| `regra 1, excecao 2: o tipo ... ja tem excecao nesta regra` | o mesmo tipo duas vezes | deixe uma só |
| `regra 1: exceto tem de ser uma lista de excecoes` | faltou o `-` antes de `tipo:` | cada exceção começa com `- tipo:` |

### Erros que só aparecem depois de ler o produto (a etapa `estrutura` sai **falhou**)

Estes o depsnitch só descobre depois de compilar e ler o binário. A mensagem aparece no relatório, na etapa `estrutura`.

| mensagem | o que aconteceu | como corrigir |
|---|---|---|
| `camada(s) sem nenhum tipo: dominio. Confira os nomes; os assemblies do produto sao ...` | nenhum tipo casou com a camada. Quase sempre é nome digitado errado | compare com a lista de assemblies que a própria mensagem traz |
| `12 tipo(s) estao nas camadas 'dominio' e 'tudo' ao mesmo tempo: ...` | duas camadas pegam os mesmos tipos. Comum quando uma é por assembly e a outra por um namespace que mora dentro dele | aperte o padrão de uma das duas. A mensagem lista os primeiros tipos |

Por que camada vazia é erro, e não aviso: uma regra sobre uma camada vazia passaria sempre, e você acharia que está protegido sem estar. Pelo mesmo motivo, regra que cita camada não declarada é erro.

Por que tipo em duas camadas é erro: a camada dele dependeria da ordem das linhas do arquivo, e ninguém lembra disso seis meses depois.

## Perguntas comuns

**Preciso pôr todos os tipos em alguma camada?** Não. O que ficar de fora é contado e mostrado, e as dependências dele não entram na tabela.

**Posso ter camadas que não são "em pilha"?** Pode. O depsnitch não assume ordem nenhuma entre as camadas; ele só conta quem usa quem, e só reclama do que você proibiu. A ordem em que você declara é a ordem em que elas aparecem no relatório.

**Código gerado (cliente de serviço, scaffold) entra?** Entra, na camada em que estiver. Outros tipos dependem dele, então ele faz parte do desenho.

**Dependência de biblioteca de terceiros entra?** Não. Camada é sobre o código do seu produto. Usar `EntityFrameworkCore` no domínio não aparece aqui.

**E os "níveis" que o relatório já mostrava?** São coisas diferentes. Nível é o que o depsnitch mede sozinho no código como ele está. Camada é o que **você diz** que o código deveria ser. A comparação entre os dois é que revela o desvio.

**Posso dizer o que é permitido, em vez do que é proibido?** Não. A lista é só do que é proibido. Num código que já existe, uma lista de "permitidos" nasceria com dezenas de violações no primeiro dia; a de "proibidos" deixa adotar uma regra por vez.

**A regra quebrada reprova o meu merge?** Só se o repositório ligou o gate `G3`, e só pelo que a sua branch criou. Sem o gate, ela aparece no relatório e nos achados, com a marca de **nova**.

**Herdei cinquenta violações. Vou ser cobrado por elas?** Não. O depsnitch separa o que a sua branch criou do que já existia. Veja "O que a sua branch mudou".

**Tenho uma ligação que é legítima. Como marco exceção?** Com `exceto` dentro da regra, e o motivo. Veja "Abrir uma exceção", acima.

**Posso marcar a exceção com um atributo no código, em vez do `.depsnitch.yml`?** Não. O produto teria de referenciar um pacote do depsnitch só para isso, e as exceções ficariam espalhadas pelo código. No arquivo elas ficam juntas, ao lado da regra, e o revisor vê todas de uma vez.

**A exceção tem prazo de validade?** Não. Ela vale até alguém tirar. O que o depsnitch faz é avisar quando ela ficou sem uso.

**Mudei o nome de um projeto e a corrida falhou.** É o erro "camada sem nenhum tipo". Atualize o nome no `.depsnitch.yml` no mesmo merge request da renomeação.

## Para quem mantém o depsnitch

- Leitura e validação do formato: `depsnitch/configuracao.py` (`_erros_de_camadas`, `camadas_de_arquitetura`).
- Classificação dos tipos, os dois erros que dependem do produto e a conferência das regras: `depsnitch/arquitetura/camadas.py` (`classificar`, `conferir`).
- Leitura e validação das regras e das exceções: `depsnitch/configuracao.py` (`_erros_de_proibido`, `_erros_de_exceto`, `proibido_de_arquitetura`).
- Linhas de camada e dependências: `depsnitch/arquitetura/analise.py` (`_camadas`).
- Cartão do relatório: `depsnitch/relatorio_arquitetura.py` (`camadas_html`, `regras_de_camada_html`).
- Achado por regra quebrada: `depsnitch/etapa_estrutura.py` (`achados_da_analise`).
- Comparação com a linha de base (nova, existente, corrigida): `depsnitch/arquitetura/comparacao.py`.
- Gate `G3` e a regra da renomeação: `depsnitch/gates.py` (`avaliar_g3`, `renomeacoes`).
- Decisões: ADR-0019 (camadas), ADR-0020 (dependência proibida) ADR-0021 (exceção), ADR-0022 (linha de base), ADR-0023 (comparação) e ADR-0024 (gate G3), nas notas do projeto.
