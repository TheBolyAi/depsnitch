---
name: configurar-depsnitch
description: Criar ou revisar o `.depsnitch.yml` de um repositório .NET (com ou sem front), conversando com o dono do projeto, para o depsnitch analisar segredos, pacotes, código, testes, SBOM e arquitetura, e barrar o merge com os gates G1, G2 e G3. Use quando pedirem "configura o depsnitch neste projeto", "cria o .depsnitch.yml", "coloca o depsnitch no repositório", "liga os gates", "declara as camadas", "o depsnitch não roda aqui", "prepara o projeto para o depsnitch", ou quando um repositório sem `.depsnitch.yml` precisar ser analisado. Também vale para monorepo (um arquivo por módulo) e para ajustar um `.depsnitch.yml` que já existe.
---

# Configurar o depsnitch num projeto

Esta skill cria o `.depsnitch.yml` de um repositório, o arquivo que diz ao depsnitch **o que analisar** e **com que regras**. Ela faz isso em conversa com o **dono do projeto** (quem responde pelo repositório e decide o que barra o merge): a IA descobre sozinha tudo o que dá para ler no código, pergunta só o que é decisão, escreve o arquivo, valida, roda a primeira análise e entrega um resumo.

**Resultado esperado:** um `.depsnitch.yml` válido, commitado numa branch, uma primeira corrida que termina com relatório, e uma lista curta do que ficou para decidir depois.

## O que é o depsnitch, em um parágrafo

