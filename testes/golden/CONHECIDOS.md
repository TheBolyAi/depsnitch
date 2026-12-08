# Comportamentos errados congelados de propósito

A Onda 0 congela o que o depsnitch faz **hoje**, inclusive o que está errado. Cada item abaixo é uma
diferença que uma onda posterior vai produzir **de propósito**. Quando o golden ou um teste mudar,
a mudança tem de estar nesta lista, com a onda que a causou. Nada fora da lista pode mudar.

As notas citadas estão em `prumo-notas-ci-local/` (fora deste repositório).

## Golden `fx-falhas` (harness da Fase 1, em memória)

| caso | hoje | o certo | achado | onda |
|---|---|---|---|---|
| ~~F1 gitleaks, imagem inexistente~~ | **corrigido na Fase 4 dos gates** (prova de leitura): agora `falhou`, "sem prova de leitura" | — | MOD-001 | gates |
| ~~F2 osv, imagem inexistente~~ | **corrigido em 24/11** (prova de leitura do osv, ver o fim deste arquivo): agora `falhou` | — | MOD-001 | 1 |
| ~~F3 semgrep, imagem inexistente~~ | **corrigido em 24/11** (prova de leitura do semgrep): agora `falhou` | — | MOD-001 | 1 |
| ~~F4b osv sem rede~~ | **corrigido em 24/11**: agora `falhou` | — | MOD-001 | 1 |
| ~~F4c semgrep sem rede~~ | **corrigido em 24/11**: agora `falhou` | — | MOD-001 | 1 |
| F5a Roslyn com C# quebrado | `executou`, 0 em 0 regras (o CA5351 some) | `falhou` | MOD-001 | 1 (adiantado pelo ADR-0015, ver o fim deste arquivo) |
| ~~F6b testes em pt-BR~~ | **corrigido na Fase 4 dos gates**: o detalhe vem do TRX (`1/2 passaram, 1 falharam...`) | — | POR-004 | gates |

O F4a (gitleaks sem rede) **acerta** hoje: o gitleaks não precisa de rede. O F5b (testes com build
quebrado) também acerta: é a única etapa que se denuncia.

## Golden `fx-main`

| o quê | hoje | achado | onda |
|---|---|---|---|
| segredo: o detalhe do achado traz "autor fixture" | dado pessoal no HTML (o golden não guarda o detalhe, só o HTML mostra) | SEG-004 / ADR-0008 | 2-3 |
| osv: Newtonsoft (NuGet) não aparece | sem `packages.lock.json` o osv não lê NuGet; só o `dotnet-vulnerable` pega | MOD-002 | 4 |
| semgrep: "N arquivos lidos" conta arquivo que nenhuma regra abriu | a nota de alcance mente para cima | C3 da Fase 1 | 4 |
| semgrep: `eval` em `App.tsx` não é pego | `p/typescript` + `p/react` não têm a regra | (limite da ferramenta, não do depsnitch) | — |
| sbom: só o NuGet (1 componente); o lodash não entra | não há SBOM npm | ALV-001 | 4 |
| licenças: lista negra por substring | ver `test_funcoes_puras.py` (`CONHECIDO`) | ADR-0011 | 4 |

## Golden `fx-env-vaza`

| o quê | hoje | achado | onda |
|---|---|---|---|
| ~~o build do repositório analisado lê o `DEPSNITCH_GIT_TOKEN` de quem chamou~~ | **corrigido em 24/11** (ambiente mínimo, ver o fim deste arquivo): a gravação registra `token_visivel=0` | SEG-002 a | 1 |

## Testes de funções puras (`test_funcoes_puras.py`, marcados `CONHECIDO`)

- `_sev_osv`: todo vetor CVSS vira MÉDIA (o mapa só conhece rótulos).
- `_licenca`: só a 1ª entrada de licença é lida.
- `_licenca_desconhecida`: "Proprietary" cai como desconhecida.
- `_copyleft`: LGPL vira ALTA; "MIT OR GPL" é falso positivo; EUPL, BUSL e Elastic são falso negativo.
- `decodificar`: o BOM sobrevive como `﻿`.
- `_duracao(59.6)` dá "60s".
- `sast_dotnet` com erro de compilação na saída continua `ok` (MOD-001).

## O que ainda não está congelado

- **Golden de repositório real.** O plano previa um produto real como amostra. Em 2026-11-11 esse produto saiu
  da responsabilidade do arquiteto, e a amostra real ficou para decidir. Até lá, só a fixture.
  Quando houver amostra: golden **só de contagens** (`extrair(..., modo="contagens")`), nunca
  `arquivo:linha` de segredo; as contagens de osv e semgrep marcadas como voláteis (dependem da base
  online e do registry).
- O pre-push (`ganchos/pre-push`): é shell, fora do seam. Corrigido e ensaiado à mão em 24/11 (ver o fim deste arquivo); continua sem teste automatizado.

## Fase 4 dos gates (ADR-0013): diferenças esperadas, escritas ANTES do código

Decisão: `prumo-notas-ci-local/03-adr/ADR-0013-gates-g1-g2-politica-do-processo.md`. Desenho:
`gates-F1-desenho.md` §2.3 e §9. Estas são as **únicas** diferenças de golden aceitas nesta fase:

| onde | antes | depois | por quê |
|---|---|---|---|
| todos os golden | sem a chave `gates` | chave `gates` nova (modo, veredito, código, G1 e G2 com estado) lida do topo do HTML | P3: veredito no topo; o extrator passa a ler o bloco |
| fx-falhas F1 (gitleaks, imagem inexistente) | `executou`, 0 | `falhou`, motivo "sem prova de leitura" | prova de execução do gitleaks (resposta 3-a da Fase 0; parte da MOD-001 adiantada) |
| fx-falhas, aviso "Leitura incompleta" | cita só F5b | cita também F1 | consequência da linha acima |
| achados da etapa `testes` | `regra` vazia | `build-quebrado`, `build-ok`, `teste-verde`, `teste-vermelho` (e as de não execução, se houver) | o G1 decide pela regra do achado, não pelo texto |
| gravações `fx-*` com `dotnet test` | sem logger | `--logger trx;LogFileName=...` e `--results-directory`; o TRX entra em `arquivos` | prova do G1 pelo TRX, independente do idioma (fecha o F6b abaixo) |
| gravações `fx-*` | sem chamadas git | `git rev-parse --abbrev-ref origin/HEAD`, `merge-base` e `diff` do `.gitleaksignore` | resposta 3-a da Fase 3: linhas do `.gitleaksignore` alteradas em relação à principal |

O F6b (detalhe dos testes em pt-BR) deixa de depender do texto do console: o detalhe passa a vir do TRX.
Ele sai da tabela de cima quando o golden for regravado.

Continuam iguais, de propósito: F2, F3, F4b, F4c e F5a (`executou, 0`), porque a prova de execução
desta fase cobre só as duas etapas de gate. O resto é da Onda 1.

## Relatório em painel (2026-11-12): diferenças esperadas, escritas ANTES do código

O `depsnitch/relatorio.py` plano é substituído pelo painel (abas, achados agrupados por regra, gráficos).
Decisão do Daniel em 12/11: "1 - aprovado | 2 - a". O extrator (`extrair.py`) passa a ler o HTML novo.
O **conteúdo** congelado não pode mudar; só a forma:

| onde | antes | depois | por quê |
|---|---|---|---|
| `ferramentas` | ordem da corrida | ordem das abas (agrupadas por categoria) | o painel organiza por categoria |
| `leituraIncompleta` | texto cru com `</b>` no primeiro item (defeito do extrator antigo) | só os nomes das ferramentas | o extrator novo lê cada `<b>` depois do rótulo |
| `secoes[].achados` | uma linha por achado | igual, reconstruída a partir do grupo (regra, severidade e título do grupo quando a linha não repete) | agrupamento por regra |
| `gates` | lido do bloco `div.gates` | lido de `section.veredito` | mesmo conteúdo |
| `_duracao` | `"59s"`, `"1 min 02s"` | `"59 s"`, `"1 min 02 s"` | formato do painel (o CONHECIDO do 59,6 → 60 continua) |
| `ferramentas[].obs` | cortada em 160 caracteres | inteira | o painel não corta a observação (achado na conferência da troca) |
| `local` de achado do Roslyn | `src\Fx\X.cs` | `src/Fx/X.cs` | o painel normaliza a barra para o link do GitLab |

Conferência obrigatória na troca: para cada cenário, o conjunto de ferramentas (estado, achados, obs),
o conjunto de achados por seção e os gates têm de ser **iguais** aos do golden anterior.

## SAST de C# (ADR-0015, 2026-11-13): diferenças esperadas, escritas ANTES do código

Decisão: `prumo-notas-ci-local/03-adr/ADR-0015-sast-de-csharp-pelo-roslyn-semgrep-so-no-front.md`. A
decisão foi aceita pelo Daniel em 13/11 ("Pode seguir com o proposto"). São dois itens da Onda 1,
adiantados:

- **d2:** o semgrep recusa C#;
- **d3:** o `sast-dotnet` prova que leu.

**Nenhuma gravação é regravada.** As respostas das ferramentas são as mesmas; muda só a interpretação.

### d3: `sast-dotnet` (Roslyn) passa a exigir prova de leitura

A regra nova tem duas condições:

- o `dotnet build` precisa sair com código 0;
- a saída precisa ter pelo menos uma linha `Projeto -> ....dll`.

Nas gravações, essa linha aparece em inglês e em pt-BR (`Fx -> <ALVO>\src\Fx\bin\Debug\net10.0\Fx.dll`) e
some no build quebrado. Sem as duas condições, a etapa sai `falhou` com o motivo. Os achados CA lidos
antes da falha continuam no relatório.

