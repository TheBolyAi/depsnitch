# Análise de arquitetura (etapa `estrutura`)

A etapa `estrutura` lê o produto **já compilado** e responde três perguntas: quem depende de quem, onde há ciclo e quais partes estão amarradas demais. Sozinha ela é de aviso. Ela só entra em gate se o repositório ligar o `G3`, que reprova a dependência proibida e o ciclo entre namespaces que a branch cria, e o método ou tipo que ela faz passar de um limiar ([`camadas.md`](camadas.md)).

Vale só para .NET 6 ou mais novo.

## Como ligar

1. Se o `.depsnitch.yml` não tem a chave `etapas`, a etapa já roda: ela faz parte das etapas de partida. Se tem, ponha `estrutura` no fim da lista:

   ```yaml
   etapas:
     - segredos
     - testes
     - estrutura
   ```

2. Rode normalmente, ou só esta etapa:

   ```powershell
   python -m depsnitch executar --so estrutura
   ```

   Se `dotnet.solution` aponta para um `.csproj`, a etapa lê só esse projeto: os que ele referencia não entram nas métricas.

3. Confira no terminal: `estrutura... ok`. Na primeira vez numa máquina demora mais, porque o depsnitch compila o extrator (precisa do NuGet uma vez).

## O que sai

Na pasta da corrida, `relatorios\<produto>-<data>-<hora>\`:

| arquivo | o que é |
|---|---|
| `estrutura.json` | os fatos lidos do binário: tipos, membros e quem usa quem |
| `arquitetura.json` | as métricas por assembly, namespace e tipo, as dependências entre eles e os ciclos |

No relatório HTML, a aba **Arquitetura** tem cinco seções. No topo da aba há um índice: clique no nome de uma seção para ir até ela.

| seção | o que responde | o que tem |
|---|---|---|
| **Esta branch** | o que a minha branch mudou? | três números: ligações proibidas novas, namespaces que entraram em ciclo, métodos e tipos que passaram de um limiar. Cada um com ✓ ou ✕. É o que o gate `G3` olha. Sem comparação, o motivo |
| **Dívida e tendência** | quanto custaria corrigir tudo, e para onde isso vai? | a nota de A a E, a razão de dívida, a divisão por tipo de problema e os que mais devem; depois, a razão de dívida ao longo do histórico. Ver "Dívida técnica" e "Tendência" |
| **Camadas e regras** | o código segue o desenho combinado? | as camadas que o repositório declarou, quem usa quem, e cada dependência proibida: cumprida ou quebrada, com as ligações que a quebram. Guia: [`camadas.md`](camadas.md) |
| **Estrutura** | quem depende de quem? | o equilíbrio dos pacotes (um ponto por assembly e por namespace), a matriz de dependência entre namespaces, o mapa de dependência (assemblies, namespaces e classes, um dentro do outro) e os ciclos |
| **Onde mexer** | por onde eu começo? | o mapa de calor do código, os pontos quentes, os arquivos que mudam juntos, o código duplicado, os tipos mais usados, os que mais dependem de outros, os que juntam coisas que não conversam, os tipos e métodos acima de um limiar, os records com muitos campos e os métodos privados que ninguém chama. Quem passou do limiar nesta branch vem primeiro |

Como ler cada desenho:

- **Equilíbrio dos pacotes:** instabilidade na horizontal, abstração na vertical. Os pontos em vermelho estão na zona da dor. Passe o mouse para ver o nome e os números; a tabela logo abaixo traz todos.
- **Matriz de dependência:** cada linha usa as colunas marcadas. Num código em camadas tudo fica abaixo da diagonal; célula vermelha com `↺` é dependência para trás, parte de um ciclo. A matriz rola dentro da própria caixa, com os números das colunas fixos no topo.
- **Grafo de dependência:** um mapa navegável do produto: cada caixa é um assembly; aberta, mostra os namespaces dele, e cada namespace aberto mostra as classes. Ver "O mapa de dependência", logo abaixo. Sem JavaScript aparece o grafo fixo, descrito em "O grafo com muitos projetos".

Nenhum estado depende só da cor: todo vermelho, laranja ou verde vem com um rótulo, um sinal (✓, ✕, ↺) ou uma forma diferente.

### O mapa de dependência

**Para que serve.** Ver o produto inteiro num desenho só e ir descendo: primeiro os projetos, depois os namespaces de cada um, depois as classes de cada namespace, e por fim os métodos de cada classe. É a vista para responder "quem depende de quem?" sem abrir tabela.

**O que aparece.** Cada caixa é um assembly. A linha entre duas caixas diz que uma usa a outra, e a seta aponta para quem é usado. A linha engrossa com o número de ligações entre tipos.

Como usar:

| você quer | faça |
|---|---|
| ver os namespaces de um projeto | dois cliques na caixa, ou um clique no sinal `▸` ao lado do nome. A caixa abre e mostra os namespaces dele, com as ligações entre eles e com o resto do produto |
| ver as classes de um namespace | o mesmo gesto, no namespace: dois cliques ou o sinal `▸`. As classes aparecem dentro dele, com as ligações entre elas e com o resto |
| ver os métodos de uma classe | o mesmo gesto, na classe. Os métodos aparecem dentro dela, e as ligações dela passam a ser as **chamadas**: de qual método para qual método (ou para o bloco fechado onde ele está) |
| fechar de novo | dois cliques, ou o sinal `▾` |
| abrir todos os projetos de uma vez, ou fechar tudo | botões **abrir os assemblies** e **fechar tudo**. Não há botão para abrir todas as classes: num produto grande seriam milhares de blocos |
| saber o que um bloco usa e quem o usa | um clique no bloco. O resto apaga. Ficam pintados: o que ele usa, quem o usa, e em vermelho quem faz as duas coisas (ciclo). A ficha embaixo traz as duas listas, da ligação maior para a menor; clicar num nome da lista seleciona aquele bloco |
| soltar a seleção | clique no bloco de novo, no fundo do desenho, em **soltar**, ou Esc |
| aproximar e afastar | botões **+** e **−**, ou **Ctrl + rolagem** do mouse. **ajustar à tela** volta a mostrar tudo |
| mover o desenho | arraste com o mouse |
| achar um bloco | digite parte do nome em "achar um bloco pelo nome". O mapa abre o projeto onde ele está e destaca o que achou |
| mais espaço | **tela cheia** (Esc sai). Em tela cheia a rolagem do mouse já faz o zoom |

No teclado: Tab anda pelos blocos, Enter seleciona, espaço abre e fecha, Esc solta.

Como ler:

- **`↺` no nome e linha vermelha:** o bloco está num ciclo, e a linha é parte dele.
- **Linha tracejada:** é um **atalho** (quem usa já chega lá por outro caminho). Os atalhos ficam escondidos para o desenho não virar um novelo; aparecem ao selecionar um bloco, ou ao marcar **mostrar atalhos**. A linha embaixo do mapa diz quantos são.
- **Classe:** o nome aparece sem o namespace, que já está no título da caixa; passe o mouse para ver o nome inteiro e se é classe, interface, enum, struct ou delegate. Interface e enum saem em itálico. Tipo gerado por ferramenta sai apagado.
- **O que a branch mudou** (só quando a corrida foi comparada com o commit base): o bloco com novidade ganha contorno laranja e uma marca ao lado do nome. `＋` é tipo novo, `▲` é tipo ou método que passou de um limiar ou piorou, `↺!` é namespace que entrou em ciclo. Num bloco fechado, o número ao lado da marca soma o que há dentro dele (`＋53` num assembly: 53 tipos novos). Ligação laranja tem pelo menos uma ligação entre tipos criada pela branch; a dica diz quantas, e avisa quando os dois blocos nem se ligavam antes. Com **destacar o que a branch mudou** marcado (vem marcado quando há novidade), o resto fica apagado. A linha embaixo do mapa traz os totais, inclusive o que foi removido, que não tem como aparecer no desenho.
- **Blocos soltos embaixo:** não têm ligação com os vizinhos naquele nível.
- **O mesmo namespace em dois projetos são dois blocos**, um em cada caixa: é assim que o código está dividido.
- **Nome cortado com `…`:** passe o mouse para ver o nome inteiro. No namespace o corte é no começo, porque o fim do nome é o que distingue um do outro.
- **Desenho grande dobra em faixas**, como texto que quebra de linha. Dentro de uma faixa, quem usa fica à esquerda de quem é usado; entre faixas, vale a seta.

Os números batem com o resto da aba: com tudo fechado, as ligações são as mesmas de `dependencias.assemblies` do `arquitetura.json`; com tudo aberto, somadas por nome de namespace, são as de `dependencias.namespaces`.

Com as classes abertas, a ligação entre duas classes é exatamente o campo `usa` do tipo no `arquitetura.json`. Com mais de 2.500 ligações na tela o mapa deixa de separar os atalhos (a conta ficaria lenta) e mostra todas; a linha embaixo do mapa avisa.

Sobre o destaque da branch, três coisas para não ler errado:

1. **É informação, não gate.** O G3 continua olhando só dependência proibida, ciclo novo e limiar. Tipo novo e ligação nova não reprovam ninguém.
2. **Tipo que mudou de namespace aparece como novo** no lugar novo e conta como removido no antigo.
3. **Tipo gerado por ferramenta fica de fora**, dos dois lados: o nome dele pode mudar de um build para o outro.

No `arquitetura.json`, os campos são `novo` e `usaNovo` em cada tipo, e `tiposNovos`, `tiposRemovidos`, `ligacoesEntreTiposNovas` e `ligacoesEntreTiposRemovidas` em `comparacao`. Se o commit base foi calculado por uma versão do depsnitch anterior ao campo `usa`, a comparação de estrutura não é feita e o mapa sai sem o destaque; apagar o cache da linha de base resolve.

**Até o método** (desde 10/12/2026). Com uma classe aberta, as ligações dela são as chamadas entre métodos, contadas uma a uma; a dica da linha diz quantas. Três coisas para não ler errado:

1. **Com a classe aberta, só aparecem chamadas.** Uso por campo, herança, assinatura ou atributo continua na ligação entre classes, que volta ao fechar a classe.
2. **Chamada por interface ou método virtual** vai para o método declarado (a interface ou a classe base), e não para a implementação que roda: é o que está escrito no código compilado.
3. **Chamada ao framework** (LINQ, `Console`, ASP.NET) não aparece: só método de tipo do próprio produto.

O nome do método sai curto, com o tipo dos parâmetros sem o namespace (`CriarAsync(IEnumerable, Decimal)`); o construtor sai como `construtor(...)`. Produto com mais de 15.000 métodos para na classe, para a página não ficar pesada; a linha embaixo do mapa avisa. No `arquitetura.json`, o campo é `chamadas`: por tipo, cada método e os `[tipo, método]` que ele chama. No `estrutura.json` do extrator, cada método traz `chamadasDeFora`, as chamadas a métodos de outros tipos do produto.

O que o mapa ainda não faz: mostrar campo.

**Explorar: o mapa e a matriz lado a lado** (desde 11/12/2026). O botão **explorar** põe ao lado do mapa a matriz de dependência do que está na tela, com a mesma seleção dos dois lados:

| você quer | faça |
|---|---|
| ver a matriz | **explorar**. Sem nada selecionado, as linhas e colunas são os blocos fechados que estão na tela. Com um bloco selecionado, são ele (ou o que está dentro dele, se estiver aberto), o que ele usa e quem o usa |
| selecionar um bloco pela matriz | clique no nome da linha. É o mesmo que clicar no bloco no mapa: o mapa pinta os vizinhos, e a matriz passa a mostrar o bloco e os vizinhos dele |
| saber o que forma uma ligação | clique no número da célula. A célula ganha contorno, o mapa destaca os dois blocos e a ligação, e a ficha embaixo da matriz lista as ligações entre tipos uma a uma (`Pedidos.Servico → Dominio.Pedido`). Com uma classe aberta, lista as chamadas entre métodos. **voltar** ou Esc sai do par |
| ver as métricas do que está selecionado | selecione um bloco. Embaixo da matriz, **Métricas** lista os tipos que estão dentro dele: linhas, métodos, quem o usa, quantos ele usa, instabilidade, dívida e camada. Numa classe, lista os métodos: linhas, complexidade do fonte e do IL, parâmetros, aninhamento e dívida. Clique no título da coluna para ordenar (começa pela dívida, a maior em cima) |
| ir até um tipo ou método da lista | clique no nome. O mapa abre o caminho até ele, seleciona e centra o desenho nele; numa classe, as métricas passam a ser os métodos dela. **subir** volta para o bloco de fora |
| mandar para alguém o ponto que você está olhando | copie o endereço da página. Ele guarda o modo e o bloco selecionado (`…/relatorio.html#aba-arquitetura/explorar/Loja.Nucleo/Loja.Pedidos/Pedido`); quem abrir o link cai na aba, com o caminho aberto e o bloco selecionado. Num relatório de outra corrida, o link para no bloco mais de dentro que ainda existe |
| andar pela matriz no teclado | Tab até uma célula ou nome, e as **setas** andam de célula em célula (pulam as vazias) e pela coluna dos nomes. Enter escolhe; Esc sai do par, e de novo solta a seleção |
| sair | **explorar** de novo |

