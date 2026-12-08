# Descobrir os fatos do repositório

Fase 1 do `SKILL.md`. Todos os comandos só **leem**. Rode da raiz do repositório. Os de PowerShell servem para o Windows; os de bash, para Linux, macOS e Git Bash.

Ignore sempre as pastas `bin`, `obj`, `node_modules`, `dist`, `build` e `.git`.

## Raiz, branch principal e estado

```text
git rev-parse --show-toplevel
git symbolic-ref --short refs/remotes/origin/HEAD      # ex.: origin/main; se falhar, procure main ou master
git status --short                                     # alteração não commitada não entra na corrida
```

Se `origin/HEAD` não existir, o `G3` não acha a linha de base. Anote para o dono; a correção é `git remote set-head origin -a`.

## Solutions e projetos

```powershell
Get-ChildItem -Recurse -Include *.sln,*.slnx -File | Where-Object FullName -notmatch '\\(bin|obj|node_modules)\\' | ForEach-Object FullName
Get-ChildItem -Recurse -Filter *.csproj -File | Where-Object FullName -notmatch '\\(bin|obj)\\' | ForEach-Object FullName
```

```bash
find . \( -name bin -o -name obj -o -name node_modules -o -name .git \) -prune -o \( -name '*.sln' -o -name '*.slnx' \) -print
find . \( -name bin -o -name obj -o -name .git \) -prune -o -name '*.csproj' -print
```

**Como ler:**
- uma solution na raiz: um produto, `.depsnitch.yml` na raiz;
- solutions em pastas irmãs, cada uma com o seu `src` e `tests`: monorepo, um `.depsnitch.yml` por pasta (`perguntas.md`, pergunta 2);
- nenhuma solution e um `.csproj`: use o `.csproj` em `dotnet.solution`;
- nenhum `.csproj`: não é .NET; veja "Só front", abaixo.

## Projetos de teste

Projeto de teste, para o depsnitch, é o `.csproj` que referencia `Microsoft.NET.Test.Sdk`.

```powershell
Get-ChildItem -Recurse -Filter *.csproj -File | Where-Object FullName -notmatch '\\(bin|obj)\\' | Select-String -Pattern 'Microsoft.NET.Test.Sdk' -List | ForEach-Object Path
```

```bash
grep -rl --include='*.csproj' 'Microsoft.NET.Test.Sdk' . | grep -v '/\(bin\|obj\)/'
```

**Sinais de teste de integração** (pergunte ao dono; `perguntas.md`, pergunta 4): nome com `Integration`, `Integracao`, `E2E`, `Functional`, `Acceptance`; referência a `Testcontainers`, `Microsoft.AspNetCore.Mvc.Testing`, `Selenium`, `Playwright`; string de conexão no `appsettings` da pasta de teste.

```text
grep -l -E "Testcontainers|Mvc.Testing|Selenium|Playwright" <cada .csproj de teste>
```

## Frameworks

```text
grep -rho --include='*.csproj' -E '<TargetFrameworks?>[^<]+' . | sort | uniq -c
```

O depsnitch atende .NET 6 ou mais novo. `netstandard2.x` em biblioteca é normal. `net5.0` ou mais antigo, ou .NET Framework (`net48`), vira aviso no relatório e pode não compilar na máquina: anote para o dono.

Para os testes rodarem, a máquina precisa do **runtime** de cada framework dos projetos de teste (`dotnet --list-runtimes`). O `depsnitch doutor` não confere isso por projeto: confira você e anote o que faltar.

## global.json e executor de testes

```text
cat global.json        # na raiz e na pasta de cada módulo
```

Se tiver `"test": { "runner": "Microsoft.Testing.Platform" }`, o projeto usa o executor novo. O depsnitch trata sozinho; não há chave a pôr.

## Front

```powershell
Get-ChildItem -Recurse -Filter package.json -File | Where-Object FullName -notmatch '\\node_modules\\' | ForEach-Object FullName
```

```bash
find . -name node_modules -prune -o -name package.json -print
find . \( -name node_modules -o -name dist -o -name build -o -name .git \) -prune -o \( -name '*.ts' -o -name '*.tsx' -o -name '*.js' -o -name '*.jsx' \) -print | sed 's|/[^/]*$||' | sort | uniq -c | sort -rn | head
```

A última linha mostra as pastas com mais código de front: o `sast.caminho` é a pasta do código-fonte (quase sempre `<front>/src`), não a raiz do front.

## Arquivos de dependência

```text
find . -name node_modules -prune -o \( -name package-lock.json -o -name packages.lock.json -o -name yarn.lock -o -name pnpm-lock.yaml \) -print
```

| achou | o que quer dizer |
|---|---|
| `package-lock.json` | a etapa `dependencias` (osv-scanner) lê os pacotes do front |
| `packages.lock.json` | a etapa `dependencias` lê também os do NuGet. Sem ele, quem cobre o NuGet é a `dependencias-dotnet`; não há o que configurar |
| só `yarn.lock` ou `pnpm-lock.yaml` | o osv-scanner lê os dois; ok |

## Nomes para as camadas

```powershell
Get-ChildItem -Recurse -Filter *.csproj -File | Where-Object FullName -notmatch '\\(bin|obj)\\' | ForEach-Object BaseName
```

```bash
find . \( -name bin -o -name obj -o -name .git \) -prune -o -name '*.csproj' -print | xargs -n1 basename | sed 's/\.csproj$//'
```

O nome do assembly é quase sempre o nome do `.csproj` sem extensão. Exceção: o `.csproj` declara `<AssemblyName>`; nesse caso vale ele:

```text
grep -rH --include='*.csproj' '<AssemblyName>' .
```

**Projeto único com as camadas em pastas:** os namespaces raiz saem de

```text
grep -rhoE --include='*.cs' '^namespace [A-Za-z0-9_.]+' src | sort | uniq -c | sort -rn | head -30
```

**Ponto de montagem da injeção de dependência** (candidato a exceção; `perguntas.md`, pergunta 9):

```text
grep -rlE --include='*.cs' 'Add(Scoped|Transient|Singleton|DbContext)\b' . | grep -v '/\(bin\|obj\|tests\?\)/'
```

## O que já existe

```text
ls .depsnitch.yml .gitleaksignore 2>/dev/null
```

- Já existe `.depsnitch.yml`: é revisão. Rode `depsnitch doutor` antes de mudar qualquer coisa, para saber se ele está válido, e mude só o que o dono pediu.
- Já existe `.gitleaksignore`: leia. Bloco `# depsnitch:baseline` com `valido-ate` vencido reprova o `G2`; anote para o dono.

## Só front (sem .NET)

Sem nenhum `.csproj`, o `.depsnitch.yml` lista só as etapas que não são de .NET e não declara `dotnet`:

```yaml
etapas: [segredos, dependencias, sast]
sast:
  caminho: src
```

O `G1` sai "não se aplica" (não há o que compilar). Use `G2` para barrar.

## A ficha para a fase 2

Feche a descoberta com uma ficha curta, que vira o começo da conversa com o dono:

```text
Repositório: <nome>, branch principal <main>, <limpo | N arquivos não commitados>
Tipo: <um produto | monorepo com N módulos: a, b, c | só front>
Solution: <caminho> (.NET <versões>)
Projetos: <lista de assemblies>
Testes: <lista>; de integração, provavelmente: <lista ou "nenhum">
Front: <pasta e linguagem | não há>
Dependências: <arquivos de lock achados>
Já configurado: <.depsnitch.yml? .gitleaksignore?>
Pendências da máquina: <runtime que falta, Docker, ...>
```
