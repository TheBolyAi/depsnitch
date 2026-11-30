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
5. **Métodos que merecem olhar:** os que passam de algum limiar de complexidade, tamanho ou número de parâmetros, com o número que passou em destaque.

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

Os limiares de partida são os do NDepend. O repositório do produto pode trocar cinco deles no `.prumo.yml`:

```yaml
arquitetura:
  limiares:
    complexidade_de_fonte: 10    # padrão 15
    complexidade_il: 20          # padrão 20
    linhas_logicas: 30           # padrão 20
    parametros: 5                # padrão 5
    distancia: 0.7               # padrão 0.7; vai de 0 a 1
```

Passo a passo:

1. Abra o `.prumo.yml` na raiz do repositório do produto.
2. Acrescente o bloco `arquitetura`, só com os limiares que quer trocar. Os outros ficam no padrão.
3. Faça commit. O prumo lê o arquivo do commit analisado, não o que está só no disco.
4. Rode o prumo. Na aba Arquitetura, a lista "Métodos que merecem olhar" diz os números usados e avisa que não são os do NDepend.

O que muda e o que não muda:

- **Muda** quais métodos entram em `metodos` e em que zona cada pacote cai (`zona` e `zonaNoProduto`).
- **Não muda** nenhuma métrica: a complexidade, a distância e os outros números são os mesmos com qualquer limiar.
- **Não reprova a corrida.** Limiar serve para escolher onde olhar; a etapa continua sendo de aviso.
- Passar do limiar é ser **maior** que ele. Com `complexidade_de_fonte: 10`, o método com 10 não entra; o com 11 entra.

O `arquitetura.json` grava em `limiares` os cinco números da corrida, declarados ou não, com os nomes dos campos do próprio JSON (`complexidadeDeFonte`, `complexidadeIl`, `linhasLogicas`, `parametros`, `distancia`).

Nome de limiar errado, ou valor que não é número maior que zero, é erro de configuração: o prumo para com código 3 e diz qual chave corrigir. Com `--perfil` (forma antiga), a etapa `estrutura` sai **falhou** com o mesmo motivo, antes do build.

Os limiares por tipo (profundidade de herança, dependências do tipo, LCOM) ainda não podem ser trocados: o prumo ainda não tem lista que os use.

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
