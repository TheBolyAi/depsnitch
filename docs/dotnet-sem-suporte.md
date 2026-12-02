# Projeto em versão do .NET sem suporte

Para quem viu, na aba **Dependências** do relatório, um achado como este:

```text
Loja.Api: .NET 7 sem suporte desde 14/05/2024
```

## O que é

O projeto foi feito para uma versão do .NET que a Microsoft parou de manter. A data é o dia em que o suporte acabou.

**Por que importa.** Versão sem suporte não recebe mais correção de segurança. Uma falha descoberta hoje no .NET 7 é corrigida no .NET 10, e no .NET 7 fica aberta para sempre. Não é um pacote que se troca: é a base em que o produto inteiro roda.

## Como ler o achado

| parte | o que diz |
|---|---|
| `Loja.Api` | o projeto (o nome do `.csproj`). O caminho do arquivo está na coluna "onde" |
| `.NET 7` | a versão que o projeto declara em `<TargetFramework>` |
| `sem suporte desde 14/05/2024` | o dia em que a Microsoft encerrou o suporte |
| no detalhe | as versões que têm suporte hoje, com a data em que cada uma acaba |

Cada projeto em versão sem suporte é uma linha. Um projeto que declara duas versões (`net6.0;net10.0`) recebe o aviso só da que saiu de suporte.

## Como corrigir

1. Escolha a versão de destino: a mais nova que o achado lista como "com suporte". Prefira a de suporte longo (as de número par).
2. No `.csproj`, troque a versão:

   ```xml
   <TargetFramework>net10.0</TargetFramework>
   ```

3. Atualize os pacotes da Microsoft que acompanham a versão (`Microsoft.AspNetCore.*`, `Microsoft.EntityFrameworkCore.*`, `Microsoft.Extensions.*`) para a mesma versão maior.
4. Se o produto tem `Dockerfile`, troque a imagem base (`mcr.microsoft.com/dotnet/aspnet:10.0`, `sdk:10.0`).
5. Rode `dotnet build` e `dotnet test`. Conte com ajuste: a Microsoft publica, para cada versão, a lista do que mudou de comportamento ("breaking changes").
6. Commite e rode o depsnitch de novo. O achado some.

Faça em todos os projetos da solution de uma vez: projeto em versão nova não consegue ser usado por projeto em versão velha.

**Não dá para subir agora?** É uma decisão de produto, com prazo e risco. Leve para a Arquitetura: o achado continua no relatório até a troca.

## O que o aviso não faz

- **Não reprova a corrida.** Nenhum gate olha este achado.
- **Não avisa antes.** Só aparece depois que o suporte acabou. A data de cada versão está na página da Microsoft: <https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core>.
- **Não cobre .NET Framework nem `netstandard`.** `net48` e `netstandard2.0` têm outra política de suporte. O depsnitch só analisa .NET 6 ou mais novo.

## De onde vêm as datas

De uma tabela dentro do depsnitch, copiada da página de suporte da Microsoft. A corrida não consulta a internet para isso: o aviso é o mesmo em qualquer máquina.

O preço é manter a tabela. Quando a Microsoft lança uma versão ou muda uma data, alguém atualiza `depsnitch/suporte_dotnet.py` (a tabela e a data em que foi conferida).

## Quando a etapa diz que faltou algo

A observação da etapa `dependencias-dotnet` avisa em dois casos:

| a observação diz | o que significa | o que fazer |
|---|---|---|
| "Versão do .NET: não deu para ler em N projeto(s)" | o `.csproj` não declara a versão de um jeito que o depsnitch leia sem rodar o build (uma variável definida fora do repositório, por exemplo) | confira a versão desses projetos à mão |
| "Versão do .NET que a tabela do depsnitch não conhece" | o projeto usa uma versão mais nova que a tabela | atualize o depsnitch, ou avise a Arquitetura |

O depsnitch lê o que está escrito no `.csproj` e nos `Directory.Build.props` do repositório. Ele não adivinha: o que não consegue ler, ele diz.

## Perguntas comuns

**O achado apareceu sem eu mudar nada.** O suporte da versão acabou. Em 10/11/2026 acabou o do .NET 8 e o do .NET 9.

**O projeto de teste também aparece.** Sim: ele roda na mesma versão e sobe junto.

**A etapa não rodou e o aviso sumiu.** O aviso faz parte da etapa `dependencias-dotnet`. Sem ela (fora de `etapas`, ou `--so` com outra etapa), não há conferência.
