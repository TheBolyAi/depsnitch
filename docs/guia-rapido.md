# Depsnitch: guia rápido

Passo a passo para quem vai **rodar** o depsnitch direto na máquina: o dev que quer conferir a própria branch antes do merge e o revisor que decide o merge.

Os comandos são para **PowerShell no Windows**. No Linux e no Mac mudam só os caminhos (`.venv/bin/python` no lugar de `.venv\Scripts\python`). Se você prefere não instalar nada além do Docker, use a imagem: [`imagem.md`](imagem.md). Os detalhes de cada opção estão em [`referencia.md`](referencia.md).

## Em uma frase

Você entra na pasta do repositório e roda o depsnitch. Ele copia o que está commitado para uma pasta limpa, roda as verificações e gera um relatório HTML que diz no topo **PODE MERGEAR** ou **NÃO MERGEAR**.

![Topo do relatório: veredito, gates e visão geral](img/relatorio-topo.png)

## Palavras que aparecem aqui

| palavra | o que quer dizer |
|---|---|
| **gate** | uma verificação que bloqueia o merge. São três: **G1** (build e testes), **G2** (segredos) e **G3** (a arquitetura não piorou). Cada um só vale se estiver ligado no `.depsnitch.yml` |
| **aviso** | qualquer outra verificação. Aparece no relatório, mas não bloqueia |
| **`.depsnitch.yml`** | o arquivo, na raiz do repositório do produto, que diz ao depsnitch o que analisar e com que regras |
| **hash** | o identificador do commit analisado. Aparece no topo do relatório |
| **segredo** | senha, token ou chave escrita no código ou no histórico do git |

## Parte 1: preparar a máquina (uma vez só)

### Passo 1. Instale o que falta

Abra o PowerShell e confira cada item. Se o comando de conferência der erro, rode o de instalação e **abra um PowerShell novo** depois.

| item | conferir | instalar |
|---|---|---|
| Git | `git --version` | `winget install --id Git.Git -e` |
| Python 3.11 ou mais novo | `python --version` | `winget install --id Python.Python.3.13 -e` |
| Docker Desktop (ou outro motor de contêiner) | `docker info --format "{{.ServerVersion}}"` | `winget install --id Docker.DockerDesktop -e` |
| .NET SDK | `dotnet --list-sdks` | `winget install --id Microsoft.DotNet.SDK.10 -e` |
| runtime do framework do produto | `dotnet --list-runtimes` | exemplo para `net8.0`: `winget install --id Microsoft.DotNet.AspNetCore.8 -e` |
| ferramenta do SBOM | `dotnet tool list -g` (procure `cyclonedx`) | `dotnet tool install --global CycloneDX` |

O Docker precisa estar **aberto**. Se `docker info` responder com um número de versão, está ok.

Como saber o framework do produto: abra um `.csproj` do repositório e veja a linha `<TargetFramework>`. Se estiver `net8.0`, o runtime 8 precisa aparecer em `dotnet --list-runtimes`. Um SDK mais novo compila os frameworks antigos, mas **só roda os testes** se o runtime daquela versão estiver instalado.

### Passo 2. Baixe e instale o depsnitch

Escolha uma pasta de trabalho (por exemplo `C:\src`) e rode:

```powershell
git clone <endereço do repositório do depsnitch> depsnitch
cd depsnitch
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Se o `git clone` disser que o repositório não existe, você não tem acesso a ele: peça à Arquitetura.

### Passo 3. Confira a máquina

Entre na pasta do **repositório do produto** e chame o `doutor` pelo Python do depsnitch:

```powershell
cd C:\src\loja
C:\src\depsnitch\.venv\Scripts\python -m depsnitch doutor
```

Ele lista cada peça com `pronto`, `aviso` ou `falta`, e diz o que fazer em cada caso ([`doutor.md`](doutor.md)). Só siga quando não houver `falta`.

Para não digitar o caminho toda vez, crie um atalho na sessão:

```powershell
function depsnitch { & C:\src\depsnitch\.venv\Scripts\python -m depsnitch @args }
```

Daqui em diante os exemplos usam `depsnitch`. Sem o atalho, troque por `C:\src\depsnitch\.venv\Scripts\python -m depsnitch`.

## Parte 2: rodar

### Passo 4. Diga ao depsnitch o que analisar (uma vez por repositório)

Na raiz do repositório do produto, crie o arquivo `.depsnitch.yml`:

```yaml
dotnet:
  solution: Loja.sln