Como ler a matriz: cada linha **usa** as colunas marcadas, e o número é o mesmo da linha do mapa (ligações entre tipos, ou chamadas entre métodos). A ordem põe quem é usado antes de quem usa, como na matriz entre namespaces: em código em camadas, tudo fica abaixo da diagonal. Célula vermelha com `↺`, acima da diagonal, é dependência para trás, parte de um ciclo. Célula com contorno laranja tem ligação nova nesta branch.

Com mais de 60 blocos na tela a matriz não aparece: selecione um bloco, ou feche alguns. A ficha de um par mostra até 200 ligações, e diz o total.

As métricas são as mesmas do resto da aba. **Linhas** são linhas lógicas. A **instabilidade** é usa ÷ (usa + usado por): 0 é estável, 1 é instável. **Usa** conta também os tipos do framework, como o Ce do NDepend. A **dívida** do método só existe quando ele passou de um limiar. A lista mostra até 300 linhas, na ordem escolhida, e diz o total. No `arquitetura.json`, os números de cada método estão em `medidasDosMetodos`: por tipo, cada método com `[linhas lógicas, complexidade do fonte, complexidade do IL, parâmetros, aninhamento]`. São os mesmos métodos de `chamadas`, e a complexidade do fonte e o aninhamento ficam vazios quando o método não tem fonte lida. Relatório refeito de uma corrida gravada antes de 11/12/2026 mostra as métricas dos tipos, mas não as dos métodos.

**Buscar no código** (desde 11/12/2026). O botão **buscar no código**, no mapa, abre um formulário para achar tipos, métodos ou namespaces pelos números deles, como a CQLinq do NDepend, sem linguagem para aprender:

| você quer | faça |
|---|---|
| achar os métodos com mais de 5 parâmetros num namespace | **buscar** métodos, **no namespace** `Loja.Pedidos` (vale com os de dentro), condição **parâmetros > 5**, e **buscar** (ou Enter) |
| mais de uma condição | **+ condição**. Todas têm de valer ao mesmo tempo; o **×** tira uma |
| restringir a um projeto ou a uma camada | **assembly** e **camada** (a camada aparece quando o `.depsnitch.yml` declara camadas; não vale para namespace) |
| ordenar o resultado | clique no título da coluna |
| ir até um resultado no mapa | clique no nome. O mapa abre o caminho até ele e o seleciona |
| levar para uma planilha | **baixar CSV**: ponto e vírgula entre as colunas e vírgula decimal, como a planilha em português espera. Leva todos os resultados, e a tela mostra até 500 |
| mandar a busca para alguém | copie o endereço da página. A busca vai nele como texto, e quem abrir o link vê o formulário preenchido e o resultado |

Os campos são os das métricas da seleção:

| busca | campos |
|---|---|
| tipos | linhas, métodos, usado por, usa, instabilidade, dívida |
| métodos | linhas, complexidade, complexidade IL, parâmetros, aninhamento, dívida |
| namespaces | tipos, e a soma de linhas, métodos e dívida dos tipos dele |

**A busca como texto.** Embaixo do formulário aparece a busca escrita, por exemplo `métodos · parâmetros > 5 · namespace Loja.Pedidos`. A ordem é: o que se busca, as condições (`campo operador número`, com `>`, `>=`, `<`, `<=`, `=` ou `!=`, e vírgula ou ponto nos decimais) e os filtros `namespace`, `assembly` e `camada`, separados por `·`. É esse texto que vai no endereço; texto que não dá para ler aparece com o motivo (campo que não existe, operador desconhecido).

Tipo gerado por ferramenta fica de fora, como nas listas da aba. Método sem fonte lida fica de fora de condição de complexidade ou aninhamento. A busca usa os números que o relatório já tem: não roda nada, e funciona com o relatório aberto de um arquivo. Busca pela linha de comando ainda não existe.

**Corrida antiga.** O mapa usa o campo `usa` de cada tipo, que o `arquitetura.json` tem desde 01/12/2026. Relatório refeito (`depsnitch relatorio <pasta>`) de uma corrida gravada antes disso sai com o grafo fixo, sem o mapa. Para ter o mapa, rode a corrida de novo.

### O grafo com muitos projetos

Este é o grafo fixo. Aparece quando o relatório é aberto sem JavaScript (pré-visualização de e-mail, por exemplo) e em relatório refeito de corrida antiga. Com JavaScript, o lugar dele é do mapa.


Num produto com dezenas de projetos, desenhar toda ligação vira um novelo: a camada de cima usa todas as de baixo, e as linhas se cobrem. O grafo faz quatro coisas para continuar legível:

| o que ele faz | por quê |
|---|---|
| **esconde os atalhos** | se `Api` usa `Aplicacao`, e `Aplicacao` usa `Dominio`, a ligação direta de `Api` para `Dominio` é um atalho: `Api` já chega lá. Ela é verdadeira, mas no desenho só repete o que o caminho mais longo já diz. Sem os atalhos sobra a espinha do produto |
| **ordena os blocos de cada coluna** | cada bloco fica perto dos blocos a que se liga, para as linhas cruzarem menos |
| **tira do desenho quem não se liga a ninguém** | os nomes aparecem numa linha de texto, embaixo |
| **deixa isolar um projeto** | clique num bloco: o resto apaga, ficam só o que ele usa e quem o usa, e abre a **ficha** dele |

Como usar:

1. **Para ver o desenho geral**, olhe como abre: só as ligações diretas.
2. **Para estudar um projeto**, clique no bloco dele. O grafo destaca as ligações dele, inclusive os atalhos (tracejados), e a ficha embaixo lista o que ele usa e quem o usa, com o número de tipos de cada ligação, do maior para o menor. Clique de novo, em "soltar o bloco" ou aperte Esc para voltar.
3. **Para achar um projeto**, digite parte do nome na caixa "achar um bloco pelo nome". Os outros apagam.
4. **Para ver todas as ligações de uma vez**, marque "mostrar também os atalhos".

A ficha de um projeto traz: quantos tipos ele tem, a instabilidade, a abstração, a distância do equilíbrio, se está na zona da dor ou num ciclo, e as duas listas (usa e é usado por).

