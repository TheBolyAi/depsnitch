# A arquitetura do prumo, do contexto ao código

**Para que serve.** Entender como o prumo é feito por dentro, em quatro níveis de zoom (o modelo C4): quem usa e o que está em volta (C1), as partes que o compõem (C2), o que há dentro de cada parte (C3) e os tipos do código que atravessam tudo (C4). Dois fluxos mostram a ordem em que as coisas acontecem.

**De onde vem.** De três arquivos de texto nesta pasta, escritos em [LikeC4](https://likec4.dev). As imagens abaixo são geradas deles. O modelo é a fonte; a imagem é só uma foto.

| arquivo | o que tem |
|---|---|
| [`especificacao.c4`](especificacao.c4) | os tipos de caixa, as cores e os tipos de ligação |
| [`modelo.c4`](modelo.c4) | o que existe e quem fala com quem; cada caixa aponta para o arquivo do código |
| [`visoes.c4`](visoes.c4) | as doze vistas |

## Como ver de forma navegável

As imagens servem para ler. Para navegar (clicar numa caixa e descer um nível, ver a descrição, seguir o link para o código), abra o modelo no visualizador:

```
npx likec4 start docs/c4
```

Precisa do Node (22 ou mais novo) e de internet na primeira vez, para baixar a ferramenta. Abre no navegador, em `http://localhost:5173`.

## Como ler as caixas

| cor | o que é |
|---|---|
| verde | o prumo e as partes dele |
| azul | o que o prumo grava (arquivos e pastas) |
| cinza | o que é de fora e o prumo só usa (git, SDK do .NET, ferramentas em contêiner) |
| roxo | gente |
| cinza-azulado, menor | tipo ou função do código (só no C4) |

| linha | quer dizer |
|---|---|
| cheia | chama como programa |
| tracejada | lê, ou usa |
| cheia azul, com losango | grava |
| cheia laranja | decide (gate) |
| pontilhada, com losango vazado | é feito de |

## C1 · Contexto

**Pergunta:** quem usa o prumo, e de que ele depende?

![C1](img/index.png)

O dev roda o prumo na própria máquina. O prumo lê o repositório do produto, chama o SDK do .NET e as ferramentas em contêiner, e grava tudo numa pasta da corrida. A Arquitetura define as regras no `.prumo.yml` e recebe o que sai da alçada do dev.

## C2 · Contêineres

**Pergunta:** de que partes o prumo é feito?

![C2](img/conteineres.png)

| parte | papel | onde está |
|---|---|---|
| Linha de comando | comanda a corrida | `prumo/__main__.py` |
| Núcleo | os tipos comuns e o jeito único de chamar programa de fora | `prumo/nucleo.py` |
| Etapas de análise | uma função por verificação | `prumo/ferramentas.py` |
| Extrator de estrutura | lê os binários e grava fatos (C#) | `estrutura/Prumo.Estrutura` |
| Análise de arquitetura | calcula métricas, ciclos, dívida e o que a branch mudou | `prumo/arquitetura/` |
| Gates e veredito | decide se aprova | `prumo/gates.py` |
| Envelope da corrida | grava o JSON da corrida, limpo e validado | `prumo/envelope.py` |
| Relatório | desenha o HTML só com os arquivos da corrida | `prumo/relatorio*.py` |

Três regras que o desenho mostra:

1. **A linha de comando comanda; ninguém mais chama etapa.**
2. **O envelope é a fonte.** O relatório não recebe nada em memória: lê os arquivos da pasta da corrida. Por isso pode ser refeito depois.
3. **Só o núcleo chama programa de fora.** Toda ferramenta passa por `rodar` ou `rodar_container`.

## C3 · Componentes

Uma vista por parte.

### Linha de comando

**Pergunta:** que comandos existem, e o que o `executar` aciona?

![C3 linha de comando](img/cli.png)

### Etapas de análise

**Pergunta:** que ferramenta cada etapa chama, e onde ela roda?

![C3 etapas](img/etapas.png)

O que é do .NET roda com o SDK da máquina. O resto roda em contêiner, com versão e sha256 fixos.

### Análise de arquitetura

**Pergunta:** como o binário compilado vira o `arquitetura.json`?

![C3 arquitetura](img/arquitetura.png)

O extrator (C#) só grava fatos. Toda métrica é calculada em Python, em funções puras, e comparada com o commit de onde a branch saiu.

### Gates e veredito

**Pergunta:** o que cada gate lê para decidir?

![C3 gates](img/gates.png)

### Envelope da corrida

**Pergunta:** como a corrida vira arquivo?

![C3 envelope](img/envelope.png)

Todo texto passa pelo limpador (sem autor, sem nome de máquina, sem caminho local), e o envelope só é gravado se passar no schema.

### Relatório

**Pergunta:** de onde o relatório tira o que mostra?

![C3 relatório](img/relatorio.png)

## C4 · Código

O C4 não desenha o código inteiro: desenha os tipos que atravessam o prumo, que são os que valem a pena conhecer antes de mexer.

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

O `prumo relatorio <pasta>` não roda etapa nenhuma: confere o envelope e redesenha.

## Como manter

**A regra.** Mudou um módulo, um comando, uma etapa ou um arquivo que a corrida grava? Mude o `modelo.c4` no mesmo commit.

**Passo a passo.**

1. Edite o arquivo `.c4`. A extensão do LikeC4 para o VS Code mostra o diagrama ao lado e aponta erro enquanto você digita.
2. Confira:
   ```
   npx likec4 validate docs/c4
   ```
   Tem de terminar em "Valid".
3. Gere as imagens de novo:
   ```
   npx likec4 export png -o docs/c4/img docs/c4
   ```
   Na primeira vez a ferramenta pede para instalar um navegador de apoio (`npx playwright install chromium`).
4. Faça commit dos `.c4` e das imagens juntos.

**O que este modelo não é.** Não é gerado do código, e nenhum teste confere se ele bate com o código: é mantido à mão. Se o desenho e o código discordarem, o código está certo e o desenho precisa de conserto.

**As imagens desta pasta** foram tiradas com o modelo validado pelo LikeC4 1.61.1, no tema claro.
