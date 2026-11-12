# Prumo: guia rápido

Para quem vai **rodar** o prumo: o dev que quer conferir a própria branch e o revisor que decide um merge. Os detalhes (perfil, regras dos gates, limites) estão em [`referencia.md`](referencia.md).

## O que é

O prumo clona uma branch do repositório num diretório limpo, roda um conjunto de verificações e gera **um relatório HTML**. No topo do relatório está o veredito: **PODE MERGEAR** ou **NÃO MERGEAR**.

Ele mede o repositório, não a sua máquina: arquivo não commitado e `bin/` antigo não entram.

## O que ele verifica

| verificação | ferramenta | bloqueia o merge? |
|---|---|---|
| segredos no código e no histórico | gitleaks | **sim (gate G2)** |
| build e testes (.NET) | `dotnet build` e `dotnet test` | **sim (gate G1)** |
| dependências vulneráveis | osv-scanner, `dotnet list --vulnerable` | não, é aviso |
| análise de código | Roslyn (C#), semgrep (TypeScript/React) | não, é aviso |
| componentes e licenças | CycloneDX | não, é aviso |

Só os dois gates bloqueiam. O resto você lê e decide.

## O que você precisa ter na máquina

- **Python 3.11 ou mais novo**;
- **Docker Desktop ligado** (gitleaks, osv e semgrep rodam em contêiner);
- **git** com acesso de leitura ao GitLab (o login normal do Git Credential Manager serve);
- para produto .NET: o **.NET SDK**, o **runtime do framework do produto** (um produto `net7.0` precisa do runtime 7) e a ferramenta do SBOM:

  ```powershell
  dotnet tool install --global CycloneDX
  ```

Sem o Docker, o gate de segredos não roda e o veredito sai "verificação incompleta". Sem o runtime do produto, acontece o mesmo com o gate de testes.

## Instalar

```powershell
git clone https://gitlab.teleperformance.com.br/amorim.286/prumo.git
cd prumo
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Rodar

Todos os comandos são dados na pasta do prumo.

```powershell
# o que o perfil vai rodar, sem executar nada
.venv\Scripts\python -m prumo plano --perfil textanalyzer

# verificar a branch de um MR
.venv\Scripts\python -m prumo executar --perfil textanalyzer --ref 1234-correcao-login
```

- `--perfil` é o nome do arquivo em `perfis/`, sem o `.yml`. Cada produto tem o seu. Se o produto tem back e front em repositórios separados, são dois perfis e duas corridas.
- `--ref` é a **branch** (ou tag) a verificar. Sem ele, roda a branch padrão do perfil. Hash de commit não é aceito.

No fim, o terminal mostra o caminho do relatório e o veredito:

```
[prumo] relatorio: ...\relatorios\textanalyzer-20261112-163732.html
[prumo] G1: PASSOU - build ok e testes verdes com TRX: TPTextAnalyzer.Tests: verde
[prumo] G2: REPROVADO - 13 segredo(s) fora do .gitleaksignore
[prumo] veredito: NAO MERGEAR: reprovado (codigo 1)
```

Uma corrida do piloto .NET leva cerca de 1,5 a 2,5 minutos; a do front, cerca de 40 segundos.

## Ler o relatório

Abra o HTML no navegador (na pré-visualização do Teams ou do e-mail ele aparece sem abas nem busca).

1. **Confira o hash.** O commit no topo tem de ser o último commit do MR.
2. **Leia o veredito** e o motivo de cada gate.
3. **Visão geral:** quantos achados por severidade, o que olhar primeiro, as regras e os arquivos com mais achados.
4. **Abas por categoria:** os achados vêm agrupados por regra. Use a busca e os botões de severidade para filtrar. Clicar na regra abre a documentação; clicar no arquivo abre o GitLab na linha.

## O que fazer com cada veredito

| veredito | código de saída | o que fazer |
|---|---|---|
| **PODE MERGEAR** | 0 | os gates passaram. Leia os avisos e siga |
| **PODE MERGEAR; ver os avisos que não rodaram** | 2 | os gates passaram, mas uma verificação de aviso não rodou (por exemplo, sem rede). Decida se vale rodar de novo |
| **NÃO MERGEAR: reprovado** | 1 | build quebrado, teste falhando ou segredo novo. O autor do MR corrige |
| **NÃO MERGEAR: verificação incompleta** | 4 | um gate não rodou. Veja o motivo no cartão do gate, resolva e rode de novo |
| (erro antes do relatório) | 3 | perfil inexistente, clone que falhou. Leia a mensagem no terminal |

**Segredo encontrado não se resolve apagando do código.** A credencial precisa ser rotacionada. O caminho para segredo antigo (baseline) está na referência.

## Problemas comuns

| sintoma | causa provável | o que fazer |
|---|---|---|
| G2 "gitleaks indisponivel: daemon do Docker nao respondeu" | Docker Desktop fechado | abra o Docker e rode de novo |
| G1 "nao executou (sem TRX...)" | falta o runtime do framework do produto | instale o runtime (`winget install Microsoft.DotNet.Runtime.7`, por exemplo) |
| G1 "Build nao executou (erro de ambiente...)" com `NU1301` | NuGet inacessível (rede, proxy) | confira a rede e rode de novo |
| G1 "Projeto de teste fora do perfil" | o repositório ganhou um projeto de teste que o perfil não lista | inclua em `dotnet.test_projects` do perfil |
| "clone falhou ... Remote branch ... not found" | `--ref` com hash ou com nome errado | use o nome da branch |
| "clone falhou por autenticacao" | sem credencial do GitLab | faça um `git clone` manual do repositório uma vez, para o Credential Manager guardar o login |

## Depois de rodar

O prumo ainda **não apaga o clone sozinho**: sobra uma pasta `prumo-*` no `%TEMP%` com o histórico do repositório. Apague depois de cada corrida:

```powershell
Get-ChildItem $env:TEMP -Directory -Filter 'prumo-*' | ForEach-Object {
  Get-ChildItem $_.FullName -Recurse -Force | ForEach-Object { $_.Attributes = 'Normal' }
  Remove-Item $_.FullName -Recurse -Force
}
```

Os relatórios ficam em `relatorios\` e não vão para o git. O relatório não traz o valor de nenhum segredo, mas traz o arquivo, a linha e o autor de cada um: não compartilhe fora do time.