Nada some: os atalhos continuam na matriz de dependência, na ficha de cada bloco e no `arquitetura.json`. Se o relatório for aberto sem JavaScript (pré-visualização de e-mail), todas as ligações aparecem, com os atalhos tracejados.

Ligação entre dois projetos do mesmo ciclo nunca é tratada como atalho: o ciclo aparece inteiro, em vermelho.

Os desenhos são SVG dentro do próprio arquivo: abrem sem internet e acompanham o tema claro ou escuro.

### O mapa de calor do código

**Para que serve.** Ver, de relance, onde o problema se concentra. Fica no começo da seção **Onde mexer**.

**Como ler.** Cada retângulo é um tipo (classe, struct...).

| no desenho | quer dizer |
|---|---|
| **área** | o tamanho do tipo, em linhas lógicas |
| **cor** | a métrica escolhida em "Cor por": quanto mais escuro, pior |
| moldura fina | um namespace |
| moldura grossa, com nome | um assembly |
| hachurado | a corrida não tem aquele número para o tipo (não é zero) |

Retângulo **grande e escuro** é muito código com muito problema: comece por ele. Pequeno e escuro é problema concentrado em pouco código, mais barato de resolver.

**As quatro cores.** Escolha em "Cor por":

| métrica | a escala |
|---|---|
| dívida técnica | tempo de trabalho: menos de 30 min, até 2 h, até 1 dia, até 3 dias, mais de 3 dias |
| complexidade do método mais complexo | em relação ao limiar: até a metade, até o limiar, até 1,5 vez, até 2 vezes, mais de 2 vezes |
| tipos de que depende | o mesmo, com o limiar de dependências do tipo |
| falta de coesão (LCOM) | o mesmo, com o limiar de LCOM |

Os limiares são os da corrida: se o `.depsnitch.yml` trocou algum, a escala acompanha. A legenda ao lado do seletor mostra as faixas com o número.

**Como usar.** Passe o mouse num retângulo para ver o tipo e os números. Clique para fixar o nome embaixo do desenho; clique de novo para soltar.

**O que não aparece.** Tipo sem linha de código (interface, enum) não tem área para desenhar, e tipo gerado por ferramenta fica de fora; uma linha embaixo do mapa diz quantos são. Todos continuam nas tabelas da mesma seção.

Sem JavaScript o mapa não aparece, e as tabelas logo abaixo trazem os mesmos tipos.

### Pontos quentes

**Para que serve.** Dizer onde arrumar rende mais. Dívida parada num arquivo que ninguém toca custa pouco. A mesma dívida num arquivo mexido toda semana custa a cada mudança. O ponto quente é o arquivo que **deve** e **muda**.

**Onde fica.** Na seção **Onde mexer**, logo depois do mapa de calor.

**De onde vem.** De duas coisas da própria corrida: o histórico do git do repositório (quantas vezes cada arquivo mudou) e a dívida técnica dos tipos de cada arquivo. Nada é consultado fora da máquina.

**Como ler a tabela.**

| coluna | o que é |
|---|---|
| Arquivo | o arquivo de código do produto |
| Mudanças | em quantos commits ele apareceu no período |
| Linhas mexidas | linhas postas mais linhas tiradas, somadas |
| Dívida | a dívida técnica dos tipos que moram no arquivo |
| Maior complexidade | a do método mais complexo do arquivo |
| Linhas lógicas | o tamanho dos tipos do arquivo |

A ordem é **mudanças vezes dívida**. O primeiro da lista é o que mais vale arrumar. Arquivo muito mexido e sem dívida vai para o fim: é código saudável em uso.

**O período.** Os 12 meses antes do commit analisado. Conta a partir do commit, e não de hoje: a mesma corrida refeita amanhã dá a mesma lista. A linha acima da tabela diz desde quando, quantos commits e quantos arquivos mudaram.

**Quatro coisas para não ler errado.**

1. **Não é gate.** A lista não reprova ninguém. É para escolher por onde começar.
2. **Nenhum nome de autor é lido.** Só arquivo e contagem. A lista não diz quem mexeu.
3. **Arquivo renomeado conta como novo.** As mudanças de antes do novo nome não são somadas.
4. **Só entra arquivo de código do produto** que a análise conhece. Arquivo de teste, de configuração e código gerado por ferramenta ficam de fora.

**"O histórico desta cópia está incompleto".** Aparece quando o repositório foi copiado sem o histórico inteiro (clone raso, comum em esteira). Os números de mudança ficam baixos. Na máquina do dev isso não acontece.

**"Não calculado nesta corrida".** O depsnitch não conseguiu ler o histórico do git. O resto da aba não é afetado.

No `arquitetura.json`, o campo é `pontosQuentes`: `estado`, `janelaMeses`, `desde`, `commits`, `arquivosAlterados`, `historicoParcial` e `arquivos` (até 30, com `mudancas`, `linhasMexidas`, `dividaMinutos`, `maiorComplexidade`, `linhasLogicas`, `tipos` e `pontuacao`).

### Arquivos que mudam juntos

**Para que serve.** Mostrar o acoplamento que o grafo de dependência não vê. Dois arquivos de pastas diferentes que quase sempre mudam no mesmo commit: nenhum usa o outro, mas quem mexe num tem de mexer no outro. Pode ser regra de negócio repetida nos dois lugares, um contrato copiado, ou uma peça que deveria estar junto da outra.

**Onde fica.** Na seção **Onde mexer**, logo depois dos pontos quentes.

**Que par entra.** Decisão de 10/12/2026:

- os dois são arquivos de código do produto (código gerado por ferramenta, teste e configuração ficam de fora) e estão em **pastas diferentes**;
- mudaram juntos em **5 commits ou mais** no período;
- e em **pelo menos metade** das mudanças do arquivo que muda menos. Um arquivo que muda toda hora não forma par com tudo o que muda de vez em quando;
- commit com **mais de 30 arquivos** não conta, nem para o par nem para as mudanças de cada um: renomeação em massa e formatação juntam tudo com tudo.

O período é o mesmo dos pontos quentes: os 12 meses antes do commit analisado.

**Como ler a tabela.**

| coluna | o que é |
|---|---|
| Os dois arquivos | o par |
| Juntos | em quantos commits os dois apareceram |
| Mudanças de cada um | em quantos commits cada um apareceu, contando os que não tinham o outro |
| Das mudanças do que muda menos | juntos dividido pelas mudanças do que muda menos: 100% é "toda vez que um mudou, o outro também" |

A ordem é **juntos**, depois a porcentagem. Como os pontos quentes, a lista **não é gate**, não entra em nota e **não lê nome de autor**. Arquivo renomeado conta como novo, e clone raso deixa os números baixos (o cartão avisa).

No `arquitetura.json`, o campo é `mudamJuntos`: `estado`, `janelaMeses`, `desde`, `commits`, `historicoParcial`, `minimo`, `fracao`, `maximoPorCommit`, `commitsContados`, `commitsGrandesIgnorados`, `total` e `pares` (até 30, com `a`, `b`, `juntos`, `mudancasA`, `mudancasB` e `fracao`).

### Ver um projeto só

**Para que serve.** A aba abre com os números do produto inteiro. Quem cuida de um projeto (um `.csproj`) quer saber só do dele: quanto ele deve, por onde começar, quem ele usa e quem o usa.

**Como abrir.** Dois caminhos, o resultado é o mesmo:

1. No topo da aba, na caixa **Ver**, troque "o produto inteiro" pelo nome do projeto. O número entre parênteses é a quantidade de tipos dele.
2. No grafo de dependência entre assemblies, clique no bloco do projeto e, na ficha que abre, em **ver só este projeto**.

Para voltar, clique em **← voltar ao produto inteiro**, ao lado do nome do projeto, ou escolha "o produto inteiro" na mesma caixa.

A caixa só aparece quando o produto tem mais de um projeto.

**O que a página do projeto mostra:**

| parte | o que responde |
|---|---|
| quatro quadros | quanto este projeto deve (e que parte da dívida do produto é dele), quantos métodos e quantos tipos passam de um limiar, quantas ligações proibidas saem dele |
| **Nesta branch, neste projeto** | o que a sua branch piorou aqui: ligações proibidas novas, métodos e tipos que passaram de um limiar, e os que já estavam acima e pioraram. Só aparece quando houve comparação com a linha de base |
| **Onde mexer primeiro** | os 10 métodos e tipos deste projeto que mais devem, com arquivo e linha. Comece pelo primeiro |
| **Dependências proibidas que saem deste projeto** | cada ligação que quebra uma regra de camada e que parte de um tipo deste projeto, com a regra quebrada. As novas da branch vêm marcadas "nova" |
| **Usa** e **É usado por** | os projetos vizinhos, com o número de tipos de cada ligação, do maior para o menor |
| namespaces | os namespaces que têm tipo neste projeto, quantos tipos, a zona, e se o namespace está em ciclo |

**Exemplo.** Num produto com `Loja.Api`, `Loja.Aplicacao`, `Loja.Dominio` e `Loja.Infra`, quem escolhe `Loja.Infra` vê algo como: dívida de 5 dias e 4 h, 43% da dívida do produto; 21 métodos e 6 tipos acima de um limiar; nenhuma ligação proibida; usa `Loja.Dominio`; é usado por `Loja.Api`.

**Como a dívida do projeto é contada.** É a soma do que devem os tipos e os métodos dele, mais o tempo das ligações proibidas que saem dele. Nada é medido de novo: é o mesmo número do produto, recortado.

**Por que a soma dos projetos não dá exatamente a dívida do produto.** A dívida dos ciclos entre namespaces é do produto: um namespace pode ter tipos em mais de um projeto, então o ciclo não é de nenhum deles. A conta fecha assim: dívida dos projetos + dívida dos ciclos = dívida do produto (pode sobrar 1 minuto de arredondamento).

