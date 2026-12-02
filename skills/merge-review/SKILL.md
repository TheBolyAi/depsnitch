---
name: merge-review
description: Revisar um merge/MR antes de integrar, com veredito de APROVA ou REPROVA e o porquê de cada um. Roda no terminal do Daniel, nunca no CI (o GitLab não tem runner). Use quando o usuário pedir "revisa esse merge", "olha essa diff", "posso mergear?", "code review disso", "revisa o MR do Torini", "essa branch está pronta pra main?", "analisa o que mudou antes de subir". Também aplica antes de qualquer merge que o próprio Claude for propor. Cobre verificação factual (a afirmação bate com o código?), superfície de risco (o que muda no runtime, qual o rollback) e qualidade com catraca (só o que a diff introduz ou piora). Mede com o depsnitch em vez de opinar.
---

# Revisão de merge — AgentFlow

Decide se uma diff entra. **Veredito obrigatório**, com o porquê escrito — tanto no aprova quanto no
reprova.

**Roda:** terminal, antes de abrir o MR.
**Não roda:** CI. O GitLab da TP não tem runner e não tem licença para approval rule. Sem fingir
que tem.

---

## Regra zero — o veredito vem de comando executado, não de leitura

Toda afirmação deste relatório tem que ter atrás dela um comando que **você rodou nesta sessão** e
cuja saída você viu. Ler a diff e achar que está certo não é revisão.

- "o campo é lido" → o `grep` que provou, com o resultado colado
- "os testes passam" → a linha `Passed!` do `dotnet test`
- "não aumenta warning" → dois números medidos **do mesmo jeito**, hoje
- não deu para verificar? Escreva **`NAO VERIFICADO`** no achado. Não preencha com plausibilidade.

Um relatório com um `NAO VERIFICADO` honesto vale mais do que um verde inteiro que ninguém checou.

---

## Por que esta skill não é sobre SOLID

Levantamento do dia 04/08/2026 — o que custou tempo de verdade:

| o que quebrou | revisão de SOLID/clean arch pegaria? |
|---|---|
| correção existia em branch não mergeada (`bb11352`) | ❌ |
| card `9098` dizia "O QUE FOI FEITO" com código fora da main | ❌ |
| cinco campos de portal que ninguém lia | ❌ |
| doc de transferência contradizendo o código desde a origem | ❌ |
| `9026` com premissa invertida bloqueando 10 cards | ❌ |
| dois segredos vivos no fonte e no bundle | ✅ só com secret scanning |
| teto de dreno herdado do contexto errado | 🟡 se alguém perguntasse "por que esse número?" |

**Seis de sete eram sobre a verdade, não sobre a forma.** Por isso a ordem das seções é A → B → C, e
não o contrário. Uma skill que abre com SOLID gera 500 achados no `SipGatewayService` de 9.700 linhas
e em duas semanas ninguém lê.

---

## Passo 0 — estabelecer o terreno

```bash
git -C <repo> fetch --all --prune
BASE=$(git -C <repo> merge-base origin/main <branch>)
git -C <repo> log --oneline $BASE..<branch>          # o que a branch traz
git -C <repo> log --oneline <branch>..origin/main    # o que a branch NAO tem
git -C <repo> diff --stat $BASE..<branch>
```

> ⚠️ **Use três pontos, ou `merge-base` explícito.** `git diff main <branch>` (dois pontos) mistura
> o que **a main ganhou** com o que a branch mudou. Numa branch 34 à frente e 5 atrás — situação real
> em 04/08 — isso põe commit de outra pessoa no seu relatório e você revisa o que não é seu.

Antes de revisar, diga em uma linha: **N commits, N arquivos, +N/-N linhas, e quantos commits a
branch está atrás.** Se estiver atrás, a ordem segura é sempre **`main` → branch primeiro**: o
conflito se resolve no terreno da branch, com os testes para provar. Resolver na main quebra a main.

---

## Seção A — Verificação factual

A que pega os erros reais. Rode **todas**; cada uma tem um comando.

### A1. Toda afirmação do MR/card é conferida contra o código

Pegue cada frase do MR ou do card que afirma um fato ("passa a usar X", "o timeout agora é 25s",
"corrige o Y") e confirme em `arquivo:linha`. A frase que não bate vira **REPROVA**.

### A2. Campo de configuração novo tem consumidor comprovado

```bash
git -C <repo> diff $BASE..<branch> | grep -E '^\+.*"[A-Z][A-Za-z]+"\s*:' # candidatos
grep -rn "NomeDoCampo" <repo> --include=*.cs --include=*.ts             # quem le
```

