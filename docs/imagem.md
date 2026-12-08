# A imagem do depsnitch

Para quem quer rodar o depsnitch sem instalar Python, SDK do .NET e ferramentas na máquina: só um motor de contêiner (Docker Engine, Docker Desktop ou Podman).

> **Estado em 08/12/2026:** a imagem está publicada em `ghcr.io/thebolyai/depsnitch` (tags `main` e `db9ccaeae0ac`, com o Opengrep da análise do front), **privada**: só quem é da organização baixa. Quem não tem acesso constrói na própria máquina (passo 1, opção B).

## O que é

Uma imagem de contêiner com tudo o que uma corrida precisa, em versão fixa:

| O que vem dentro | Versão | Para quê |
|---|---|---|
| SDK do .NET | 10 | compilar, testar e analisar o código |
| Runtimes do .NET 6, 7, 8 e 9 | o último de cada | rodar os testes de produto que ainda está nessas versões |
| gitleaks | 8.30.1 | segredos no histórico |
| osv-scanner | 1.9.1 | dependências vulneráveis |
| CycloneDX .NET | 5.5.0 | SBOM |
| coverlet | 10.0.1 | cobertura de teste (etapa opcional) |
| Extrator de estrutura | o do próprio depsnitch, já compilado | arquitetura |
| Python | o do sistema da imagem (3.12) | o depsnitch em si |

**Por que existe.** O mesmo artefato roda igual na máquina de qualquer pessoa e, mais adiante, na esteira. Ninguém precisa acertar versão de ferramenta.

**O front também:** desde 08/12/2026 a imagem traz o Opengrep da etapa `sast` ([`sast.md`](sast.md)), conferido pelo SHA-256. Ele não precisa de Node.

## Passo a passo

### 1. Ter a imagem

**Opção A: baixar a publicada** (precisa de acesso à organização).

```text
docker login ghcr.io
docker pull ghcr.io/thebolyai/depsnitch:main
docker tag ghcr.io/thebolyai/depsnitch:main depsnitch:local
```

O `docker login` pede o seu usuário do GitHub e, como senha, um token pessoal com a permissão `read:packages`. A última linha dá à imagem o nome curto usado no resto deste guia. A tag `main` é a última publicação; cada publicação também tem a tag do commit (12 caracteres), que não muda.

**Opção B: construir na sua máquina**, na pasta do repositório do depsnitch:

```text
docker build -f imagem/Dockerfile -t depsnitch:local --build-arg DEPSNITCH_COMMIT=$(git rev-parse HEAD) .
```

No PowerShell, troque `$(git rev-parse HEAD)` por `(git rev-parse HEAD)`. Esse argumento grava na imagem com que commit ela foi feita; é o que aparece no relatório como versão do depsnitch.

A primeira vez baixa as imagens de base e leva alguns minutos. A imagem pronta ocupa cerca de 2,4 GB na máquina.

### 2. Conferir se está tudo no lugar

Dentro da pasta do produto (a que tem o `.depsnitch.yml`):

```text
docker run --rm -v "${PWD}:/repo:ro" depsnitch:local doutor
```

Sai uma lista com `pronto`, `aviso` ou `falta` para cada peça. Um aviso é esperado: o da base de avisos, até você fazer o passo 4.

### 3. Rodar

```text
docker run --rm -v "${PWD}:/repo:ro" -v "${HOME}/depsnitch-relatorios:/saida" depsnitch:local executar
```

O que cada pedaço faz:

- `-v "${PWD}:/repo:ro"`: entrega o seu repositório ao contêiner **só para leitura**. O depsnitch copia o que está commitado para dentro do contêiner e analisa a cópia. Nada é alterado na sua pasta.
- `-v "...:/saida"`: a pasta da sua máquina onde o relatório fica. Sem ela, o relatório morre com o contêiner.
- `--rm`: apaga o contêiner no fim. A cópia do código e o resultado do build vão embora junto.

No fim, abra o `.html` que apareceu na pasta de saída. A pasta com o mesmo nome guarda o `envelope.json` e os demais arquivos da corrida.

### 4. (Opcional) Guardar a base de avisos e os pacotes entre corridas

Dois volumes deixam as corridas seguintes mais rápidas e menos dependentes da rede:

```text
docker run --rm -v depsnitch-bases:/bases depsnitch:local atualizar

docker run --rm -v "${PWD}:/repo:ro" -v "${HOME}/depsnitch-relatorios:/saida" \
  -v depsnitch-bases:/bases -v depsnitch-nuget:/home/depsnitch/.nuget/packages \
  depsnitch:local executar
```