**O que não muda ao escolher um projeto:**

- os gates: `G3` continua olhando o produto inteiro;
- as outras abas e a lista de achados da etapa, logo abaixo, continuam com o produto inteiro;
- o `arquitetura.json`: a página do projeto é outra forma de ler o mesmo arquivo.

Sem JavaScript (pré-visualização de e-mail) a caixa não aparece e a aba mostra o produto inteiro, como sempre.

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
| `novo`, `usaNovo` | só com comparação: o tipo não existia no commit base; e, dos que ele usa, os que não usava | informam o mapa de dependência; nenhum gate lê |
| `usa` | os tipos **do produto** que este usa, pelo `nome` com que aparecem na lista de tipos | é a ligação mais fina do arquivo: as de namespace e de assembly são esta, agrupada. O mapa de dependência nasce daqui |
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
| `camada` | a camada do tipo, pelas camadas declaradas no `.depsnitch.yml` | vazio (`null`): nenhuma camada pega o tipo, ou o repositório não declarou camadas. Ver [`camadas.md`](camadas.md) |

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
| `acima` | em quais dos seis limiares o método passou | |
| `gerado` | o método é de um tipo gerado por ferramenta | esses não aparecem no relatório |
| `aninhamentoDeFonte` | o maior número de comandos de controle (`if`, laço, `switch`, `try`, `using`, `lock`) um dentro do outro. `else if` não aprofunda | acima de 4 |
| `variaveis` | variáveis locais no binário, com as temporárias que o compilador cria | acima de 8 |
| `linhasDeComentario` | linhas do método com comentário, inclusive o de documentação logo antes dele. No relatório sai em percentual: comentário ÷ (comentário + linhas lógicas) | sem limiar: só informa |

**Aninhamento e variáveis têm limiar desde 08/12/2026**, o mesmo do NDepend: aninhamento acima de 4 e mais de 8 variáveis. Passar de um deles põe o método na lista, na dívida (como "método grande ou complexo") e no G3, como os outros. O aninhamento é contado no fonte, que é o que quem lê enxerga; o NDepend conta no binário, onde o compilador às vezes desfaz ou cria níveis. O comentário só informa. Corrida antiga mostra um traço nessas colunas, e o histórico marca os pontos de antes como "medido com outra régua".

**Método `async` e iterador (`yield`) não têm complexidade no binário nem variáveis** (desde 11/12/2026). O compilador transforma o corpo deles numa máquina de estados, num tipo à parte. O método que se escreveu fica só com o disparo, que dá sempre complexidade 1 e quase nenhuma variável. Por isso as duas colunas saem com um traço, e esses dois limiares não valem para eles. A régua deles é a do fonte: complexidade de fonte, aninhamento e linhas lógicas, que já medem o código escrito. A regra de método grande ou complexo do NDepend faz o mesmo: deixa o `async` de fora. No `estrutura.json`, o método traz `maquinaDeEstados: true`; corrida gravada antes disso continua como era.

**Exceção:** o construtor de um record posicional não conta em `parametros`, e por isso não entra em `metodos` só por ter muitos campos. Veja "Record posicional não deve por parâmetros", mais abaixo.

**O que conta na complexidade de fonte.** É a lista do NDepend: `if`, `while`, `for`, `foreach`, `case`, `default`, `continue`, `goto`, `&&`, `||`, `catch`, `?:`, `??` e os padrões `and` e `or`. Cada um soma 1.

**O que não conta**, mesmo sendo desvio: `else`, `do`, `switch`, `try`, `finally`, o operador `?.` e os braços de uma expressão `switch`. Seguir a lista é o que torna o número comparável com o do NDepend.

Lambda e função local contam no método que os contém.

**Vazio (`null`)** quer dizer "não registrada", nunca zero: construtor que a classe não declara, método sem corpo, membro que o compilador escreveu, código que não é C#, ou build sem PDB.

### Trocar os limiares

Os limiares de partida são os do NDepend. O repositório do produto pode trocar os onze no `.depsnitch.yml`:

```yaml
arquitetura:
  limiares:
    # por método
    complexidade_de_fonte: 10    # padrão 15
    complexidade_il: 20          # padrão 20
    linhas_logicas: 30           # padrão 20
    parametros: 5                # padrão 5
    aninhamento: 4               # padrão 4
    variaveis: 8                 # padrão 8
    # por tipo
    profundidade_de_heranca: 6   # padrão 6; passa quem tem 6 ou mais
    dependencias_do_tipo: 50     # padrão 50; compara com o campo "ce" do tipo
    lcom: 0.8                    # padrão 0.8; vai de 0 a 1
    lcom_hs: 1.0                 # padrão 1.0; vai de 0 a 2
    # por assembly e por namespace
    distancia: 0.7               # padrão 0.7; vai de 0 a 1
```

Passo a passo:

1. Abra o `.depsnitch.yml` na raiz do repositório do produto.
2. Acrescente o bloco `arquitetura`, só com os limiares que quer trocar. Os outros ficam no padrão.
3. Faça commit. O depsnitch lê o arquivo do commit analisado, não o que está só no disco.
4. Rode o depsnitch. Na aba Arquitetura, os cartões "Tipos acima do limiar" e "Métodos que merecem olhar" dizem os números usados e avisam que não são os do NDepend.

O que muda e o que não muda:

- **Muda** quais métodos entram em `metodos`, o `acima` de cada tipo e em que zona cada pacote cai (`zona` e `zonaNoProduto`).
- **Não muda** nenhuma métrica: a complexidade, a distância e os outros números são os mesmos com qualquer limiar.
- **Não reprova a corrida.** Limiar serve para escolher onde olhar; a etapa continua sendo de aviso.
- Passar do limiar é ser **maior** que ele. Com `complexidade_de_fonte: 10`, o método com 10 não entra; o com 11 entra. A exceção é `profundidade_de_heranca`: com 6, o tipo com 6 classes base já entra.

O `arquitetura.json` grava em `limiares` os onze números da corrida, declarados ou não, em camelCase: `complexidadeDeFonte`, `complexidadeIl`, `linhasLogicas`, `parametros`, `aninhamentoDeFonte`, `variaveis`, `profundidadeDeHeranca`, `dependenciasDoTipo`, `lcom`, `lcomHs` e `distancia`. São os mesmos nomes que aparecem em `acima`.

Nome de limiar errado, valor que não é número maior que zero, ou valor acima do teto da métrica (`distancia` e `lcom` até 1, `lcom_hs` até 2) é erro de configuração: o depsnitch para com código 3 e diz qual chave corrigir. Com `--perfil` (forma antiga), a etapa `estrutura` sai **falhou** com o mesmo motivo, antes do build.

### Camadas

Nível é o que o depsnitch mede sozinho. Camada é o que o time declara: "isto é domínio, isto é infraestrutura". O repositório declara as suas em `arquitetura.camadas`, no `.depsnitch.yml`, e o `arquitetura.json` ganha:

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

**Tipo gerado não fecha ciclo entre namespaces.** O compilador cria tipos por conta própria (por exemplo, para guardar uma lista escrita direto no código) e os põe sem namespace, o mesmo lugar do `Program` de um executável. Como o `Program` usa quase tudo, bastava uma classe do domínio "usar" um desses tipos para o produto inteiro aparecer num ciclo que ninguém escreveu. Por isso, na procura de ciclo entre namespaces, a ligação em que um dos lados é tipo gerado (pelo compilador ou por ferramenta) não conta. Ela continua no `arquitetura.json` e nas métricas do namespace. A matriz de dependência, o mapa e o campo `nivel` seguem a mesma regra desde 08/12/2026: a ligação continua desenhada, com o peso dela, mas não fecha ciclo. Cada namespace traz também `usaSemGerados`, a lista dos namespaces que ele usa sem contar tipo gerado; é o grafo dos ciclos.

### Limiar: o que a sua branch mudou

Num produto que já existe, dezenas de métodos passam de algum limiar. Ninguém vai refatorar todos antes do próximo merge. O que dá para garantir é que **nenhum método ou tipo novo passe**, e ver quando um que já passava piora.

O depsnitch compara cada método e cada tipo da sua branch com o mesmo método ou tipo no commit de onde ela saiu (ver "Linha de base", abaixo). Há duas marcas:

| marca | o que quer dizer | o que fazer |
|---|---|---|
| **passou nesta branch** | no commit base o método (ou tipo) estava no limiar ou abaixo, ou não existia. Agora está acima | é seu. Divida o método, tire parâmetros, extraia uma classe: o número volta para baixo do limiar |
| **piorou** | já estava acima do limiar no commit base, e o número subiu | você mexeu num método que já era grande. Não reprova. Se puder, deixe menor do que achou |
| *(sem marca)* | já estava acima, e o número ficou igual ou desceu | nada |

Cada limiar é julgado sozinho. Um método que já tinha linhas demais e agora ganhou o sexto parâmetro sai com "passou nesta branch" por causa dos parâmetros.

**Como aparece no relatório**, nos cartões "Métodos que merecem olhar" e "Tipos acima do limiar":

```
Nesta branch, 1 método(s) passaram de um limiar e 1 que já estavam acima pioraram. Eles vêm primeiro na lista.

[passou nesta branch]  Loja.Pedidos.FechamentoDePedido   Fechar(...)      linhas lógicas 34
[piorou]               Loja.Pedidos.Faturamento          EmitirNota(...)  linhas lógicas 61
                       Loja.Estoque.Inventario           Recontar(...)    linhas lógicas 45
```

Se a frase for "Nenhum passou do limiar nem piorou nesta branch", a sua branch não mexeu em nada disso.