| onde | antes | depois | por quê |
|---|---|---|---|
| fx-falhas F5a (Roslyn com C# quebrado) | `executou`, 0, "0 achados em 0 regras" | `falhou`, motivo "build falhou (rc=1)" e a 1ª linha `error CS…` | MOD-001: build quebrado não é "nada encontrado" |
| fx-falhas, aviso "Leitura incompleta" | cita F1 e F5b | cita também F5a | consequência da linha acima |
| fx-quebrado-cs, `roslyn` | `executou`, 0 | `falhou`, mesmo motivo | mesma causa |
| fx-quebrado-cs, aviso "Leitura incompleta" | cita `dotnet-test` | cita também `roslyn` | consequência da linha acima |
| `test_funcoes_puras.py::test_roslyn_duplicata_por_tfm_e_erro_de_compilacao` | `CONHECIDO`: estado `ok` | estado `falhou` (com `rc=1` na saída simulada); o CA1848 continua como achado | o `CONHECIDO` da MOD-001 deixa de existir |

**Continuam iguais, de propósito:**

- o código de saída dos dois cenários, que segue 1 porque o G1 já reprova pelo build quebrado;
- os gates, porque a etapa `sast` não é de gate;
- F6a, `roslyn` do fx-main e o fx-env-vaza.

### d2: semgrep não lê C#

| onde | antes | depois | por quê |
|---|---|---|---|
| perfil com regra cujo nome contém `csharp` (ex.: `p/csharp`) no `sast` | roda e responde com o que conseguiu ler | `falhou` sem rodar o contêiner, motivo citando o ADR-0015 e a etapa `sast-dotnet` | o leitor de C# da versão gratuita não lê C# 12 ou mais novo (41 de 201 arquivos em 13/11) |
| saída do semgrep com erro de parsing em arquivo `.cs` | nota "⚠️ N com erro de parsing" e `executou` | `falhou`, motivo com a quantidade de `.cs` lidos em parte; os achados ficam | o mesmo, quando a regra de C# vem por um pacote amplo (`p/default`) |
| erro de parsing só em `.ts`/`.tsx` | nota "⚠️ N com erro de parsing" e `executou` | **igual** | o front é o uso aceito; a prova de leitura do semgrep (F3, F4c) segue na Onda 1 |

Nenhum golden muda pela d2: a fixture usa `p/typescript` e `p/react` em `web/src`. Ela é coberta por
testes de função nova em `test_funcoes_puras.py`, com uma saída JSON do semgrep simulada.

**Fica fora desta mudança** (continua `executou, 0` e na tabela da Onda 1 acima): F2, F3, F4b e F4c.

## Prova de execução nas dependências (Onda 1, 2026-11-24): diferenças esperadas, escritas ANTES do código

Item da Onda 1 (`04-plano.md`, MOD-001), card AB#10818. Pedido do Daniel em 24/11: "não me sinto
confiante como ele roda". As duas etapas de dependências eram as últimas que saíam `executou, 0` sem
ter lido nada.

**Nenhuma gravação é regravada.** Os comandos e as respostas das ferramentas são os mesmos; muda só a
interpretação.

### `dependencias` (osv-scanner) passa a exigir prova de leitura

Medido em 24/11 com a imagem pinada (`v1.9.1`):

| situação | código | stdout | stderr |
|---|---|---|---|
| leu e não achou vulnerabilidade | 0 | JSON com `results: []` | `Scanned <arquivo> file and found N package(s)` |
| leu e achou | 1 | JSON com `results` | idem |
| nenhum arquivo de dependência que ele leia, pasta sem `.git` | 128 | vazio | `No package sources found` |
| nenhum arquivo de dependência que ele leia, repositório git | 0 | JSON com `results: []` | só `Scanning dir` e `Scanning ... at commit`; **nenhuma** linha `Scanned` |
| sem rede (F4b) | 129 | vazio | `API query failed` |
| imagem que não sobe (F2) | 125 | vazio | erro do Docker |

A regra nova:

- `ok` só com as três coisas: stdout em JSON com a lista `results`, ao menos uma linha `Scanned ... and found N package(s)` no stderr e código coerente (0 sem vulnerabilidade, 1 com);
- "nenhum arquivo lido", nos dois formatos da tabela, vira `pulada`, com o motivo. Não é `ok`: num repositório só .NET sem `packages.lock.json`, o osv não leu nada (MOD-002, Onda 4). O formato do repositório git apareceu na corrida real do piloto em 24/11, depois de esta seção ser escrita: código 0 e JSON vazio, com um pacote vulnerável no `.csproj`. A fixture não tem esse caso (ela tem `package-lock.json`), então nenhum golden muda por ele;
- qualquer outra combinação vira `falhou`, com o motivo.

### `dependencias-dotnet` (`dotnet list package --vulnerable`) passa a exigir prova de leitura

- código diferente de 0 vira `falhou`. Antes o código era ignorado;
- `ok` só com ao menos um projeto citado na saída. O nome do projeto vem entre crases em inglês e em pt-BR (`Project \`Fx\` has...`, `O projeto \`Fx\` tem...`);
- a severidade do achado passa a ser a que o comando informa (`Critical`, `High`, `Moderate`, `Low`; a palavra fica em inglês também no SDK em pt-BR, conferido na gravação F6c). Antes era sempre `alta`. Palavra desconhecida continua `alta`.

O `--format json` continua na Onda 2: troca o comando e pede regravação.

### As únicas diferenças de golden aceitas

| onde | antes | depois | por quê |
|---|---|---|---|
| fx-falhas F2 (osv, imagem inexistente) | `executou`, 0 | `falhou`, "sem prova de leitura" | prova de leitura do osv |
| fx-falhas F4b (osv sem rede) | `executou`, 0 | `falhou`, "sem prova de leitura" | idem |
| fx-falhas, aviso "Leitura incompleta" | F1, F5a, F5b | F1, F2, F4b, F5a, F5b | consequência das duas linhas acima |
| fx-main, fx-quebrado-cs: `obs` do osv-scanner | vazia | "1 arquivo(s) de dependencia lido(s): web/package-lock.json" | a prova vira nota: mostra o que foi lido e deixa visível que o NuGet não foi |
| todos: `obs` do dotnet-vulnerable | vazia | "1 projeto(s) conferido(s): Fx" | idem |

Continuam iguais, de propósito:

- contagem e severidade dos achados do osv e do `dotnet-vulnerable` (o `High` da fixture já saía `alta`);
- F5c (`dotnet-vulnerable` com C# quebrado): continua `executou`, 1. O `dotnet list` não compila; lê o grafo restaurado;
- F3 e F4c (semgrep): continuam `executou, 0`. São o próximo item da Onda 1.

Com isto saem da primeira tabela deste arquivo as linhas F2 e F4b.

## Prova de execução no semgrep (Onda 1, 2026-11-24): diferenças esperadas, escritas ANTES do código

Último item da prova de execução (MOD-001), Feature AB#10810. **Nenhuma gravação é regravada.**

O que as gravações mostram (semgrep 1.97.0, sem `--error`):

| situação | código | stdout |
|---|---|---|
| leu, com ou sem achado | 0 | JSON com `version`, `results`, `errors` e `paths.scanned` |
| sem rede, não baixa as regras (F4c) | 2 | vazio |
| imagem que não sobe (F3) | 125 | vazio |

A regra nova:

- `ok` só com stdout em JSON que tenha a lista `paths.scanned` e código 0 ou 1 (o 1 é o de "achou", quando alguém liga `--error`);
- JSON válido com `paths.scanned` vazio vira `pulada`, com o motivo: nenhuma regra abriu nenhum arquivo, e "0 achados" ali seria cegueira;
- o resto vira `falhou`, com o motivo. A recusa de C# (ADR-0015) continua valendo depois da prova.

### As únicas diferenças de golden aceitas

| onde | antes | depois |
|---|---|---|
| fx-falhas F3 (semgrep, imagem inexistente) | `executou`, 0, "0 arquivos lidos" | `falhou`, "sem prova de leitura" |
| fx-falhas F4c (semgrep sem rede) | `executou`, 0, "0 arquivos lidos" | `falhou`, "sem prova de leitura" |
| fx-falhas, aviso "Leitura incompleta" | F1, F2, F4b, F5a, F5b | mais F3 e F4c |

fx-main e fx-quebrado-cs: sem diferença. Com isto saem da primeira tabela deste arquivo as linhas F3 e F4c,
e a prova de execução da Onda 1 cobre todas as etapas.

## Clone, token e ambiente (Onda 1, 2026-11-24)

Feature AB#10810. Três mudanças fora da interpretação das ferramentas, sem diferença em nenhum golden:

| o quê | antes | depois | achado |
|---|---|---|---|
| ambiente dos processos filhos | herdavam tudo de quem chamou | só a lista permitida de `depsnitch/nucleo.py`, mais `ambiente.permitir` do perfil; `DEPSNITCH_*` nunca | SEG-002 a |
| token do clone | dentro da URL (linha de comando do git e `.git/config`) | cabeçalho passado por variável de ambiente, só para o servidor do repositório; gerenciador de credenciais desligado | SEG-001 d |
| limpeza do clone | `rmtree(ignore_errors=True)`: os objetos somente-leitura do `.git` sobravam | tira o atributo, remove, confere e avisa se sobrar; `git clone --no-hardlinks` | SEG-001 a |

**Gravação refeita: só `fx-env-vaza`** (`python -m testes.gravar fx-env-vaza`, em 24/11, com o SDK real). Era
o critério da Onda 1 para o SEG-002: o valor precisa ser medido numa corrida real, não na reprodução. A
observação `espiao` passou de `token_visivel=24` para `token_visivel=0`. O golden do cenário ficou igual; na
gravação mudaram só duração, identificadores do TRX e horários.

Conferido fora dos testes, em 24/11:

- produto piloto, `--so testes`, com o ambiente mínimo: G1 `PASSOU`, igual à corrida de antes da mudança;
- a corrida não deixou pasta `depsnitch-*` no `%TEMP%`. As quatro corridas do mesmo dia, anteriores à correção, tinham deixado 7 arquivos cada;
- clone com token falso contra o servidor real: cabeçalho `Authorization` enviado, resposta 401, falha sem cair no gerenciador de credenciais, token ausente da saída.

Não conferido: clone com um token **válido**.

## `--redact` na etapa de segredos (Onda 1, SEG-005, 2026-11-24): escrito ANTES do código

Feature AB#10810. A etapa `segredos` passa a chamar o gitleaks com `--redact`, como o gancho já fazia. É
pré-condição da Onda 2, que vai gravar a saída crua de cada ferramenta.

**O comando muda, então as gravações `fx-main`, `fx-quebrado-cs` e `fx-falhas` são refeitas.** A
`fx-env-vaza` não chama o gitleaks e fica como está.

Diferença de golden esperada: **nenhuma**. O depsnitch nunca usou os campos `Secret` e `Match`; regra, arquivo,
linha, fingerprint e contagem não dependem deles.

Risco conhecido de regravar: as respostas do osv-scanner e do semgrep dependem da base online e do registro
de regras (ver "O que ainda não está congelado"). Se a contagem deles mudar, a diferença é registrada aqui
embaixo, com o motivo, antes do commit.

**Resultado da regravação (24/11):** nenhum golden mudou, nem os do osv e do semgrep. Nas três gravações o
JSON do gitleaks traz `Secret` e `Match` com o texto `REDACTED`. Isso fecha o `[VERIFICAR]` do SEG-005: o
`--redact` mascara também o relatório em JSON, não só o log.

## Gancho pre-push e frase do código 4 (Onda 1, 2026-11-24)

Feature AB#10810. Nenhum golden muda: o gancho é shell, fora do seam, e nenhum cenário da fixture sai com código 4.

**Frase do código 4** (`gates.frase`): de "NAO MERGEAR: verificacao incompleta, rode de novo" para
"NAO MERGEAR: verificacao incompleta, veja o motivo em cada gate". "Rode de novo" estava errado quando a causa
era configuração.

**Gancho (POR-001 a e b).** Antes, no Git for Windows, o bash reescrevia `/alvo`, o gitleaks nunca rodava e
todo push era bloqueado como "segredo detectado". Agora: `MSYS_NO_PATHCONV=1`; `--exit-code 42` separa "achei"
de "não rodei"; a varredura cobre só os commits que estão saindo, lidos do stdin do gancho.

Ensaio de 24/11 no Git for Windows (git 2.52, Docker 27.4, pasta com espaço e acento), com um token falso
montado na hora:

| caso | esperado | obtido |
|---|---|---|
| H2: push limpo, ref nova | libera | "nenhum segredo nos commits que estao saindo", código 0 |
| H1: commit com segredo | bloqueia | "PUSH BLOQUEADO", código 1 |
| H4: segredo já no servidor, push novo limpo | libera | "nenhum segredo...", código 0 |
| H5: imagem inexistente | avisa e libera | "o gitleaks NAO rodou ... (codigo 125). Isto nao e um segredo", código 0 |
| H3: sem `docker` no PATH | avisa e libera | "Docker fechado ou ausente", código 0 |

Não ensaiado: push de várias refs de uma vez, e `git push --delete`.

## Configuração no repositório do produto (V1 #1, 2026-11-24): escrito ANTES do código

Feature AB#10822, `docs/v1/04-como-roda-local.md`. O depsnitch passa a rodar sem `--perfil`: lê o `.depsnitch.yml` do
repositório analisado, no commit analisado. A forma com `--perfil` continua igual.

Diferença de golden esperada: **nenhuma**. Os cenários da fixture chamam as etapas direto, com o perfil em
memória, que lista `test_projects`.

Uma mudança de comportamento, fora dos golden:

| situação | antes | depois |
|---|---|---|
| perfil **sem** a chave `dotnet.test_projects`, com projeto de teste no repositório | `teste-fora-do-perfil`: o projeto não rodava e o G1 saía "não executado" | o projeto roda. Projeto de teste novo entra sozinho |
| perfil com a chave, mesmo vazia (`test_projects: []`) | vale a lista | igual: vale a lista |

## Métricas de arquitetura pela definição do NDepend (2026-11-26): escrito ANTES do código

Task AB#10872. A conferência manual dos números no piloto achou quatro pontos em que o depsnitch se afasta da
definição do NDepend (`ndepend.com/docs/code-metrics`, relida em 26/11). Cada correção entra separada.

Diferença de golden esperada: **nenhuma** nos quatro cenários (`fx-*`), que não rodam a etapa `estrutura`.
O que muda é o `arquitetura.json` e a aba Arquitetura do relatório.

### 1. LCOM e LCOM HS

| o quê | antes | depois (NDepend) |
|---|---|---|
| M, os métodos | todos, inclusive `get`/`set` de propriedade e `add`/`remove` de evento | sem os acessores. Construtor e método estático continuam contando |
| F, os campos de instância | todos, inclusive o campo que o compilador cria para propriedade automática | só os campos declarados |
| classe só com propriedades automáticas | LCOM perto de 1 (no piloto, uma entidade com 124 propriedades dava 0,9887) | `null`: sem campo declarado, a conta não se aplica |

Na fixture `arq`: `Coesa` (0,3333 e 0,5) e `SemCoesao` (0,6667 e 1,0) **não mudam**, porque só têm campo
declarado e nenhum acessor. Mudam os tipos com propriedade automática.

Campos novos por tipo: `metodosNaCoesao` e `camposNaCoesao`, o M e o F usados na conta. `metodos` e `campos`
continuam sendo o total. `gruposDeCoesao` não muda: já ignorava acessor.

### 2. Linhas lógicas (`pontosDeSequencia`)

O NDepend conta os pontos de sequência do PDB e avisa: "sequence points which correspond to C# braces open
and close '{' and '}' are not taken account". O depsnitch contava todos os pontos visíveis.

| o quê | antes | depois (NDepend) |
|---|---|---|
| `int Id() { return _id; }` | 3 (`{`, `return`, `}`) | 1 |
| método de corpo vazio (`{ }`) | 2 | 0 |
| membro de expressão (`=> _a + _b`) | 1 | 1, igual: não tem chave |

**Como o extrator reconhece a chave.** O PDB não diz o que cada ponto é. A regra: ponto que começa e termina
na mesma linha e tem um caractere de largura, **e cujo caractere no arquivo-fonte é `{` ou `}`**.

*Corrigido no mesmo dia (AB#10874).* A primeira versão olhava só a largura, com o argumento de que nenhuma
instrução cabe em um caractere. Era falso: o corpo de `int Um() => 1;` tem um caractere, e o método saía com 0
linha lógica. A fixture de complexidade mostrou o furo. Sem o arquivo no disco, vale só a largura.

O que muda: `pontosDeSequencia` de cada método e de cada tipo, e o total no resumo, sempre para menos.
O arquivo e a linha de cada método **não mudam**: continuam vindo do primeiro ponto visível, chave ou não.
A fixture `arq` é regravada (`testes/fixtures/arq/estrutura.json`).

### 3. O `Program` de instruções de nível superior

Num `Program.cs` sem classe declarada, o compilador cria a classe `Program` e o método `<Main>$`, e marca a
classe como gerada pelo compilador. O extrator descartava todo tipo com essa marca, junto com closures e
máquinas de estado.

| o quê | antes | depois |
|---|---|---|
| a classe `Program` do executável | fora do modelo | tipo do produto, no namespace global (nome vazio) |
| tipo usado só no `Program.cs` (registro de injeção de dependência, por exemplo) | Ca = 0: "ninguém depende dele" | Ca conta o `Program` |
| lambda e `await` escritos no `Program.cs` | perdidos | somados ao método `<Main>$`, como em qualquer outro método |

**Como o extrator reconhece.** Tipo cujo nome não começa com `<` e que tem um método chamado `<Main>$`. Os
outros tipos marcados como gerados (atributos embutidos do compilador, closures) continuam fora.

O que muda no `arquitetura.json`: um tipo a mais por executável com instruções de nível superior; Ca maior nos
tipos que ele usa; um namespace de nome vazio, o global, quando o `Program` é o único tipo sem namespace;
instabilidade e nível dos pacotes que o executável liga.

A fixture `arq` ganha o projeto `Fx.Exe`, que não referencia os outros dois: os números de `Fx.Nucleo` e
`Fx.App` **não mudam**. Mudam as contagens do conjunto: 15 tipos (eram 12), 3 assemblies, 8 namespaces.

**Achado ao conferir a correção 3 no piloto: nome de tipo repetido.** A análise identificava o tipo só pelo nome
completo. Com dois executáveis, cada um com o seu `Program`, um sobrescrevia o outro: entrava 1 tipo, e as
dependências do outro se perdiam. O mesmo valia para qualquer tipo declarado com o mesmo nome em dois assemblies.

| o quê | antes | depois |
|---|---|---|
| dois tipos com o mesmo nome completo, em assemblies diferentes | ficava só o último lido | ficam os dois; o nome de cada um ganha o assembly entre parênteses: `Program (AnalyzerAPI)` |
| tipo de nome único | `Espaco.Tipo` | igual |

A dependência já trazia o assembly do tipo usado; a análise passa a usá-lo para achar o tipo certo.

### 4. Tipo gerado por ferramenta

Medido no piloto em 26/11: 205 de 1.046 tipos têm o atributo `[GeneratedCode]`, 202 deles de um cliente SOAP
gerado e commitado, incluindo o tipo mais usado do produto. Tirar esses tipos do modelo faria o acoplamento
com o cliente parecer acoplamento com biblioteca de terceiros.

Decisão do Daniel em 26/11, igual à do NDepend ("não é meu código"): **o tipo fica no grafo e nas métricas,
com uma marca**, e sai das listas que pedem ação.

| o quê | antes | depois |
|---|---|---|
| tipo com `[GeneratedCode]`, ou declarado dentro de um | tipo comum | igual nas métricas, com `gerado: true` |
| tipo declarado dentro de um tipo que o compilador criou (saída de `[GeneratedRegex]`) | tipo comum | igual nas métricas, com `gerado: true` |
| listas "tipos que merecem olhar" do relatório | incluíam tipo gerado | só tipo escrito por alguém; o relatório diz quantos gerados ficaram de fora e de que arquivos vêm |
| Ca, Ce, instabilidade, abstração dos pacotes | contam o tipo gerado | iguais: continuam contando |

Campos novos: `gerado` por tipo; `tiposGerados` por assembly, por namespace e no resumo.

**Como o extrator reconhece.** O tipo, ou algum tipo que o contém, tem o atributo
`System.CodeDom.Compiler.GeneratedCodeAttribute`; ou algum tipo que o contém foi criado pelo compilador.
Código gerado sem nenhuma marca (entidades de scaffold do EF Core, por exemplo) não é reconhecido.

Na fixture `arq`, o projeto `Fx.Exe` ganha `ClienteGerado` (com o atributo) e `ClienteGerado+Resposta`
(sem atributo, declarado dentro dele): 17 tipos no total, 2 gerados. Os números de `Fx.Nucleo` e `Fx.App`
não mudam.

## Complexidade de fonte e métricas por método (2026-11-26): escrito ANTES do código do lado Python

Task AB#10874, ADR-0017. O extrator passa a contar a complexidade ciclomática no fonte, pela lista do NDepend, e
o `arquitetura.json` ganha a visão por método.

Diferença de golden esperada: **nenhuma** nos quatro cenários (`fx-*`), que não rodam a etapa `estrutura`.

| o quê | antes | depois |
|---|---|---|
| `estrutura.json`, cada método | sem complexidade de fonte | `complexidadeDeFonte`: 1 + as expressões da lista do NDepend; `null` quando não há declaração no fonte |
| `arquitetura.json`, cada tipo | só `maiorComplexidadeIl` | também `maiorComplexidadeDeFonte` |
| `arquitetura.json` | sem lista de métodos | `metodos`: os que passam de algum limiar do NDepend, com os quatro números |
| relatório, aba Arquitetura | três listas de tipos | mais a lista "métodos que merecem olhar", sem os de tipo gerado |
| linha lógica de membro de expressão de um caractere (`=> 1`) | 0 (furo da regra das chaves) | 1 |

Limiares do NDepend: complexidade de fonte acima de 15, de IL acima de 20, linhas lógicas acima de 20, parâmetros
acima de 5.

A fixture `arq` ganha `Fx.Exe/Complexidade.cs`, com um método por item da lista e o valor esperado no nome do
método. Total: 18 tipos. Os números de `Fx.Nucleo` e `Fx.App` não mudam.

### Profundidade de herança (2026-11-26, AB#10874)

Definição do NDepend: "The Depth of Inheritance Tree for a class or a structure is its number of base classes
(including the System.Object class thus DIT >= 1)". Limiar: 6 ou mais.

| o quê | antes | depois |
|---|---|---|
| `estrutura.json` e `arquitetura.json`, cada tipo | sem o campo | `profundidadeDeHeranca`: classe que só herda de `object` vale 1 |
| interface, enum e delegate | — | `null`: não se aplica |
| classe base que o extrator não acha em disco | — | `null` (não registrada), com a contagem num aviso |

A cadeia passa por tipos de fora do produto (`Exception`, `ControllerBase`). O extrator procura essas classes na
pasta do build e nas pastas do runtime do .NET em que ele mesmo está rodando.

A fixture `arq` ganha `Fx.Exe/Heranca.cs`, com cinco tipos e o valor esperado no nome. Total: 23 tipos. Os números de `Fx.Nucleo` e `Fx.App` não mudam.

### Limiares declarados no `.depsnitch.yml` (2026-11-30, AB#10892, ADR-0018)

Escrito antes do código. Os limiares das métricas de arquitetura deixam de ser fixos: o repositório do produto
pode declarar os seus em `arquitetura.limiares`. Quem não declara fica com os de hoje, os do NDepend.

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml` | sem bloco `arquitetura` | `arquitetura.limiares`, com cinco chaves opcionais: `complexidade_de_fonte`, `complexidade_il`, `linhas_logicas`, `parametros`, `distancia` |
| `arquitetura.json` | não dizia com que limiar foi calculado | `limiares`: os cinco números usados na corrida, declarados ou não |
| `arquitetura.json`, `metodos` e as zonas dos pacotes | sempre pelos limiares do NDepend | pelos limiares da corrida |
| relatório, aba Arquitetura | os números 15, 20, 20, 5 e 0,7 escritos no texto | os números da corrida, e uma frase dizendo quando não são os do NDepend |
| chave desconhecida, ou valor que não é número maior que zero | — | erro de configuração; a corrida não começa |

**O que não pode mudar:** sem o bloco, `metodos`, `resumo`, as zonas e todo o resto do `arquitetura.json` saem
iguais aos de antes. A única diferença é a chave `limiares`, que passa a existir.

Na primeira entrega (`167523f`) os limiares por tipo ficaram fixos, porque nenhuma lista os usava. A segunda
entrega, abaixo, cria a lista e libera as quatro chaves.

### Tipos acima do limiar (2026-11-30, AB#10892, ADR-0018)

Escrito antes do código. Aprovado pelo Daniel em 30/11 ("Siga com a 1").

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml`, `arquitetura.limiares` | cinco chaves | mais quatro: `profundidade_de_heranca`, `dependencias_do_tipo`, `lcom`, `lcom_hs` |
| `arquitetura.json`, `limiares` | cinco números | nove: entram `profundidadeDeHeranca` (6), `dependenciasDoTipo` (50), `lcom` (0,8) e `lcomHs` (1) |
| `arquitetura.json`, cada tipo | sem o campo | `acima`: em quais desses quatro limiares o tipo passa. Lista vazia quando não passa de nenhum |
| `arquitetura.json`, `resumo` | sem o campo | `tiposAcimaDoLimiar`: quantos tipos passam de algum, sem contar os gerados por ferramenta |
| relatório, aba Arquitetura | três listas de tipos | mais o cartão "Tipos acima do limiar", com o número que passou em destaque, sem os gerados |
| relatório, lista "Tipos que mais dependem de outros" | "Acima de 50" escrito no texto | o número da corrida |

Como cada limiar de tipo é lido (definições do NDepend, "Code Metrics Definitions"):

- `profundidadeDeHeranca`: passa quem tem o limiar **ou mais** ("higher or equal than 6"). É o único que inclui o próprio número;
- `dependenciasDoTipo`: passa quem tem `ce` maior que o limiar ("TypeCe > 50");
- `lcom` e `lcomHs`: passa quem tem o número maior que o limiar **e** mais de 10 campos e mais de 10 métodos. Os campos
  e os métodos contados são os que entraram na conta da coesão (`camposNaCoesao`, `metodosNaCoesao`). Os 10 são fixos.

**O que não pode mudar:** nenhuma métrica, e nada do que já existia nos tipos, pacotes, métodos e ciclos. Só entram os campos novos.

### Camadas declaradas no `.depsnitch.yml` (2026-11-30, AB#10904, ADR-0019)

Escrito antes do código. Formato aprovado pelo Daniel em 30/11: cada camada se define por assemblies, por
namespaces, ou pelos dois; `.*` no fim do namespace pega o que está abaixo; tipo em duas camadas é erro; tipo em
nenhuma fica de fora e é contado.

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml`, bloco `arquitetura` | só `limiares` | também `camadas`: nome da camada para `assemblies` e/ou `namespaces` |
| `arquitetura.json` | sem camadas | `camadas`: uma linha por camada declarada (tipos, quem ela usa, quem a usa). Lista vazia sem declaração |
| `arquitetura.json`, cada tipo | sem o campo | `camada`: o nome, ou `null` quando nenhuma camada pega o tipo |
| `arquitetura.json`, `dependencias` | `assemblies` e `namespaces` | também `camadas`: de, para e quantas ligações entre tipos |
| `arquitetura.json`, `resumo` | sem os campos | `camadas` (quantas) e `tiposSemCamada` (`null` quando nada foi declarado) |
| relatório, aba Arquitetura | sem camadas | cartão "Camadas": tipos por camada, quem usa quem, e quantos tipos ficaram sem camada. Sem declaração, uma linha dizendo como declarar |
| tipo que cai em duas camadas, ou camada sem tipo nenhum | — | a etapa `estrutura` sai `falhou`, dizendo qual tipo ou qual camada |
| formato errado no arquivo (chave desconhecida, `*` no meio do nome, mesmo assembly em duas camadas) | — | erro de configuração; a corrida não começa |

**O que não pode mudar:** nenhuma métrica, lista ou ciclo. Sem o bloco `camadas`, só entram os campos novos, vazios.

Nesta entrega **não há regra**: o depsnitch só mostra as dependências entre camadas. A dependência proibida é a entrega seguinte.

### Dependência proibida entre camadas (2026-11-30, AB#10905, ADR-0020)

Escrito antes do código. Formato escolhido pelo Daniel em 30/11: lista do que é proibido (`de`/`para`), e não do
que é permitido.

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml`, bloco `arquitetura` | `limiares` e `camadas` | também `proibido`: lista de regras, cada uma com `de` e `para` (um nome de camada ou uma lista) |
| `arquitetura.json` | sem regras | `regrasDeCamada`: uma linha por par de camadas proibido, com `violacoes` (quantas ligações quebram a regra) e `ligacoes` (quais) |
| `arquitetura.json`, `resumo` | sem os campos | `regrasDeCamada`, `regrasQuebradas` e `ligacoesProibidas` |
| relatório, cartão "Camadas" | só as camadas | também as regras: cumprida ou quebrada, e as ligações que quebram |
| etapa `estrutura`, achados | resumo e ciclos de namespace | mais um achado de severidade média por regra quebrada (`dependencia-proibida`) |
| regra que cita camada não declarada, ou com `de` igual a `para` | — | erro de configuração; a corrida não começa |

- Regra cumprida **aparece**, com zero violações: regra que foi conferida não pode ser confundida com regra que não rodou.
- Ligação que sai de tipo gerado por ferramenta não conta como violação (ninguém escreveu aquele código); a regra traz
  quantas são, em `ligacoesDeGerados`.
- **Não reprova a corrida.** Os gates de hoje (G1 e G2) não olham achado de arquitetura.

**O que não pode mudar:** sem o bloco `proibido`, tudo igual, só com os campos novos vazios.

### Exceção a uma regra de dependência proibida (2026-11-30, AB#10906, ADR-0021)

Escrito antes do código. Formato escolhido pelo Daniel em 30/11: exceção dentro da regra, no `.depsnitch.yml`, com
motivo obrigatório (e não atributo no código do produto).

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml`, cada regra de `arquitetura.proibido` | `de` e `para` | também `exceto`: lista de exceções, cada uma com `tipo` (o tipo que pode quebrar a regra) e `motivo` |
| `arquitetura.json`, cada linha de `regrasDeCamada` | `violacoes`, `ligacoes`, `ligacoesDeGerados` | também `excecoes` (tipo, motivo e quantas ligações cobre) e `ligacoesEmExcecao` (o total) |
| `violacoes` e `ligacoes` de uma regra | toda ligação de `de` para `para` | sem as que saem de um tipo em exceção |
| `arquitetura.json`, `resumo` | sem os campos | `excecoesDeCamada`, `excecoesSemUso` e `ligacoesEmExcecao` |
| relatório, cada regra | cumprida ou quebrada | também as exceções, com o motivo e quantas ligações cada uma cobre; a que não cobre nenhuma sai marcada "sem uso" |
| exceção sem `tipo`, sem `motivo`, repetida, ou com chave desconhecida | — | erro de configuração; a corrida não começa |

- Exceção sem uso **não** é erro: o tipo pode ter sido corrigido ou apagado, e consertar o código não pode quebrar a corrida.
  Nome digitado errado também cai aqui, e se denuncia sozinho: a exceção não vale e as violações continuam aparecendo.
- Regra cujas únicas ligações estão em exceção sai **cumprida**, sem achado.

**O que não pode mudar:** regra sem `exceto` dá o mesmo resultado de antes, só com os campos novos vazios.

### Linha de base de arquitetura (2026-11-30, AB#10907, ADR-0022)

Escrito antes do código. Escolha do Daniel em 30/11: o depsnitch calcula a linha de base sozinho, no commit em que a
branch saiu da principal, e guarda em cache na máquina (e não um arquivo commitado no repositório do produto).

| o quê | antes | depois |
|---|---|---|
| etapa `estrutura` numa branch | lê só o commit analisado | lê também o commit base (build e extrator numa cópia à parte), uma vez por base |
| pasta da corrida | `estrutura.json` e `arquitetura.json` | também `arquitetura-base.json`, quando há base: a arquitetura do commit base, com as camadas, regras e limiares **da branch** |
| `arquitetura.json` | sem o campo | `linhaDeBase`: `estado` (`comBase` ou `semBase`), e `commit`, `ramo` e `origem` (`cache` ou `calculada`) ou `motivo` |
| mensagem da etapa e relatório | sem linha de base | dizem o commit base e de onde veio, ou por que não há base |
| máquina do dev | — | cache em `%LOCALAPPDATA%\depsnitch\linhas-de-base` (Windows) ou `~/.cache/depsnitch/linhas-de-base`; `DEPSNITCH_CACHE` troca a pasta |

- Sem base (corrida no commit da branch principal, base sem a solution, base que não compila, repositório sem branch
  principal): `estado: semBase` com o motivo. **Não falha a etapa**, e nunca diz que comparou.
- Na base, camada que não pega tipo nenhum **não é erro**: o projeto pode ter nascido na branch.
- **Nada é comparado nesta entrega.** O que piorou, e o gate, são as seguintes.

**O que não pode mudar:** nenhum número do `arquitetura.json` do commit analisado. Só entra `linhaDeBase`.

**Dívida anotada:** o `envelope.json` continua gravando `linhaDeBase: semBase` (item 3 da V1, parado). Os dois
passam a discordar até o envelope ser retomado.

### Comparação com a linha de base: dependência proibida nova e corrigida (2026-11-30, AB#10908, ADR-0023)

Escrito antes do código. Definição do Daniel em 30/11: piorou quando existe uma ligação que quebra uma regra de
dependência proibida e que não existia na base. Ciclo novo e limiar ficam para depois.

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json`, cada ligação de `regrasDeCamada` | `de`, `para`, `arquivo`, `linha` | com linha de base, também `estado`: `nova` ou `existente` |
| `arquitetura.json`, cada regra | `violacoes`, `ligacoes`, exceções | com linha de base, também `novas` (quantas) e `corrigidas` (a lista do que estava na base e saiu) |
| `arquitetura.json` | sem o campo | `comparacao`: `estado` (`comparado` ou `semBase`) e, quando comparado, `ligacoesNovas`, `ligacoesExistentes` e `ligacoesCorrigidas` |
| relatório, "Dependências proibidas" | cumprida ou quebrada | por regra, quantas ligações são novas e quantas já existiam; as novas primeiro e marcadas; as corrigidas listadas |
| achado `dependencia-proibida` | "em N ligacao(oes)" | com linha de base, diz também quantas são novas nesta branch |

- Identidade da ligação: o par (tipo que usa, tipo usado). Arquivo e linha não entram.
- Sem linha de base, **nenhuma** ligação ganha `estado`, a regra não ganha `novas` nem `corrigidas`, e o relatório diz que
  não foi possível dizer o que é novo.
- Tipo usado que é gerado por ferramenta entra na identidade sem o nome: o nome pode mudar de um build para o outro.
- **Não reprova a corrida.** O gate é a entrega seguinte.

**O que não pode mudar:** `violacoes`, a lista de ligações e todos os outros números. Só entram os campos novos.

Limite conhecido: renomear um tipo que quebra uma regra dá uma ligação `nova` e uma `corrigida`.

### Gate G3: dependência proibida nova reprova (2026-11-30, AB#10909, ADR-0024)

Escrito antes do código. Formato escolhido pelo Daniel em 30/11: um gate novo, `G3`, ligado em `politica.regras`
como o `G1` e o `G2`.

| o quê | antes | depois |
|---|---|---|
| `politica.regras` | aceita `G1` e `G2` | aceita também `G3` |
| veredito com `G3` | — | **REPROVADO** (código 1) quando a branch cria ao menos uma ligação proibida nova |
| | | **PASSOU** quando não cria nenhuma, mesmo com violações que já existiam |
| | | **NÃO EXECUTADO** (código 4) sem linha de base, sem a etapa `estrutura`, ou com a etapa falhada |
| ligação nova com uma corrigida na mesma regra e o mesmo tipo usado | contava como nova | o gate trata como renomeação: não reprova, e avisa |
| `G3` na política sem nenhuma regra em `arquitetura.proibido` | — | erro de configuração (código 3) |
| etapa `estrutura` com `G3` ligado | etapa "de aviso": se não termina ok, vira aviso incompleto (código 2) | é etapa de gate: quem decide é o `G3` |

**O que não pode mudar:** sem `G3` em `politica.regras`, o veredito, a frase e o código de saída são os de antes. A regra
quebrada continua sendo achado de severidade média.

### G3 também reprova namespace que entra em ciclo (2026-11-30, AB#10910, ADR-0025)

Escrito antes do código. Definição aprovada pelo Daniel em 30/11: ciclo novo é um namespace que está em ciclo na branch
e não estava em ciclo nenhum no commit base. Namespace que já estava em ciclo e continua não conta, mesmo que o ciclo
tenha crescido. Entra no mesmo `G3`.

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json`, `comparacao` | só os totais de ligações | também `namespacesQueEntraramEmCiclo` e `namespacesQueSairamDeCiclo` (as listas) e `namespacesQueJaEstavamEmCiclo` (quantos) |
| gate `G3` | reprova por ligação proibida nova | reprova também por namespace que entrou em ciclo; o motivo e o cartão dizem qual, e com quem ele está em ciclo |
| `G3` na política sem nenhuma regra em `arquitetura.proibido` | erro de configuração | **aceito**: o gate confere os ciclos, que não dependem de configuração |
| `G3` com documento sem nenhuma regra | NÃO EXECUTADO ("não teve o que conferir") | avalia os ciclos |
| achado `ciclo-de-namespace` | "Ciclo entre N namespaces: ..." | com comparação, diz quantos entraram nesta branch |
| relatório, cartão "Ciclos" | os ciclos | com comparação, uma linha dizendo quem entrou e quem saiu |

- Sem linha de base, `comparacao` não ganha os campos de ciclo.
- Ciclo entre **tipos** não entra: continua só informado.

**O que não pode mudar:** `ciclos`, `resumo` e o veredito de quem não ligou o `G3`.

Limite conhecido: renomear um namespace que está em ciclo faz o nome novo "entrar" e o antigo "sair". O gate reprova.

### G3 também reprova método ou tipo que cruza um limiar (2026-11-30, AB#10911, ADR-0026)

Escrito antes do código. Definição aprovada pelo Daniel em 30/11: reprova o método ou tipo que estava no limiar ou
abaixo no commit base (ou não existia) e está acima na branch. Quem já estava acima e piorou não reprova, mas aparece
marcado.

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json`, cada item de `metodos` e de `tipos` | só `acima` | com linha de base, também `cruzou` (os limiares que passou nesta branch) e `piorou` (os que já passava e o número subiu) |
| `arquitetura.json`, `comparacao` | ligações e ciclos | também `metodosQueCruzaramLimiar`, `tiposQueCruzaramLimiar`, `metodosQuePioraram`, `tiposQuePioraram`, `metodosQueSairamDoLimiar` e `tiposQueSairamDoLimiar` |
| gate `G3` | ligação proibida nova e namespace que entrou em ciclo | também método ou tipo que cruzou um limiar; o cartão diz qual, o limiar e o número |
| relatório, "Métodos que merecem olhar" e "Tipos acima do limiar" | a lista | quem cruzou vem primeiro e marcado; quem piorou vem marcado; uma frase com os totais |

Como o método da branch é casado com o do commit base, nesta ordem:

1. mesmo tipo e mesmo nome com assinatura;
2. mesmo tipo e mesmo nome, com outra assinatura (ganhou ou perdeu parâmetro), se o da base não existe mais na branch;
3. mesmo nome com assinatura, em tipo que não existe mais na branch (o tipo foi movido ou renomeado).

Tipo é casado pelo nome completo; se não achar, pelo nome sem o namespace, quando o tipo da base não existe mais na branch.

- Os limiares são os da branch, aplicados aos dois lados.
- Método e tipo gerados por ferramenta não são comparados: saem com `cruzou` e `piorou` vazios e fora das contagens.
- Sem linha de base, nenhum item ganha `cruzou` nem `piorou`.

**O que não pode mudar:** `acima`, a lista `metodos`, o `resumo` e o veredito de quem não ligou o `G3`.

Limite conhecido: renomear o método (o nome, não a assinatura), ou renomear um tipo que passa de um limiar de tipo,
faz o item aparecer como quem cruzou.

### Dívida técnica de arquitetura (2026-11-30, AB#10912, ADR-0027)

Escrito antes do código. Decidido com o Daniel em 30/11: a unidade é tempo estimado, com nota de A a E; e a tabela de
tempo por problema (fórmulas das regras do NDepend onde existem; 30 min por ligação proibida e 1 h por tipo com
dependências demais, que são do depsnitch).

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json` | sem dívida | `divida`: `minutos`, `linhasLogicas`, `custoDeReescreverMinutos`, `razao`, `nota`, `porProblema` e `constantes` |
| `arquitetura.json`, cada método de `metodos` e cada tipo | sem o campo | `dividaMinutos`: a parcela dele; zero quando não deve nada ou é gerado por ferramenta |
| `arquitetura-base.json` | — | o mesmo, porque sai da mesma conta |
| relatório, aba Arquitetura | sem dívida | cartão "Dívida técnica" no topo: a nota, a razão, o total, a divisão por problema, onde está a maior parte, e como a conta é feita |

Tempo por problema:

| problema | tempo |
|---|---|
| método grande ou complexo | de 20 min a 3 h, pela nota `linhas/2 + complexidade de fonte + complexidade de IL/3`, de 30 a 400 |
| método com parâmetros demais | de 1 h (até 8 parâmetros) a 6 h (40 ou mais) |
| tipo com baixa coesão | de 5 min a 4 h, pela nota `1/(1,01 - LCOM)`, de 5 a 50 |
| herança funda | 3 min por classe base além de duas |
| tipo com dependências demais | 1 h |
| ciclo entre namespaces | 2 h por ciclo |
| ligação proibida | 30 min por ligação que quebra uma regra (sem as de exceção e as de código gerado) |

Custo de reescrever: 18 homens-dia por mil linhas lógicas, dia de 8 horas. Nota: A abaixo de 5%, B abaixo de 10%, C
abaixo de 20%, D abaixo de 50%, E com 50% ou mais. Código gerado por ferramenta fora da dívida e do custo.

**O que não pode mudar:** nenhum número que já existia, a comparação e o gate `G3`. A dívida não entra em gate.

Nesta entrega os tempos **não** são trocáveis pelo `.depsnitch.yml`, e não há tendência.

### Números da dívida declarados no `.depsnitch.yml` (2026-11-30, AB#10913, ADR-0027)

Escrito antes do código. Formato aprovado pelo Daniel em 30/11. Era a parte que tinha ficado de fora do AB#10912.

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml`, bloco `arquitetura` | `limiares`, `camadas`, `proibido` | também `divida`, com quatro chaves opcionais: `dias_por_mil_linhas`, `horas_por_dia`, `minutos_por_ligacao_proibida`, `minutos_por_tipo_com_dependencias_demais` |
| `arquitetura.json`, `divida.constantes` | sempre os números de partida | os números da corrida |
| relatório, cartão "Dívida técnica" | "30 min por ligação" e "1 h por tipo" escritos no texto | os números da corrida, e uma frase quando o repositório trocou algum |
| chave desconhecida, valor que não é número maior que zero, ou `horas_por_dia` acima de 24 | — | erro de configuração |

As fórmulas que vêm das regras do NDepend, o tempo por ciclo e o tempo por classe base continuam fixos.

**O que não pode mudar:** sem o bloco, a dívida sai idêntica.

### Tendência: histórico commitado no repositório do produto (2026-11-30, AB#10917, ADR-0028)

Escrito antes do código. Escolha do Daniel em 30/11: o histórico fica num arquivo commitado no repositório do produto
(e não à espera da esteira).

| o quê | antes | depois |
|---|---|---|
| linha de comando | `executar` sem registro | `executar --historico`: depois da corrida, grava o ponto do commit analisado em `depsnitch-historico.json`, na raiz do repositório do dev |
| repositório do produto | — | `depsnitch-historico.json`: `formato` e `pontos`; um ponto por commit, com data do commit, nota, razão, dívida, custo, linhas, contagens e a régua (limiares, números da dívida, número de regras) |
| `arquitetura.json` | sem o campo | `tendencia`: `estado` (`comHistorico`, `semHistorico` ou `ilegivel`), os `pontos` do arquivo do commit analisado (cada um com `outraRegua`) e o ponto `atual` |
| relatório, aba Arquitetura | sem série | cartão "Tendência": desenho da razão de dívida, tabela dos pontos e a corrida atual como último ponto |

- O arquivo lido pelo relatório é o do **commit analisado**; o gravado pelo `--historico` é o da pasta de trabalho do dev.
- Registrar o mesmo commit de novo troca o ponto.
- Arquivo que existe e não serve: o relatório diz o motivo, a análise sai inteira, e o `--historico` **não** grava por cima.
- `--historico` não vale com `--perfil` (não há repositório do dev onde gravar).
- O ponto não tem usuário, máquina nem caminho.

**O que não pode mudar:** nenhum número, nem o veredito. A tendência não entra em gate.

### Leitura da aba Arquitetura: layout, gráficos e textos (2026-11-30, AB#10918, ADR-0029)

Pedido do Daniel em 30/11. **Escrito depois do código, e não antes:** a mudança foi feita olhando capturas de tela, uma
volta por vez, e a lista do que mudaria só ficou clara no fim. Fica registrado como exceção à regra da casa.

Só a apresentação muda. Nenhum número, e nada no `arquitetura.json`.

| o quê | antes | depois |
|---|---|---|
| aba Arquitetura | uma coluna de cartões, na ordem em que foram sendo criados | cinco seções com título e uma frase de para que servem, e um índice no topo |
| o que a branch mudou | espalhado em três cartões diferentes | um bloco no topo, com os três números e ✓ ou ✕ |
| números do topo (assemblies, namespaces, tipos, linhas) | cinco quadros | uma linha de texto: são contexto, não destaque |
| cartão da dívida | quadros de tamanhos diferentes; tabela com a porcentagem; maiores devedores recolhidos | quadros numa grade; a nota com faixa de cor e rótulo; barra da parte de cada problema; os maiores devedores à vista, ao lado, com nome curto |
| tendência | desenho pequeno, sem eixo | eixo com três marcas, área, datas, o último ponto com o valor escrito, legenda; a tabela recolhe quando passa de quatro pontos |
| equilíbrio dos pacotes | dois desenhos soltos | dois painéis do mesmo tamanho, com legenda |
| matriz de dependência | ocupava a altura inteira (64 linhas no piloto) | cabe numa caixa de 560 px que rola, com os números das colunas fixos |
| listas de tipos | nome quebrando letra por letra em coluna estreita | o nome fica com a largura que sobra; os números não quebram |
| janela estreita | não conferida | conferida a 520 px: tudo empilha, e a barra da dívida some para sobrar texto |

O HTML das funções mudou em três pontos que os testes não fixavam: os cinco quadros do topo deixaram de existir, os
maiores devedores saíram de um `details`, e a tabela da tendência entrou num `details`.

Acrescentado no mesmo card, depois de o Daniel ver o relatório ("o grafo vai embolar tudo com muitos projetos"):

| o quê | antes | depois |
|---|---|---|
| grafo de dependência | toda ligação desenhada | as ligações que são só atalho de um caminho mais longo ficam escondidas (aparecem ao isolar um bloco, ao marcar a opção, ou sem JavaScript) |
| ordem dos blocos numa coluna | alfabética | a que cruza menos linhas (baricentro), com empate alfabético |
| bloco sem ligação nenhuma | desenhado numa coluna | fora do desenho, citado numa linha de texto |
| clicar num bloco | nada (só o passar do mouse destacava) | fixa o destaque e abre a ficha do projeto: números, o que usa e quem o usa |
| achar um bloco | — | caixa de busca pelo nome |
| ordem dos blocos no HTML | a da entrada | fixa (alfabética): o mesmo produto dá sempre o mesmo arquivo |

Medido num produto de mentira com 40 projetos em 6 camadas e 182 ligações: 86 são atalho; o desenho abre com 96.

### Ajuda para o dev em cada achado (2026-11-30, AB#10919, ADR-0030)

Escrito antes de ligar no relatório. Ideia do Daniel em 30/11 ("documentações pros desenvolvedores de acordo com os
achados"); ele aprovou começar por esta parte.

| o quê | antes | depois |
|---|---|---|
| grupo de achados, aberto | a tabela de ocorrências | antes da tabela, um bloco: o que é, por que importa e como corrigir, e onde ler mais |
| de onde vem a ajuda | — | `depsnitch/ajuda.py`: uma entrada por regra que o depsnitch emite; uma por família para as regras das ferramentas (segredos, avisos de pacote, `CAxxxx`, semgrep) |
| achado sem entrada no catálogo | — | sem bloco: aparece como antes |

**O que não pode mudar:** ferramentas, achados, contagens, gates e os golden. O extrator dos golden lê os grupos por
`<details class='grp'>`, `grp-tit` e as linhas da tabela; o bloco novo não tem nenhum dos três.

### Ver um projeto só na aba Arquitetura (2026-11-30, AB#10920, ADR-0031)

Escrito antes do código. Segunda parte do "relatório mais dinâmico" ("abrir um csproj isolado"); o Daniel aprovou seguir.

| o quê | antes | depois |
|---|---|---|
| aba Arquitetura, com mais de um projeto | só a visão do produto | um seletor de projeto ao lado do índice |
| ao escolher um projeto | — | a aba mostra só a página dele: números, quem ele usa e quem o usa, namespaces, os que mais devem, ligações proibidas que saem dele, e o que a branch mudou nele |
| ficha de um bloco no grafo de assemblies | números e as duas listas | mais o botão "ver só este projeto" |
| sem JavaScript | a aba inteira | igual: o seletor e as páginas de projeto ficam escondidos |

Dívida do projeto: a soma de `dividaMinutos` dos tipos e dos métodos dele, mais o tempo das ligações proibidas que
saem dele. A dívida dos ciclos é do produto e não entra em projeto nenhum. A soma dos projetos mais a dos ciclos dá a
dívida do produto (a menos do arredondamento de cada item).

**O que não pode mudar:** nenhum número da visão do produto, e nada no `arquitetura.json`.

### Versão que corrige em cada pacote vulnerável (2026-11-30, AB#10921, ADR-0032)

Terceira parte do "relatório mais dinâmico". Escrito junto com o código, não antes: a entrega foi desenhada para não
mudar nenhum golden, e a suíte confirmou.

| o quê | antes | depois |
|---|---|---|
| achado do `dotnet list`, numa corrida com `sbom` e Docker | a linha do `dotnet list` | mais: em uso, corrige na, direto ou transitivo, projeto e o comando |
| observação da etapa `dependencias-dotnet` | os projetos conferidos | mais uma frase: quantos achados ganharam versão, ou por que não houve consulta |
| `envelope.json` | achado sem `depsnitch/detalhe` | `depsnitch/detalhe` com a frase da correção. O schema não muda |
| texto da ajuda de pacote vulnerável | "abra o aviso e ache a versão" | "veja a linha do achado"; o aviso fica para quando não há versão |
| caixa de um grupo de achados aberto | até 420 px de altura | até 600 px (a ajuda mais a correção não cabiam) |

**Por que os golden não mudam:** os cenários chamam as etapas uma a uma, e a consulta ao OSV fica no fim da corrida
(`correcao.aplicar`, chamada só pelo `__main__`). Sem ela o achado tem `dados`, que ninguém mostra, e sai igual.

**O que não pode mudar:** quantidade, título, severidade, arquivo e regra dos achados; o resultado dos gates; a
impressão digital do achado no envelope (ela não usa o detalhe).

### Aviso que só o OSV vê vira achado (2026-11-30, AB#10922, ADR-0033)

Decisão do Daniel depois de ver a entrega anterior ("sim, devem"). Muda um item do "não pode mudar" acima: a
**quantidade** de achados da etapa `dependencias-dotnet`.

| o quê | antes | depois |
|---|---|---|
| aviso de NuGet que o OSV vê no SBOM e o `dotnet list` não listou | uma linha na observação da etapa | um achado da etapa, ferramenta `osv-scanner`, regra = identificador do aviso |
| etapa `dependencias-dotnet` sem achado, com `sbom` na corrida | não era conferida no OSV | é conferida |
| comando de um achado do `dotnet list` | maior versão entre os avisos listados no projeto | maior versão entre todos os avisos que o OSV conhece para o pacote naquela versão |
| observação da etapa | "Versão que corrige: consultada..." | "Conferência no OSV, a partir do SBOM: ..." |

Medido no piloto: 61 achados viraram 66. O veredito não muda: nenhum gate lê achado de dependência.

**Continua sem poder mudar:** título, severidade, arquivo e regra dos achados do `dotnet list`; os golden (a
conferência fica no `__main__`, fora dos cenários).

### `junit.xml` na pasta da corrida (2026-11-30, AB#10923, ADR-0034)

Item 4 da V1, primeira parte. Não muda nenhum golden: o arquivo é gerado no fim da corrida, pelo `__main__`, dos TRX
que a etapa `testes` já guardava em `brutos/`. A etapa `testes` não mudou.

| o quê | antes | depois |
|---|---|---|
| pasta da corrida, com a etapa `testes` | relatório, `envelope.json`, `brutos/` | mais o `junit.xml` |
| terminal | `relatorio`, `json`, `brutos` | mais a linha `junit` |
| corrida sem a etapa `testes` ou sem TRX | — | igual: sem `junit.xml` |

**O que não pode mudar:** o veredito, os achados da etapa `testes` e o conteúdo de `brutos/`.

### Aviso de versão do .NET sem suporte (2026-11-30, AB#10924, ADR-0035)

Item 4 da V1, segunda parte. A etapa `dependencias-dotnet` passa a conferir a versão do .NET de cada `.csproj`.

| o quê | antes | depois |
|---|---|---|
| projeto em versão do .NET que saiu de suporte | nada | um achado por projeto e versão, regra `dotnet-sem-suporte`, severidade média |
| projeto cuja versão não deu para ler, ou versão fora da tabela | nada | uma frase na observação da etapa |

**Os golden não mudam hoje:** a fixture é `net10.0`, com suporte até 14/11/2028. **Vão mudar nesse dia:** a partir de
15/11/2028 a fixture ganha o achado, se ninguém a subir de versão antes. É o comportamento certo, não um defeito.

**O que não pode mudar:** os achados do `dotnet list`, o veredito dos gates.

### Base de avisos local e `depsnitch atualizar` (2026-11-30, AB#10926, ADR-0037)

Item 6 da V1, no jeito de rodar de hoje. Não muda nenhum golden: a conferência no OSV fica no `__main__`.

| o quê | antes | depois |
|---|---|---|
| conferência no OSV, com a base local de menos de 24 h | sempre pela rede | sem rede (`--network none`), com a base montada só para leitura |
| conferência com a base velha, ausente ou que não funcionou | pela rede | igual, pela rede |
| observação da etapa `dependencias-dotnet` | "Conferência no OSV, a partir do SBOM: ..." | diz de onde veio: "(sem rede, base local de ...)" ou "(pela rede, porque ...: rode `depsnitch atualizar`)" |
| `depsnitch doutor` | sem a base | linha "Base de avisos" |

Medido no piloto: 72 achados sem rede e 72 pela rede, idênticos.

**O que não pode mudar:** os achados e o veredito, com ou sem a base. **Os testes não dependem da base de quem roda:**
`DEPSNITCH_BASES` aponta para uma pasta vazia nos testes da conferência e do doutor.

### Números de alcance de cada etapa (2026-12-01, AB#10928, ADR-0038)

Escrito antes do código. Item 3 da V1, primeira parte. Regra do Daniel (opção A): lacuna aparece, não muda estado
nem gate.

| o quê | antes | depois |
|---|---|---|
| `envelope.json`, `etapas[].alcance.analisados` | sempre `null` | o número, nas 8 etapas |
| `etapas[].alcance.elegiveis` | sempre `null` | o número em `dependencias-dotnet`, `sast-dotnet`, `testes` e `estrutura`; `null` nas outras |
| `etapas[].alcance.lacunas` e `resumo.lacunasDeAlcance` | ausente e vazio | uma frase por projeto que devia ter sido lido e não foi |
| `etapas[].alcance.falhasParse` | ausente | na etapa `sast`, os arquivos que o semgrep leu só em parte |
| relatório, cabeçalho de cada ferramenta | estado, contagem e tempo | mais "leu N de M projetos" (ou "leu N commits") |
| relatório, faixa antes dos números | só etapa que não executou | também as lacunas, com nome |

**Onde o denominador fica `null`, e por quê (medido, não estimado):**

- `segredos`: no piloto o gitleaks disse "283 commits scanned"; o git conta 324 commits ao todo e 284 sem os de merge.
  O gitleaks conta o commit que tem diferença para ler, e não há comando do git que dê o mesmo número.
- `dependencias`: o osv-scanner diz quais arquivos leu; a lista de nomes de arquivo que ele reconhece não é do depsnitch.
- `sast`: o semgrep decide o que é alvo; a saída dá o que ele leu e o que leu só em parte.
- `sbom`: componente não tem "quanto devia".

**O que não pode mudar:** estado de etapa, veredito, código de saída e achados, com ou sem lacuna. O schema do
`envelope.json` continua o 1.2.0: os campos já existiam.

### `envelope.json` 1.3.0: os campos que o relatório mostra e o JSON não tinha (2026-12-01, AB#10930, ADR-0039)

Escrito antes do código. Fatia 1 de 4 do "HTML gerado do JSON" (opção A, escolhida pelo Daniel). Só campos novos.

| o quê | antes (1.2.0) | depois (1.3.0) |
|---|---|---|
| `schemaVersion` | `1.2.0` | `1.3.0` |
| achado de pacote com a versão que corrige | só a frase em `depsnitch/detalhe` | mais `depsnitch/correcao`, em campos |
| achado cuja ferramenta não é a da etapa | nada | `depsnitch/ferramenta` |
| etapa `naoExecutada` | só o estado e o motivo | mais `naoExecutadaPor`: `ferramentaIndisponivel` ou `pulada` |
| `politica` | sem as etapas de aviso que não terminaram | `incompletas` |
| arquivos da pasta da corrida | não listados | `artefatos` |

**O que não pode mudar:** nenhum campo que já existia; a impressão digital dos achados; o relatório (ele só passa a
ler do JSON na fatia 2). O schema 1.2.0 continua no repositório, para quem guardou envelope antigo.

### O relatório passa a ser desenhado a partir do `envelope.json` (2026-12-01, AB#10931, ADR-0040)

Fatia 2 de 4 do "HTML gerado do JSON". O `executar` monta o envelope e desenha o relatório a partir dele; os cenários
dos golden fazem o mesmo caminho (`cenarios.envelope_do_cenario`).

**Os golden não mudaram.** O extrator lê gates, ferramentas, observações e, de cada achado, severidade, título, local
e regra: tudo isso sai igual depois de passar pelo JSON. As diferenças estão no que o extrator não lê:

| o quê | antes | depois |
|---|---|---|
| detalhe de um segredo | fingerprint, commit, **autor e data do commit** | fingerprint e commit |
| texto com caminho da pasta do clone (erro de build, por exemplo) | o caminho da máquina aparecia | caminho relativo ao repositório |
| caminho do arquivo no índice de busca do grupo | com a barra do sistema (`src\fx\cripto.cs`) | sempre `src/fx/cripto.cs` |
| mensagem de teste muito longa | inteira | cortada no mesmo teto do JSON |

Conferido pedaço por pedaço nos quatro cenários gravados: fora dessas, nenhuma diferença
(`test_nos_cenarios_gravados_o_relatorio_do_envelope_so_difere_do_antigo_no_que_foi_decidido`).

**O que não pode mudar:** veredito, estados, contagens, títulos, locais e regras; o bloco de correção do pacote.

### Faixa "o que as ferramentas nunca cobrem" (2026-12-01, AB#10932, ADR-0041)

Escrito antes do código. Fatia 3 de 4 do "HTML gerado do JSON".

| o quê | antes | depois |
|---|---|---|
| limites de desenho de cada etapa (`alcance.naoCobre`) | só no `envelope.json` | também no relatório, numa faixa recolhida antes dos números |
| texto dos limites | sem acento | com acento: passou a ser lido por gente |

**Os golden não mudam:** a faixa nova tem classe própria (`limites`), e o extrator lê `aviso`, `ferr` e os grupos.
**O que não pode mudar:** as duas faixas que já existiam ("Leitura incompleta" e "Leitura com lacuna"), que vêm antes.

### `depsnitch relatorio`: refazer o relatório de uma corrida guardada (2026-12-01, AB#10933, ADR-0042)

Fatia 4 de 4. Comando novo; não muda nenhuma saída da corrida, e os golden não mudam.

Conferido numa corrida real do piloto: o relatório refeito da pasta é idêntico ao que a corrida gravou (1,6 MB), menos a
hora em que foi gerado. Uma corrida guardada no formato 1.2.0 também é lida; ela sai sem o bloco de correção do pacote
(66 blocos no original, nenhum no refeito), porque o arquivo antigo só tem a frase.

### Projeto de teste no executor novo do .NET, o Microsoft.Testing.Platform (2026-12-01, AB#10934, ADR-0043)

Escrito antes do código. Achado no primeiro produto fora do piloto: os 9 projetos de teste dele usam o executor novo
(`global.json` com `test.runner = Microsoft.Testing.Platform`) e nenhum executava pelo depsnitch.

| o quê | antes | depois |
|---|---|---|
| projeto de teste com o executor novo | `dotnet test <projeto> --logger trx`, que o SDK 10 recusa; achado `teste-nao-executou` | `dotnet test --project <projeto>`, rodado da pasta do `global.json`, com a opção de TRX do projeto |
| projeto no executor novo sem como gravar TRX | o mesmo achado, com a mensagem crua do SDK | o mesmo achado, com o que falta e como resolver |
| projeto de teste no executor antigo (VSTest) | como sempre | igual: mesmo comando |

**Os golden não mudam:** a fixture não tem `global.json`, então os comandos dela são os mesmos e as gravações servem.
**O que não pode mudar:** o comando e o resultado de projeto no executor antigo.

### Monorepo: uma corrida por módulo (2026-12-01, AB#10935, ADR-0044)

Escrito antes do código. Decisão do Daniel (opção B) depois do primeiro teste num monorepo.

| o quê | antes | depois |
|---|---|---|
| `.depsnitch.yml` | só na raiz do repositório | também na pasta de um módulo; vale o mais perto de onde o depsnitch foi chamado |
| caminhos do `.depsnitch.yml` de um módulo | — | relativos à pasta do módulo |
| corrida de um módulo: projetos de teste | todos os do repositório | só os de dentro da pasta do módulo |
| corrida de um módulo: segredos, arquivos de dependência, versão do .NET | o repositório inteiro | só o que está dentro da pasta do módulo; o que ficou de fora é dito na observação |
| nome da corrida de um módulo | o do repositório | `<repositório>-<módulo>` |
| raiz sem `.depsnitch.yml`, com módulos | "não existe `.depsnitch.yml`" | o mesmo erro, com a lista dos módulos |

**Na raiz nada muda** (módulo vazio): mesmos comandos, mesmos achados. Os golden são de repositório com `.depsnitch.yml`
na raiz e não mudam.

### gitleaks 8.30.1 e `.depsnitch.yml` sem solution (2026-12-01, AB#10936, ADR-0045)

Achado no primeiro produto fora do piloto. O `.gitleaks.toml` dele libera um arquivo com `[[allowlists]]`, sintaxe que o
gitleaks 8.21.2 não entende: o depsnitch acusava 2 segredos críticos que o CI do produto (8.30.1) não acusa.

| o quê | antes | depois |
|---|---|---|
| imagem do gitleaks | `v8.21.2` | `v8.30.1` |
| opção do relatório | `--report-path /dev/stdout` | `--report-path -` |
| `.depsnitch.yml` sem `dotnet.solution` | sempre inválido | válido quando nenhuma etapa pedida lê a solution (só `segredos`, por exemplo) |

**Medido antes de trocar:** com `/dev/stdout` a 8.30.1 não escreve nada na saída. Na primeira regravação a etapa saiu
"falhou: a saída do gitleaks não é JSON", e o gate `G2` "não executado". A prova de leitura (ADR-0013) pegou; a opção foi
corrigida para `-`, que é a forma documentada.

**Regravado:** os quatro cenários, com a ferramenta nova. **Os golden não mudaram** (só o fim de linha, descartado): mesmos
segredos, mesmos gates, mesmas contagens. As gravações mudaram: comando novo do gitleaks e as respostas das outras
ferramentas da data da regravação. Dois testes do `junit.xml` conferiam a hora e a duração do TRX gravado; passaram a
conferir a forma.

**Ferramenta mais nova enxerga mais:** no piloto, 14 segredos contra 13 (a 8.30.1 tem uma regra de chave da OpenAI).

### Cartão do gate com muitos detalhes (2026-12-01, AB#10939)

Visto no relatório de um produto real (14 projetos, branch com 96 pontos de arquitetura piorados): o cartão do `G3` listava
todos os detalhes e ocupava três telas antes do primeiro número; o texto do `G1` vazava do cartão.

| o quê | antes | depois |
|---|---|---|
| detalhes de um gate | todos à vista | os 2 primeiros à vista; o resto recolhido em "mais N detalhes" (abre sem JavaScript) |
| texto longo sem espaço (caminho de projeto, namespace) | vazava do cartão | quebra dentro dele |

Nada é cortado: o HTML continua com todos os detalhes. O extrator dos golden não lê os detalhes dos gates.

### Mapa de dependência navegável, fatia 1 (2026-12-01, AB#10941)

Pedido do arquiteto depois do teste num produto real (11 assemblies, 195 namespaces): o grafo era fixo, parava no
namespace e, acima de 30 namespaces, nem era desenhado.

| o quê | antes | depois |
|---|---|---|
| cartão "Grafo de dependência", com JavaScript | grafo fixo entre assemblies; entre namespaces só até 30 | mapa navegável: assembly por fora, namespace por dentro, zoom, busca e seleção |
| o mesmo cartão, sem JavaScript | grafo fixo | o mesmo grafo fixo (continua no HTML) |
| `arquitetura.json`, cada tipo | sem a lista do que usa | campo novo `usa` (aditivo) |

O extrator dos golden não lê o grafo. Relatório refeito de corrida antiga (sem `usa`) sai como antes.

### Mapa de dependência, fatia 2: classes dentro do namespace (2026-12-01, AB#10942)

| o quê | antes | depois |
|---|---|---|
| namespace no mapa | bloco fechado | abre e mostra as classes dele, com as ligações entre elas e com o resto |
| botão "abrir tudo" | abria os assemblies (era tudo o que havia) | chama "abrir os assemblies": abrir todas as classes seriam milhares de blocos |
| dado embutido no HTML | assemblies e namespaces | mais um bloco por tipo, com o nome sem o namespace (cerca de 230 KB num produto de 2.500 tipos) |

O extrator dos golden não lê o mapa.

### Mapa de dependência, fatia 3: o que a branch mudou (2026-12-01, AB#10943)

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json`, com comparação | ciclo, limiar e ligação proibida | mais `novo` e `usaNovo` em cada tipo, e quatro totais em `comparacao` (aditivo; nenhum gate lê) |
| mapa, com comparação | igual ao de sem comparação | bloco e ligação com novidade em laranja, com marca (`＋`, `▲`, `↺!`); o resto apagado enquanto "destacar o que a branch mudou" estiver marcado |
| mapa, sem comparação | | igual ao de antes |

O extrator dos golden não lê o mapa nem esses campos.

### Aba de testes com os números (2026-12-01, AB#10945)

Visto num produto real: a corrida guardava 6.162 testes, 47 pulados e o tempo de cada um, e a aba dizia só "verde".

| o quê | antes | depois |
|---|---|---|
| aba "Build e testes" | só a lista de achados da ferramenta | antes dela, o cartão "Testes": números, tabela por projeto, falhas, mais lentos, pulados por motivo |
| `envelope.json`, `testes` | sempre `null` | `projetos` preenchido quando há `junit.xml` (formato que o schema 1.3.0 já previa) |
| `junit.xml`, teste pulado | `<skipped />` | `<skipped message="...">` quando o executor escreveu o motivo |

Os cenários gravados não têm TRX, então os golden não mudam.

### TRX guardado que não abria (2026-12-01, AB#10946)

Teste com nome parecido com caminho de pasta fazia a marca `<caminho local>` entrar crua no TRX de `brutos/`, e o arquivo deixava
de ser XML válido (2 de 3 no produto real). Agora, em `.trx` e `.xml`, a marca entra como `&lt;caminho local&gt;`. O `junit.xml`
não era afetado: ele é montado antes da limpeza.

### Aba de SBOM com o inventário (2026-12-01, AB#10947)

Visto num produto real: a corrida guardava a licença de 207 componentes e quem depende de quem; a aba mostrava só os 9 sem licença.

| o quê | antes | depois |
|---|---|---|
| aba "SBOM e licenças" | só a lista de achados da ferramenta | antes dela, o cartão "Inventário de componentes": números, licenças em barras, tabela com busca e "de onde vem" |

Nenhum arquivo da corrida muda: o cartão é desenhado do `sbom-dotnet.json` que já era gravado. Os cenários gravados não têm SBOM, então os golden não mudam.

### Aba Código enxuta (2026-12-01, AB#10948)

Visto num produto real: 15.455 achados de código, 60 deles de segurança, 38% em código de teste; a aba era 3,9 MB dos 5,2 MB do relatório.

| o quê | antes | depois |
|---|---|---|
| topo da aba Código | a barra de filtro | antes dela, o cartão "O que há nesta aba" (segurança, qualidade e estilo, código de teste) |
| grupo de regra de segurança | igual aos outros | selo "segurança"; botão "só segurança" na barra |
| ocorrência em código de teste | igual às outras | contada no grupo e marcada; botão "esconder código de teste" (só com a etapa de testes) |
| grupo com mais de 30 ocorrências | todas no HTML | as 30 primeiras; as outras compactadas, a um clique |

Os cenários gravados não têm grupo com mais de 30 ocorrências. Cenário com achado de código ganha o cartão do topo: é diferença esperada no texto, não nos números.

### Aba Dependências por pacote (2026-12-01, AB#10949)

Visto num produto real: 163 achados na aba eram 30 pacotes; um só pacote do front tinha 20 avisos.

| o quê | antes | depois |
|---|---|---|
| topo da aba Dependências | a barra de filtro | antes dela, o cartão "Por pacote": números e uma linha por pacote numa versão |

Nenhum achado muda. Cenário com achado de dependência ganha o cartão: diferença esperada no texto, não nos números dos achados.

### Versão que corrige para pacote do front; envelope 1.4.0 (2026-12-01, AB#10950)

| o quê | antes | depois |
|---|---|---|
| achado de pacote do front (`osv-scanner`) | título e resumo do aviso | bloco de correção: em uso, corrige na, e o caminho para atualizar (sem comando) |
| `envelope.json` | 1.3.0; achado do front sem `depsnitch/correcao` | 1.4.0; `depsnitch/correcao` com `ecossistema` |
| tabela "Por pacote" | "atualizar para" só em .NET | também nos pacotes do front |

**Golden regravados:** `fx-main` e `fx-quebrado-cs`. A única diferença são as 5 linhas do `lodash 4.17.15` em cada um: o texto da linha passou a ser o bloco de correção. Conferido campo a campo antes de gravar; severidade, contagem e gates não mudaram.

### Painel por assunto na Visão geral (2026-12-01, AB#10951)

| o quê | antes | depois |
|---|---|---|
| topo da Visão geral | os cinco números por severidade | antes deles, o cartão "Como está o projeto": uma nota de A a E por assunto, com o motivo |

A nota é só leitura: nenhum gate, veredito ou achado muda. O extrator dos golden não lê o painel.

### Nota por assunto no envelope (2026-12-01, AB#10952)

| o quê | antes | depois |
|---|---|---|
| `envelope.json` | a nota do painel só existia no HTML | campo `notas` na raiz (formato 1.4.0) |
| painel do relatório | calculava a nota ao desenhar | mostra a nota que está no envelope; sem o campo, calcula |

O schema `envelope-1.4.0.schema.json` foi alterado no mesmo dia em que nasceu, antes de qualquer corrida real gravar um 1.4.0: ganhou `notas`.

### Tendência das notas (2026-12-02, AB#10953)

| o quê | antes | depois |
|---|---|---|
| ponto do `depsnitch-historico.json` | só os números da arquitetura | também `assuntos`, com a nota de cada assunto (opcional; formato continua `depsnitch-historico/1`) |
| cartão do painel | nota e motivo | mais uma linha: melhorou, piorou ou igual, contra o último ponto do histórico que tem as notas |

Sem histórico, ou com histórico antigo, o painel sai como antes, com uma frase dizendo como registrar.

### Mapa de calor do código (2026-12-02, AB#10955)

| o quê | antes | depois |
|---|---|---|
| seção "Onde mexer" da aba Arquitetura | só tabelas | antes delas, o mapa de calor: um retângulo por tipo, área pelo tamanho, cor pela métrica escolhida |

Nenhum arquivo da corrida muda. O extrator dos golden não lê o mapa.

### Pontos quentes (2026-12-02, AB#10959)

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json` | sem nada sobre mudança | campo novo `pontosQuentes` (aditivo; nenhum gate lê) |
| seção "Onde mexer" | mapa de calor e tabelas | mais o cartão "Pontos quentes", com os arquivos que devem e mudam |

A etapa de estrutura passa a rodar um `git log` do último ano. O extrator dos golden não lê o cartão.

### Relatório abria rolado para baixo (2026-12-02, AB#10963)

Com a aba marcada no endereço, o navegador rolava até a seção e deixava o cabeçalho e o veredito fora da tela (922 pontos, medido
num produto real). Regressão das entregas de 01/12. Com script, a margem de rolagem da aba faz o destino ser o topo. Só estilo:
nenhum número muda.

### Textos dos gates com acento, só no relatório (2026-12-02, AB#10966)

| o quê | antes | depois |
|---|---|---|
| cartão do veredito no HTML | `NAO MERGEAR`, `NAO EXECUTADO`, "a etapa segredos nao rodou" | `NÃO MERGEAR`, `NÃO EXECUTADO`, "a etapa segredos não rodou" |

Decisão do Daniel (opção A): o acento entra só na tela. O `envelope.json` e o terminal continuam com os valores sem acento.
Os golden leem o veredito do HTML, por isso o bloco `gates` deles mudou; nenhum outro bloco mudou.

### Ciclo de namespace falso por tipo gerado (2026-12-02, AB#10973)

| o quê | antes | depois |
|---|---|---|
| procura de ciclo entre namespaces | todas as ligações entre tipos | sem a ligação em que um dos lados é tipo gerado |

Achado num produto real: o `Program` sem namespace e os tipos que o compilador cria ficavam no mesmo namespace vazio e fechavam um ciclo
com quase todo o produto (21 de 26 namespaces num módulo, 9 de 11 em outro). Recalculado com os dados da mesma corrida: 3 ciclos de 2
e 1 ciclo de 2. A dívida técnica conta cada ciclo: onde um ciclo grande virou três pequenos, a dívida dos ciclos subiu.
Os golden e a fixture de arquitetura não mudam.

### `dotnet.solution` com arquivo de projeto na etapa de estrutura (2026-12-02, AB#10974)

A etapa rodava `dotnet sln <arquivo> list`, que recusa um `.csproj`, e saía "sem prova de leitura". Agora lê esse projeto, como o alcance já dizia.

### Construtor de record posicional fora da dívida (2026-12-02, AB#10975, ADR-0058)

| o quê | antes | depois |
|---|---|---|
| construtor de record posicional com parâmetros acima do limiar | "método com parâmetros demais", de 1 h a 6 h cada | fora da dívida; o record sai em `recordsComMuitosCampos`, sem minutos |
| `divida.constantes` | sem a chave | `construtorDeRecordPosicionalConta: false` (é a régua: ponto antigo do histórico vira "outra régua") |
| aba Arquitetura | sem o cartão | cartão "Records com muitos campos", no fim de "Onde mexer" |

Decisão do Daniel (opção A), a partir do uso num produto real: num módulo, 56 dos 86 itens e 72 das 154 horas de dívida eram construtores de record.
Recalculado com os dados da mesma corrida: a razão de dívida desse módulo foi de 16,2% para 8,6% (nota C para B).
A fixture de arquitetura e os golden não mudam: nenhum deles tem record posicional acima do limiar.

### Revisão de código de 03/12/2026 (AB#10977)

Uma revisão do código inteiro confirmou 16 defeitos; 15 foram corrigidos aqui, cada um com teste em `testes/test_revisao_de_codigo.py`. O que muda de comportamento:

| o quê | antes | depois |
|---|---|---|
| `.gitleaksignore` alterado na branch, na corrida sem `--perfil` | a comparação era da branch com ela mesma: o aviso "ALTERADO NESTA BRANCH" nunca aparecia | compara com o commit base da corrida |
| erro interno ou Ctrl+C depois da cópia | o clone ficava na pasta temporária, sem aviso | o clone é apagado em qualquer saída (salvo `--manter-clone`) |
| etapa que não existe (`--so segredo`, ou num perfil) | era ignorada, e a corrida podia terminar "leitura completa" | a corrida para com código 3 e lista as etapas que existem |
| Python 3.11 | apagar o clone levantava erro (parâmetro que só existe no 3.12) | funciona nas duas versões |
| ponto do histórico sem `nota` | o relatório caía com erro interno | o ponto sai com "—" no lugar da nota |
| acento no cartão do gate | nome de namespace ou tipo igual a uma palavra da lista era "corrigido" (`Relatorio` virava `Relatório`) | só troca palavra toda em minúscula ou toda em maiúscula |
| ferramenta que falhou ou não rodou | aparecia com "nenhum achado" | "sem leitura", e a frase diz que não dá para saber |
| motivo de "sem linha de base" | ia para o `arquitetura.json` sem passar pelo limpador | passa pelo limpador |
| `nome` no `.depsnitch.yml` | qualquer texto; podia levar a corrida para fora da pasta de saída | só letras, números, espaço, ponto, hífen e sublinhado |
| arquivo com acento no nome | nunca virava ponto quente | entra |
| `.dcproj`, `.shproj` e `.esproj` na solution | viravam "projeto que devia ter sido lido" | não contam: só projeto de C#, VB e F# |
| SBOM ilegível | "0 componentes", etapa ok | etapa falha, "sem prova de leitura" |
| versão da ferramenta no envelope, dentro da imagem | sempre vazia | a versão do programa |
| duração de teste | "1 min 60 s" | "2 min 0 s" |
| link do arquivo | qualquer endereço com "gitlab" no texto | só quando o servidor é um GitLab |

Os golden não mudam. Ficou sem correção, por ser decisão de desenho: `ambiente.permitir` é lido do `.depsnitch.yml` do próprio repositório analisado.

### Cobertura de teste (2026-12-06, AB#10997, ADR-0059)

| o quê | antes | depois |
|---|---|---|
| etapas | sete | mais a `cobertura`, opcional (não entra nas etapas de partida) e sempre a última |
| pasta da corrida | sem cobertura | `cobertura.xml`, em Cobertura, só com caminho relativo |
| `envelope.json` | `testes.coberturaCodigo` nunca saía | sai quando a etapa mede (o campo já existia no schema 1.4.0; `linhasAlteradas` fica `null`) |
| aba Build e testes | só os testes | mais o cartão "Cobertura de teste" |
| G1 e nota de Testes | olhavam o primeiro resultado da categoria de testes | ignoram o resultado da cobertura, que é medida e não verificação |

Os golden não mudam: nenhum cenário gravado pede a etapa.

### O que mudou no código (2026-12-08, AB#11064, ADR-0060)

| o quê | antes | depois |
|---|---|---|
| `estrutura.json`, cada método | sem impressão do corpo | campo `corpo`: SHA-256 (16 hexadecimais) do IL normalizado, ou `null` sem corpo |
| `arquitetura.json` | sem o campo | `mudancasDeCodigo`: métodos novos, alterados, removidos e quebras de API pública contra o commit base |
| seção Esta branch | sem o cartão | cartão "O que mudou no código" |

A fixture de arquitetura (`testes/fixtures/arq/estrutura.json`) foi regravada: o campo novo em cada método. O teste no Linux confere que o
arquivo sai igual byte a byte, inclusive a impressão. O cache do commit base se renova sozinho: a versão do leitor muda com o fonte do extrator.
Os golden não mudam.

### Aninhamento, variáveis, comentário e privado sem chamada (2026-12-08, AB#11065, ADR-0061)

| o quê | antes | depois |
|---|---|---|
| `estrutura.json`, cada método | sem as três medidas | `variaveis` (IL), `aninhamentoDeFonte` e `linhasDeComentario` (fonte; `null` como a complexidade de fonte) |
| `arquitetura.json`, `metodos` | quatro medidas | mais as três, sem limiar |
| `arquitetura.json` | sem o campo | `metodosSemChamada` e `resumo.metodosSemChamada` |
| relatório | sem as colunas e sem o cartão | três colunas em "Métodos que merecem olhar" e o cartão "Métodos privados que ninguém chama" |

A fixture de arquitetura foi regravada. Os golden não mudam.

### Limiar de aninhamento e de variáveis (2026-12-08, AB#11066, ADR-0062)

| o quê | antes | depois |
|---|---|---|
| `arquitetura.json`, `limiares` | nove | onze: mais `aninhamentoDeFonte` (4) e `variaveis` (8) |
| `arquitetura.json`, `metodos` | só informavam | passar de um deles põe o método na lista, na dívida e no G3 |
| `.depsnitch.yml` | sem as chaves | `arquitetura.limiares.aninhamento` e `arquitetura.limiares.variaveis` |
| histórico | | os pontos de antes ficam como "medido com outra régua" |

A fixture não tem método acima dos dois: o documento de arquitetura só ganha os dois limiares. Os golden não mudam.

### A etapa sast troca o semgrep pelo Opengrep com regras do depsnitch (2026-12-08, AB#10965, ADR-0063)

| o quê | antes | depois |
|---|---|---|
| ferramenta da etapa `sast` | `semgrep` (imagem `semgrep/semgrep:1.97.0`, regras `p/typescript` e `p/react` do registro) | `opengrep` 2.1.0, binário conferido por SHA-256, regras em `depsnitch/regras_sast/` |
| fx-main e fx-quebrado-cs | só o `dangerouslySetInnerHTML` | também o `eval(props.expr)` plantado em `App.tsx`, que o semgrep não pegava (`codigo-montado-em-execucao`, média) |
| fx-falhas, F3 | imagem do semgrep que não sobe: `falhou` | opengrep que não baixou: `não rodou`, com o motivo |
| fx-falhas, F4c | semgrep sem rede: `falhou` | caso removido: o Opengrep não usa rede depois de baixado |
| resposta guardada | `brutos/sast.semgrep.json` | `brutos/sast.opengrep.json`, com o id da regra sem o caminho da máquina |
| gravações | | o comando gravado é `opengrep`; a pasta das regras vira `<REGRAS_SAST>` e o prefixo que o Opengrep põe no id vira `<REGRAS_SAST_PONTOS>` |

As gravações e os golden dos quatro cenários foram regravados.

