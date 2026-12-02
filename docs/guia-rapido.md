# Depsnitch: guia rápido

Passo a passo para quem vai **rodar** o depsnitch: o dev que quer conferir a própria branch antes de abrir o MR e o revisor que decide o merge.

Os comandos são para **PowerShell no Windows**. Todos foram executados num clone novo em 12/11/2026. Os detalhes (perfil, regras completas, limites) estão em [`referencia.md`](referencia.md).

## Em uma frase

Você dá ao depsnitch o nome de uma branch. Ele baixa essa branch numa pasta limpa, roda as verificações e gera um relatório HTML que diz no topo **PODE MERGEAR** ou **NÃO MERGEAR**.

![Topo do relatório: veredito, gates e visão geral](img/relatorio-topo.png)

## Palavras que aparecem aqui

| palavra | o que quer dizer |
|---|---|
| **gate** | uma verificação que bloqueia o merge. São duas: **G1** (build e testes) e **G2** (segredos) |
| **aviso** | qualquer outra verificação. Aparece no relatório, mas não bloqueia |
| **perfil** | o arquivo que diz ao depsnitch qual repositório analisar e como. Um por repositório, em `perfis/` |
| **ref** | o nome da branch (ou tag) a analisar |
| **hash** | o identificador do commit analisado. Aparece no topo do relatório |
| **segredo** | senha, token ou chave escrita no código ou no histórico do git |

## Parte 1: preparar a máquina (uma vez só)

### Passo 1. Instale o que falta

Abra o PowerShell e confira cada item. Se o comando de conferência der erro, rode o de instalação e **abra um PowerShell novo** depois.

| item | conferir | instalar |
|---|---|---|
| Git | `git --version` | `winget install --id Git.Git -e` |
| Python 3.11 ou mais novo | `python --version` | `winget install --id Python.Python.3.12 -e` |
| Docker Desktop | `docker info --format "{{.ServerVersion}}"` | `winget install --id Docker.DockerDesktop -e` |

O Docker precisa estar **aberto** (ícone na bandeja, sem aviso de erro). Se `docker info` responder com um número de versão, está ok. Se responder com erro de `dockerDesktopLinuxEngine`, o Docker Desktop está fechado: abra e espere.

**Só para produto .NET** (repositório com `.sln` ou `.csproj`):

| item | conferir | instalar |
|---|---|---|
| .NET SDK | `dotnet --list-sdks` | `winget install --id Microsoft.DotNet.SDK.10 -e` |
| runtime do framework do produto | `dotnet --list-runtimes` | exemplo para `net7.0`: `winget install --id Microsoft.DotNet.Runtime.7 -e` e `winget install --id Microsoft.DotNet.AspNetCore.7 -e` |
| ferramenta do SBOM | `dotnet tool list -g` (procure `cyclonedx`) | `dotnet tool install --global CycloneDX` |

Como saber o framework do produto: abra um `.csproj` do repositório e veja a linha `<TargetFramework>`. Se estiver `net7.0`, o runtime 7 precisa aparecer em `dotnet --list-runtimes`. Um SDK mais novo compila os frameworks antigos, mas **só roda os testes** se o runtime daquela versão estiver instalado.

### Passo 2. Garanta o acesso ao GitLab

O depsnitch usa o login do git da sua máquina. Teste clonando qualquer repositório seu do GitLab uma vez. Se o Windows pedir login, faça: ele fica guardado.

### Passo 3. Baixe e instale o depsnitch

Escolha uma pasta de trabalho (por exemplo `C:\src`) e rode:

```powershell
git clone <endereço do repositório do depsnitch>
cd depsnitch
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Se o `git clone` disser que o repositório não existe, você não tem acesso a ele: peça à Arquitetura.

### Passo 4. Confira que funcionou

Neste guia, `loja` e `loja-web` são nomes de exemplo. No lugar deles, use o nome do perfil do seu repositório: é o nome de um arquivo da pasta `perfis\`, sem o `.yml`.

```powershell
.venv\Scripts\python -m depsnitch plano --perfil loja-web
```

Tem de aparecer algo assim, com `docker : ok`:

```
perfil    : loja-web
repo      : https://gitlab.exemplo.com/loja/loja-web.git
ref       : master
docker    : ok — 27.4.0

etapas:
  - segredos               container
  - dependencias           container
  - sast                   container
