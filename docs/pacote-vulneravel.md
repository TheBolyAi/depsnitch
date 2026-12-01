# Pacote vulnerável: como corrigir

Para quem viu, no relatório do prumo, um achado na aba **Dependências** e quer resolver.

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
4. Commite e rode o prumo de novo. O achado some.

Se o mesmo pacote aparece em vários projetos, rode o comando de cada linha.

## Casos que mudam o passo a passo

### "Corrige na" mostra uma versão maior (de `12` para `15`)

O aviso só foi corrigido numa versão maior. Versão maior pode mudar o jeito de usar o pacote. Leia as notas de versão do pacote antes, e conte com ajuste no código.

O prumo sempre escolhe a **menor** mudança possível. Exemplo: um aviso corrigido na `7.0.7` e na `8.0.3`. Quem usa a `7.0.4` recebe `7.0.7`, não `8.0.3`.

### "outro aviso do mesmo pacote pede a ..."

O pacote tem mais de um aviso, e cada um corrige numa versão. O comando já usa a maior: um comando só resolve todos.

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

O prumo não conseguiu consultar a versão. O motivo está na observação da etapa, no topo de `dotnet-vulnerable`:

| a observação diz | o que fazer |
|---|---|
| "a etapa sbom não rodou nesta corrida" | ponha `sbom` em `etapas` no `.prumo.yml`, ou rode sem `--so` |
| "o Docker não está disponível" | abra o Docker Desktop e rode de novo |
| "o osv-scanner não leu o SBOM" | quase sempre é rede. Rode de novo |

Sem a consulta, o achado continua lá, com o link do aviso. Abra o aviso, procure "Patched versions" e rode `dotnet add <projeto> package <pacote> --version <versão corrigida>`.

## De onde vem a versão que corrige

O `dotnet list` diz o pacote e o aviso, mas não a versão que corrige. O prumo já gera a lista de componentes do produto (o SBOM, na etapa `sbom`). Ele entrega essa lista ao osv-scanner, que consulta a base pública de avisos (OSV) e devolve, para cada aviso, as versões corrigidas.

O que sai da sua máquina nessa consulta: nomes e versões de pacotes públicos do NuGet. Nenhum código, nenhum nome de projeto.

## "O OSV tem N aviso(s) que o dotnet list não listou"

As duas fontes nem sempre concordam. Quando o OSV conhece um aviso que o `dotnet list` não trouxe, o prumo **não** cria achado: ele lista o pacote, a versão e o aviso na observação da etapa.

Vale olhar: abra `https://github.com/advisories/<identificador>` e veja se o seu uso é afetado.

## O que não muda

- A versão que corrige é uma informação a mais. Ela não cria achado, não muda severidade e não muda o resultado de nenhum gate.
- Sem Docker, sem rede ou sem a etapa `sbom`, a corrida sai igual a antes: só não tem "Corrige na".

## Perguntas comuns

**Rodei o comando e o achado continua.** Confira se commitou: o prumo analisa o que está commitado. Depois veja se o pacote aparece em outro projeto: cada linha é um projeto.

**Atualizei e apareceu outro aviso no mesmo pacote.** A versão nova tem um aviso próprio, que não atingia a antiga. Rode o comando da nova linha.

**Posso ignorar um achado?** Hoje não há lista de exceção para pacote vulnerável. Leve o caso para a Arquitetura.

**O comando mostra `<caminho do .csproj>`.** O prumo não achou um `.csproj` com o nome do projeto. Troque pelo caminho do seu `.csproj`.