**Os limiares são os da sua branch.** Se você apertou um limiar no `.depsnitch.yml` (ver "Trocar os limiares"), a base é medida com o mesmo limiar. O método que já passava do limiar novo no commit base não aparece como "passou nesta branch".

**O que o depsnitch entende como o mesmo método.** Ele casa o método da branch com o do commit base nesta ordem:

1. mesmo tipo e mesmo nome com os mesmos parâmetros;
2. mesmo tipo e mesmo nome, com outros parâmetros (você acrescentou ou tirou um), desde que a versão antiga não exista mais;
3. mesmo nome e mesmos parâmetros, num tipo que não existe mais (o tipo foi movido ou renomeado).

Assim, acrescentar um parâmetro a um método que já era grande não faz ele parecer um método novo. O tipo é casado pelo nome completo e, se mudou de namespace, pelo nome sem o namespace.

**O que ainda engana a comparação:** renomear o método (o nome, não os parâmetros), ou renomear um tipo que passa de um limiar de tipo. O item aparece como "passou nesta branch". Se o repositório usa o gate `G3`, ele reprova.

Código gerado por ferramenta não entra nesta comparação.

No `arquitetura.json`:

| onde | o que tem |
|---|---|
| cada item de `metodos` e de `tipos` | `cruzou`: os limiares que passou nesta branch; `piorou`: os que já passava e o número subiu. Os dois não existem quando não houve comparação |
| `comparacao` | `metodosQueCruzaramLimiar`, `metodosQuePioraram`, `metodosQueSairamDoLimiar`, e os três iguais para `tipos` |

"Saíram do limiar" conta o que estava acima no commit base e não está mais: melhorou, ou foi apagado.

**O que cruzou reprova a corrida** se o repositório ligou o gate `G3` ([`camadas.md`](camadas.md), "Barrar o merge: o gate G3"). O que só piorou não reprova.

### Ciclo novo: o que a sua branch mudou

Um produto antigo costuma ter ciclos, e desfazer um ciclo é trabalho de semanas. O que dá para garantir a partir de hoje é que **nenhum namespace novo entre em ciclo**.

O depsnitch compara a sua branch com o commit de onde ela saiu (ver "Linha de base", abaixo) e responde, para cada namespace: **ele estava em algum ciclo antes?**

| situação | é ciclo novo? |
|---|---|
| o namespace não estava em ciclo nenhum e agora está | **sim** |
| o namespace já estava em ciclo e continua | não |
| o ciclo dele ganhou um vizinho | não para ele; **sim** para o vizinho, se o vizinho não estava em ciclo |
| dois ciclos que já existiam viraram um só | não: todos já estavam em ciclo |
| o namespace saiu de ciclo | não. Aparece como "saiu de ciclo" |

A pergunta é por namespace de propósito. Quem herdou um novelo não é culpado por ele; quem põe um namespace limpo dentro do novelo é.

**Como aparece no relatório**, no cartão "Ciclos":

```
↺ 2 namespaces   Loja.Pedidos, Loja.Entregas (entrou nesta branch)

Esta branch pôs 1 namespace(s) em ciclo: Loja.Entregas. 4 já estava(m) em ciclo no commit base.
```

**Como desfazer um ciclo que você acabou de criar.** O ciclo existe porque `A` usa `B` e `B` usa `A`. Uma das duas setas é a que você acrescentou:

1. Na matriz de dependência do relatório, ache a célula vermelha com `↺` entre os dois namespaces. Ela mostra quantos tipos fazem a ligação.
2. Veja qual das duas direções é nova. Em geral é a que vai do namespace mais básico para o mais específico: o domínio passando a conhecer a tela, o modelo passando a conhecer o serviço.
3. Corte essa seta. Os três jeitos mais comuns:
   - mover o tipo para o namespace de quem o usa;
   - criar uma interface no namespace básico e implementar no específico;
   - passar o dado por parâmetro, em vez de o tipo básico buscar no específico.

No `arquitetura.json`, o campo `comparacao` traz `namespacesQueEntraramEmCiclo` e `namespacesQueSairamDeCiclo` (as listas) e `namespacesQueJaEstavamEmCiclo` (quantos). Sem linha de base, os três não existem.

**O ciclo novo reprova a corrida** se o repositório ligou o gate `G3` ([`camadas.md`](camadas.md), "Barrar o merge: o gate G3"). Sem o gate, ele só aparece.

Renomear um namespace que está em ciclo faz o nome novo "entrar" e o antigo "sair". Para o binário é outro namespace, e o gate reprova. Ciclo entre tipos não entra nesta comparação.

## Dívida técnica

O relatório aponta dezenas de coisas: método grande, ciclo, dependência proibida. A dívida técnica junta tudo isso num número só, em **tempo**, e numa **nota de A a E**.

### Para que serve

- **Para conversar com quem não lê código.** "O produto tem nota B, e corrigir tudo levaria 30 dias" é uma frase que cabe numa reunião de planejamento.
- **Para comparar o produto com ele mesmo.** A nota de hoje contra a de três meses atrás diz se o time está pagando a dívida ou fazendo mais.
- **Para escolher por onde começar.** O cartão lista onde está a maior parte da dívida.

Ela **não serve** para comparar dois produtos diferentes, nem como medida exata de esforço. É uma estimativa, e os tempos são médias.

### Como ler o cartão

No relatório, aba **Arquitetura**, cartão **Dívida técnica**:

| número | o que é |
|---|---|
| **nota** | de A (melhor) a E (pior). Sai da razão de dívida |
| **razão de dívida** | a dívida dividida pelo custo de reescrever o produto, em porcentagem |
| **para corrigir tudo** | a dívida: a soma do tempo estimado para corrigir cada problema |
| **para reescrever o produto** | o custo de escrever de novo todas as linhas lógicas que o produto tem hoje |

O tempo aparece em dias de trabalho, de 8 horas.

| nota | razão de dívida |
|---|---|
| A | abaixo de 5% |
| B | de 5% a menos de 10% |
| C | de 10% a menos de 20% |
| D | de 20% a menos de 50% |
| E | 50% ou mais |

Abaixo dos números, a tabela mostra a dívida por tipo de problema, do maior para o menor. Em "Onde está a maior parte" estão os métodos e tipos que mais devem, com arquivo e linha.

### Como a conta é feita

**1. Cada problema vale um tempo para corrigir:**

| problema | tempo | quando conta |
|---|---|---|
| método grande ou complexo | de 20 min a 3 h | o método passa do limiar de complexidade de fonte, de complexidade de IL, de linhas lógicas, de aninhamento ou de variáveis |
| método com parâmetros demais | de 1 h a 6 h | o método passa do limiar de parâmetros |
| tipo com baixa coesão | de 5 min a 4 h | o tipo passa do limiar de LCOM ou de LCOM HS |
| herança funda | 3 min por classe base além de duas | o tipo passa do limiar de profundidade de herança |
| tipo com dependências demais | 1 h | o tipo passa do limiar de dependências |
| ciclo entre namespaces | 2 h por ciclo | qualquer ciclo, de qualquer tamanho |
| dependência proibida | 30 min por ligação | cada ligação que quebra uma regra de `arquitetura.proibido`, fora as que estão em exceção |

Os três primeiros crescem com o tamanho do problema:

- **método grande ou complexo:** a nota do método é `linhas lógicas / 2 + complexidade de fonte + complexidade de IL / 3`. Com nota 30 ou menos, 20 min; com 400 ou mais, 3 h; entre as duas, em linha reta;
- **parâmetros demais:** com até 8 parâmetros, 1 h; com 40 ou mais, 6 h; entre os dois, em linha reta;
- **baixa coesão:** a nota do tipo é `1 / (1,01 - LCOM)`. Com nota 5 ou menos, 5 min; com 50 ou mais, 4 h.

Um método pode dever por dois motivos (grande e com parâmetros demais), e um tipo por três. As parcelas somam.

**Record posicional não deve por parâmetros.** Num `record Pedido(Guid Id, string Cliente, ...)`, a lista entre parênteses é a lista de campos do record. O compilador transforma essa lista num construtor, e um record com oito campos pareceria um método com oito parâmetros. Não é o mesmo problema: ninguém erra a ordem dos argumentos de um record do jeito que erra a de um método. Por isso esse construtor fica fora da dívida.

- **Onde aparecem:** no cartão **Records com muitos campos**, no fim da seção "Onde mexer", e no `arquitetura.json`, campo `recordsComMuitosCampos` (`tipo`, `campos`, `arquivo`, `linha`). É informação, sem minutos.
- **O que continua devendo:** construtor grande de classe comum; um segundo construtor escrito à mão no record; qualquer método do record com parâmetros demais; e o próprio construtor do record, se ele passar de outro limiar (tamanho ou complexidade).
- **Como o depsnitch sabe que é record posicional:** o compilador escreve um `Deconstruct` com um parâmetro por campo, e só nesse caso.
- **No histórico:** a regra entrou em 02/12/2026. Ponto medido antes dela aparece marcado como "outra régua" na tendência, porque a dívida dele contava esses construtores.

**2. O custo de reescrever** é o número de linhas lógicas do produto vezes 18 dias de trabalho por mil linhas, com dia de 8 horas. Mil linhas lógicas custam 144 horas.

**3. A razão** é a dívida dividida pelo custo. **A nota** sai da tabela acima.

Exemplo: um produto com 10.000 linhas lógicas custa 180 dias para reescrever. Se a dívida soma 12 dias, a razão é 12 / 180 = 6,7%, e a nota é B.

### De onde vêm os números

O modelo (dívida, custo de reescrever, razão e nota) e as fórmulas de tempo vêm das regras padrão do NDepend. Dois tempos são do depsnitch, porque o NDepend não tem regra padrão para eles: a dependência proibida (30 min) e o tipo com dependências demais (1 h).