Só conta consumidor **que executa**: leitura em `IConfiguration`, binding em classe de options que
é injetada. Aparecer só no `appsettings` e no DTO **não é consumidor**.

> ⚠️ Em 04/08 apareceram **cinco campos do portal** que ninguém lia. O operador mexia, salvava, e
> nada acontecia — o pior tipo de defeito, porque parece configuração e é decoração.

### A3. Flag nova: o "off" é byte a byte o comportamento anterior?

Achou `if (flag)` novo? Leia o caminho do `else` e responda **explicitamente**: com a flag desligada,
o código executa exatamente o que executava antes do commit? Se houver qualquer diferença — ordem de
chamada, log a mais, alocação — a flag **não é reversível**, e isso muda o rollback da seção B.

> ⚠️ Precedente: `interruptibility="blocked"` **sem `when`** bloqueava tudo. O "off" não era o
> anterior, e ninguém tinha olhado.

### A4. Card citado diz "feito"? Então o commit tem que estar alcançável da main

```bash
git -C <repo> branch -a --contains <commit> | grep -E 'main$'
```

Vazio = o card mente. Em 04/08 isso custou um dia no MetLife: a correção existia, em branch parada.

### A5. Doc alterado aponta para linha que existe?

Todo `arquivo:linha` citado em `.md` tocado pela diff: o arquivo existe e a linha diz aquilo?
Doc que contradiz o código é pior que doc ausente — foi o caso do doc de transferência.

---

## Seção B — Superfície de risco

O que muda quando isso roda em ligação de verdade.

1. **Flags nos valores de PRODUÇÃO, não nos defaults do código.** O default do `appsettings` do repo
   não é o que está no `.env` do 102/103. Se não der para conferir o valor de produção, escreva
   `NAO VERIFICADO — valor de producao desconhecido`.
2. **Rollback: qual é, e quanto tempo leva.** Flag (segundos), imagem anterior (minutos), revert +
   build (dezenas de minutos). Se a resposta for "não tem", isso é achado de risco alto.
3. **Caminho quente.** Toca thread de RTP (janela de 20 ms), handler de evento do VoiceLive, ou
   parsing por pacote? Alocação e log nesses pontos custam. Precedente: use-after-free do GTCRN na
   thread de RTP.
4. **Teste que exercita o comportamento novo** — ou declaração explícita de que não existe.
   Suíte verde sem teste do que mudou é suíte que não viu a mudança.

> ⚠️ **Teste que reimplementa a lógica não é cobertura.** Registrado em 30/07: o teste do som de
> fundo repetia o cálculo em vez de chamar o código, e passou verde enquanto 2 dos 3 caminhos reais
> continuavam quebrados.

---

## Seção C — Qualidade, com catraca

**Só entra no relatório o que a diff INTRODUZ ou PIORA.** Código que a diff apenas encosta fica de
fora, mesmo sendo ruim.

Sem essa trava a régua morre na primeira semana: hoje quase tudo reprovaria, todo MR nasceria
vermelho, e em duas semanas ninguém lê o relatório. A catraca faz a qualidade subir de forma
monotônica sem travar entrega.

O que olhar no código **novo**: responsabilidade única de verdade (método novo de 300 linhas),
dependência de infra vazando para dentro do domínio, duplicação do que já existe no repo, nome que
mente sobre o que a coisa faz.

> ⚠️ Rótulo que mente é achado de seção A, não de C. Precedente: `sip-voice-live-pure` que não era
> puro, e `RuntimeMode = "hybrid"` comparado contra `"voice-live-hybrid"` — a policy nunca rodou.

---

## A medição — depsnitch, e por que sempre nos dois lados

A catraca precisa de número. O número vem do `depsnitch` (`E:\Teleperformance CRM SA\Arquitetura\Fontes\depsnitch`),
que roda contra **clone limpo**, nunca contra o worktree.

**Meça os dois lados agora, na mesma máquina, com a mesma versão do depsnitch:**

```bash
cd "E:/Teleperformance CRM SA/Arquitetura/Fontes/depsnitch"
REPO="E:/Teleperformance CRM SA/Arquitetura/Fontes/AgentFlowMonolitico/agentflow"

python -m depsnitch executar --perfil agentflow --so testes --repo "$REPO" --ref <merge-base>
python -m depsnitch executar --perfil agentflow --so testes --repo "$REPO" --ref <branch>
```