```

Se aparecer `docker : INDISPONIVEL`, volte ao passo 1.

## Parte 2: rodar

### Passo 5. Descubra o perfil e a branch

- **Perfil:** veja os arquivos em `perfis\`. O nome do perfil é o nome do arquivo sem `.yml`, e a primeira linha de cada arquivo diz de que repositório ele é. Cada repositório analisado tem o seu (nos exemplos deste guia, `loja` e `loja-web`). Os que começam com `_modelo` não são para rodar. Se o seu repositório não tem perfil, peça à Arquitetura (ou veja "Produto novo" na referência).
- **Branch:** é o nome da branch do MR, como aparece no topo da página do MR no GitLab (por exemplo `1234-correcao-login`). Use o **nome**, não o hash do commit.

### Passo 6. Atualize o depsnitch e rode

Sempre dentro da pasta `depsnitch`:

```powershell
git pull
.venv\Scripts\python -m depsnitch executar --perfil loja --ref 1234-correcao-login
```

Troque `loja` pelo seu perfil e `1234-correcao-login` pela sua branch. Sem o `--ref`, ele analisa a branch principal.

Se o MR mexe no backend e no front, e eles são repositórios separados, rode uma vez para cada perfil.

Enquanto roda, o terminal mostra cada etapa. No fim aparece:

```
[depsnitch] relatorio: C:\src\depsnitch\relatorios\loja-20261112-163732.html
[depsnitch] G1: PASSOU - build ok e testes verdes com TRX: Loja.Tests: verde
[depsnitch] G2: REPROVADO - 13 segredo(s) fora do .gitleaksignore
[depsnitch] veredito: NAO MERGEAR: reprovado (codigo 1)
```

Tempo medido nos pilotos: backend .NET de 1,5 a 2,5 minutos; front cerca de 40 segundos.

### Passo 7. Abra o relatório

Copie o caminho da linha `[depsnitch] relatorio:` e abra **no navegador** (cole na barra de endereço ou dê dois cliques no arquivo). Não leia pela pré-visualização do Teams ou do e-mail: lá ele aparece sem abas e sem busca.

## Parte 3: ler o relatório

### Passo 8. Confira o hash

No topo, ao lado de `commit`, está o hash analisado. Ele tem de ser **igual ao último commit do MR** no GitLab. Se for diferente, alguém fez push depois: rode de novo.

### Passo 9. Leia o veredito

| o que aparece | o que significa | o que você faz |
|---|---|---|
| **PODE MERGEAR** | os dois gates passaram e tudo rodou | leia os avisos (passo 10) e siga |
| **PODE MERGEAR; ver os avisos que não rodaram** | os gates passaram, mas uma verificação de aviso não rodou | veja qual foi na faixa amarela. Se foi falta de rede, rode de novo |
| **NÃO MERGEAR: reprovado** | build quebrado, teste falhando ou segredo novo | o cartão do gate diz qual. O autor do MR corrige e você roda de novo |
| **NÃO MERGEAR: verificação incompleta** | um gate **não rodou**. Não quer dizer que o código está ruim | o cartão do gate diz o motivo. Veja "Deu problema" abaixo, resolva e rode de novo |

Cada gate tem um cartão com o estado e o motivo:

- **G1 · build e testes:** `PASSOU`, `REPROVADO`, `NAO EXECUTADO` ou `NAO SE APLICA` (repositório sem .NET).
- **G2 · segredos:** `PASSOU`, `REPROVADO` ou `NAO EXECUTADO`.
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
- o arquivo é um link para o GitLab, na linha e no commit analisado.

Avisos não bloqueiam o merge. Eles servem para o revisor comentar e para o time priorizar.

### Passo 11. Guarde o relatório e limpe a máquina

1. Anexe o arquivo HTML ao card do ADO.
2. O depsnitch apaga sozinho a cópia do repositório que fez no `%TEMP%`. Só se o terminal mostrar
   `AVISO: nao consegui apagar o clone`, apague à mão:

```powershell
Get-ChildItem $env:TEMP -Directory -Filter 'depsnitch-*' | ForEach-Object {
  Get-ChildItem $_.FullName -Recurse -Force | ForEach-Object { $_.Attributes = 'Normal' }
  Remove-Item $_.FullName -Recurse -Force
}
```

O relatório não traz o valor de nenhum segredo, mas traz o arquivo, a linha e o autor de cada um. Não mande para fora do time.

## Deu problema

Procure o texto que apareceu no cartão do gate ou no terminal.

| o que apareceu | por quê | como resolver |
|---|---|---|
| `G2: NAO EXECUTADO - gitleaks indisponivel: daemon do Docker nao respondeu` | o Docker Desktop está fechado | abra o Docker, espere iniciar e rode de novo |
| `G2: NAO EXECUTADO - gitleaks indisponivel: docker nao esta no PATH` | o Docker não está instalado, ou o PowerShell foi aberto antes da instalação | instale (passo 1) e abra um PowerShell novo |
| `G1: NAO EXECUTADO - ...: nao executou (sem TRX, rc=1)` | falta o runtime do framework do produto | instale o runtime (passo 1) e rode de novo |
| `G1: NAO EXECUTADO - Build nao executou (erro de ambiente, nao de codigo)` | o NuGet não respondeu (rede, VPN, proxy) | confira a rede e rode de novo |
| `G1: NAO EXECUTADO - Projeto de teste fora do perfil: ...` | o repositório tem um projeto de teste que o perfil não lista | peça à Arquitetura para incluir no perfil (ou inclua em `dotnet.test_projects`) |
| `G1: NAO EXECUTADO - Repositorio .NET sem nenhum projeto de teste` | o produto não tem teste automatizado | o G1 só passa com pelo menos um projeto de teste |
| `G1: REPROVADO - Build falhou` | o código da branch não compila | o autor corrige |
| `G1: REPROVADO - ...: VERMELHO` | um teste falhou | o autor corrige. O detalhe mostra quantos falharam |
| `G2: REPROVADO - N segredo(s) fora do .gitleaksignore` | há senha, token ou chave no código ou no histórico | veja a seção abaixo |
| `G2: REPROVADO - baseline de segredos vencida` | o prazo de rotação dos segredos antigos passou | rotacione as credenciais (seção abaixo) |
| `clone falhou: ... Remote branch ... not found` | o nome da branch está errado, ou você passou um hash | use o nome exato da branch |
| `clone falhou por autenticacao` | o git não tem login do GitLab | faça o passo 2 |
| `clone falhou: ... Could not resolve host` | sem rede ou sem VPN | confira a conexão |
| `perfil '...' nao existe. Disponiveis: ...` | nome do perfil errado | use um dos nomes listados na mensagem |
| aviso "não rodou": `semgrep` com `regra de C# recusada` | o perfil pede `p/csharp`. O semgrep não lê C# moderno (ADR-0015) | peça à Arquitetura para tirar a regra; o C# já é analisado pelo `roslyn` |
| aviso "não rodou": `semgrep` com `arquivo(s) .cs lido(s) so em parte` | o `sast.caminho` do perfil inclui código C# | peça à Arquitetura para apontar o `sast.caminho` só para a pasta do front |
| aviso "não rodou": `roslyn` com `build falhou (rc=...)` | o código não compila (o G1 também vai reprovar) ou faltou o SDK do framework | se o G1 reprovou, o autor corrige; senão, confira o SDK e a rede e rode de novo |
| aviso "não rodou": `osv-scanner` com `nao achou arquivo de dependencia que ele leia` | o repositório não tem lockfile (`package-lock.json`, `packages.lock.json`). É o normal em produto só .NET | nada a fazer: os pacotes NuGet são conferidos pelo `dotnet-vulnerable`. Confira que ele está "executou" |
| aviso "não rodou": `osv-scanner` com `sem prova de leitura` | a imagem não subiu ou a consulta à base de vulnerabilidades falhou (rede, VPN, proxy) | confira a rede e o Docker e rode de novo |
| aviso "não rodou": `dotnet-vulnerable` com `dotnet list falhou (rc=...)` | o `dotnet list` não conseguiu ler a `solution` ou falar com o NuGet | leia o erro que vem depois dos dois-pontos; em geral é rede. Rode de novo |
| aviso "não rodou": `semgrep` com `sem prova de leitura` | a imagem não subiu ou as regras não baixaram (rede, VPN, proxy) | confira a rede e o Docker e rode de novo |
| aviso "não rodou": `semgrep` com `nao abriu nenhum arquivo` | o `sast.caminho` do perfil não tem TypeScript, ou o repositório não tem front | peça à Arquitetura para corrigir o caminho ou tirar a etapa `sast` do perfil |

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

**Posso rodar na minha branch antes de abrir o MR?** Pode, e é o melhor jeito de não ser reprovado depois. A branch precisa estar no GitLab (com `git push`): o depsnitch analisa o que está lá, não a sua pasta.

**Mudei o código e não fiz push. O depsnitch vê?** Não. Ele clona do GitLab.

**O relatório disse "0 achados" em dependências num projeto .NET. Está limpo?** Não necessariamente. Uma das duas ferramentas de dependência não lê pacotes NuGet sem lockfile. Olhe a ferramenta `dotnet-vulnerable` na mesma aba.

**Onde ficam os relatórios antigos?** Na pasta `relatorios\` do depsnitch. Eles não vão para o git.

**O código de saída serve para quê?** Para scripts: 0 aprovado, 1 reprovado, 2 aprovado com aviso incompleto, 3 erro do depsnitch, 4 gate não executado.

**Travou ou deu um erro que não está aqui.** Copie a mensagem do terminal e o cartão do gate e mande para a Arquitetura.
