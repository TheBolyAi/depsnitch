---
name: merge-review
description: Revisar um merge request antes de integrar, com veredito de APROVA ou REPROVA e o porquê de cada um. Roda no terminal de quem revisa, antes do merge. Use quando pedirem "revisa esse merge", "olha essa diff", "posso mergear?", "code review disso", "essa branch está pronta pra main?", "analisa o que mudou antes de subir". Também vale antes de qualquer merge que o próprio agente for propor. Cobre verificação factual (a afirmação bate com o código?), superfície de risco (o que muda quando roda, qual o rollback) e qualidade com catraca (só o que a diff introduz ou piora). Mede com o depsnitch em vez de opinar.
---

# Revisão de merge

Decide se uma diff entra. **Veredito obrigatório**, com o porquê escrito, tanto no aprova quanto no reprova.

**Roda:** no terminal de quem revisa, antes do merge.
**Não substitui:** a esteira. Se o repositório tem CI, esta revisão vem antes dele, não no lugar.

Este arquivo é um modelo. Copie para a pasta de skills do seu agente e troque os exemplos (`Loja`, os caminhos) pelos do seu produto.

---

## Regra zero: o veredito vem de comando executado, não de leitura

Cada afirmação do relatório aponta para o que a provou:

- "o teste passa" → a saída do `dotnet test`
- "o campo é lido" → o `grep` que provou, com o resultado colado
- "não há segredo novo" → a etapa `segredos` do depsnitch

Não deu para verificar? Escreva **`NAO VERIFICADO`** no achado. Não preencha com plausibilidade.

Um relatório com um `NAO VERIFICADO` honesto vale mais do que um verde inteiro que ninguém checou.

---

## Por que esta revisão não começa por SOLID

O que costuma custar tempo de verdade num produto em andamento:

| o que quebra | uma revisão de SOLID pegaria? |
|---|---|
| a correção existe, mas numa branch que nunca entrou | não |
| o card diz "feito" e o código está fora da `main` | não |
| campo de configuração que ninguém lê | não |
| documento que contradiz o código | não |
| segredo no fonte | só com varredura de segredo |
| número mágico herdado de outro contexto | só se alguém perguntar "por que esse número?" |

**Quase tudo é sobre a verdade, não sobre a forma.** Por isso a ordem das seções é A, B, C. Uma revisão que abre com SOLID gera centenas de achados num arquivo grande e em duas semanas ninguém lê.

---

## Passo 0: estabelecer o terreno

```bash
git -C <repo> fetch --all --prune
BASE=$(git -C <repo> merge-base origin/main <branch>)
git -C <repo> log --oneline $BASE..<branch>          # o que a branch traz
git -C <repo> log --oneline <branch>..origin/main    # o que a branch NAO tem
git -C <repo> diff --stat $BASE..<branch>
```

> **Use o `merge-base`, ou três pontos.** `git diff main <branch>` (dois pontos) mistura o que **a main ganhou** com o que a branch mudou. Numa branch atrasada, isso põe commit de outra pessoa no seu relatório.

Antes de revisar, diga em uma linha: **N commits, N arquivos, +N/-N linhas, e quantos commits a branch está atrás.** Se estiver atrás, a ordem segura é **`main` → branch primeiro**: o conflito se resolve no terreno da branch, com os testes para provar.

---

## Seção A: verificação factual

A que pega os erros reais. Rode **todas**; cada uma tem um comando.

### A1. Toda afirmação do MR ou do card é conferida contra o código

Pegue cada frase que afirma um fato ("passa a usar X", "o timeout agora é 25 s", "corrige o Y") e confirme em `arquivo:linha`. A frase que não bate vira **REPROVA**.

### A2. Campo de configuração novo tem consumidor comprovado

```bash
git -C <repo> diff $BASE..<branch> | grep -E '^\+.*"[A-Z][A-Za-z]+"\s*:'   # candidatos
grep -rn "NomeDoCampo" <repo> --include=*.cs --include=*.ts               # quem lê
```

Só conta consumidor **que executa**: leitura em `IConfiguration`, binding em classe de options que é injetada. Aparecer só no `appsettings` e no DTO **não é consumidor**. Campo que ninguém lê é o pior tipo de defeito: parece configuração e é decoração.

### A3. Flag nova: o "desligado" é exatamente o comportamento anterior?

Achou `if (flag)` novo? Leia o caminho do `else` e responda **explicitamente**: com a flag desligada, o código executa o que executava antes do commit? Qualquer diferença (ordem de chamada, log a mais, alocação) e a flag **não é reversível**, o que muda o rollback da seção B.

### A4. O card diz "feito"? Então o commit tem de estar alcançável da `main`

```bash
git -C <repo> branch -a --contains <commit> | grep -E 'main$'
```

Vazio: o card está errado.

### A5. Documento alterado aponta para linha que existe?

Todo `arquivo:linha` citado em `.md` tocado pela diff: o arquivo existe e a linha diz aquilo? Documento que contradiz o código é pior que documento ausente.

---

## Seção B: superfície de risco

O que muda quando isso roda de verdade.