> ⚠️ **Nunca compare contra um número anotado antes.** Baseline guardada não carrega o método com
> que foi tirada, e método diferente dá número diferente **no mesmo commit**. Medido em 04/08 contra
> `0056375`, mesma árvore, mesmo código:
>
> | build | linhas cruas | distintas |
> |---|---|---|
> | árvore limpa, `--no-incremental` | 84 | **41** |
> | árvore já compilada, incremental | 4 | 1 |
> | árvore já compilada, `--no-incremental` | 84 | **41** |
>
> A linha do meio é o que acontecia quando o `sast-dotnet` compilava o clone antes: o MSBuild pulava
> os projetos já atualizados e os warnings deles nunca eram impressos. **95% de queda por ordem de
> execução, zero linha de código.** Uma catraca ancorada nesse 4 aprovaria qualquer regressão em
> silêncio. Corrigido em `f0833b4` (`--no-incremental` + contagem de distintos), mas a regra fica:
> dois números tirados hoje, ou nenhum número.

Referência atual: **41 warnings distintos** e **625 testes verdes** em `0056375`.

Para o relatório completo (segredo, SAST, dependência, SBOM), rode sem `--so`. Leva dezenas de
minutos e é isso mesmo — é o retrato do nível, não um gate de MR.

> ⚠️ Sem `DEPSNITCH_GIT_TOKEN` no ambiente o clone do GitLab falha (`terminal prompts disabled`). Use
> `--repo` com o caminho local: continua sendo clone limpo, mas só enxerga o que o local já buscou —
> então `git fetch` antes, sempre.

---

## Os oito REPROVA

Qualquer um destes, sozinho, reprova. Sem ponderação, sem "mas o resto está bom".

| # | condição | como conferir |
|---|---|---|
| 1 | **segredo novo** na diff | `gitleaks` / etapa `segredos` do depsnitch |
| 2 | **teste vermelho** | `Failed: 0` na saída do `dotnet test` |
| 3 | **build quebrado** | código de saída do `dotnet build` |
| 4 | **warnings distintos aumentaram** | dois runs de hoje, mesmo método (acima) |
| 5 | **afirmação do MR contradita pelo código** | A1 |
| 6 | **campo de config sem consumidor** | A2 |
| 7 | **flag cujo "off" não é idêntico ao anterior** | A3 |
| 8 | **card diz "feito" com commit não alcançável da main** | A4 |

Tudo o mais é achado com severidade, não bloqueio.

---

## O relatório

Sempre nesta ordem. **Veredito primeiro** — quem lê quer saber se pode mergear.

```
VEREDITO: APROVA | REPROVA
  <uma frase dizendo por quê. No aprova também — "aprovado" sem motivo não ensina nada.>

TERRENO
  <branch> · N commits · N arquivos · +N/-N · N commits atras da main

REPROVA POR   (some quando aprova)
  [n] <condicao> — <evidencia com arquivo:linha ou saida de comando>

A. FACTUAL      <achado ou "conferido: A1-A5 sem divergencia">
B. RISCO        <flags em producao, rollback e tempo, caminho quente, teste do novo>
C. QUALIDADE    <so o que a diff introduz ou piora; "nada" e uma resposta legitima>

MEDIDO
  warnings distintos: <base> -> <branch>   testes: <n> verdes
  <os dois medidos hoje, mesmo metodo>

NAO VERIFICADO
  <o que voce nao conseguiu conferir e por que. Vazio e otimo; omitir e desonesto.>
```

No **APROVA**, escreva o porquê com a mesma seriedade do reprova: o que foi conferido e o que
justifica a confiança. Foi pedido explicitamente em 04/08 — "ambos com descrição e porquês".

---

## Depois do veredito

- **A aprovação do merge é do Daniel.** A skill dá veredito; quem integra é ele. Não rode `git merge`
  nem `git push` por conta própria.
- Ordem quando a branch está atrás: **`main` → branch**, resolver conflito lá, testes verdes, e só
  então branch → main.
- Merge de terceiro (Torini, Thiago) vai **sozinho**, num MR só dele, para o diff ficar legível.
- ⚠️ Merge do Thiago em `CriarAgentesPage.tsx` conflita sempre no mesmo ponto, por causa do
  `resetForm` removido.
- Decisão técnica mora no **repo** (commit + `docs/`). O Obsidian **aponta** para o repo, nunca copia
  — senão viram duas verdades, que foi exatamente o problema do doc de transferência.

---

## Sincronia deste arquivo

Canônico: `skills/merge-review/SKILL.md` **no repo do depsnitch**. `~/.claude/skills/merge-review` é uma
junction para cá — é o mesmo arquivo, não uma cópia. Se um dia a junction virar cópia de verdade,
o repo é que manda.