- `depsnitch-bases`: a base de avisos baixada pelo `atualizar` ([`atualizar.md`](atualizar.md)). Com ela, a conferência dos pacotes roda sem consultar a rede.
- `depsnitch-nuget`: os pacotes NuGet do produto. Sem esse volume, cada corrida baixa todos de novo.

## Como ler o que sai

Igual a uma corrida fora da imagem: mesmo relatório, mesmo `envelope.json`, mesmos códigos de saída ([`referencia.md`](referencia.md)). Três diferenças aparecem:

1. **Os caminhos são os do contêiner** (`/saida/...`, `/tmp/...`). O relatório está na pasta que você montou em `/saida`.
2. **A hora no nome da pasta é UTC**, não a da sua máquina.
3. **Em "com o que a corrida rodou"**, o depsnitch aparece com o commit da imagem, e o gitleaks e o osv-scanner com a versão do programa (fora da imagem aparece a imagem de cada um).

## O que fazer quando...

| O que apareceu | O que é | O que fazer |
|---|---|---|
| `nao esta dentro de um repositorio git` | você rodou fora da pasta do produto, ou montou uma subpasta | rode na raiz do repositorio; em monorepo, monte a raiz e passe `--repo /repo/<modulo>` |
| todas as etapas de .NET falham logo de início | o contêiner não alcança o NuGet (sem rede, ou atrás de proxy) | com rede: rode de novo. Com proxy: passe `-e HTTPS_PROXY=...`. Sem rede: faça uma corrida com rede usando o volume `depsnitch-nuget` do passo 4 |
| a etapa `sast` sai "não disponível" com `nao traz o opengrep` | a imagem é de antes de 08/12/2026 | use a imagem mais nova |
| não aparece relatório nenhum na sua máquina | faltou montar `/saida` | acrescente `-v "<pasta>:/saida"` |
| `permission denied` ao gravar em `/saida` (Linux) | a pasta é de outro usuário; o contêiner roda com um usuário sem privilégio (10001) | crie a pasta e libere a escrita para ela, ou monte um volume do Docker em `/saida` |
| projeto `net*-windows` (WinForms, WPF) não compila | a imagem é Linux | esse projeto só é analisado fora da imagem, no Windows |

Dúvida que não está aqui, ou resultado diferente do que a sua máquina dá fora da imagem: leve para a Arquitetura.

## O que a imagem não faz

1. **Não se publica sozinha.** A publicação é um workflow do repositório (`.github/workflows/imagem.yml`) que só roda quando alguém pede. A imagem nasce privada.
2. **Front só na análise de código.** Sem Node: nada de `npm audit` nem teste de front.
3. **Só `linux/amd64`.** Em máquina ARM (Mac com Apple Silicon) roda por emulação, mais lenta; não foi medida.
4. **Não compila projeto que só existe no Windows.**
5. **Não isola a rede de cada ferramenta.** Fora da imagem, a conferência com a base local roda com a rede desligada; dentro, quem garante que ela não consulta nada é a opção de modo offline do próprio osv-scanner. Para garantir por fora, rode o contêiner com `--network none` (com os dois volumes do passo 4 já preenchidos; as etapas `dependencias` e `dependencias-dotnet` precisam de rede e vão falhar).
6. **Não substitui o gancho de `pre-push`**, que continua usando o gitleaks direto.

## Como foi conferido

Em 02/12/2026, numa máquina Windows com Docker Desktop, contra dois repositórios de teste do próprio depsnitch (um com segredo, pacote vulnerável e testes; outro com uma `solution` de três projetos):

- as sete etapas rodaram dentro da imagem: segredos, dependências, dependências do .NET, análise de código, testes, SBOM e arquitetura;
- `doutor` e `atualizar` rodaram dentro da imagem;
- com os dois volumes preenchidos e `--network none`, build, testes, análise de código e SBOM rodaram sem rede, e a conferência dos pacotes usou a base local;
- repositório montado do Windows: os arquivos com fim de linha do Windows deixaram de ser contados como "alteração não commitada".

A publicação de 08/12/2026 foi conferida assim: o workflow conferiu o Opengrep pelo SHA-256, construiu a imagem, rodou `--help` e as ferramentas dentro dela (gitleaks 8.30.1, osv-scanner 1.9.1, opengrep 2.1.0, SDK 10.0.404) e publicou. A mesma imagem, construída localmente do mesmo commit, rodou o `doutor` (Programa opengrep pronto) e uma análise com a etapa `sast` (ok, 3 achados) num repositório de teste. A leitura sem login foi recusada, como se espera de imagem privada.

Não foi conferido: produto real, Podman, Linux como máquina hospedeira, ARM, proxy, e baixar a imagem publicada numa máquina (falta um token com `read:packages`).