1. **Flags nos valores de produção, não nos de partida do código.** O `appsettings` do repositório não é o que está no ambiente. Se não der para conferir o valor de produção, escreva `NAO VERIFICADO: valor de producao desconhecido`.
2. **Rollback: qual é, e quanto tempo leva.** Flag (segundos), imagem anterior (minutos), revert e build (dezenas de minutos). Se a resposta for "não tem", é achado de risco alto.
3. **Caminho quente.** A mudança toca código que roda muitas vezes por segundo (laço de mensagens, processamento por pacote, handler de evento)? Alocação e log nesses pontos custam.
4. **Teste que exercita o comportamento novo**, ou declaração explícita de que não existe. Suíte verde sem teste do que mudou é suíte que não viu a mudança.

> **Teste que reimplementa a lógica não é cobertura.** Um teste que repete o cálculo em vez de chamar o código passa verde enquanto o código real continua quebrado.

---

## Seção C: qualidade, com catraca

**Só entra no relatório o que a diff INTRODUZ ou PIORA.** Código que a diff apenas encosta fica de fora, mesmo sendo ruim.

Sem essa trava a régua morre na primeira semana: quase tudo reprovaria, e ninguém leria o relatório. A catraca faz a qualidade subir sem travar a entrega.

O que olhar no código **novo**: método novo enorme, dependência de infraestrutura vazando para o domínio, duplicação do que já existe no repositório, nome que mente sobre o que a coisa faz.

> Nome que mente é achado da seção A, não da C: um rótulo de modo comparado contra outro texto faz a política nunca rodar.

O G3 do depsnitch já faz essa catraca para a arquitetura: dependência proibida nova, namespace que entrou em ciclo, método ou tipo que passou de um limiar. Use o cartão dele em vez de procurar à mão.

---

## A medição: depsnitch, e sempre nos dois lados

A catraca precisa de número, e o número vem do depsnitch, que analisa uma **cópia limpa** do commit, nunca a pasta de trabalho.

**Meça os dois lados agora, na mesma máquina, com a mesma versão do depsnitch:**

```bash
cd <repositório do produto>
git switch --detach <merge-base> && python -m depsnitch executar --so testes
git switch <branch>              && python -m depsnitch executar --so testes
```

Com o `.depsnitch.yml` do produto ligando o G3, uma corrida só na branch já compara a arquitetura com o ponto de onde ela saiu.

> **Nunca compare contra um número anotado antes.** O número guardado não carrega o método com que foi tirado, e método diferente dá número diferente **no mesmo commit**. Exemplo real: contar os warnings de um build incremental, numa árvore já compilada, deu 1 onde o build completo dava 41, porque o MSBuild pula os projetos já atualizados e não imprime os warnings deles. Uma catraca ancorada nesse 1 aprovaria qualquer regressão em silêncio. A regra: dois números tirados hoje, ou nenhum número.

Para o relatório completo (segredos, análise de código, dependências, SBOM, arquitetura), rode sem `--so`. É o retrato do nível do produto, não um gate de merge.

---

## Os oito REPROVA

Qualquer um destes, sozinho, reprova. Sem ponderação, sem "mas o resto está bom".

| # | condição | como conferir |
|---|---|---|
| 1 | **segredo novo** na diff | etapa `segredos` do depsnitch (gate G2) |
| 2 | **teste vermelho** | etapa `testes` do depsnitch (gate G1) |
| 3 | **build quebrado** | etapa `testes` do depsnitch (gate G1) |
| 4 | **warnings distintos aumentaram** | dois runs de hoje, mesmo método (acima) |
| 5 | **afirmação do MR contradita pelo código** | A1 |
| 6 | **campo de configuração sem consumidor** | A2 |
| 7 | **flag cujo "desligado" não é idêntico ao anterior** | A3 |
| 8 | **card diz "feito" com commit fora da `main`** | A4 |

Se o produto liga o G3, a arquitetura que piorou também reprova. Tudo o mais é achado com severidade, não bloqueio.

---

## O relatório

Sempre nesta ordem. **Veredito primeiro**: quem lê quer saber se pode mergear.

```
VEREDITO: APROVA | REPROVA
  <uma frase dizendo por quê. No aprova também: "aprovado" sem motivo não ensina nada.>

TERRENO
  <branch> · N commits · N arquivos · +N/-N · N commits atras da main

REPROVA POR   (some quando aprova)
  [n] <condicao> - <evidencia com arquivo:linha ou saida de comando>

A. FACTUAL      <achado ou "conferido: A1-A5 sem divergencia">
B. RISCO        <flags em producao, rollback e tempo, caminho quente, teste do novo>
C. QUALIDADE    <so o que a diff introduz ou piora; "nada" e uma resposta legitima>

MEDIDO
  warnings distintos: <base> -> <branch>   testes: <n> verdes   gates: <veredito do depsnitch>
  <os dois medidos hoje, mesmo metodo>

NAO VERIFICADO
  <o que voce nao conseguiu conferir e por que. Vazio e otimo; omitir e desonesto.>
```

No **APROVA**, escreva o porquê com a mesma seriedade do reprova: o que foi conferido e o que justifica a confiança.

---

## Depois do veredito

- **Quem aprova o merge é uma pessoa.** A revisão dá veredito; não rode `git merge` nem `git push` por conta própria.
- Ordem quando a branch está atrás: **`main` → branch**, resolver o conflito lá, testes verdes, e só então branch → `main`.
- Merge de terceiro vai **sozinho**, num MR só dele, para a diff ficar legível.
- Decisão técnica mora no **repositório** (commit e `docs/`). Outras anotações apontam para o repositório, nunca copiam: senão viram duas verdades.
