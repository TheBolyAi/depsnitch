# `depsnitch doutor`: a máquina está pronta?

Para quem vai rodar o depsnitch pela primeira vez, ou para quem viu uma etapa sair "indisponível" e não sabe por quê.

## O que é

Um comando que confere tudo de que o depsnitch depende na sua máquina, antes de você rodar. Para cada coisa ele diz se está pronta e, se não está, quais etapas ficam sem rodar e o que fazer.

**Por que existe.** Sem ele você descobre o que falta no meio da corrida, uma etapa de cada vez: primeiro o Docker fechado, depois a ferramenta do SBOM, depois o `.depsnitch.yml`. O `depsnitch doutor` mostra tudo de uma vez, em segundos.

Ele **não usa rede** e **não altera nada**: não instala, não baixa, não compila. Só olha.

## Como rodar

De dentro do repositório do produto:

```text
python -m depsnitch doutor
```

De outra pasta, aponte o repositório:

```text
python -m depsnitch doutor --repo C:\src\loja
```

## Como ler a saída

```text
[depsnitch] doutor: conferindo a máquina (sem usar rede, sem alterar nada)

  pronto  Python: 3.13.1
  pronto  Dependências do Python: pyyaml, jsonschema
  pronto  git: 2.52.0
  pronto  SDK do .NET: 10.0.403
  falta   CycloneDX (SBOM): a ferramenta global não está instalada
          sem isto não roda: sbom
          o que fazer: dotnet tool install --global CycloneDX
  pronto  Extrator de estrutura: já compilado
  pronto  Docker: 27.4.0
  aviso   Programa opengrep: o opengrep 2.1.0 ainda nao foi baixado
          o que fazer: nada a fazer: a primeira corrida da etapa sast baixa (precisa de rede). Para baixar já: python -m depsnitch atualizar
  pronto  .depsnitch.yml: válido; etapas: segredos, dependencias-dotnet, testes, sbom, estrutura
  pronto  Solution: Loja.sln

[depsnitch] doutor: falta(m) 1 item(ns) e há 1 aviso(s). Resolva o que está marcado como "falta" e rode de novo.
```

| estado | o que significa | o que você faz |
|---|---|---|
| `pronto` | está certo | nada |
| `aviso` | dá para rodar, mas vale saber | leia "o que fazer"; quase sempre é só esperar a primeira corrida |
| `falta` | alguma etapa não vai rodar | faça o que a linha "o que fazer" diz e rode o doutor de novo |

Debaixo de cada `falta`, a linha **sem isto não roda** lista as etapas que ficam de fora. "todas" quer dizer que o depsnitch nem começa.

## Cada linha, e como resolver

| linha | o que ele confere | se faltar |
|---|---|---|
| **Python** | a versão. O depsnitch é testado no 3.13 | instale o Python 3.13 e recrie o ambiente virtual |
| **Dependências do Python** | `pyyaml` e `jsonschema` instalados | na pasta do depsnitch: `pip install -r requirements.txt` |
| **git** | o `git` no PATH | instale o git e abra um terminal novo |
| **SDK do .NET** | o `dotnet` no PATH, com SDK (só o runtime não serve). Lista as versões instaladas | instale o SDK. Sem ele não rodam `dependencias-dotnet`, `sast-dotnet`, `testes`, `sbom` e `estrutura` |
| **CycloneDX (SBOM)** | a ferramenta global que gera o SBOM | `dotnet tool install --global CycloneDX` |
| **coverlet (cobertura)** | a ferramenta global `coverlet.console` | só se for usar a etapa `cobertura`: `dotnet tool install --global coverlet.console`. Sem ela a linha é `aviso` |
| **Extrator de estrutura** | se o extrator do depsnitch já foi compilado | nada: a primeira corrida da etapa `estrutura` compila (precisa do NuGet uma vez) |
| **Docker** | o Docker instalado **e respondendo**. Docker Desktop fechado conta como falta | abra o Docker Desktop. Sem ele não rodam `segredos`, `dependencias` e `sast`, e os pacotes vulneráveis ficam sem a versão que corrige |
| **Imagem do gitleaks, do osv-scanner** | se a imagem de cada etapa em contêiner já está na máquina | nada: a primeira corrida baixa. Para baixar antes, o `docker pull` que a linha mostra |
| **Programa opengrep** | se o Opengrep da etapa `sast` já foi baixado e conferido pelo SHA-256 ([`sast.md`](sast.md)) | nada: a primeira corrida baixa. Para baixar antes: `python -m depsnitch atualizar` |
| **Base de avisos** | se a base de avisos está na máquina e tem menos de 24 h | nada quebra: a conferência dos pacotes vai pela rede. Para rodar sem rede: `python -m depsnitch atualizar` ([guia](atualizar.md)) |
| **`.depsnitch.yml`** | se existe na raiz do repositório e se é válido. O erro é o mesmo que o `executar` daria | crie ou corrija o arquivo, e commite |
| **Solution** | se o arquivo de `dotnet.solution` existe | corrija o caminho no `.depsnitch.yml` |
| **Alterações não commitadas** | arquivos mudados e não commitados | commite antes de rodar: o depsnitch analisa o que está commitado |

As três últimas linhas só aparecem dentro de um repositório git. Fora dele, o doutor mostra no lugar delas o aviso `Repositório`, dizendo que a pasta não é um repositório git.

## O código de saída

| código | quando |
|---|---|
| `0` | nada falta. Aviso não muda o código |
| `1` | falta ao menos um item |

Serve para script: `python -m depsnitch doutor && python -m depsnitch executar`.

## O que o doutor não confere

- **Rede.** Ele não testa se a máquina alcança o NuGet, o registro de imagens ou a base de avisos. Uma corrida ainda pode falhar por rede.
- **Se a solution compila.** Isso é a etapa `testes`.
- **A versão exata de cada ferramenta.** Ele mostra a versão que achou; não compara com uma versão exigida.
- **O `.depsnitch.yml` commitado.** Ele lê o arquivo da pasta. Se você mudou e não commitou, o `executar` vai usar o antigo: é por isso que a linha "Alterações não commitadas" existe.

## Perguntas comuns

**Tudo "pronto" e a etapa saiu "indisponível".** O mais comum é o Docker Desktop ter sido fechado entre o doutor e a corrida. Rode o doutor de novo.

**Não uso as etapas em contêiner. O Docker em "falta" me impede?** Não impede a corrida: as etapas que precisam dele saem "indisponível" e as outras rodam. O doutor marca "falta" porque o relatório fica incompleto.

**E dentro da imagem do depsnitch?** O doutor mostra os programas (`Programa gitleaks`, `Programa osv-scanner`) no lugar do Docker e das imagens. O Opengrep vem na imagem desde 08/12/2026; numa imagem mais antiga, o aviso dele é esperado ([`imagem.md`](imagem.md)).
