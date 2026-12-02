# depsnitch

O depsnitch é o dedo-duro das dependências (`dep` de dependência, `snitch` de quem entrega): conta o que
o código deve, de quem depende e onde está o problema, independente da opinião de quem escreveu.

Ele roda um conjunto de análises contra um **clone limpo** do repositório e produz um relatório único,
sem filtro.

---

## Documentação

- [`docs/guia-rapido.md`](docs/guia-rapido.md): o que é, o que precisa, como instalar, rodar e ler o relatório.
- [`docs/atualizar.md`](docs/atualizar.md): o `depsnitch atualizar`, que guarda a base de avisos na máquina para a conferência rodar sem rede.
- [`docs/imagem.md`](docs/imagem.md): a imagem de contêiner do depsnitch, para rodar sem instalar Python, SDK nem ferramentas.
- [`docs/doutor.md`](docs/doutor.md): o `depsnitch doutor`, que confere se a máquina está pronta e diz o que falta.
- [`docs/referencia.md`](docs/referencia.md): perfil, etapas, gates, códigos de saída, baseline de segredos, protocolos do revisor e limites conhecidos.
- [`docs/arquitetura.md`](docs/arquitetura.md): a análise de arquitetura (.NET): o que sai, como ler cada número e como trocar os limiares.
- [`docs/camadas.md`](docs/camadas.md): como o dev declara as camadas do produto no `.depsnitch.yml`, e por quê.
- [`docs/monorepo.md`](docs/monorepo.md): repositório com vários produtos: um `.depsnitch.yml` por módulo e uma corrida por módulo.
- [`docs/pacote-vulneravel.md`](docs/pacote-vulneravel.md): como ler um achado de pacote vulnerável e corrigir com o comando que o relatório traz.
- [`docs/dotnet-sem-suporte.md`](docs/dotnet-sem-suporte.md): o aviso de projeto em versão do .NET que saiu de suporte, e como subir de versão.
- [`docs/junit.md`](docs/junit.md): o `junit.xml` da corrida, e como o GitLab mostra os testes no merge request com ele.
- [`docs/alcance.md`](docs/alcance.md): quanto cada etapa leu e quanto devia ler, e o que fazer quando o relatório diz "leitura com lacuna".
- [`docs/envelope.md`](docs/envelope.md): o `envelope.json` que toda corrida grava, e como conferir uma corrida por ele.
- [`docs/painel.md`](docs/painel.md): o painel por assunto, com a nota de A a E de cada um, e como ela é dada.
- [`docs/codigo.md`](docs/codigo.md): a aba Código: segurança separada de estilo, código de teste, e como chegar no que importa.
- [`docs/sbom.md`](docs/sbom.md): o inventário de componentes e licenças, e de onde vem cada pacote.
- [`docs/c4/`](docs/c4/README.md): a arquitetura do próprio depsnitch, do contexto ao código (modelo C4, em LikeC4), com as imagens.

---

## Para que serve, e para que NÃO serve

**Serve** para duas coisas, conforme o perfil:

1. **Diagnóstico (modo relatório):** responder *"qual o estado real deste código?"* com evidência,
   num relatório que dá para mandar por e-mail. Roda o tempo que precisar.
2. **Verificação do processo dos produtos (modo portão, ADR-0013):** enquanto não há CI, o revisor
   do MR roda o depsnitch contra a branch do MR e decide o merge pelo **topo do relatório**, onde estão os
   gates **G1** (build e testes) e **G2** (segredos). Ver "Gates do processo (G1 e G2)" abaixo.

**Não substitui** a skill de review. Ela olha o *diff* e opina sobre o que mudou; o depsnitch olha a
solução inteira e só bloqueia nos dois gates. Os outros achados do depsnitch são aviso.

