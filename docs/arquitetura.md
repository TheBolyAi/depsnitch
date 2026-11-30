# Análise de arquitetura (etapa `estrutura`)

A etapa `estrutura` lê o produto **já compilado** e responde três perguntas: quem depende de quem, onde há ciclo e quais partes estão amarradas demais. Ela é de aviso: não entra em nenhum gate.

Vale só para .NET 6 ou mais novo.

## Como ligar

1. No perfil do produto, acrescente `estrutura` ao fim da lista de etapas:

   ```yaml
   etapas:
     - segredos
     - testes
     - estrutura
   ```

2. Rode normalmente, ou só esta etapa:

   ```powershell
   .venv\Scripts\python -m prumo executar --perfil <produto> --so estrutura
   ```

3. Confira no terminal: `estrutura... ok`. Na primeira vez numa máquina demora mais, porque o prumo compila o extrator (precisa do NuGet uma vez).

## O que sai

Na pasta da corrida, `relatorios\<produto>-<data>-<hora>\`:

| arquivo | o que é |
|---|---|
| `estrutura.json` | os fatos lidos do binário: tipos, membros e quem usa quem |
| `arquitetura.json` | as métricas por assembly, namespace e tipo, as dependências entre eles e os ciclos |

No relatório HTML, a aba **Arquitetura** mostra, nesta ordem:

1. **Equilíbrio dos pacotes:** um ponto por assembly e por namespace, com a instabilidade na horizontal e a abstração na vertical. Os pontos em vermelho estão na zona da dor. Passe o mouse para ver os números; a tabela logo abaixo traz todos.
2. **Matriz de dependência entre namespaces:** cada linha usa as colunas marcadas. Num código em camadas tudo fica abaixo da diagonal; célula vermelha com `↺` é dependência para trás, parte de um ciclo.
3. **Grafo de dependência:** quem usa à esquerda, quem é usado à direita. Entre assemblies sempre; entre namespaces só até 30, porque acima disso vira um novelo e a matriz mostra o mesmo.
4. **Ciclos** e três listas de **tipos que merecem olhar**: os mais usados, os que mais dependem de outros e os que juntam coisas que não conversam.
5. **Camadas:** as que o repositório declarou no `.prumo.yml`, com o tamanho de cada uma e quem usa quem, e as **dependências proibidas**: cada regra, cumprida ou quebrada, com as ligações que a quebram. Sem declaração, uma linha dizendo como declarar. Guia: [`camadas.md`](camadas.md).
6. **Tipos acima do limiar:** os que passam de algum limiar de herança, dependências ou coesão, com o número que passou em destaque.
7. **Métodos que merecem olhar:** os que passam de algum limiar de complexidade, tamanho ou número de parâmetros, com o número que passou em destaque.

Os desenhos são SVG dentro do próprio arquivo: abrem sem internet e acompanham o tema claro ou escuro.

## Como ler os números

### Por assembly e por namespace

| campo | o que é | como ler |
|---|---|---|
| `ca` | quantos tipos **de fora** dependem de tipos daqui | alto: muita gente quebra se isto mudar |
| `ce` | quantos tipos de fora este pacote usa, contando a biblioteca do .NET e os pacotes NuGet | |
| `ceNoProduto` | o mesmo, contando só os tipos do próprio produto | alto: este pacote quebra quando os outros mudam |
| `instabilidadeNoProduto` | `ceNoProduto / (ca + ceNoProduto)` | 0 é estável (difícil de mudar), 1 é instável (fácil de mudar) |
| `abstracao` | interfaces e classes abstratas, sobre o total de tipos | 0 é todo concreto, 1 é todo abstrato |
| `distanciaNoProduto` | o quanto o pacote foge do equilíbrio entre os dois acima | acima de 0,7 merece olhar |
| `zonaNoProduto` | `equilibrio`, `dor` ou `inutilidade` | ver abaixo |
| `coesaoRelacional` | relações entre os tipos do próprio pacote, mais 1, sobre o número de tipos | bom entre 1,5 e 4,0 |
| `nivel` | em que camada o pacote está | vazio (`null`) quer dizer que ele está num ciclo ou depende de um |
| `usa`, `usadoPor` | os pacotes do produto de que ele depende, e os que dependem dele | |

**As duas zonas ruins:**

- **dor:** concreto e com muita gente dependendo. Qualquer mudança ali atinge o resto. O remédio costuma ser extrair interfaces para os tipos mais usados.
- **inutilidade:** abstrato e sem ninguém usando. Costuma ser abstração criada antes da hora.

Há também `instabilidade`, `distancia` e `zona` sem o sufixo. São os mesmos cálculos com a definição do NDepend, que conta a biblioteca do .NET no `ce`. Como todo código usa dezenas de tipos dela, esses saem perto de 1 em quase tudo. Use os com sufixo `NoProduto` para decidir, e os sem sufixo para comparar com um relatório do NDepend.

### Por tipo

| campo | o que é | como ler |
|---|---|---|
| `ca` | quantos tipos do produto usam este | alto: é um tipo central; teste e revisão rendem mais aqui |
| `ce` | quantos tipos este usa | acima de 50: depende de coisas demais |
| `gruposDeCoesao` | em quantos grupos os métodos se dividem, sem campo nem chamada em comum entre os grupos | 1 é o normal; 2 ou mais: a classe junta coisas que não conversam e pode ser dividida nesses grupos |
| `lcom`, `lcomHs` | falta de coesão, nas duas fórmulas clássicas | `lcom` acima de 0,8 em classe com mais de 10 campos e 10 métodos. Vazio (`null`): a classe não tem campo declarado, e a conta não se aplica |
| `metodosNaCoesao`, `camposNaCoesao` | os métodos e os campos que entram no `lcom` | não contam `get`/`set` de propriedade nem o campo de propriedade automática, como no NDepend. Uma classe só de propriedades fica com 0 campos aqui |
| `maiorComplexidadeDeFonte` | a complexidade do método mais complicado, contada no fonte | acima de 15 é difícil de entender; acima de 30, dividir. É o número para decidir onde mexer |
| `maiorComplexidadeIl` | a complexidade do método mais complicado, medida no binário | acima de 20 é difícil de manter; acima de 40, dividir. Sobe com `?.` e com `foreach`, que o fonte conta de outro jeito |
| `pontosDeSequencia` | linhas lógicas de código do tipo: as instruções que o depurador enxerga. Chave (`{`, `}`), declaração e comentário não contam, como no NDepend | um `{ return x; }` vale 1 |
| `nivel` | camada | vazio: o tipo está num ciclo ou depende de um |
| `profundidadeDeHeranca` | quantas classes base o tipo tem, contando `object` | 1 é quem só herda de `object`; 6 ou mais é herança funda demais. Vazio em interface, enum e delegate, e quando a classe base não foi achada em disco |
| `rank` | importância pelo grafo: sobe quando muitos dependem dele, ou quando tipos importantes dependem | média 1; os maiores são onde um defeito se espalha mais |
| `acima` | em quais limiares de tipo ele passa | lista vazia: não passa de nenhum. Ver a tabela abaixo |
| `camada` | a camada do tipo, pelas camadas declaradas no `.prumo.yml` | vazio (`null`): nenhuma camada pega o tipo, ou o repositório não declarou camadas. Ver [`camadas.md`](camadas.md) |

**Quando um tipo entra em `acima`.** São quatro limiares, cada um lido como o NDepend escreve:

| nome em `acima` | campo comparado | passa quando | limiar de partida |
|---|---|---|---|
| `profundidadeDeHeranca` | `profundidadeDeHeranca` | é **igual ou maior** que o limiar | 6 |
| `dependenciasDoTipo` | `ce` | é maior que o limiar | 50 |
| `lcom` | `lcom` | é maior que o limiar, **e** o tipo tem mais de 10 campos e mais de 10 métodos | 0,8 |
| `lcomHs` | `lcomHs` | é maior que o limiar, com a mesma condição de tamanho | 1 |

- A profundidade de herança é o único em que o próprio número do limiar já passa.
- Os campos e os métodos da condição de tamanho são `camposNaCoesao` e `metodosNaCoesao`, os mesmos que entram na conta. Os dois 10 são fixos.
- Tipo gerado por ferramenta também recebe `acima`, mas não aparece no relatório nem conta em `resumo.tiposAcimaDoLimiar`.

### Por método

O campo `metodos` do `arquitetura.json` lista só os métodos que passam de algum limiar. Os números de todos os métodos estão no `estrutura.json`.

Os limiares abaixo são os de partida. Para usar outros, veja "Trocar os limiares", mais abaixo.

| campo | o que é | limiar |
|---|---|---|
| `complexidadeDeFonte` | 1 + o número de desvios escritos no método | acima de 15 |
| `complexidadeIl` | 1 + os destinos de desvio no binário | acima de 20 |
| `linhasLogicas` | instruções que o depurador enxerga, sem chaves | acima de 20 |
| `parametros` | parâmetros do método | acima de 5 |
| `acima` | em quais dos quatro o método passou | |
| `gerado` | o método é de um tipo gerado por ferramenta | esses não aparecem no relatório |

**O que conta na complexidade de fonte.** É a lista do NDepend: `if`, `while`, `for`, `foreach`, `case`, `default`, `continue`, `goto`, `&&`, `||`, `catch`, `?:`, `??` e os padrões `and` e `or`. Cada um soma 1.

**O que não conta**, mesmo sendo desvio: `else`, `do`, `switch`, `try`, `finally`, o operador `?.` e os braços de uma expressão `switch`. Seguir a lista é o que torna o número comparável com o do NDepend.

Lambda e função local contam no método que os contém.

**Vazio (`null`)** quer dizer "não registrada", nunca zero: construtor que a classe não declara, método sem corpo, membro que o compilador escreveu, código que não é C#, ou build sem PDB.

### Trocar os limiares

Os limiares de partida são os do NDepend. O repositório do produto pode trocar os nove no `.prumo.yml`:

```yaml
arquitetura:
  limiares:
    # por método
    complexidade_de_fonte: 10    # padrão 15
    complexidade_il: 20          # padrão 20
    linhas_logicas: 30           # padrão 20
    parametros: 5                # padrão 5
    # por tipo
    profundidade_de_heranca: 6   # padrão 6; passa quem tem 6 ou mais
    dependencias_do_tipo: 50     # padrão 50; compara com o campo "ce" do tipo
    lcom: 0.8                    # padrão 0.8; vai de 0 a 1
    lcom_hs: 1.0                 # padrão 1.0; vai de 0 a 2
    # por assembly e por namespace
    distancia: 0.7               # padrão 0.7; vai de 0 a 1
