# prumo

Prumo é o instrumento mais antigo de controle de qualidade: um peso na ponta de um fio que diz se a
parede está reta — independente da opinião de quem construiu.

Esta ferramenta faz o mesmo com uma solução: roda um conjunto de análises contra um **clone limpo**
do repositório e produz um relatório único, sem filtro.

---

## Para que serve, e para que NÃO serve

**Serve** para responder *"qual o estado real deste código?"* com evidência, num relatório que dá
para mandar por e-mail. Roda o tempo que precisar — a leitura importa mais que a velocidade.

**Não serve** como portão de merge. Portão é a skill de review, que olha o *diff* e é rápida. Se as
duas virarem a mesma coisa, a lenta contamina a rápida e ninguém roda nenhuma.

| | prumo | skill de review |
|---|---|---|
| escopo | solução inteira | o diff |
| quando | agendado ou sob demanda | antes de cada MR |
| duração aceitável | horas | ~1 min |
| filtra o que já existe? | **não** — mostra tudo | **sim** — só o que o diff introduz |

---

## Por que clone limpo

Rodar contra a árvore de trabalho mede a máquina de quem rodou: arquivo não commitado, branch
local, `bin/` de outro build. O prumo clona a ref alvo num diretório temporário e analisa aquilo.
O número que sai é o do repositório, não o do notebook.

---

## Instalação

Python 3.11+ e Docker Desktop. As ferramentas de análise vivem em container com **tag pinada** —
nada é instalado na máquina.

```bash
pip install pyyaml
```

⚠️ **Tag pinada, nunca `latest`.** Scan que muda de resultado sozinho entre duas execuções não
serve para comparar nada.

---

## Uso

```bash
# lista o que o perfil vai rodar, sem executar
python -m prumo plano --perfil agentflow

# roda tudo
python -m prumo executar --perfil agentflow

# só uma categoria, para iterar rápido
python -m prumo executar --perfil agentflow --so segredos

# instala o gancho de pre-push num repositorio alvo
python -m prumo gancho --instalar "E:/caminho/do/repo"
```

O relatório sai em `relatorios/<perfil>-<data>.html`, autocontido.

---

## Ferramentas e onde cada uma roda

| categoria | ferramenta | onde |
|---|---|---|
| segredos (inclui histórico) | gitleaks | container |
| dependência vulnerável | osv-scanner | container |
| dependência .NET (conferência) | `dotnet list package --vulnerable` | nativo |
| dependência npm (conferência) | `npm audit` | nativo |
| SAST | semgrep | container |
| SBOM .NET | CycloneDX | nativo (tool global) |
| SBOM npm | cyclonedx-npm | container |
| build e testes | `dotnet build` / `dotnet test` | nativo |

**Docker para as ferramentas de segurança** — versão pinada, nada instalado na máquina.
**Nativo para build e teste** — o SDK já está aí e container montando volume do Windows é lento.

**DAST fica fora de propósito.** O alvo dele é a aplicação rodando, não o repositório, e misturar os
dois faz o prumo depender de ambiente de pé. ZAP separado, contra a URL do deploy.

---

## Degradação graciosa

Ferramenta indisponível — Docker fechado, binário ausente, timeout — **não derruba a execução**.
Ela entra no relatório como não executada, com o motivo.

Numa corrida de horas, perder tudo no minuto 40 porque um container não subiu seria pior que o
problema que a ferramenta ia achar.

---

## Gancho de pre-push

`ganchos/pre-push` roda **só a varredura de segredo** antes de cada push. É a única checagem barata
o bastante para não virar estorvo, e a que mais se paga: em 04/08/2026, duas credenciais de produção
foram encontradas vivas no fonte de um projeto — uma delas no bundle servido ao navegador.

Testes e SAST no hook seriam desligados na primeira semana.

---

## Perfis

Um arquivo por projeto alvo, em `perfis/`. Ele diz o que clonar, o que analisar e o que ignorar.
O prumo não sabe nada sobre nenhum projeto específico: tudo vem do perfil.

---

## Por que o SAST de C# não é o semgrep

**Medido em 04/08/2026 contra o AgentFlow:** o semgrep com `p/csharp` escaneou 320 arquivos e
devolveu **37 erros de `PartialParsing` e um único achado**. O parser de C# dele está atrás da
linguagem — o projeto é .NET 10 / C# 13, com expressão de coleção, construtor primário e namespace
com escopo de arquivo. Ele lê parte do arquivo e desiste do resto, **em silêncio**.

Um SAST que não consegue parsear responde *"nenhum problema encontrado"*, que é a pior resposta
possível: parece aprovação.

Os mesmos arquivos, pelos analisadores do próprio compilador (`AnalysisMode=All`, parser do
Roslyn): **3.353 achados em 55 regras**. Não existe a classe de erro "não consegui ler" — se o
Roslyn não parseasse, o build não compilaria.

Então: **semgrep só no front** (onde funciona — foi lá que achou um XSS real), **C# pelo Roslyn**.
E o relatório mostra quantos arquivos cada um leu e quantos falharam no parsing, porque sem isso
"0 achados" é indistinguível de "não enxerguei nada".

⚠️ `AnalysisMode=All` liga **tudo**, inclusive estilo e microperformance. As 5 regras mais
frequentes somaram 2.271 dos 3.353 e são todas cosméticas. Por isso as famílias de regra têm peso
(`_sev_ca`): sem isso, uma falha de cripto nasce enterrada embaixo de 1.170 `ConfigureAwait`.

---

## O que este projeto já aprendeu sobre checagem que mente

Três vezes no primeiro dia, uma verificação respondeu com confiança a pergunta **errada**:

| a checagem perguntava | a pergunta certa era | o estrago |
|---|---|---|
| o semgrep rodou? | ele conseguiu **ler** o código? | 1 achado em vez de 3.353 |
| o campo de licença está preenchido? | a licença é **conhecida**? | 5 componentes com licença `"Unknown"` contados como licenciados |
| quantos achados? *(no rótulo "regras distintas")* | quantas **regras**? | o rodapé diria "3.353 regras" quando são 55 |

É a mesma falha das flags que não faziam nada e dos docs que contradiziam o código: **a ferramenta
respondeu, a resposta era formalmente verdadeira, e significava outra coisa.** Toda checagem nova
aqui precisa declarar o que ela *não* cobre — é o que as notas de rodapé no relatório fazem.