| | depsnitch (modo portão) | depsnitch (modo relatório) | skill de review |
|---|---|---|---|
| escopo | solução inteira | solução inteira | o diff |
| quando | antes de cada merge, pelo revisor | agendado ou sob demanda | antes de cada MR |
| bloqueia? | só G1 e G2 | nunca | veredito do revisor |
| filtra o que já existe? | só segredo em baseline | **não**, mostra tudo | **sim**, só o que o diff introduz |

---

## Por que clone limpo

Rodar contra a árvore de trabalho mede a máquina de quem rodou: arquivo não commitado, branch
local, `bin/` de outro build. O depsnitch clona a ref alvo num diretório temporário e analisa aquilo.
O número que sai é o do repositório, não o do notebook.

---

## Instalação

As ferramentas de segurança vivem em container com **tag pinada**. O resto é nativo.

| o quê | por quê | sem ele |
|---|---|---|
| Python 3.11+ e `pip install -r requirements.txt` (`pyyaml`) | o depsnitch | não roda |
| Docker Desktop ligado | gitleaks, osv, semgrep | G2 **NÃO EXECUTADO**, código 4 |
| .NET SDK **e o runtime do framework do produto** (ex.: `net7.0` precisa do runtime 7) | build, testes, Roslyn, SBOM | G1 **NÃO EXECUTADO** (o testhost não sobe) |
| tool global `dotnet-CycloneDX` | SBOM .NET | etapa `falhou` (aviso) |
| `git` com leitura no GitLab (Git Credential Manager ou `DEPSNITCH_GIT_TOKEN`) | clone | código 3 |

Testes do próprio depsnitch: `testes/LEIAME.md` (`pip install -r requirements-dev.txt` e `python -m pytest`,
sem Docker).

**O clone é apagado ao fim da corrida**, inclusive os arquivos somente-leitura do `.git`. Se a remoção
falhar, o depsnitch avisa no terminal com o caminho. Com `DEPSNITCH_GIT_TOKEN`, o token vai para o git como
cabeçalho, por variável de ambiente: não entra na URL, não é gravado no `.git/config` e o Gerenciador de
Credenciais do Windows não é consultado. O build e os testes do repositório analisado recebem só uma
lista fixa de variáveis de ambiente, sem o token (detalhes na seção 9 de `docs/referencia.md`).

⚠️ **Tag pinada, nunca `latest`.** Scan que muda de resultado sozinho entre duas execuções não
serve para comparar nada.

---

## Uso

```bash
# lista o que o perfil vai rodar, sem executar
python -m depsnitch plano --perfil loja

# de dentro do repositório do produto, que tem um .depsnitch.yml na raiz
python -m depsnitch executar

# forma antiga, com o perfil guardado no repositório do depsnitch: roda tudo
python -m depsnitch executar --perfil loja

# só uma categoria, para iterar rápido
python -m depsnitch executar --perfil loja --so segredos

# verificação de um MR: a branch do MR, pelo perfil do produto (modo portão)
python -m depsnitch executar --perfil loja --ref 1234-correcao-login

# instala o gancho de pre-push num repositorio alvo
python -m depsnitch gancho --instalar "E:/caminho/do/repo"
```

O relatório sai em `relatorios/<perfil>-<data>.html`, autocontido. É um **painel** (ADR-0014):

- o veredito e os gates no topo;
- uma visão geral com as severidades, o que olhar primeiro, as regras e os arquivos com mais achados;
- uma aba por categoria, com os achados **agrupados por regra** e recolhidos, busca e filtro por severidade;
- links para a documentação de cada regra e para o arquivo no GitLab, no commit analisado.

Nada é carregado de fora: os gráficos são HTML e CSS, e há um único script embutido. Na
pré-visualização do Teams ou do e-mail (sem script) a página aparece empilhada, sem abas nem busca:
baixe o arquivo e abra no navegador.

⚠️ `--ref` aceita **branch ou tag**, não hash de commit (`git clone --branch` recusa; o depsnitch sai com 3).
O hash que vale é o que aparece no topo do relatório: confira com o último commit do MR.

---

## Gates do processo (G1 e G2)

