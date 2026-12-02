# Pacote vulnerável: como corrigir

Para quem viu, no relatório do depsnitch, um achado na aba **Dependências** e quer resolver.

## O que é o achado

O seu produto usa uma versão de um pacote NuGet que tem uma falha de segurança conhecida e publicada. Quem achou foi o `dotnet list package --vulnerable`, na etapa `dependencias-dotnet`.

**Por que corrigir.** A falha é pública. Quem ataca sabe o pacote, a versão e, muitas vezes, como explorar. Quase sempre a correção é trocar um número de versão.

## Como ler a linha do achado

Abra o grupo do achado. Cada linha é um projeto que usa o pacote:

```text
Loja.Banco · em uso 7.0.4 · referência direta em Loja.Api
Corrige na 7.0.7
dotnet add src/Loja.Api/Loja.Api.csproj package Loja.Banco --version 7.0.7     [copiar]
```

| parte | o que diz |
|---|---|
| **em uso** | a versão que o seu projeto usa hoje |
| **referência direta** | o pacote está no `.csproj` do projeto |
| **referência transitiva** | o pacote não está no seu `.csproj`: ele vem por outro pacote que você usa |
| **Corrige na** | a versão que corrige este aviso, para quem está na sua versão |
| o comando | o que rodar para atualizar. O botão **copiar** põe o comando na área de transferência |

## Passo a passo

1. Clique em **copiar** na linha do achado.
2. Cole no terminal, na raiz do repositório, e rode.
3. Rode os testes: `dotnet test`.
4. Commite e rode o depsnitch de novo. O achado some.

Se o mesmo pacote aparece em vários projetos, rode o comando de cada linha.

## Casos que mudam o passo a passo

### "Corrige na" mostra uma versão maior (de `12` para `15`)

O aviso só foi corrigido numa versão maior. Versão maior pode mudar o jeito de usar o pacote. Leia as notas de versão do pacote antes, e conte com ajuste no código.

O depsnitch sempre escolhe a **menor** mudança possível. Exemplo: um aviso corrigido na `7.0.7` e na `8.0.3`. Quem usa a `7.0.4` recebe `7.0.7`, não `8.0.3`.

### "outro aviso do mesmo pacote pede a ..."

O pacote tem mais de um aviso, e cada um corrige numa versão. O comando já usa a maior, contando também os avisos que só o OSV conhece: um comando só resolve todos.

### Referência transitiva

O pacote vem por outro pacote. Dois caminhos:

- **rodar o comando da linha:** o seu projeto passa a referenciar o pacote direto, na versão corrigida. É o caminho rápido;
- **atualizar o pacote que o traz:** mais limpo, quando esse pacote já tem versão nova que usa a versão corrigida. Para saber quem traz: `dotnet nuget why <projeto> <pacote>` (SDK 8.0.400 ou mais novo).

### O repositório usa `Directory.Packages.props`

Com versões centralizadas, a versão não fica no `.csproj`. Em vez do comando, a linha diz:

```text
As versões deste repositório ficam em Directory.Packages.props:
troque lá a versão de Loja.Banco para 7.0.7.
```

Abra o arquivo, ache a linha `<PackageVersion Include="Loja.Banco" ... />` e troque a versão. Se o pacote é transitivo e não está no arquivo, acrescente a linha.

### "O aviso não publicou versão que corrige"

Ainda não existe versão corrigida, ou o pacote foi abandonado. Abra o aviso (o link está no título do grupo) e veja o que ele recomenda: outro pacote, uma configuração, ou esperar. Leve o caso para a Arquitetura.

### A linha não mostra "Corrige na"

O depsnitch não conseguiu consultar a versão. O motivo está na observação da etapa, no topo de `dotnet-vulnerable`:

| a observação diz | o que fazer |
|---|---|
| "a etapa sbom não rodou nesta corrida" | ponha `sbom` em `etapas` no `.depsnitch.yml`, ou rode sem `--so` |
| "Conferência no OSV: não foi feita, porque o Docker não está disponível" | abra o Docker Desktop e rode de novo |
| "Conferência no OSV: não foi feita, porque o osv-scanner não leu o SBOM" | quase sempre é rede. Rode de novo |

Sem a consulta, o achado continua lá, com o link do aviso. Abra o aviso, procure "Patched versions" e rode `dotnet add <projeto> package <pacote> --version <versão corrigida>`.

## De onde vem a versão que corrige

O `dotnet list` diz o pacote e o aviso, mas não a versão que corrige. O depsnitch já gera a lista de componentes do produto (o SBOM, na etapa `sbom`). Ele entrega essa lista ao osv-scanner, que consulta a base pública de avisos (OSV) e devolve, para cada aviso, as versões corrigidas.

O que sai da sua máquina nessa consulta: nomes e versões de pacotes públicos do NuGet. Nenhum código, nenhum nome de projeto.

Com a base de avisos guardada na máquina, nem isso sai: a conferência roda sem rede. Ver [`atualizar.md`](atualizar.md).

## O achado que diz "aviso do OSV, lido do SBOM"

As duas fontes nem sempre concordam. Quando o OSV conhece um aviso que o `dotnet list` não trouxe, o depsnitch cria um achado para ele, na mesma etapa. A linha fica assim:

```text
Loja.Mapa · em uso 12.0.1 · aviso do OSV, lido do SBOM
Corrige na 15.1.4
dotnet add <caminho do .csproj> package Loja.Mapa --version 15.1.4     [copiar]
O dotnet list não listou este aviso. O SBOM não diz qual projeto usa o pacote: ...
```

**Por que existe.** Um aviso que só uma das fontes conhece continua sendo uma falha publicada. Sem esse achado ele ficaria fora do relatório.