```

Passo a passo:

1. Abra o `.prumo.yml` na raiz do repositório do produto.
2. Acrescente o bloco `arquitetura`, só com os limiares que quer trocar. Os outros ficam no padrão.
3. Faça commit. O prumo lê o arquivo do commit analisado, não o que está só no disco.
4. Rode o prumo. Na aba Arquitetura, os cartões "Tipos acima do limiar" e "Métodos que merecem olhar" dizem os números usados e avisam que não são os do NDepend.

O que muda e o que não muda:

- **Muda** quais métodos entram em `metodos`, o `acima` de cada tipo e em que zona cada pacote cai (`zona` e `zonaNoProduto`).
- **Não muda** nenhuma métrica: a complexidade, a distância e os outros números são os mesmos com qualquer limiar.
- **Não reprova a corrida.** Limiar serve para escolher onde olhar; a etapa continua sendo de aviso.
- Passar do limiar é ser **maior** que ele. Com `complexidade_de_fonte: 10`, o método com 10 não entra; o com 11 entra. A exceção é `profundidade_de_heranca`: com 6, o tipo com 6 classes base já entra.

O `arquitetura.json` grava em `limiares` os nove números da corrida, declarados ou não, em camelCase: `complexidadeDeFonte`, `complexidadeIl`, `linhasLogicas`, `parametros`, `profundidadeDeHeranca`, `dependenciasDoTipo`, `lcom`, `lcomHs` e `distancia`. São os mesmos nomes que aparecem em `acima`.

Nome de limiar errado, valor que não é número maior que zero, ou valor acima do teto da métrica (`distancia` e `lcom` até 1, `lcom_hs` até 2) é erro de configuração: o prumo para com código 3 e diz qual chave corrigir. Com `--perfil` (forma antiga), a etapa `estrutura` sai **falhou** com o mesmo motivo, antes do build.

### Camadas

Nível é o que o prumo mede sozinho. Camada é o que o time declara: "isto é domínio, isto é infraestrutura". O repositório declara as suas em `arquitetura.camadas`, no `.prumo.yml`, e o `arquitetura.json` ganha:

| onde | o que tem |
|---|---|
| `camadas` | uma linha por camada declarada: `nome`, `assemblies` e `namespaces` (como foi definida), `tipos`, `usa` e `usadaPor` |
| `dependencias.camadas` | `de`, `para` e `tipos`: quantas ligações entre tipos existem de uma camada para outra |
| `resumo.camadas`, `resumo.tiposSemCamada` | quantas camadas, e quantos tipos nenhuma delas pegou. `tiposSemCamada` é vazio (`null`) quando nada foi declarado |
| `regrasDeCamada` | uma linha por dependência proibida em `arquitetura.proibido`: `de`, `para`, `violacoes`, `ligacoes` (tipo que usa, tipo usado, arquivo e linha), `excecoes` (tipo, motivo e quantas ligações cobre), `ligacoesEmExcecao` e `ligacoesDeGerados` |
| `resumo.regrasDeCamada`, `resumo.regrasQuebradas`, `resumo.ligacoesProibidas` | quantas regras, quantas quebradas, e o total de ligações que quebram |
| `resumo.excecoesDeCamada`, `resumo.excecoesSemUso`, `resumo.ligacoesEmExcecao` | quantas exceções declaradas, quantas não cobrem nenhuma ligação, e quantas ligações estão em exceção |

Cada regra quebrada vira um achado de severidade média (`dependencia-proibida`), ao lado do de ciclo entre namespaces. Nada disso reprova a corrida. O passo a passo para o dev, com exemplos e a correção de cada erro, está em [`camadas.md`](camadas.md).

### Ciclos

`ciclos.namespaces` e `ciclos.tipos` listam os grupos que dependem uns dos outros em círculo. Dentro de um grupo, nenhum elemento pode ser entendido, testado ou movido sem os outros.

Ciclo entre **tipos** de um mesmo namespace é comum e muitas vezes aceitável (entidades com navegação nos dois sentidos). Ciclo entre **namespaces** é o que cobra o preço: é ele que vira aviso no relatório.

## O que esta etapa não vê

Está escrito também no `naoCobre` de cada `arquitetura.json`.

- **`nameof(X)` e constante de outro tipo:** o compilador troca pelo valor, e não sobra referência no binário.
- **Reflexão, `dynamic` e injeção de dependência configurada por texto.**
- **Tipo declarado com `file`** (C# 11): o nome que o compilador dá faz ele ser tratado como código gerado.
- **Lambda, `async`, iterador ou função local em método com sobrecarga:** o código gerado é somado a todas as sobrecargas de mesmo nome.
- **Complexidade de método `async` ou iterador:** no binário, os desvios ficam na máquina de estados, e o número sai baixo.
- **Código de `Program.cs` sem classe declarada:** entra. O compilador cria a classe `Program`, que aparece no namespace global (nome vazio no JSON, "(namespace global)" no relatório). É por ela que um serviço registrado só na inicialização aparece como usado.
- **Código gerado por ferramenta** (cliente de serviço gerado, saída de `[GeneratedRegex]`): entra no grafo e nas métricas dos pacotes, porque outros tipos dependem dele, mas sai das listas de "tipos que merecem olhar". No JSON cada tipo traz `gerado`, e os pacotes e o resumo trazem `tiposGerados`. O prumo reconhece pelo atributo `[GeneratedCode]`, no tipo ou em quem o contém; código gerado sem marca nenhuma, como entidades de scaffold do EF Core, conta como escrito à mão.
- **Projeto de teste:** fica fora das métricas de propósito. Um projeto de teste depende do produto inteiro, e faria todo assembly parecer mais estável do que é.

## Deu problema

| o que apareceu | por quê | como resolver |
|---|---|---|
| `build falhou (rc=...)` | o produto não compila; sem binário não há o que ler | o autor corrige (o G1 também vai reprovar) |
| `nao consegui compilar o extrator` | faltou rede para o NuGet na primeira vez, ou não há SDK do .NET 8 ou mais novo | confira a rede e o `dotnet --list-sdks`, e rode de novo |
| `Sem assembly compilado: <projeto>` | um projeto da solution não gerou DLL | veja se ele está fora da configuração de build da solution |
| `sem PDB` na observação | o projeto compila sem símbolos | as métricas saem, mas sem arquivo, linha e linhas lógicas |
| `saida incoerente do extrator` | o arquivo lido não é o desta corrida | rode de novo; se repetir, é defeito do prumo |

## Para quem mantém o prumo

| peça | onde | o que faz |
|---|---|---|
| extrator | `estrutura/Prumo.Estrutura` (C#, Mono.Cecil) | lê o binário e grava **fatos**. Não calcula métrica derivada |
| contador de fonte | `estrutura/Prumo.Estrutura/Fonte.cs` (Roslyn, só sintaxe) | conta a complexidade de fonte do método que o PDB aponta. Não carrega projeto nem solution |
| métricas | `prumo/arquitetura` (Python, funções puras) | calcula tudo o que é derivado. Cada fórmula tem a fonte no docstring e um teste com valor feito à mão |
| etapa | `prumo/etapa_estrutura.py` | build, descoberta das DLLs, chamada do extrator e prova de leitura |
| fixture | `testes/fixtures/arq` | solution mínima com o grafo esperado escrito à mão em `testes/test_arquitetura.py` |

Mudou o extrator ou a fixture? Regrave e explique a diferença no commit:

```powershell
.venv\Scripts\python -m testes.gravar_estrutura
$env:PRUMO_TESTE_DOTNET = "1"; .venv\Scripts\python -m pytest testes/test_etapa_estrutura.py
```

As definições das métricas seguem a documentação do NDepend (<https://www.ndepend.com/docs/code-metrics>) e Robert C. Martin. Onde o prumo se afasta, o docstring da função diz onde e por quê.