Decisão: ADR-0013 (`prumo-notas-ci-local/03-adr/`). Ligados por perfil:

```yaml
politica:
  modo: portao        # sem o bloco = modo relatorio (sem gates)
  regras: [G1, G2]    # outro nome = perfil invalido (codigo 3)
```

| gate | reprova quando | não executado quando | não se aplica |
|---|---|---|---|
| **G1** build e testes | build quebra com erro de C#, ou o TRX tem teste falhando | timeout, restore sem rede, testhost que não sobe, TRX ausente ou com 0 executados, projeto de teste do perfil ausente no clone, projeto de teste do clone fora do perfil, **repositório .NET sem nenhum projeto de teste** | o clone não tem `.sln` nem `.csproj` |
| **G2** segredos | o gitleaks acha segredo **fora** do `.gitleaksignore`, ou a baseline de segredos venceu | Docker fechado, gitleaks sem prova de leitura (`N commits scanned` ausente ou zero, saída que não é JSON, código incoerente), bloco de baseline mal formado | — |

**Gate que não rodou nunca passa.** A prova de leitura existe porque o gitleaks já respondeu
"executou, 0" com a imagem inexistente e "no leaks found" numa pasta sem `.git`.

### Código de saída

| código | significado | frase no topo |
|---|---|---|
| 0 | aprovado e completo | PODE MERGEAR |
| 1 | gate reprovado | NAO MERGEAR: reprovado |
| 2 | gates aprovados, alguma etapa de aviso não terminou | PODE MERGEAR; ver os avisos que nao rodaram |
| 3 | erro do depsnitch: perfil inválido, clone que falhou, erro interno | — |
| 4 | gate não executado | NAO MERGEAR: verificacao incompleta |

Precedência: 3 > 1 > 4 > 2 > 0. Sem `politica`, só 0, 2 e 3. Script que não conhece um código deve
tratá-lo como falha.

### Segredo legado: baseline e `.gitleaksignore`

Segredo antigo achado na primeira verificação entra numa **baseline com prazo**, no `.gitleaksignore`
da raiz do repositório, commitado por MR:

```
# depsnitch:baseline card=AB#1234 valido-ate=2026-12-31
<fingerprint do gitleaks>
<fingerprint do gitleaks>
```

- O fingerprint (`commit:arquivo:regra:linha`) aparece no detalhe de cada achado do G2.
- A data vem do card de rotação; não há prazo padrão. **Baseline vencida reprova o G2.**
- Depois de rotacionado, o fingerprint sai do bloco e fica com o comentário **na linha de cima**:
  `# AB#1234 rotacionado em 2026-11-20`.
- ⚠️ **Comentário na mesma linha do fingerprint não funciona:** o gitleaks não suprime e não avisa
  (medido no 8.21.2; o depsnitch usa o 8.30.1 desde 01/12/2026 e a medida não foi refeita). O depsnitch lista essa linha como aviso no topo do G2.
- O topo do G2 lista as linhas do `.gitleaksignore` **alteradas nesta branch** em relação à principal:
  o mesmo MR pode trazer o segredo e a linha que o ignora. Quem confere é o revisor.

---

## Ferramentas e onde cada uma roda

| categoria | ferramenta | onde |
|---|---|---|
| segredos (inclui histórico) | gitleaks | container |
| dependência vulnerável | osv-scanner | container |
| dependência .NET (conferência) | `dotnet list package --vulnerable` | nativo |
| dependência npm (conferência) | `npm audit` | **não implementado** (o osv lê o `package-lock.json`) |
| SAST | semgrep | container |
| SBOM .NET | CycloneDX | nativo (tool global) |
| arquitetura .NET (dependências, acoplamento, ciclos) | extrator próprio sobre o binário, `estrutura/` | nativo. Ver `docs/arquitetura.md` |
| SBOM npm | cyclonedx-npm | **não implementado** (Onda 4) |
| build e testes | `dotnet build` / `dotnet test --logger trx` | nativo |