**O que muda para você:**

1. O comando vem com `<caminho do .csproj>`, porque o SBOM é do produto inteiro e não diz qual projeto usa o pacote.
2. Ache o projeto: `dotnet list package --include-transitive` na raiz, e procure o nome do pacote.
3. Troque `<caminho do .csproj>` pelo caminho desse projeto e rode. Se o pacote aparece em mais de um projeto, rode em cada um.
4. Daí em diante é igual: testes, commit, depsnitch de novo.

O título do grupo é o identificador do aviso, com link. A última linha do achado é o resumo do aviso, nas palavras de quem o publicou (em inglês).

Aviso que o `dotnet list` já listou não aparece duas vezes.

## O que não muda

- A conferência no OSV não muda o resultado de nenhum gate: hoje nenhum gate olha achado de dependência.
- O achado do `dotnet list` continua com o mesmo título e a mesma severidade. Ele só ganha a versão que corrige e o comando.
- Sem Docker, sem rede ou sem a etapa `sbom`, a corrida sai igual a antes: sem "Corrige na" e sem os achados do OSV. A observação da etapa diz o motivo.

## Perguntas comuns

**Rodei o comando e o achado continua.** Confira se commitou: o depsnitch analisa o que está commitado. Depois veja se o pacote aparece em outro projeto: cada linha é um projeto.

**Atualizei e apareceu outro aviso no mesmo pacote.** A versão nova tem um aviso próprio, que não atingia a antiga. Rode o comando da nova linha.

**Posso ignorar um achado?** Hoje não há lista de exceção para pacote vulnerável. Leve o caso para a Arquitetura.

**O comando mostra `<caminho do .csproj>`.** Ou o achado veio do OSV (ver "O achado que diz 'aviso do OSV, lido do SBOM'"), ou o depsnitch não achou um `.csproj` com o nome do projeto. Troque pelo caminho do seu `.csproj`.

**A contagem de achados subiu sem eu mexer em nada.** A partir desta versão do depsnitch, o aviso que só o OSV conhece também vira achado. E a base de avisos cresce todo dia: pacote que ontem estava limpo pode ter aviso hoje.

## A tabela "Por pacote"

**Para que serve.** A lista de achados da aba Dependências é por **aviso**: o mesmo pacote aparece uma vez para cada aviso, e de novo em cada arquivo de dependência. Quem vai corrigir pensa por **pacote**: "o que eu atualizo?". A aba abre com o cartão **Por pacote**, que junta.

**O que aparece.**

| parte | o que diz |
|---|---|
| os números | pacotes com aviso; avisos diferentes; pacotes com aviso crítico ou alto; quantos já vêm com a versão para atualizar |
| uma linha por pacote **numa versão** | quantos avisos diferentes ele tem, o mais grave, a versão para atualizar (quando a corrida conhece) e onde ele está |

O mais grave vem primeiro; no empate, quem tem mais avisos.

**Como ler.**

- **Avisos** conta avisos diferentes. O mesmo aviso em dois arquivos de dependência conta uma vez.
- **Duas versões do mesmo pacote são duas linhas.** A correção de cada uma pode ser outra, e elas costumam estar em lugares diferentes.
- **Atualizar para** é a maior versão que corrige entre todos os avisos do pacote: a que resolve todos de uma vez. Vale para pacote .NET e para pacote do front. Fica sem versão só quando nenhum aviso do pacote publicou correção; aí a coluna manda abrir os avisos.
- **Onde está** mostra o arquivo de dependência (ou "2 arquivos"; passe o mouse para ver quais). "direto" ou "transitivo" só aparece quando a corrida tem essa informação.
- Achado que não diz de que pacote é fica fora da tabela, e uma linha embaixo diz quantos são.

**Como usar.** Comece pela primeira linha. Atualizar um pacote costuma resolver todos os avisos dele de uma vez: num produto real, um pacote do front tinha 20 avisos. Para achar um pacote ou um aviso, use a busca do cartão.

A tabela não muda achado nem gate: é outra forma de ver a mesma lista.

## Pacote do front (npm)

**O que mudou.** O aviso de um pacote do front também traz, agora, em que versão foi corrigido. A informação já vinha na resposta do `osv-scanner`, que lê o `package-lock.json`; o depsnitch só passou a mostrá-la. Nada é consultado a mais.

**Como aparece.** Na linha do achado:

> **loja-http** · em uso **1.16.0** · pacote do npm, lido do arquivo de dependência
> Corrige na **1.16.3** · outro aviso do mesmo pacote pede a **1.20.0**: use esta

E, na tabela "Por pacote", a coluna "Atualizar para" vem preenchida.

**Por que não há comando para copiar**, como no .NET. No front, o pacote vulnerável quase sempre veio junto com outro: ele não está no seu `package.json`. Um comando pronto o transformaria em dependência direta sem ninguém ter decidido isso. O caminho é:

1. Procure o pacote no `package.json`. **Está lá?** Troque a versão para a indicada e rode a instalação.
2. **Não está?** Ele veio com outro pacote. Descubra qual (`npm ls <pacote>`) e atualize esse outro para uma versão que já traga a correção.
3. **O pacote que o traz não tem versão nova?** Dá para forçar a versão (`overrides`, no npm), mas isso pode quebrar quem depende dele. Leve o caso para a Arquitetura antes.

**Sem versão que corrige.** Quando o aviso não publicou correção, a linha diz isso e manda abrir o aviso: às vezes a saída é trocar de pacote.

**A versão indicada é a menor mudança que resolve**, olhando a linha de versão em que você está. Se ela muda o primeiro número (de 1.x para 2.x), espere mudança que quebra: leia as notas da versão antes.