O depsnitch é uma CI local para .NET 6 ou mais novo. Ele copia o último commit do repositório para uma pasta limpa, roda as verificações (segredos no histórico, pacotes com vulnerabilidade, análise do código C# e do front, build e testes, SBOM, arquitetura) e grava um relatório HTML com o veredito no topo: **PODE MERGEAR** ou **NÃO MERGEAR**. Quem decide o veredito são os **gates**, que o `.depsnitch.yml` liga:

| gate | barra o merge quando | precisa da etapa |
|---|---|---|
| `G1` | o build quebra ou um teste falha | `testes` |
| `G2` | há segredo (senha, token, chave) no histórico fora da lista de aceitos | `segredos` |
| `G3` | a branch **piora** a arquitetura: cria dependência proibida entre camadas, põe namespace em ciclo, ou faz método ou tipo passar de um limiar | `estrutura` |

Sem gates (modo `relatorio`), o depsnitch mostra tudo e não barra nada.

## Arquivos desta skill

| arquivo | quando ler |
|---|---|
| [`perguntas.md`](perguntas.md) | antes de falar com o dono: as perguntas, por que cada uma existe, a resposta padrão e o que muda no arquivo |
| [`descoberta.md`](descoberta.md) | na fase 1: os comandos para levantar os fatos do repositório sem perguntar |
| [`referencia-do-arquivo.md`](referencia-do-arquivo.md) | ao escrever: cada chave, o tipo, o padrão e o erro que o depsnitch dá quando ela está errada |
| [`modelos/`](modelos/) | ponto de partida: do mínimo ao completo, monorepo e front. Todos passam no validador do depsnitch (a suíte dele confere) |

## Antes de começar

1. **O depsnitch precisa estar instalado na máquina** (o repositório dele clonado, com o ambiente virtual). Procure, nesta ordem: a variável `DEPSNITCH_RAIZ`; uma pasta `depsnitch` ao lado do repositório do produto; o que o dono disser. O comando é:

   ```text
   <pasta do depsnitch>/.venv/Scripts/python -m depsnitch     (Windows)
   <pasta do depsnitch>/.venv/bin/python -m depsnitch         (Linux e macOS)
   ```

   Nesta skill ele aparece como `depsnitch`. Sem o depsnitch na máquina, dá para escrever o arquivo, mas não para validar nem rodar: diga isso ao dono no resumo final.

2. **Combine com o dono o que você pode fazer no repositório.** O padrão desta skill é: criar uma branch, escrever o `.depsnitch.yml`, commitar nela, rodar o depsnitch localmente. **Não** fazer push, **não** abrir merge request e **não** mexer na branch principal sem o dono pedir. Se o projeto tiver regras próprias para agentes (um `CLAUDE.md`, um `AGENTS.md`, um guia de contribuição), elas mandam.

## O fluxo

São seis fases. Não pule a 1 nem a 3: arquivo escrito sem descoberta vira chute, e arquivo não validado falha na primeira corrida.

### Fase 1. Descobrir (sem perguntar)

Leia o repositório e levante os fatos. Os comandos estão em [`descoberta.md`](descoberta.md). Ao fim, você precisa ter:

- [ ] a raiz do repositório e a branch principal;
- [ ] se é **um produto** ou **monorepo** (várias solutions em pastas diferentes, cada uma com o seu `src` e `tests`); no monorepo, se os testes de algum módulo moram **fora** da pasta dele (uma pasta `tests` comum): esses entram em `dotnet.test_projects` do módulo, com `../` (`docs/monorepo.md`);
- [ ] a(s) solution(s): `.sln`, `.slnx`, ou o `.csproj` único;
- [ ] os projetos de teste: os `.csproj` que referenciam `Microsoft.NET.Test.Sdk`, e se algum parece de integração (nome com `Integration`, `E2E`, `Integracao`; referência a `Testcontainers`, banco, fila);
- [ ] os frameworks (`<TargetFramework>`): o depsnitch atende .NET 6 ou mais novo; versão fora de suporte vira aviso no relatório;
- [ ] se há `global.json` (o executor novo de testes, Microsoft.Testing.Platform, aparece lá);
- [ ] se há front: `package.json`, arquivos `.ts`, `.tsx`, `.js`; e a pasta dele;
- [ ] os arquivos de dependência: `package-lock.json`, `packages.lock.json`;
- [ ] os nomes dos assemblies (o nome do `.csproj` sem extensão) e dos namespaces raiz, para propor camadas;
- [ ] se já existe `.depsnitch.yml` (então é revisão, não criação) e `.gitleaksignore`.

Não altere nada nesta fase.

### Fase 2. Perguntar ao dono (só o que é decisão)

Mostre ao dono, em poucas linhas, o que você achou, e faça **só as perguntas que os fatos não respondem**. A lista completa, com a resposta padrão de cada uma, está em [`perguntas.md`](perguntas.md). Em resumo:

| # | pergunta | se o dono não souber |
|---|---|---|
| 1 | Qual o nome do produto (ou do módulo)? | o nome da solution |
| 2 | (monorepo) Quais módulos entram agora? | todos os que têm solution |
| 3 | A solution certa é esta? | a da raiz |
| 4 | Estes projetos de teste rodam numa máquina comum? Algum precisa de banco, fila ou serviço externo? | rodar só os de unidade |
| 5 | O front em `<pasta>` deve ser analisado? | sim, se houver TypeScript ou JavaScript |
| 6 | Por enquanto, o depsnitch **só mostra** ou **já barra** o merge? | só mostra na primeira semana; depois `G1` e `G2` |
| 7 | Estas camadas estão certas? | as propostas pelos nomes dos projetos |
| 8 | Que dependência entre camadas o time proíbe? | o domínio não usa ninguém |
| 9 | Algum tipo precisa quebrar a regra (o ponto de montagem da injeção de dependência)? Por quê? | nenhuma exceção |
| 10 | Quer medir cobertura de teste? Roda os testes de novo. | não |
| 11 | Algum teste demora mais de uma hora? | não mexer nos tempos |

Faça as perguntas juntas, numeradas, cada uma com a sua sugestão. O dono responde "ok" para aceitar todas as sugestões. Quando a resposta trouxer um fato novo (um projeto de teste que precisa de banco), registre no resumo final.

**O que nunca entra no `.depsnitch.yml`, mesmo que o dono peça:**
- a chave `ambiente` (variável de ambiente para o build). O depsnitch recusa o arquivo: o produto não pode escolher quais variáveis de quem roda ele lê. Quem roda libera com `--permitir-ambiente NOME`. Explique isso e anote no resumo;
- segredo, token ou senha de qualquer tipo;
- chave que não está em [`referencia-do-arquivo.md`](referencia-do-arquivo.md). O depsnitch recusa chave que não conhece e diz o nome parecido (`politca (quis dizer politica?)`), mas copie os nomes da referência para não perder uma rodada do `doutor`.

### Fase 3. Escrever e validar

1. Crie a branch: `chore/depsnitch` (ou o padrão de nome do projeto).
2. Parta do modelo mais próximo em [`modelos/`](modelos/) e escreva o `.depsnitch.yml` na **raiz do repositório**, ou na **pasta do módulo** no monorepo. Os caminhos dentro dele são relativos à pasta onde ele está.
3. Ponha um comentário curto acima de cada bloco dizendo **por que** ele está ali ("G3 desligado até as camadas serem conferidas na primeira corrida"). Quem abrir o arquivo daqui a seis meses não vai ter esta conversa.
4. Valide, de dentro da pasta do arquivo:

   ```text
   depsnitch doutor
   ```

   A linha do `.depsnitch.yml` tem de sair `pronto`, com as etapas listadas, e a da `Solution` também. Se sair `falta`, a mensagem diz a chave errada: corrija e rode de novo. As mensagens possíveis e a correção de cada uma estão em [`referencia-do-arquivo.md`](referencia-do-arquivo.md), "Erros".
5. O `doutor` também diz o que falta **na máquina** (SDK, Docker, runtime do framework do produto). Isso não é do arquivo: anote para o resumo.
6. Commite **só** o `.depsnitch.yml`:

   ```text
   git add .depsnitch.yml
   git commit -m "chore: configura o depsnitch"
   ```

   O depsnitch lê o arquivo **do commit**, não do disco. Sem commit, a corrida não vê a configuração.

### Fase 4. Primeira corrida

Rode de dentro da pasta do arquivo, na branch nova:

```text
depsnitch executar
```

Demora de 1 a 5 minutos num produto médio; quase tudo é build e teste. Leia o fim do terminal: a linha `relatorio:` diz onde está o HTML, e a `veredito:` o resultado.

O que conferir, nesta ordem:

| no relatório ou no terminal | se aparecer | o que fazer |
|---|---|---|
| código de saída 3, sem relatório | erro de configuração ou de clone | leia a mensagem; quase sempre é o arquivo ou o acesso ao repositório |
| etapa `estrutura` **falhou** com `camada(s) sem nenhum tipo` | nome de assembly ou namespace errado | compare com a lista que a mensagem traz; corrija e commite |
| etapa `estrutura` **falhou** com `tipo(s) estao nas camadas X e Y` | duas camadas pegam os mesmos tipos | aperte o padrão de uma delas |
| `G1` **NÃO EXECUTADO**: `projeto de teste fora do perfil` | há projeto de teste que não está em `dotnet.test_projects` | ou inclua, ou leve a decisão ao dono (pergunta 4) |
| `G1` **REPROVADO** | o build quebra ou há teste vermelho **no próprio produto** | não é configuração: anote para o dono |
| `G2` **REPROVADO** | há segredo no histórico | **não suprima.** Veja a fase 5 |
| etapa `sast` **pulada** | `sast.caminho` sem TypeScript nem JavaScript | corrija o caminho, ou tire a etapa |
| aviso de .NET sem suporte | framework antigo no produto | não é configuração: anote para o dono |

Para conferir só as camadas, sem esperar o resto: `depsnitch executar --so estrutura`.

### Fase 5. Segredos achados na primeira corrida

Repositório antigo quase sempre tem segredo no histórico. A decisão sobre cada um é **do dono**, nunca da IA:

1. Liste os segredos que o relatório mostra (aba **Segredos**): o arquivo, a regra e o fingerprint. **Não copie o valor do segredo** para nenhum lugar: nem para o resumo, nem para o chat, nem para commit.
2. Pergunte ao dono, para cada grupo: o segredo ainda vale? Quem vai trocar (rotacionar)? Qual o card dessa troca e até quando?
3. Só com o número do card e a data, o segredo entra num bloco de baseline no `.gitleaksignore`, na raiz do repositório:

   ```text
   # depsnitch:baseline card=AB#1234 valido-ate=2026-12-31
   3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3
   ```

   O bloco vale até a primeira linha em branco. Baseline vencida reprova o `G2` de novo: é de propósito.
4. Sem card e data, **não** crie baseline. Deixe o `G2` desligado (modo relatório, ou só `G1`) e registre no resumo que há segredos esperando decisão.

Comentário na mesma linha do fingerprint não funciona (o gitleaks lê a linha inteira como chave). O comentário vai **na linha de cima**.

### Fase 6. Entregar

Escreva para o dono um resumo curto com:

1. **O que foi configurado:** o caminho do arquivo, as etapas, os gates ligados e as camadas.
2. **A primeira corrida:** o veredito, o código de saída e o caminho do relatório.
3. **O que depende dele** (lista numerada, uma decisão por item): segredos sem baseline, projetos de teste de integração que ficaram de fora, ligar o `G3` depois de ver as camadas, variáveis de ambiente para `--permitir-ambiente`.
4. **O que falta na máquina**, se o `doutor` apontou.
5. **O estado do git:** a branch, o commit, e que nada foi enviado ao servidor (ou o que foi, se ele pediu).

## Regras

- **O dono decide; a IA propõe.** Gate, camada proibida, exceção e baseline de segredo são decisões de time. Sugira com o motivo, e escreva só o que ele aceitou.
- **Motivo de exceção vem do dono.** O depsnitch exige `motivo` em cada exceção de camada. Não invente: "ponto de montagem da injeção de dependência" serve se for o caso; "legado" ou "depois a gente vê" não dizem nada.
- **Comece pequeno.** Num projeto que nunca rodou o depsnitch: modo relatório, ou `G1` e `G2`. O `G3` entra depois que a primeira corrida mostrou as camadas certas. Ele só reprova o que a branch **cria**, então ligar com dívida antiga não trava ninguém.
- **Não mexa nos limiares** sem pedido. Os de partida são os do NDepend; trocar exige um motivo do time.
- **Não toque no código do produto** para "fazer passar". Teste vermelho e build quebrado são achados para o dono.
- **Nada de segredo em texto:** nem no arquivo, nem no resumo, nem no commit.
- **Sem `etapas` no arquivo, rodam sete:** `segredos`, `dependencias`, `dependencias-dotnet`, `sast-dotnet`, `testes`, `sbom`, `estrutura`. `sast` (front) e `cobertura` só rodam se a lista existir e as tiver. Escrever a lista é escrever **todas** as que devem rodar.
- **Repositório só com front, sem .NET:** escreva a lista `etapas` sem as de .NET (`segredos`, `dependencias`, `sast`) e não declare `dotnet`.
- **Se o depsnitch e esta skill discordarem, o depsnitch vale.** A mensagem de erro dele é a fonte da verdade: siga a mensagem e avise quem mantém a skill.

## Exemplo de conversa

> **Dono:** configura o depsnitch aqui.
>
> **IA:** Achei uma solution (`Loja.sln`, .NET 8), quatro projetos (`Loja.Dominio`, `Loja.Aplicacao`, `Loja.Infra`, `Loja.Api`), dois de teste (`Loja.Testes` e `Loja.Testes.Integracao`, que usa Testcontainers) e um front em `web/` com TypeScript. Seis perguntas, cada uma com a minha sugestão:
> 1. Nome: **Loja**?
> 2. `Loja.Testes.Integracao` sobe contêiner de banco. Rodo só `Loja.Testes` por enquanto?
> 3. Analiso o front em `web/src`?
> 4. Na primeira semana o depsnitch só mostra, e depois liga `G1` e `G2`? Ou já barra?
> 5. Camadas: `dominio` = `Loja.Dominio`, `aplicacao` = `Loja.Aplicacao`, `infra` = `Loja.Infra`, `api` = `Loja.Api`. Certo?
> 6. Regras: o domínio não usa nenhuma outra camada, e a aplicação não usa a infra. O `Program` da API registra a infra na injeção de dependência: abro uma exceção para ele com esse motivo?
>
> **Dono:** ok para tudo, mas já liga G1 e G2.
>
> **IA:** *(escreve a partir de `modelos/camadas.yml`, roda `depsnitch doutor`, commita em `chore/depsnitch`, roda `depsnitch executar` e entrega o resumo: veredito NÃO MERGEAR por `G2`, três segredos de 2024 no histórico esperando decisão de rotação; camadas conferidas; sugestão de ligar o `G3` no próximo merge.)*

## Instalar esta skill

Copie a pasta `skills/configurar-depsnitch/` inteira (o `SKILL.md`, as três páginas e `modelos/`) para onde o agente procura skills:

| agente | onde |
|---|---|
| Claude Code, só neste projeto | `<repositório do produto>/.claude/skills/configurar-depsnitch/` |
| Claude Code, em todos os projetos da máquina | `~/.claude/skills/configurar-depsnitch/` |
| outro agente | a pasta de skills ou de instruções dele; o `SKILL.md` é Markdown comum |

Depois peça ao agente, de dentro do repositório do produto: "configura o depsnitch neste projeto".

## Para quem mantém esta skill

- A fonte da verdade do formato é `depsnitch/configuracao.py` (validação) e `depsnitch/gates.py` (política). Mudou uma chave lá, mude aqui no mesmo commit.
- `testes/test_skill_configurar.py` confere que todo modelo em `modelos/` passa no validador e que a referência cita todas as chaves que o código aceita.
- Guias do depsnitch que esta skill resume: `docs/guia-rapido.md`, `docs/referencia.md` (seções 3, 5 e 6), `docs/camadas.md`, `docs/monorepo.md`, `docs/sast.md`, `docs/cobertura.md`, `docs/arquitetura.md`.