**A nota do depsnitch não é a nota que o NDepend daria.** O depsnitch marca um método a partir de complexidade 16 ou de 6 parâmetros; as regras do NDepend só a partir de 18 e de 8. Como o depsnitch aponta mais coisa, a dívida aqui sai maior para o mesmo código.

### O que fica de fora

- **Código gerado por ferramenta** não deve nada e não entra no custo de reescrever: ninguém o escreveu e ninguém vai reescrever.
- **Segurança, testes e dependências de pacote** não entram. Esta dívida é só de arquitetura e de forma do código.
- **O aninhamento**, que no NDepend aumenta o tempo do método complexo: o depsnitch não mede.

Código gerado que o depsnitch não reconhece conta como escrito à mão. O caso típico é o `OnModelCreating` criado pelo scaffold do EF Core: ele aparece entre os maiores devedores e também aumenta o custo de reescrever.

**Tipo com uma parte escrita e outra gerada.** Uma classe parcial com `[GeneratedRegex]` (ou outro gerador de fonte) tem uma parte em `obj/`, que o gerador escreve no build. O arquivo que aparece ao lado do tipo, na lista dos que mais devem e no resto do relatório, é sempre o que alguém escreveu; o gerado só aparece quando o tipo não tem outro.

### Trocar os números da conta

Quatro números da conta podem ser trocados no `.depsnitch.yml` do produto:

```yaml
arquitetura:
  divida:
    dias_por_mil_linhas: 18                        # padrão 18
    horas_por_dia: 8                               # padrão 8
    minutos_por_ligacao_proibida: 30               # padrão 30
    minutos_por_tipo_com_dependencias_demais: 60   # padrão 60
```

| chave | o que muda | quando faz sentido trocar |
|---|---|---|
| `horas_por_dia` | o custo de reescrever, e como os tempos aparecem em dias | a empresa conta dia de 6 horas produtivas, por exemplo |
| `dias_por_mil_linhas` | o custo de reescrever, e com ele a razão e a nota | o time tem a própria medida de produtividade. Mexa com cuidado: é o número que mais move a nota |
| `minutos_por_ligacao_proibida` | a parcela das dependências proibidas | desfazer uma ligação entre as suas camadas costuma custar mais (ou menos) que meia hora |
| `minutos_por_tipo_com_dependencias_demais` | a parcela dos tipos com dependências demais | o mesmo, para dividir um tipo |

Passo a passo:

1. Abra o `.depsnitch.yml` na raiz do repositório do produto.
2. Acrescente `divida` dentro de `arquitetura`, só com os números que quer trocar. Os outros ficam no padrão.
3. Faça commit e rode o depsnitch.
4. No cartão "Dívida técnica", abra "Como a conta é feita": o relatório diz quais números este repositório trocou e qual era o padrão.

O que saber antes de trocar:

- **Trocar um número muda a nota sem mudar o código.** A nota de antes e a de depois não são comparáveis. Troque uma vez, no começo, e deixe.
- **A comparação com o commit base usa os números da sua branch** nos dois lados. Trocar um número não faz a dívida "aparecer" como aumento da branch.
- As fórmulas que vêm das regras do NDepend (método, parâmetros, coesão, herança) e o tempo por ciclo **não** podem ser trocados. Para mudar o que conta como problema, troque os limiares ("Trocar os limiares", acima).
- Chave com nome errado, valor que não é número maior que zero, ou `horas_por_dia` acima de 24 é erro de configuração: o depsnitch para e diz qual chave corrigir.

### No `arquitetura.json`

| onde | o que tem |
|---|---|
| `divida.minutos` | a dívida total |
| `divida.linhasLogicas`, `divida.custoDeReescreverMinutos` | as linhas contadas (sem as de código gerado) e o custo |
| `divida.razao`, `divida.nota` | a razão como fração (`0.0254` é 2,54%) e a nota. Vazios (`null`) quando não há linha para medir |
| `divida.porProblema` | para cada problema: `itens` e `minutos` |
| `divida.constantes` | os quatro números que o `.depsnitch.yml` pode trocar, mais `minutosPorCiclo`, `minutosPorClasseBaseAlemDeDuas` e `construtorDeRecordPosicionalConta` (sempre `false`: o construtor de record posicional não conta) |
| `resumo.recordsComMuitosCampos` | quantos records posicionais têm mais campos que o limiar de parâmetros, sem os gerados. A lista está em `recordsComMuitosCampos`, com `tipo`, `assembly`, `campos`, `arquivo`, `linha` e `gerado` |
| cada item de `metodos` e de `tipos` | `dividaMinutos`: a parcela dele |

A dívida não entra em gate: ela não reprova a corrida. Quem barra o merge é o `G3`, que olha o que a branch piorou ([`camadas.md`](camadas.md), "Barrar o merge: o gate G3").

## Tendência

A nota de hoje diz como o produto está. A tendência diz **para onde ele vai**: a dívida está sendo paga, ou está crescendo?

### Para que serve

- **Para ver o efeito do trabalho.** Uma sprint de refatoração aparece no gráfico. Três meses de pressa também.
- **Para a conversa de planejamento.** "A razão de dívida foi de 8% para 12% no semestre" é um dado, não uma impressão.
- **Para notar cedo.** Um ponto fora da curva pede uma pergunta enquanto ainda é barato responder.

O `G3` barra o que cada branch piora; a tendência mostra o resultado somado de todas elas.

### Como funciona

O histórico mora num arquivo do próprio repositório do produto: `depsnitch-historico.json`, na raiz. Cada ponto é um commit, com a data do commit, a nota, a razão de dívida e as contagens.

Por ficar no repositório, o histórico:

- viaja com o código: quem clona tem a série inteira;
- é o mesmo para todo mundo, e não depende de servidor nem da máquina de ninguém;
- muda por merge request, como o resto.

O depsnitch **não grava o ponto sozinho**. Você pede, e depois faz commit do arquivo.

### Passo a passo

**1. Esteja na branch principal, atualizada e sem nada pendente.** O ponto é do commit em que você está.

```powershell
git checkout main
git pull
```

**2. Rode o depsnitch pedindo o registro:**

```powershell
python -m depsnitch executar --historico
```

No fim da corrida aparece:

```
[depsnitch] historico: ponto do commit 1a2b3c4d5e6f gravado em ...\depsnitch-historico.json. Faca commit desse arquivo: git add depsnitch-historico.json
```

**3. Faça commit do arquivo**, numa branch e por merge request, como qualquer mudança:

```powershell
git checkout -b registra-ponto-do-historico
git add depsnitch-historico.json
git commit -m "chore: registra o ponto do historico de arquitetura"
git push -u origin registra-ponto-do-historico
```

**4. Veja o resultado.** A partir do segundo ponto, toda corrida mostra o cartão **Tendência** na aba Arquitetura.

### Na esteira de CI: o histórico fora do repositório

A esteira não commita no repositório do time. Para a tendência aparecer no relatório do CI, o histórico mora fora dele, num arquivo que a própria esteira guarda de uma corrida para a outra (o artefato do último job da branch principal, por exemplo):

```
python -m depsnitch executar --historico-arquivo <caminho>/historico.json
```

- **A tendência vem desse arquivo**, e não do `depsnitch-historico.json` commitado, que é ignorado quando a opção é usada.
- **No fim, o depsnitch grava nele o ponto desta corrida.** Se o arquivo ainda não existe, ele é criado, com a pasta: é a primeira corrida da série.
- **Arquivo que não serve** (editado à mão, cortado) não é sobrescrito, igual ao `--historico`. A esteira vê a linha `historico: nao registrei o ponto` e o arquivo continua como estava.

A régua, a data do commit e o que entra no ponto são os mesmos do `--historico`. A opção vale com e sem `--perfil`, mas não junto com `--historico`: um dos dois. Quem baixa e guarda o arquivo entre os jobs é a esteira.

### Quando registrar

Escolha um ritmo e mantenha. Os que funcionam:

| ritmo | para quem |
|---|---|
| a cada release | produto com versão marcada |
| no fim de cada sprint | time com sprint de duas semanas |
| uma vez por mês | produto mais parado |

Não registre a cada commit: o arquivo cresce e o gráfico vira ruído. Um ponto ocupa cerca de 1 KB.

Registrar duas vezes o mesmo commit não duplica: o ponto é trocado.

### Como ler o cartão

```
Desde 2026-03-02, a razão de dívida subiu: de 8,1% para 11,4%.
São 6 ponto(s) do depsnitch-historico.json deste repositório, mais esta corrida.
```

- **O desenho** mostra a razão de dívida, um ponto por registro, do mais antigo para o mais novo. O último ponto é a corrida que você acabou de fazer. Passe o mouse num ponto para ver a data, o commit e a nota.
- **A tabela** traz, para cada ponto, a nota, a razão, a dívida em tempo, as linhas lógicas e as contagens: ciclos, métodos e tipos acima do limiar, ligações proibidas.
- **A frase** compara a corrida de agora com o ponto mais antigo medido com a mesma régua.

Olhe a razão, e não só a dívida em tempo. Um produto que cresce acumula mais minutos de dívida mesmo ficando melhor; a razão desconta o tamanho.

### "Régua diferente"

Cada ponto guarda a régua com que foi medido: os limiares, os números da conta da dívida e quantas regras de camada o repositório tinha.

Se você apertar um limiar ou criar uma regra, os pontos antigos passam a aparecer com a marca **régua diferente**. Eles continuam no gráfico, mas a frase de comparação os ignora: a diferença deles para os novos pode ser da régua, e não do código.

Por isso vale decidir os limiares e as regras cedo, e mexer pouco depois. Quando mexer, a série "recomeça" a partir dali.