```

Faça commit dele. O depsnitch lê a configuração **do commit analisado**: arquivo que não foi commitado não existe para ele.

Só com isso, rodam as sete etapas de .NET em **modo relatório**: mostra tudo e não barra nada. Para barrar o merge, acrescente:

```yaml
politica:
  modo: portao
  regras: [G1, G2]      # G3 entra depois de declarar as camadas: veja camadas.md
```

Repositório com vários produtos tem um arquivo por módulo: [`monorepo.md`](monorepo.md).

### Passo 5. Rode

Dentro da pasta do repositório do produto, na branch que você quer conferir:

```powershell
depsnitch executar
```

Enquanto roda, o terminal mostra cada etapa. No fim aparece algo assim:

```
[depsnitch] segredos... ok, 0 achados, 7s
[depsnitch] dependencias-dotnet... ok, 0 achados, 16s
[depsnitch] sast-dotnet... ok, 41 achados, 10s
[depsnitch] testes... ok, 3 achados, 156s
[depsnitch] sbom... ok, 7 achados, 11s
[depsnitch] estrutura... ok, 2 achados, 23s

[depsnitch] relatorio: C:\Users\voce\depsnitch\relatorios\loja-20261202-163732.html
[depsnitch] json     : C:\Users\voce\depsnitch\relatorios\loja-20261202-163732\envelope.json
[depsnitch] G1: PASSOU - build ok e testes verdes com TRX: tests/Loja.Testes: verde
[depsnitch] G2: REPROVADO - 13 segredo(s) fora do .gitleaksignore
[depsnitch] veredito: NAO MERGEAR: reprovado (codigo 1)
```

As linhas `G1`, `G2` e `G3` só aparecem para os gates que você ligou.

O que mais dá para pedir:

| quero | comando |
|---|---|
| rodar só uma etapa, para ir mais rápido | `depsnitch executar --so testes` |
| analisar um repositório sem entrar na pasta dele | `depsnitch executar --repo C:\src\loja` |
| gravar o relatório em outra pasta | `depsnitch executar --saida C:\relatorios` |
| conferir pacotes sem depender da rede | `depsnitch atualizar`, uma vez por dia ([`atualizar.md`](atualizar.md)) |

Quanto demora: num produto .NET de porte médio, de 1 a 5 minutos. Quase todo o tempo é do build e dos testes do próprio produto.

### Passo 6. A forma antiga, com perfil

Antes do `.depsnitch.yml`, a configuração ficava num arquivo dentro do depsnitch (`perfis/<nome>.yml`) e o depsnitch clonava o repositório por um endereço. Essa forma continua funcionando com `--perfil <nome>` e está descrita em [`referencia.md`](referencia.md). Para produto novo, use o `.depsnitch.yml`.

### Passo 7. Abra o relatório

Copie o caminho da linha `[depsnitch] relatorio:` e abra **no navegador** (cole na barra de endereço ou dê dois cliques no arquivo). Não leia pela pré-visualização do Teams ou do e-mail: lá ele aparece sem abas e sem busca.

## Parte 3: ler o relatório

### Passo 8. Confira o hash

No topo, ao lado de `commit`, está o hash analisado. Ele tem de ser **igual ao último commit da branch** que você quer conferir. Se for diferente, alguém fez commit depois: atualize a sua cópia e rode de novo.

### Passo 9. Leia o veredito

| o que aparece | o que significa | o que você faz |
|---|---|---|
| **PODE MERGEAR** | todos os gates ligados passaram e tudo rodou | leia os avisos (passo 10) e siga |
| **PODE MERGEAR; ver os avisos que não rodaram** | os gates passaram, mas uma verificação de aviso não rodou | veja qual foi na faixa amarela. Se foi falta de rede, rode de novo |
| **NÃO MERGEAR: reprovado** | build quebrado, teste falhando, segredo novo, ou a arquitetura piorou | o cartão do gate diz qual. O autor corrige e você roda de novo |
| **NÃO MERGEAR: verificação incompleta** | um gate **não rodou**. Não quer dizer que o código está ruim | o cartão do gate diz o motivo. Veja "Deu problema" abaixo, resolva e rode de novo |
| **modo relatório, sem gates** | o `.depsnitch.yml` não liga nenhum gate | é só leitura: nada barra. Para barrar, veja o passo 4 |

Cada gate ligado tem um cartão com o estado e o motivo:

- **G1 · build e testes:** `PASSOU`, `REPROVADO`, `NÃO EXECUTADO` ou `NÃO SE APLICA` (repositório sem .NET).
- **G2 · segredos:** `PASSOU`, `REPROVADO` ou `NÃO EXECUTADO`.
- **G3 · arquitetura:** `PASSOU`, `REPROVADO` ou `NÃO EXECUTADO`. Reprova o que **a branch piorou**: dependência proibida nova, namespace que entrou em ciclo, método ou tipo que passou de um limiar ([`camadas.md`](camadas.md)).
- **Acento:** no relatório os textos do veredito e dos gates aparecem com acento (`NÃO EXECUTADO`, `NÃO MERGEAR`). No terminal e no `envelope.json` eles continuam sem (`NAO EXECUTADO`, `NAO MERGEAR`): são valores que um script pode estar comparando. É o mesmo resultado.

### Passo 10. Leia os avisos

Na **Visão geral**:

- os cartões de severidade mostram quantos achados há; clicar num deles filtra as abas;
- **"O que olhar primeiro"** lista onde estão os críticos e altos;
- os dois rankings mostram as regras e os arquivos com mais achados.

Nas **abas** (Segredos, Dependências, Código...), os achados vêm agrupados por regra:

![Aba de dependências: grupos por advisory, busca e filtro](img/relatorio-aba.png)

- clique num grupo para abrir a lista de ocorrências;
- digite na busca o nome de um arquivo, de uma regra ou parte da mensagem;
- os botões `CRÍTICA`, `ALTA`... ligam e desligam cada severidade;
- o identificador da regra é um link para a documentação dela;
- o arquivo é um link para o repositório remoto, na linha e no commit analisado (quando o repositório tem um remoto `origin`).

Avisos não bloqueiam o merge. Eles servem para o revisor comentar e para o time priorizar.

### Passo 11. Guarde o relatório e limpe a máquina

1. Guarde o arquivo HTML onde o seu time guarda evidência de revisão (o card da tarefa, por exemplo).
2. O depsnitch apaga sozinho a cópia do repositório que fez na pasta temporária. Só se o terminal mostrar
   `AVISO: nao consegui apagar o clone`, apague à mão:

```powershell
Get-ChildItem $env:TEMP -Directory -Filter 'depsnitch-*' | ForEach-Object {
  Get-ChildItem $_.FullName -Recurse -Force | ForEach-Object { $_.Attributes = 'Normal' }
  Remove-Item $_.FullName -Recurse -Force
}
```

O relatório não traz o valor de nenhum segredo nem o autor do commit, mas traz o arquivo, a linha, o commit e o fingerprint de cada um. Não mande para fora do time.

## Deu problema

Procure o texto que apareceu no cartão do gate ou no terminal.

| o que apareceu | por quê | como resolver |
|---|---|---|
| `G2: NAO EXECUTADO - gitleaks indisponivel: daemon do Docker nao respondeu` | o Docker Desktop está fechado | abra o Docker, espere iniciar e rode de novo |
| `G2: NAO EXECUTADO - gitleaks indisponivel: docker nao esta no PATH` | o Docker não está instalado, ou o PowerShell foi aberto antes da instalação | instale (passo 1) e abra um PowerShell novo |
| `G1: NAO EXECUTADO - ...: nao executou (sem TRX, rc=1)` | falta o runtime do framework do produto | instale o runtime (passo 1) e rode de novo |
| `G1: NAO EXECUTADO - Build nao executou (erro de ambiente, nao de codigo)` | o NuGet não respondeu (rede, VPN, proxy) | confira a rede e rode de novo |
| `G1: NAO EXECUTADO - Projeto de teste fora do perfil: ...` | o repositório tem um projeto de teste que a configuração não lista | inclua em `dotnet.test_projects`, ou tire essa chave para o depsnitch achar todos sozinho |
| `G1: NAO EXECUTADO - Repositorio .NET sem nenhum projeto de teste` | o produto não tem teste automatizado | o G1 só passa com pelo menos um projeto de teste |
| `G1: REPROVADO - Build falhou` | o código da branch não compila | o autor corrige |
| `G1: REPROVADO - ...: VERMELHO` | um teste falhou | o autor corrige. O detalhe mostra quantos falharam |
| `G2: REPROVADO - N segredo(s) fora do .gitleaksignore` | há senha, token ou chave no código ou no histórico | veja a seção abaixo |
| `G2: REPROVADO - baseline de segredos vencida` | o prazo de rotação dos segredos antigos passou | rotacione as credenciais (seção abaixo) |
| `nao tem .depsnitch.yml na raiz` | o repositório ainda não foi configurado, ou o arquivo não foi commitado | crie o arquivo (passo 4) e faça commit |
| `... nao esta dentro de um repositorio git` | você rodou fora da pasta do produto | entre na pasta do repositório, ou passe `--repo` |
| `AVISO: N arquivo(s) com alteracao nao commitada` | há mudança sua que não entrou na análise | se ela importa, faça commit e rode de novo |
| `.depsnitch.yml invalido: ...` | uma chave errada no arquivo | a mensagem diz qual. As chaves aceitas estão em [`referencia.md`](referencia.md) |
| aviso "não rodou": `opengrep` com `regra de C# recusada` | a configuração pede regra de C#. O C# é lido pelo compilador, na etapa `sast-dotnet` (ADR-0015) | tire a regra de `sast.regras`; o C# já é analisado pelo `roslyn` |
| aviso "não rodou": `opengrep` com `arquivo(s) .cs lido(s) so em parte` | o `sast.caminho` inclui código C# | aponte o `sast.caminho` só para a pasta do front |
| aviso "não rodou": `roslyn` com `build falhou (rc=...)` | o código não compila (o G1 também vai reprovar) ou faltou o SDK do framework | se o G1 reprovou, o autor corrige; senão, confira o SDK e a rede e rode de novo |
| aviso "não rodou": `osv-scanner` com `nao achou arquivo de dependencia que ele leia` | o repositório não tem lockfile (`package-lock.json`, `packages.lock.json`). É o normal em produto só .NET | nada a fazer: os pacotes NuGet são conferidos pelo `dotnet-vulnerable`. Confira que ele está "executou" |
| aviso "não rodou": `osv-scanner` com `sem prova de leitura` | a imagem não subiu ou a consulta à base de vulnerabilidades falhou (rede, VPN, proxy) | confira a rede e o Docker e rode de novo |
| aviso "não rodou": `dotnet-vulnerable` com `dotnet list falhou (rc=...)` | o `dotnet list` não conseguiu ler a `solution` ou falar com o NuGet | leia o erro que vem depois dos dois-pontos; em geral é rede. Rode de novo |
| aviso "não rodou": `opengrep` com `nao deu para baixar` | a primeira corrida não conseguiu baixar o Opengrep (rede, VPN, proxy) | confira a rede e rode `python -m depsnitch atualizar` |
| aviso "não rodou": `opengrep` com `sem prova de leitura` ou `regra que o opengrep nao carregou` | o Opengrep não respondeu em JSON, ou uma regra de `sast.regras` tem erro | a mensagem diz qual; corrija a regra do repositório ou leve para a Arquitetura |
| aviso "não rodou": `opengrep` com `nao abriu nenhum arquivo` | o `sast.caminho` não tem TypeScript, ou o repositório não tem front | corrija o caminho ou tire a etapa `sast` |