**Docker para as ferramentas de segurança** — versão pinada, nada instalado na máquina.
**Nativo para build e teste** — o SDK já está aí e container montando volume do Windows é lento.

**DAST fica fora de propósito.** O alvo dele é a aplicação rodando, não o repositório, e misturar os
dois faz o depsnitch depender de ambiente de pé. ZAP separado, contra a URL do deploy.

---

## Degradação graciosa

Ferramenta indisponível — Docker fechado, binário ausente, timeout — **não derruba a execução**.
Ela entra no relatório como não executada, com o motivo. Se for etapa de gate, o gate fica
**NÃO EXECUTADO** e o código de saída é 4: degradar não pode virar aprovar.

Numa corrida de horas, perder tudo no minuto 40 porque um container não subiu seria pior que o
problema que a ferramenta ia achar.

---

## Gancho de pre-push

`ganchos/pre-push` roda **só a varredura de segredo**, e só nos commits que estão saindo naquele push. Ele
bloqueia quando o gitleaks acha segredo; quando o gitleaks não consegue rodar (Docker fechado, imagem que
não sobe), avisa e libera. Funciona no Git for Windows. É a única checagem barata
o bastante para não virar estorvo, e a que mais se paga: em 04/08/2026, duas credenciais de produção
foram encontradas vivas no fonte de um projeto — uma delas no bundle servido ao navegador.

Testes e SAST no hook seriam desligados na primeira semana.

---

## Perfis

Um arquivo por projeto alvo, em `perfis/`. Ele diz o que clonar, o que analisar e o que ignorar.
O depsnitch não sabe nada sobre nenhum projeto específico: tudo vem do perfil.

Modelos: `perfis/_modelo-dotnet.yml` (produto .NET) e `perfis/_modelo-react.yml` (front React). O
cabeçalho de cada um diz o que ele **não** cobre. Back e front em repositórios separados são dois
perfis e duas corridas por MR.

---

## Por que o SAST de C# não é o semgrep

**Medido em 04/08/2026 contra um produto real:** o semgrep com `p/csharp` escaneou 320 arquivos e
devolveu **37 erros de `PartialParsing` e um único achado**. O parser de C# dele está atrás da
linguagem — o projeto é .NET 10 / C# 13, com expressão de coleção, construtor primário e namespace
com escopo de arquivo. Ele lê parte do arquivo e desiste do resto, **em silêncio**.

Um SAST que não consegue parsear responde *"nenhum problema encontrado"*, que é a pior resposta
possível: parece aprovação.

Os mesmos arquivos, pelos analisadores do próprio compilador (`AnalysisMode=All`, parser do
Roslyn): **3.353 achados em 55 regras**. Não existe a classe de erro "não consegui ler" — se o
Roslyn não parseasse, o build não compilaria.

Então: **semgrep só no front** (onde funciona — foi lá que achou um XSS real), **C# pelo Roslyn**.

**Remedido em 13/11/2026 (ADR-0015).** Alvo: um produto .NET 10 com 201 arquivos `.cs`. O semgrep 1.97.0
e o 1.184.0 deram o mesmo resultado: 41 arquivos lidos só em parte (`PartialParsing`), quase todos
controllers e repositórios. O leitor novo de C# do semgrep é da versão paga ("Pro only") e vai só até o
C# 13; o .NET 10 usa o C# 14. Desde então o depsnitch **recusa** C# no semgrep: regra de C# no perfil, ou
arquivo `.cs` lido em parte, fazem a etapa sair `falhou`. E o Roslyn passou a provar que leu: build
com código diferente de 0, ou sem nenhum projeto compilado, também sai `falhou`, em vez de "0 achados".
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

---

## Licença

MIT. O texto está em [`LICENSE`](LICENSE). Pode usar, copiar, alterar e distribuir, inclusive em produto comercial; só mantenha o aviso de copyright.

As ferramentas que o depsnitch chama (gitleaks, osv-scanner, semgrep, CycloneDX, SDK do .NET) têm cada uma a sua licença.