### Deu problema

| o que aparece | o que aconteceu | o que fazer |
|---|---|---|
| `Este repositório ainda não tem histórico` | o commit analisado não tem o `depsnitch-historico.json` | siga o passo a passo acima. Se você já rodou com `--historico`, faltou o commit do arquivo |
| `Não consegui ler o histórico: depsnitch-historico.json nao e JSON valido` | o arquivo foi editado à mão, ou um conflito de merge deixou marcas dentro dele | resolva o conflito ficando com os pontos dos dois lados, ou restaure a versão anterior com `git checkout main -- depsnitch-historico.json` |
| `historico: nao registrei o ponto: ... Corrija ou apague o arquivo` | o arquivo que está na sua pasta não serve, e o depsnitch não grava por cima | o mesmo da linha acima |
| `historico: nao registrei o ponto: a etapa estrutura nao terminou` | o build quebrou, ou a etapa `estrutura` não está na lista | corrija o que a etapa disse e rode de novo |
| `--historico so vale sem --perfil` | você usou a forma antiga da linha de comando | rode de dentro do repositório do produto, sem `--perfil` |
| `use --historico ... ou --historico-arquivo ..., nao os dois` | as duas opções na mesma corrida | escolha: `--historico` grava no repositório, `--historico-arquivo` grava fora dele |

O relatório lê o arquivo **do commit analisado**. Um ponto que você acabou de gravar e ainda não commitou não aparece na tabela como ponto; ele aparece como "esta corrida".

Histórico ilegível não derruba nada: o resto da aba sai inteiro, e o cartão diz o motivo.

### No arquivo e no `arquitetura.json`

`depsnitch-historico.json`: `formato` (`depsnitch-historico/1`) e `pontos`. Cada ponto tem `data` e `commit`; `nota`, `razao`, `dividaMinutos`, `custoDeReescreverMinutos`, `linhasLogicas`, `tipos`, `ciclosDeNamespace`, `namespacesEmCiclo`, `metodosAcimaDoLimiar`, `tiposAcimaDoLimiar`, `ligacoesProibidas`; e `regua`. Não tem usuário, máquina nem caminho.

`arquitetura.json`, campo `tendencia`: `estado` (`comHistorico`, `semHistorico` ou `ilegivel`), `pontos` (os do arquivo, cada um com `outraRegua`) e `atual` (o ponto desta corrida).

O ponto gravado pelo `--historico` também leva `assuntos`: a nota de A a E de cada assunto do painel naquela corrida (`{"seguranca": {"nota": "E", "motivo": "..."}, ...}`). É campo opcional do mesmo formato: ponto antigo, sem ele, continua válido. Serve para a linha "melhorou ou piorou" do painel; ver [`painel.md`](painel.md).

A tendência não entra em gate: ela não reprova a corrida.

### O que mudou no código: métodos e API pública

Na seção **Esta branch**, o cartão **O que mudou no código** compara o código da branch com o do commit base, método a método.

| Número | O que conta |
|---|---|
| **métodos novos** | método que não existia no commit base |
| **métodos alterados** | método cujo corpo mudou. Mudar só de linha, ou mudar outro método do mesmo tipo, não conta |
| **métodos removidos** | método que existia e não existe mais |
| **quebras de API pública** | o que outro projeto podia usar e deixou de poder (veja abaixo) |

**Como sabe que o corpo mudou.** O extrator grava, para cada método, uma impressão digital do código compilado (o IL), incluindo o que o compilador gerou para ele (lambda, `async`, iterador, função local). A impressão não muda quando o método só muda de linha, nem quando o compilador renumera o que gera porque outro método entrou antes. Conferido em 08/12/2026: linhas em branco no começo de todo arquivo não alteram nada; um método novo com lambda em dez classes não altera os outros; mudar uma linha de um método altera só ele.

**API pública** é o que outro projeto pode usar: um tipo público (se for aninhado, o de fora também tem de ser) e, dentro dele, os métodos públicos e protegidos. Quebra é:

| O que aconteceu | Por que quebra |
|---|---|
| tipo removido | quem usava não compila |
| tipo deixou de ser público | quem usava não enxerga mais |
| método removido ou com a assinatura trocada | trocar o tipo de um parâmetro, ou acrescentar um, é a mesma coisa que remover para quem chama |
| método deixou de ser visível fora do assembly | quem chamava não enxerga mais |

Para um produto que ninguém referencia (uma API, um executável), quebra de API pública só importa se outro projeto da mesma solution usa o tipo. Para uma biblioteca, é o que obriga a subir a versão maior.

**O que fica de fora:** tipo gerado por ferramenta, método que o compilador escreveu inteiro (acessor de propriedade automática, membros de record) e projeto de teste.

**Método renomeado** aparece como um removido e um novo: o depsnitch não adivinha que é o mesmo.

No `arquitetura.json`, o campo `mudancasDeCodigo` traz `estado`, os `totais` e as quatro listas (até 200 itens cada), com assembly, tipo, método e, quando há, arquivo e linha. Sem commit base, `estado` é `semBase`. Se o commit base foi lido por uma versão do extrator que não grava a impressão, os alterados não saem e `estado` é `semCorpoNaBase`.

Não entra em gate. É para o revisor saber onde olhar, e para quem mantém uma biblioteca saber o que deixa de compilar.

### Métodos privados que ninguém chama

No fim de **Onde mexer**, o cartão **Métodos privados que ninguém chama** lista o código morto que dá para afirmar com segurança: método privado sem nenhuma chamada no próprio tipo. Privado só pode ser chamado de dentro do tipo, e o extrator já junta a cada método o que o compilador gerou para ele, inclusive quem o passa como delegate (`+=`, `Select(Metodo)`).

Ficam de fora: o que o compilador escreveu, construtor, finalizador e implementação explícita de interface (o nome tem ponto, e quem chama é a interface).

**O que escapa:** método chamado por reflexão, pelo nome num texto. Se a lista apontar um desses, ele não é morto: deixe uma chamada explícita, ou ignore o item.

**O que ainda não está aqui:** tipo e método público ou interno sem uso. Esses podem ser chamados por injeção de dependência, por rota de API ou por outro produto, e a lista teria muito falso positivo.

No `arquitetura.json`: `metodosSemChamada` (tipo, método, assembly, arquivo, linha e linhas lógicas) e `resumo.metodosSemChamada`. Não entra na dívida nem em gate.

### Código duplicado

**Para que serve.** Achar o método copiado. Quem corrige um defeito numa cópia e esquece a outra deixa o defeito vivo; é o item de duplicação que o NDepend tem.

**Onde fica.** Em **Onde mexer**, depois dos arquivos que mudam juntos.

**Como é achado** (decisão de 10/12/2026). O extrator lê o corpo de cada método no fonte e troca cada nome (variável, parâmetro, campo, método chamado) por um marcador, e cada valor fixo (número, texto) por outro. O que sobra são as palavras da linguagem e a pontuação. Dois métodos com a mesma sequência são cópia um do outro. Entram:

- a **cópia exata** e a **cópia com nomes e valores trocados**;
- métodos de **10 linhas lógicas ou mais**: método curto repetido (`return Math.Round(valor, 2);`) é normal e não conta;
- só **C#**, e só o código escrito por alguém: o que o compilador ou uma ferramenta gerou fica de fora.

**O que não é achado.** Cópia com uma linha a mais ou a menos, ou com um `if` trocado de lugar: a sequência muda. Também não olha o front.

**Como ler.** Cada linha da tabela é um grupo de métodos iguais, com tipo, método, arquivo e linha de cada um; o grupo que mais linhas repete vem primeiro. A correção costuma ser tirar o corpo para um lugar só e chamar dos dois.

No `arquitetura.json`: `codigoDuplicado` (cada grupo com `linhasLogicas` e `metodos`: tipo, método, assembly, arquivo, linha e linhas lógicas), `resumo.gruposDeCodigoDuplicado` e `resumo.metodosDuplicados`. No `estrutura.json` do extrator, cada método traz `formaDoCorpo`, o hash da sequência. Não entra na dívida nem em gate.

## Linha de base

A linha de base responde a uma pergunta: **o que esta branch mudou na arquitetura?** Para responder, o depsnitch precisa saber como o produto estava antes da branch.

**Você não precisa fazer nada.** O depsnitch descobre sozinho o commit em que a sua branch saiu da principal, lê o produto nesse commit e guarda o que leu em cache, na sua máquina.

### O que acontece numa corrida

1. O depsnitch acha a **branch principal**: a que o remoto aponta (`origin/HEAD`). Se o repositório não diz, ele usa a primeira que existir entre `origin/main`, `origin/master`, `main` e `master`.
   - **Exceção:** se a branch apontada não é `main` nem `master` e o commit analisado já está nela, o depsnitch tenta `main` e `master` antes de desistir. Acontece quando o repositório foi copiado de uma pasta que já estava na branch analisada: na cópia, `origin/HEAD` é essa branch.
2. Acha o **commit base**: o ponto em que a sua branch saiu da principal (`git merge-base`).
3. Lê o produto nesse commit, numa cópia à parte: compila e roda o extrator, como faz com o seu commit.
4. Guarda o resultado em cache. Nas próximas corridas com a mesma base, o passo 3 não se repete.
5. Calcula a arquitetura da base **com as camadas, as regras e os limiares da sua branch**, e grava em `arquitetura-base.json`, ao lado do `arquitetura.json`.

O passo 5 é o que torna a comparação justa: se você apertou um limiar ou criou uma regra na branch, a base é medida com a mesma régua.