## O G2 reprovou por segredo. E agora?

Abra a aba **Segredos** do relatório. Cada achado mostra o arquivo, a linha e um **fingerprint** (um texto no formato `commit:arquivo:regra:linha`).

**Apagar o segredo do código não resolve.** Ele continua no histórico do git, e a credencial continua valendo.

### Se o segredo entrou nesta branch (é novo)

1. Trate a credencial como vazada: **troque-a** no sistema de origem (rotação).
2. Tire o valor do código e leia-o de configuração segura.
3. Rode o depsnitch de novo.

### Se o segredo é antigo (já estava no repositório)

Ele não é culpa deste MR, mas precisa de dono e de prazo:

1. Abra um card de rotação no ADO, com responsável e data.
2. Na raiz do repositório, crie (ou edite) o arquivo `.gitleaksignore` com este bloco, usando o número do card, a data do card e os fingerprints copiados do relatório:

   ```
   # depsnitch:baseline card=AB#1234 valido-ate=2026-12-31
   3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3
   ```

3. Faça commit desse arquivo por MR. O revisor confere.
4. A partir daí o G2 passa e mostra no cartão "baseline em vigor", com o card e a validade.
5. **Quando a data vencer, o G2 volta a reprovar.** Rotacione antes.

Depois de rotacionar, troque o cabeçalho por um comentário simples, **na linha de cima** do fingerprint:

```
# AB#1234 rotacionado em 2026-11-20
3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3
```

Atenção: o comentário tem de ficar **na linha de cima**. Se você escrever `# AB#1234` na mesma linha do fingerprint, o gitleaks ignora a linha inteira e o segredo continua aparecendo. O relatório avisa quando isso acontece.

## Perguntas rápidas

**Posso rodar na minha branch antes de abrir o MR?** Pode, e é o melhor jeito de não ser reprovado depois. Basta fazer commit: o depsnitch analisa o que está commitado na sua máquina, não precisa de push.

**Mudei o código e não fiz commit. O depsnitch vê?** Não. Alteração não commitada fica de fora, e o terminal avisa quantos arquivos ficaram.

**Ele mexe no meu repositório?** Não. Ele copia o commit para uma pasta temporária e trabalha lá. A única exceção é o `--historico`, que grava um arquivo na raiz do repositório porque você pediu ([`arquitetura.md`](arquitetura.md), "Tendência").

**O relatório disse "0 achados" em dependências num projeto .NET. Está limpo?** Não necessariamente. Uma das duas ferramentas de dependência não lê pacotes NuGet sem lockfile. Olhe a ferramenta `dotnet-vulnerable` na mesma aba.

**Onde ficam os relatórios antigos?** Em `depsnitch\relatorios`, na sua pasta de usuário (ou na pasta que você passou em `--saida`).

**O código de saída serve para quê?** Para scripts: 0 aprovado, 1 reprovado, 2 aprovado com aviso incompleto, 3 erro do depsnitch, 4 gate não executado.

**Não quero instalar Python nem SDK.** Use a imagem: [`imagem.md`](imagem.md).

**Travou ou deu um erro que não está aqui.** Copie a mensagem do terminal e o cartão do gate e mande para a Arquitetura.
