# Aba Código: como ler sem se afogar

**Para que serve.** A aba Código junta o que os analisadores acharam no código: os do .NET (regras `CA...`) e, no front, o Opengrep ([`sast.md`](sast.md)). Num produto de verdade isso passa de dez mil linhas, e quase tudo é regra de estilo. Esta página mostra como chegar no que importa.

## O cartão do topo

A aba abre com **O que há nesta aba**:

| número | o que é |
|---|---|
| achados de análise de código | o total da aba |
| **de segurança**, em N regras | o que aponta risco de ataque: injeção de SQL, de comando, de caminho de arquivo, criptografia fraca |
| de qualidade e estilo | o resto: nomes, `ConfigureAwait`, `Dispose`, desempenho |
| em código de teste | o que está na pasta de um projeto de teste desta corrida |

Quando poucas regras concentram o volume, uma linha diz quais são e quanto somam. É comum quatro regras de estilo darem mais de 70% do total.

## O que conta como segurança

| ferramenta | regra de segurança é |
|---|---|
| analisadores do .NET | as famílias que a Microsoft publica como "Security": `CA2100`, `CA3xxx` e `CA5xxx` |
| Opengrep (e o semgrep, em corrida antiga) | a regra que traz `security` no próprio identificador. Todas as regras do depsnitch trazem |

O que não cai em nenhuma das duas fica em qualidade e estilo. Errar para esse lado só deixa o achado na lista maior; ele não some.

O grupo de segurança ganha o selo **segurança** ao lado do identificador.

## O que conta como código de teste

O arquivo que está dentro da pasta de um projeto de teste **que a etapa de testes desta corrida rodou**. Não é adivinhação pelo nome da pasta. Por isso:

- corrida sem a etapa de testes não tem como dizer o que é teste, e o cartão avisa;
- projeto de teste que não está no `.depsnitch.yml` não conta como teste.

Cada grupo diz quantas das ocorrências estão em código de teste ("734 ocorrências em 173 arquivos · 561 em código de teste").

## Os dois botões

| botão | o que faz |
|---|---|
| **só segurança** | esconde os grupos de qualidade e estilo |
| **esconder código de teste** | esconde as ocorrências em código de teste e os grupos que só têm ocorrência em teste. Só aparece quando a corrida rodou testes |

Eles somam com a busca e com os botões de severidade. Clique de novo para desligar. Nada é apagado: é só o que a tela mostra.

Regra de segurança em código de teste costuma ser falso alarme (um `Random` num teste não é risco). Mesmo assim ela aparece, marcada; quem decide é você.

## Grupo com muita ocorrência

Um grupo mostra as **30 primeiras** ocorrências. Havendo mais, aparece o botão **mostrar as outras N ocorrências**, que as põe na tabela.

- A busca da aba enxerga todos os arquivos do grupo, mesmo os que ainda não foram abertos.
- Sem JavaScript o botão não aparece, e uma linha diz onde está o restante: no `envelope.json` da corrida, que tem todos os achados.
- Isso existe para o relatório abrir rápido. Num produto com 15 mil achados, o arquivo caiu de 5,2 MB para 2,7 MB.

## Como usar, na ordem

1. Olhe o cartão do topo: quantos são de segurança?
2. Marque **só segurança** e trate esses primeiro. Dúvida se é falso positivo volta para a Arquitetura; não suprima por conta própria.
3. Desmarque, marque **esconder código de teste** e olhe o que sobra por severidade.
4. Regra de estilo com milhares de ocorrências não se corrige à mão: ou o time adota a regra e corrige com a ferramenta do editor, ou desliga a regra no `.editorconfig`, com o motivo escrito. Essa decisão é do time com a Arquitetura.

## Para quem mantém o depsnitch

`depsnitch/relatorio.py`: `resumo_do_codigo`, `pastas_de_teste`, `_grupo_html` (o limite `A_VISTA` e a compactação) e `_barra_de_ferramentas`. A regra do que é segurança está em `depsnitch/ajuda.py` (`de_seguranca`). Testes em `testes/test_relatorio_codigo.py`. Decisão: ADR-0049.
