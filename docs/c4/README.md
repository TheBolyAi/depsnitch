# A arquitetura do depsnitch, do contexto ao código

**Para que serve.** Entender como o depsnitch é feito por dentro, em quatro níveis de zoom (o modelo C4): quem usa e o que está em volta (C1), as partes que o compõem (C2), o que há dentro de cada parte (C3) e os tipos do código que atravessam tudo (C4). Um mapa da rede e dois fluxos mostram o caminho de uma corrida.

**De onde vem.** De três arquivos de texto nesta pasta, escritos em [LikeC4](https://likec4.dev). As imagens e a página navegável são geradas deles. O modelo é a fonte; a imagem é só uma foto.

| arquivo | o que tem |
|---|---|
| [`especificacao.c4`](especificacao.c4) | os tipos de caixa, as cores e as linhas |
| [`modelo.c4`](modelo.c4) | o que existe e quem fala com quem; cada caixa aponta para o arquivo do código |
| [`visoes.c4`](visoes.c4) | as vinte e uma vistas |

## Como ler: é um mapa de metrô

O desenho segue a lógica de um mapa de metrô. Dá para seguir uma cor de ponta a ponta sem ler rótulo nenhum.

**As linhas.** Cada tipo de ligação é uma linha, com cor própria:

| linha | cor | quer dizer |
|---|---|---|
| comando | verde | quem aciona quem, dentro do depsnitch |
| ferramenta de fora | índigo | o depsnitch chama um programa de terceiros (git, SDK do .NET, ferramenta em contêiner) |
| gravação | laranja, com losango na ponta | o que vira arquivo |
| leitura | azul, tracejada | quem lê o quê |
| decisão | vermelha | os gates decidindo o veredito |
| gente | roxa | quem usa o quê |
| "é feito de" | cinza, pontilhada | um tipo do código que contém outro (só no C4) |

Quando duas caixas têm ligações de linhas diferentes entre si, a vista mostra uma linha só, cinza: o detalhe está um nível abaixo.

**As caixas.**

| caixa | cor | o que é |
|---|---|---|
| estação | verde | uma parte do depsnitch (contêiner) |
| parada | verde, menor | um componente dentro de uma parte |
| **baldeação** | **azul-noite, maior** | onde três ou mais linhas se cruzam. São seis: `executar`, a etapa de estrutura, `montar` (o envelope), o leitor do envelope, o núcleo e a pasta da corrida |
| estação de fora | cinza | o que o depsnitch só usa: repositório, SDK do .NET, motor de contêiner, base de avisos, registro de imagens e o workflow que publica a imagem |
| arquivo | azul, com a base ondulada | o que a corrida grava |
| pátio | azul, cilindro | onde as coisas ficam guardadas |
| gente | roxo | quem usa |

As baldeações são o que vale conhecer primeiro: mexer numa delas afeta mais de uma linha.

**As regras do desenho**, para nenhuma vista ficar amontoada nem solta:

1. No máximo umas 15 caixas por vista. Passou disso, a vista é dividida (por isso há duas de etapas e duas do relatório).
2. Trilho em ângulo reto e o mesmo espaçamento em todas.
3. Cada vista responde uma pergunta e só mostra as linhas dela. O que é de outra pergunta fica na vista dela.

## Como abrir a versão navegável

As imagens servem para ler. Na versão navegável dá para clicar numa caixa e descer um nível, ver a descrição, abrir o arquivo do código e ligar a legenda.

**Sem instalar nada no editor**, gere a página (um arquivo só, que abre direto do disco):

```
npx likec4 build --output-single-file --base "./" -o docs/c4/site docs/c4
```

Depois abra `docs/c4/site/index.html` no navegador. A pasta `site/` não vai para o repositório: é gerada.

**Com atualização ao vivo**, enquanto edita:

```
npx likec4 start docs/c4
```

Os dois precisam do Node (22 ou mais novo) e de internet na primeira vez, para baixar a ferramenta.

## Mapa da rede

**Pergunta:** qual é o caminho de uma corrida, numa página?

![Mapa da rede](img/rede.png)

O dev aciona o `executar`, que é a baldeação central. Dele sai a linha verde para cada parte. As linhas laranja descem até os arquivos da corrida; as índigo saem para as ferramentas de fora; a azul tracejada é o relatório lendo de volta o que foi gravado.

## C1 · Contexto

**Pergunta:** quem usa o depsnitch, e de que ele depende?

![C1](img/index.png)

## C2 · Contêineres

**Pergunta:** de que partes o depsnitch é feito, e como elas se falam?

![C2 estações](img/conteineres.png)

| parte | papel | onde está |
|---|---|---|
| Linha de comando | comanda a corrida | `depsnitch/__main__.py` |
| Núcleo | os tipos comuns e o jeito único de chamar programa de fora | `depsnitch/nucleo.py` |
| Etapas de análise | uma função por verificação | `depsnitch/ferramentas.py` |
| Extrator de estrutura | lê os binários e grava fatos (C#) | `estrutura/Depsnitch.Estrutura` |
| Análise de arquitetura | calcula métricas, ciclos, dívida e o que a branch mudou | `depsnitch/arquitetura/` |
| Gates e veredito | decide se aprova | `depsnitch/gates.py` |
| Envelope da corrida | grava o JSON da corrida, limpo e validado | `depsnitch/envelope.py` |
| Relatório | desenha o HTML só com os arquivos da corrida | `depsnitch/relatorio*.py` |

Três regras que o desenho mostra:

1. **A linha de comando comanda; ninguém mais chama etapa.** Toda linha verde sai dela.
2. **O envelope é a fonte.** O relatório não recebe nada em memória: lê os arquivos da pasta da corrida. Por isso pode ser refeito depois.
3. **Só o núcleo chama programa de fora.** Ele aparece sem linha nesta vista porque todas as partes o usam; a ligação está no C4.

**Pergunta:** o que cada parte usa de fora?

![C2 vizinhança](img/vizinhanca.png)

## C3 · Componentes

### Linha de comando

**Pergunta:** que comandos existem, e o que o `executar` aciona?

![C3 linha de comando](img/cli.png)

### Etapas que não são do .NET

**Pergunta:** que ferramenta cada etapa chama, e de onde vem a versão que corrige um pacote? O gitleaks e o osv-scanner rodam em contêiner; o Opengrep, da análise do front, roda direto na máquina ([`../sast.md`](../sast.md)).

![C3 etapas que não são do .NET](img/etapasEmConteiner.png)

### Etapas que rodam com o SDK do .NET

**Pergunta:** o que roda com o SDK da máquina?

![C3 etapas com o SDK](img/etapasComSdk.png)

### Análise de arquitetura

**Pergunta:** como os fatos do extrator viram o `arquitetura.json`?

![C3 arquitetura](img/arquitetura.png)

### Extrator de estrutura

**Pergunta:** o que a parte em C# faz?

![C3 extrator](img/extrator.png)

O extrator só grava fatos. Toda métrica é calculada em Python, em funções puras.

### Gates e veredito

**Pergunta:** o que cada gate lê para decidir?

![C3 gates](img/gates.png)

### Envelope da corrida

**Pergunta:** como a corrida vira arquivo?

![C3 envelope](img/envelope.png)

Todo texto passa pelo limpador (sem autor, sem nome de máquina, sem caminho local), e o envelope só é gravado se passar no schema.

### Relatório

**Pergunta:** de onde o relatório tira o que mostra?

![C3 relatório: de onde lê](img/relatorio.png)

**Pergunta:** que telas a página monta?

![C3 relatório: as telas](img/telasDoRelatorio.png)

## C4 · Código

O C4 não desenha o código inteiro: desenha os tipos que atravessam o depsnitch, que são os que valem a pena conhecer antes de mexer.

### Os tipos do núcleo

**Pergunta:** o que uma etapa devolve?

![C4 núcleo](img/codigoDoNucleo.png)

Toda etapa devolve um `Resultado`. Todo `Resultado` tem um `Estado`, os `Achado`s e um `Alcance`, que é a prova do que a etapa leu. "ok" sem prova de leitura não existe.

### Do Resultado ao Veredito

**Pergunta:** como os resultados viram decisão?

![C4 gates](img/codigoDosGates.png)

## Fluxos

### Uma corrida, do comando ao relatório

![Fluxo da corrida](img/corrida.png)

### Refazer o relatório de uma corrida guardada

![Fluxo do relatório refeito](img/relatorioRefeito.png)

O `depsnitch relatorio <pasta>` não roda etapa nenhuma: confere o envelope e redesenha.

### Uma corrida dentro da imagem

![Fluxo da corrida na imagem](img/corridaNaImagem.png)

O mesmo caminho, para quem usa a imagem ([`../imagem.md`](../imagem.md)). Quem sobe o contêiner é o motor da máquina; lá dentro não há outro contêiner. O núcleo pergunta "estou na imagem?" e, se sim, chama o gitleaks e o osv-scanner como programas. O Opengrep já é programa nos dois jeitos.

## Distribuição e implantação

Estas três vistas respondem "onde isso roda?" e "como chega até mim?". As anteriores respondem "como é feito".

### Como a imagem chega a quem usa

![Distribuição](img/distribuicao.png)

A receita (`imagem/Dockerfile`) fica no repositório. O workflow de publicação só roda quando alguém pede: constrói, confere que a imagem sobe e publica no registro, privada.

### Direto na máquina

![Implantação direta](img/implantacaoDireta.png)

`python -m depsnitch`: o Python e o SDK são os da máquina, o gitleaks e o osv-scanner sobem cada um no contêiner dele, e o Opengrep roda do cache, baixado e conferido na primeira vez.

### Dentro da imagem

![Implantação na imagem](img/implantacaoNaImagem.png)

Um contêiner só, que some no fim. Da máquina entram o repositório (só para leitura) e a pasta de saída; os volumes de apoio são opcionais.

## Como manter

**A regra.** Mudou um módulo, um comando, uma etapa ou um arquivo que a corrida grava? Mude o `modelo.c4` no mesmo commit.

**Ao acrescentar uma ligação**, escolha a linha: `-[comanda]->`, `-[chama]->`, `-[grava]->`, `-[le]->`, `-[decide]->`, `-[gente]->` ou `-[tem]->`. Ligação sem linha sai cinza e quebra a leitura do mapa.

**Ao acrescentar uma caixa**, veja se ela vira baldeação (três ou mais linhas chegando ou saindo). Se virar, ponha a marca `#baldeacao` e o estilo das outras.

**Passo a passo.**

1. Edite o arquivo `.c4`.
2. Confira:
   ```
   npx likec4 validate docs/c4
   ```
   Tem de terminar em "Valid".
3. Gere a página navegável (o comando da seção "Como abrir") e olhe as vistas que mudou. Vista com mais de 15 caixas pede divisão.
4. Gere as imagens de novo:
   ```
   npx likec4 export png -o docs/c4/img docs/c4
   ```
   Na primeira vez a ferramenta pede para instalar um navegador de apoio (`npx playwright install chromium`).
5. Faça commit dos `.c4` e das imagens juntos.

**O que este modelo não é.** Não é gerado do código, e nenhum teste confere se ele bate com o código: é mantido à mão. Se o desenho e o código discordarem, o código está certo e o desenho precisa de conserto.

**As imagens desta pasta** foram tiradas com o modelo validado pelo LikeC4 1.61.1, no tema claro, em 03/12/2026.