Com as duas arquiteturas lado a lado, o depsnitch **compara** as regras de dependência proibida: cada ligação que quebra uma regra sai marcada como nova (a branch criou) ou existente (a branch herdou), e o que saiu aparece como corrigido. Como ler isso está em [`camadas.md`](camadas.md), "O que a sua branch mudou". Ele compara também os **ciclos entre namespaces** (quem entrou em ciclo nesta branch e quem saiu; "Ciclo novo", acima) e os **limiares** (que método ou tipo passou de um limiar nesta branch, e qual já passava e piorou; "Limiar", acima). Para qualquer um dos três reprovar a corrida, o repositório liga o gate `G3` ([`camadas.md`](camadas.md), "Barrar o merge: o gate G3").

### O que você vê

No relatório, aba **Arquitetura**, cartão **O que esta branch mudou**. No terminal o motivo só aparece na linha do G3, quando o gate está ligado:

| você vê | o que quer dizer |
|---|---|
| `Linha de base: commit 1a2b3c4d5e6f, de onde esta branch saiu de origin/main (lida agora...)` | a base foi lida nesta corrida. A corrida demora mais, uma vez |
| `Linha de base: commit 1a2b3c4d5e6f ... (lida do cache desta máquina)` | a base veio do cache. Sem custo |
| `Sem linha de base: o commit analisado ja esta em origin/main` | você rodou na própria branch principal. Não há branch para comparar; é o esperado |
| `Sem linha de base: o commit analisado ja esta em origin/<branch>, que o repositorio aponta como branch principal, e nao achei main nem master...` | o repositório veio de uma pasta que estava na própria branch analisada, e a principal dele não se chama `main` nem `master`. Rode a partir de um repositório em que `origin/HEAD` aponte para a principal (`git remote set-head origin -a`) |
| `Sem linha de base: nao achei a branch principal do repositorio` | o repositório não tem `origin/HEAD`, `main` nem `master` |
| `Sem linha de base: o commit base ... nao tem a solution ...` | a solution foi criada ou renomeada na branch |
| `Sem linha de base: nao consegui ler o commit base ...` | a base não compila, ou o extrator falhou nela. O motivo vem junto |

**Sem linha de base não é erro.** A análise do seu commit sai inteira, e o relatório diz que nada foi comparado. O depsnitch nunca finge que comparou.

No `arquitetura.json`, o campo `comparacao` diz se houve comparação (`comparado` ou `semBase`), os totais de ligações novas, existentes e corrigidas, os namespaces que entraram e saíram de ciclo, e quantos métodos e tipos cruzaram um limiar, pioraram ou saíram dele. O campo `linhaDeBase` traz o resto: `estado` (`comBase` ou `semBase`) e, conforme o caso, `commit`, `ramo`, `origem` (`cache` ou `calculada`) ou `motivo`.

### Quanto custa

A primeira corrida de cada commit base paga um build a mais. Num produto de mil tipos, medido: 47 segundos na primeira corrida, 20 nas seguintes.

### Onde fica o cache, e como apagar

| sistema | pasta |
|---|---|
| Windows | `%LOCALAPPDATA%\depsnitch\linhas-de-base` |
| Linux e macOS | `~/.cache/depsnitch/linhas-de-base` (ou `$XDG_CACHE_HOME/depsnitch/linhas-de-base`) |
| qualquer um | a pasta que estiver na variável de ambiente `DEPSNITCH_CACHE` |

Há um arquivo por commit base. Ele guarda o que o extrator leu daquele commit: nomes de tipos, métodos e dependências, com caminhos relativos ao repositório. Não guarda código-fonte.

**Apagar é sempre seguro.** A próxima corrida lê a base de novo. Apague a pasta se quiser liberar espaço: cada arquivo tem alguns megabytes.

```powershell
Remove-Item -Recurse "$env:LOCALAPPDATA\depsnitch\linhas-de-base"
```

O cache vale para o mesmo commit base, a mesma solution e a mesma versão do extrator do depsnitch. Mudou qualquer um dos três, a base é lida de novo. Mudar o `.depsnitch.yml` **não** invalida o cache: o que fica guardado são os fatos do commit, e as regras são aplicadas na hora.

### Perguntas comuns

**Minha branch está atrás da principal. A base é a ponta da principal?** Não. É o commit de onde a sua branch saiu. O que outras pessoas mergearam depois não entra na comparação, e não vira "culpa" da sua branch.

**Fiz `git fetch` e a principal andou. Muda alguma coisa?** Só se você fizer merge ou rebase. A base é o ponto de saída da sua branch.

**Preciso estar conectado?** Não. O depsnitch usa o que já está no seu repositório local.

## O que esta etapa não vê

Está escrito também no `naoCobre` de cada `arquitetura.json`.

- **`nameof(X)` e constante de outro tipo:** o compilador troca pelo valor, e não sobra referência no binário.
- **Reflexão, `dynamic` e injeção de dependência configurada por texto.**
- **Tipo declarado com `file`** (C# 11): o nome que o compilador dá faz ele ser tratado como código gerado.
- **Lambda, `async`, iterador ou função local em método com sobrecarga:** o código gerado é somado a todas as sobrecargas de mesmo nome.
- **Complexidade de método `async` ou iterador:** no binário, os desvios ficam na máquina de estados, e o número sai baixo.
- **Código de `Program.cs` sem classe declarada:** entra. O compilador cria a classe `Program`, que aparece no namespace global (nome vazio no JSON, "(namespace global)" no relatório). É por ela que um serviço registrado só na inicialização aparece como usado.
- **Código gerado por ferramenta** (cliente de serviço gerado, saída de `[GeneratedRegex]`): entra no grafo e nas métricas dos pacotes, porque outros tipos dependem dele, mas sai das listas de "tipos que merecem olhar". No JSON cada tipo traz `gerado`, e os pacotes e o resumo trazem `tiposGerados`. O depsnitch reconhece pelo atributo `[GeneratedCode]`, no tipo ou em quem o contém; código gerado sem marca nenhuma, como entidades de scaffold do EF Core, conta como escrito à mão.
- **Projeto de teste:** fica fora das métricas de propósito. Um projeto de teste depende do produto inteiro, e faria todo assembly parecer mais estável do que é.

## Deu problema

| o que apareceu | por quê | como resolver |
|---|---|---|
| `build falhou (rc=...)` | o produto não compila; sem binário não há o que ler | o autor corrige (o G1 também vai reprovar) |
| `nao consegui compilar o extrator` | faltou rede para o NuGet na primeira vez, ou não há SDK do .NET 8 ou mais novo | confira a rede e o `dotnet --list-sdks`, e rode de novo |
| `Sem assembly compilado: <projeto>` | um projeto da solution não gerou DLL | veja se ele está fora da configuração de build da solution |
| `sem PDB` na observação | o projeto compila sem símbolos | as métricas saem, mas sem arquivo, linha e linhas lógicas |
| `saida incoerente do extrator` | o arquivo lido não é o desta corrida | rode de novo; se repetir, é defeito do depsnitch |

## Para quem mantém o depsnitch

- Tendência: `depsnitch/historico.py` (o ponto, ler e registrar o arquivo), `__main__.registrar_no_historico` (a opção `--historico`) e `relatorio_arquitetura.tendencia_html`. Decisão: ADR-0028.
- Dívida: `depsnitch/arquitetura/divida.py` (as fórmulas, cada uma com a regra do NDepend de onde veio) e `relatorio_arquitetura.divida_html`. Decisão: ADR-0027.
- Pontos quentes: `depsnitch/arquitetura/mudancas.py` (a leitura do `git log` e o cruzamento, funções puras) e `etapa_estrutura.pontos_quentes_do_repositorio`. Decisão: ADR-0056.
- Mapa de calor: `depsnitch/relatorio_calor.py`. A conta dos retângulos é o `DepsnitchCalor` (JavaScript puro), testado pelo Node em `testes/test_relatorio_calor.py`. Decisão: ADR-0055.
- Mapa de dependência: `depsnitch/relatorio_mapa.py`. O Python prepara o dado (`dados`) e a moldura; a conta do desenho é o `DepsnitchMapa` (JavaScript puro, sem página), testado pelo Node em `testes/test_relatorio_mapa.py` (sem Node, esses testes são pulados). Decisão: ADR-0046.
- Linha de base: `depsnitch/linha_de_base.py` (qual é o commit base, chave e pasta do cache) e `depsnitch/etapa_estrutura.py` (`ler_produto`, `estrutura_da_base`). Decisões: ADR-0005 e ADR-0022.


| peça | onde | o que faz |
|---|---|---|
| extrator | `estrutura/Depsnitch.Estrutura` (C#, Mono.Cecil) | lê o binário e grava **fatos**. Não calcula métrica derivada |
| contador de fonte | `estrutura/Depsnitch.Estrutura/Fonte.cs` (Roslyn, só sintaxe) | conta a complexidade de fonte do método que o PDB aponta. Não carrega projeto nem solution |
| métricas | `depsnitch/arquitetura` (Python, funções puras) | calcula tudo o que é derivado. Cada fórmula tem a fonte no docstring e um teste com valor feito à mão |
| etapa | `depsnitch/etapa_estrutura.py` | build, descoberta das DLLs, chamada do extrator e prova de leitura |
| fixture | `testes/fixtures/arq` | solution mínima com o grafo esperado escrito à mão em `testes/test_arquitetura.py` |

Mudou o extrator ou a fixture? Regrave e explique a diferença no commit:

```powershell
.venv\Scripts\python -m testes.gravar_estrutura
$env:DEPSNITCH_TESTE_DOTNET = "1"; .venv\Scripts\python -m pytest testes/test_etapa_estrutura.py
```

As definições das métricas seguem a documentação do NDepend (<https://www.ndepend.com/docs/code-metrics>) e Robert C. Martin. Onde o depsnitch se afasta, o docstring da função diz onde e por quê.
