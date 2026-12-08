# Cobertura de teste

Para quem quer saber quanto do código do produto os testes exercitam, e onde não há teste nenhum.

## O que é

A etapa `cobertura` roda os testes do produto mais uma vez, medindo quais linhas do código foram executadas. O resultado aparece na aba **Build e testes** do relatório, num cartão próprio, e num arquivo `cobertura.xml` na pasta da corrida.

**Por que existe.** Saber que "os testes passaram" não diz quanto do código eles tocam. Um módulo pode ter todos os testes verdes e metade do código sem teste nenhum.

**O que ela não é.** Não é gate e não muda a nota de Testes. É uma medida: mostra, não barra.

## Como ligar

A etapa é opcional, porque roda os testes uma segunda vez. São dois passos.

### 1. Instale o coverlet (uma vez por máquina)

```text
dotnet tool install --global coverlet.console
```

Na imagem do depsnitch ele já vem instalado ([`imagem.md`](imagem.md)).

O `depsnitch doutor` mostra se ele está na máquina. Sem ele, a linha sai como `aviso`, não como `falta`: as outras etapas rodam normalmente.

### 2. Peça a etapa no `.depsnitch.yml`

A chave `etapas` lista o que roda. Sem ela, rodam as sete etapas de partida, e a cobertura **não** é uma delas. Para incluí-la, escreva a lista inteira:

```yaml
dotnet:
  solution: Loja.sln

etapas:
  - segredos
  - dependencias
  - dependencias-dotnet
  - sast-dotnet
  - testes
  - sbom
  - estrutura
  - cobertura
```

Faça commit do arquivo e rode como sempre. Para rodar só ela:

```text
python -m depsnitch executar --so cobertura
```

A posição na lista não importa: a cobertura é sempre a última etapa a rodar (o porquê está em "O que ela não faz").

## Como ler

No terminal:

```text
[depsnitch] cobertura... ok, 1 achados, 23s
```

No relatório, aba **Build e testes**, cartão **Cobertura de teste**:

| O que aparece | O que quer dizer |
|---|---|
| **72,7% das linhas executadas por algum teste** | de cada 100 linhas de código do produto, 73 rodaram durante os testes |
| **913 de 1.256 linhas** | os números por trás do percentual |
| **73,7% dos desvios** | de cada caminho de `if`, `switch` e `??`, quantos os testes percorreram. Um `if` com teste só para o "sim" conta metade |
| **343 linhas que nenhum teste executa** | onde um defeito passaria sem nenhum teste notar |
| tabela **por assembly** | a mesma conta para cada parte do produto. É onde aparece o módulo bem testado ao lado do módulo sem teste |
| **arquivos com mais linhas sem teste** | por onde começar, se a ideia é aumentar a cobertura |
| **Complexos e com pouco teste** | os métodos acima do limiar de complexidade que os testes não cobrem inteiros (veja abaixo). Só aparece quando a corrida também rodou a etapa `estrutura` |

**Linha executada não é linha conferida.** A cobertura diz que o teste passou por ali. Não diz que ele verificou o resultado. Use o número para achar o que **não** tem teste; não use como prova de que o que tem teste está certo.

### Complexos e com pouco teste

É o cruzamento que mais diz onde mexer dá medo: o método difícil de entender **e** sem teste. A lista usa o **CRAP** (Savoia e Evans, 2007):

```text
CRAP = complexidade² × (1 − cobertura)³ + complexidade
```

| Método | Complexidade | Cobertura | CRAP |
|---|---|---|---|
| bem coberto | 18 | 100% | 18 (não aparece na lista) |
| metade coberto | 22 | 65% | 42 |
| sem teste nenhum | 18 | 0% | 342 |

Acima de **30**, o corte do artigo original, o número sai em vermelho: mudar esse método é arriscado. Para baixar, escreva teste para ele (a cobertura pesa ao cubo) ou divida-o (a complexidade pesa ao quadrado).

Como a lista é montada:

1. Entram os métodos que a aba Arquitetura já marca como acima do limiar de complexidade (de fonte ou do binário). Método só grande, sem ser complexo, fica de fora.
2. A cobertura de cada um é a das linhas dele, casadas pelo arquivo e pela primeira linha, que o extrator e o coverlet leem do mesmo lugar.
3. Método de um assembly que nenhum teste carregou entra com 0% e a nota "nenhum teste carrega este assembly".
4. Método coberto inteiro não entra: o problema dele é só a complexidade, e isso a aba Arquitetura mostra.

### Um exemplo

Um produto com três assemblies:

| Assembly | Linhas |
|---|---|
| `Loja.Dominio` | 94,7% |
| `Loja.Aplicacao` | 91,2% |
| `Loja.Infra` | 50,4% |

A leitura: as regras de negócio estão bem cobertas; metade do código que fala com banco e serviços de fora não tem teste. É onde um erro de integração passaria.

## Os arquivos

| Arquivo | O que tem |
|---|---|
| `cobertura.xml` | a cobertura linha a linha, no formato Cobertura, que as esteiras e os editores leem. Só tem caminho relativo ao repositório |
| `envelope.json`, campo `testes.coberturaCodigo` | os totais de linhas e de desvios, o total por assembly e o nome e o SHA-256 do `cobertura.xml` |

Com mais de um projeto de teste, o `cobertura.xml` junta todos: uma linha executada por qualquer um deles conta como coberta.

## O que fazer quando...

| O que apareceu | O que é | O que fazer |
|---|---|---|
| `cobertura... indisponivel` | o coverlet não está instalado | `dotnet tool install --global coverlet.console` |
| `cobertura... pulada` | o repositório não tem projeto de teste, ou não tem `dotnet.solution` | nada: não há o que medir |
| `cobertura... falhou`, "sem prova de leitura" | nenhum projeto de teste gravou a cobertura | o motivo vem depois dos dois-pontos, por projeto. A saída do coverlet está em `brutos/`, na pasta da corrida |
| aviso amarelo no cartão: "N teste(s) falharam nesta corrida" | os testes falharam enquanto a cobertura era medida | corrija os testes e rode de novo. Com teste falhando, a cobertura sai menor do que é |
| achado `cobertura-nao-medida` | um dos projetos de teste não foi medido | o título diz por quê. A cobertura da corrida não inclui o que só ele exercita |
| um assembly com 0% | nenhum teste carrega esse assembly, ou os testes dele falharam nesta corrida | confira se os testes desse assembly passaram. Se passaram e mesmo assim deu 0%, ele não tem teste |
| um assembly de apoio aos testes aparece na tabela | o coverlet mede todo assembly do repositório que os testes carregam, menos o próprio projeto de teste | é esperado. Ele pesa pouco no total |

Número que não bate com o da sua máquina, ou dúvida que não está aqui: leve para a Arquitetura.

## O que ela não faz

1. **Não barra nada.** Não há gate de cobertura mínima, nem de cobertura do que a branch mudou. Os dois estão previstos.
2. **Não entra na nota de Testes** do painel.
3. **Não mede front-end**, nem teste que não é do .NET.
4. **Não reaproveita a corrida dos testes.** Os testes rodam duas vezes: uma na etapa `testes`, de onde sai o gate G1, e outra aqui. Foi de propósito: para medir, o coverlet troca os binários do produto por versões com contadores, e o resultado do G1 não pode depender disso. Pelo mesmo motivo a cobertura é sempre a última etapa: a de arquitetura lê esses binários e já terminou quando ela começa.
5. **Não conta código que nenhum teste carrega.** Um assembly que nenhum projeto de teste referencia não aparece na tabela, em vez de aparecer com 0%.

## Como foi conferido

Em 06/12/2026, rodando de verdade em três lugares: o repositório de teste do próprio depsnitch (executor antigo de testes) e dois módulos de um produto real (executor novo, um deles com dois projetos de teste). Num deles o percentual foi conferido contra o que o coverlet mostra quando roda sozinho: o mesmo número.

Também rodou dentro da imagem do depsnitch, no Linux, contra o repositório de teste.

Não foi conferido: produto com mais de um alvo de framework.
