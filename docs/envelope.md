# O JSON da corrida (`envelope.json`)

Toda corrida grava um arquivo `envelope.json` na pasta dela. É a corrida inteira num formato que uma máquina lê: as etapas, o estado de cada uma, os achados, os gates e as versões usadas.

O relatório HTML continua sendo o que você abre para ler. O JSON é para a esteira, para scripts e para auditoria.

## Onde ele fica

Ao terminar, o depsnitch mostra o caminho:

```text
[depsnitch] relatorio: ...\relatorios\meu-produto-20261126-141012.html
[depsnitch] json     : ...\relatorios\meu-produto-20261126-141012\envelope.json
[depsnitch] brutos   : ...\relatorios\meu-produto-20261126-141012\brutos
```

## Como conferir uma corrida pelo JSON

1. Abra o arquivo e vá ao bloco `politica`. O campo `codigo` é o código de saída da corrida e `frase` é o veredito.
2. Ainda em `politica`, leia `gates`: cada gate traz `estado` e `motivo`.
3. Vá ao bloco `resumo`. Se `completo` for `false`, a lista `etapasIncompletas` diz qual etapa não olhou o código e por quê.
4. Só depois leia os números, em `resumo.porCategoria`.

A ordem importa: número de achados de uma etapa que não rodou não quer dizer nada.

## O relatório sai deste arquivo

O relatório HTML é desenhado a partir do `envelope.json`, e de mais nada (para a aba Arquitetura, do `arquitetura.json` da mesma pasta). Tudo o que o relatório mostra está aqui: se um dado não está no JSON, ele não aparece no HTML.

É por isso que o relatório não mostra o autor nem a data do commit de um segredo: este arquivo nunca os teve.

## Refazer o relatório de uma corrida guardada

**Para que serve.** Como o relatório sai do `envelope.json`, quem tem a pasta de uma corrida tem como desenhar o relatório de novo, sem rodar ferramenta nenhuma. Dois usos:

- **reabrir uma corrida antiga** cujo HTML se perdeu (a esteira guarda a pasta, não necessariamente o HTML);
- **ver uma corrida antiga com o desenho de hoje**, depois de atualizar o depsnitch.

**Como rodar:**

```text
python -m depsnitch relatorio C:\src\depsnitch\relatorios\loja-20261130-101500
```

Sai assim:

```text
[depsnitch] relatorio: C:\src\depsnitch\relatorios\loja-20261130-101500\relatorio.html
[depsnitch] corrida  : loja-20261130-101500 · commit 0123456789ab · formato 1.5.0
[depsnitch] veredito da corrida: NAO MERGEAR: reprovado (codigo 1)
```

Passo a passo:

1. Ache a pasta da corrida: é a que tem o `envelope.json` dentro.
2. Rode o comando com o caminho dela.
3. Abra o `relatorio.html` que aparece dentro da pasta.

Para gravar em outro lugar: `--saida C:\temp\relatorio.html`.

**O que saber:**

| | |
|---|---|
| o relatório original | fica ao lado da pasta e **não é tocado**. O refeito vai para dentro dela |
| o veredito | é o da corrida. Refazer não reavalia nada: mostra o que foi decidido naquele dia |
| o código de saída | `0` se o relatório foi refeito, mesmo que a corrida tenha sido reprovada. `3` se não deu para refazer |
| rede e ferramentas | não usa. Não precisa de Docker nem de SDK |
| a aba Arquitetura | aparece se a pasta tiver o `arquitetura.json` |
| corrida no formato 1.2.0 | é lida. Onde o arquivo antigo não tem um dado (a correção do pacote em campos, por exemplo), o relatório mostra a frase que ele tem, sem inventar |

**Quando ele se recusa** (não grava nada e sai com `3`):

| mensagem | causa | o que fazer |
|---|---|---|
| "não há envelope.json em ..." | a pasta não é de uma corrida, ou é de antes de 26/11/2026 | aponte a pasta certa; corrida sem o arquivo não tem como ser refeita |
| "não é um JSON legível" | o arquivo está truncado ou foi trocado | recupere a pasta de onde ela foi guardada |
| "versão ..., que este depsnitch não conhece" | a corrida foi feita por um depsnitch mais novo que o seu | atualize o depsnitch |
| "não passa no schema da versão ..." | o arquivo foi alterado depois da corrida | não confie nele. O depsnitch não desenha relatório de arquivo que não confere |

A última recusa é de propósito: um relatório com cara de oficial, desenhado de um arquivo mexido à mão, seria pior do que nenhum.

## O que tem dentro

| Bloco | O que traz |
|---|---|
| `schemaVersion` | a versão do formato. Hoje, `1.5.0` |
| `corrida` | quando rodou, quanto durou, qual repositório, branch e commit |
| `etapas` | uma entrada por etapa: ferramenta, estado, duração e o que a etapa nunca cobre |
| `resumo` | se a leitura foi completa, o que ficou incompleto e a contagem por categoria e severidade |
| `politica` | os gates, o veredito e o código de saída |
| `achados` | tudo o que foi achado, no padrão SARIF 2.1.0, com um `run` por etapa |
| `pesos` | as severidades que o depsnitch fixa, e o motivo de cada uma |
| `versoes` | com o que a corrida rodou: depsnitch, sistema, SDK e ferramentas |
| `artefatos` | os arquivos e as pastas da corrida, ao lado deste arquivo: `junit.xml`, `sbom-dotnet.json`, `arquitetura.json`, `brutos/` |

## Estado de uma etapa

| Estado | Quer dizer |
|---|---|
| `ok` | a ferramenta rodou e provou que leu o código |
| `falhou` | rodou e não conseguiu provar que leu |
| `timeout` | passou do tempo |
| `naoExecutada` | não olhou o código: Docker fechado, ou nada para ela ler neste repositório |

O schema também aceita `naoAplicavel`; o depsnitch ainda não grava esse estado.

Na etapa `naoExecutada`, o campo `naoExecutadaPor` diz qual dos dois: `ferramentaIndisponivel` (Docker fechado, SDK ausente: resolva na máquina e rode de novo) ou `pulada` (a etapa não tinha o que ler, ou a configuração não pede ela).

Toda etapa que não está `ok` traz o campo `motivo`.

## Regras do formato

- **`null` quer dizer "não registrado", nunca zero.** Em `etapas[].alcance`, `analisados` é quanto a etapa leu e `elegiveis` é quanto devia ler. Onde a ferramenta não dá o número, o campo sai `null`; o depsnitch não estima. O que devia ter sido lido e não foi vem em `lacunas`, e reunido em `resumo.lacunasDeAlcance`. Tabela por etapa e o que fazer: [`alcance.md`](alcance.md).
- **Nenhum dado pessoal.** Autor e data de commit, nome da máquina e caminho de pasta local não entram. Caminho de arquivo é sempre relativo à raiz do repositório.
- **Segredo nunca aparece.** O achado de segredo traz a regra, o arquivo, a linha e o commit. O valor, não.
- **Cada achado tem uma identidade**, em `partialFingerprints["depsnitch/v1"]`. Ela não usa o número da linha, então o mesmo achado continua o mesmo quando o arquivo é editado acima dele.

## O que a esteira lê: contrato

Uma esteira de CI pode ler o envelope para avisar o time (um cartão no chat, por exemplo) e para alimentar o relatório de qualidade do merge request (o Code Quality do GitLab). Os campos abaixo são **contrato**: mudar qualquer um deles só acontece numa versão nova do envelope, com nota em "O que mudou".

| campo | o que é |
|---|---|
| `notas[].assunto`, `notas[].nome`, `notas[].nota`, `notas[].motivo` | a nota de cada assunto, como no painel. O texto que explica a nota é `motivo` |
| `resumo.porCategoria` | por categoria, quantos achados de cada severidade (`critica`, `alta`, `media`, `baixa`, `nota`) |
| `resumo.etapasIncompletas` | as etapas que não terminaram `ok` |
| `politica.modo` e `politica.frase` | relatório ou portão, e o veredito em uma frase |
| em cada achado (`achados.runs[].results[]`): `ruleId`, `level`, `message.text` | a regra, o nível SARIF (`error`, `warning`, `note`) e o texto |
| `locations[0].physicalLocation` | o arquivo (`artifactLocation.uri`, relativo à raiz) e a linha (`region.startLine`). Achado sem arquivo não tem `locations` |
| `partialFingerprints["depsnitch/v1"]` | a identidade do achado entre corridas. O cálculo também é contrato: mudá-lo faria todo achado parecer novo |
| `baselineState` (1.5.0) | com `--comparar-com`: `new` ou `unchanged` em relação à principal. É o campo que diz ao merge request o que a branch trouxe |
| `properties["depsnitch/severidade"]` | a severidade do depsnitch, mais fina que o `level` |

O schema exige todos esses campos, e o teste `testes/test_contrato_da_esteira.py` falha se algum deixar de ser exigido ou se o cálculo da identidade mudar.

## O schema

O formato está descrito em [`depsnitch/schema/envelope-1.5.0.schema.json`](../depsnitch/schema/envelope-1.5.0.schema.json).

### O que mudou da 1.4.0 para a 1.5.0

A comparação dos achados com a branch principal (AB#155, ADR-0079), feita quando a corrida recebe `--comparar-com <envelope da principal>`:

- **`corrida.linhaDeBase`** ganha a origem `envelope`.
  - `estado: comparada`: todas as etapas tinham com o que comparar.
  - `baseIncompleta`: alguma não tinha. As etapas ficam em `etapasSemBase`, com o motivo.
  - `semBase`: não houve comparação, com o motivo.
  - `ref` e `commit` são os da corrida da principal.
- **Cada achado** ganha `baselineState`:
  - `new`: a branch trouxe;
  - `unchanged`: já estava na principal.
  - O depsnitch não grava `absent` nem `updated`.
  - Achado de etapa sem com o que comparar sai sem o campo.
  - Na 1.5.0, achado sem arquivo também pode ter estado (a 1.4.0 exigia arquivo).
- **`resumo.porEstadoDeBase`** traz `novos` e `existentes` por severidade, e `corrigidos` (total).

Sem `--comparar-com`, o envelope 1.5.0 é como o 1.4.0, com `linhaDeBase.estado: semBase`. O schema 1.4.0 continua no repositório, para conferir corrida antiga.

### O que mudou da 1.3.0 para a 1.4.0

Dois campos novos, e só.

**1. `ecossistema`, no bloco de correção.** Em cada achado de pacote vulnerável, o bloco `depsnitch/correcao` ganhou **`ecossistema`**:

| situação | como vem |
|---|---|
| pacote do NuGet | sem `ecossistema`, como sempre foi |
| pacote de outro lugar (do front, por exemplo) | `ecossistema: "npm"`, `fonte: "osv"`, com `corrige` e `atualizarPara`; **sem** `comando`, `referencia` e `projeto` |

Antes, o achado de pacote do front não tinha o bloco: o envelope dizia que o pacote tinha um aviso, mas não em que versão ele estava corrigido.

**2. `notas`, na raiz do envelope.** A nota de A a E de cada assunto, a mesma do painel do relatório (ver [`painel.md`](painel.md)):

```json
"notas": [
  { "assunto": "seguranca",    "nome": "Segurança",    "nota": "E",  "motivo": "2 segredos fora da lista de aceitos",
    "base": "segredos e regras de segurança do código" },
  { "assunto": "dependencias", "nome": "Dependências", "nota": "A",  "motivo": "nenhum pacote com aviso" },
  { "assunto": "testes",       "nome": "Testes",       "nota": "B",  "motivo": "todos passaram; 2 testes pulados de 100" },
  { "assunto": "arquitetura",  "nome": "Arquitetura",  "nota": "C",  "motivo": "nota B de dívida técnica, um degrau abaixo porque a branch piorou: ..." },
  { "assunto": "higiene",      "nome": "Higiene do repositório", "nota": null, "motivo": "o depsnitch ainda não verifica este assunto" }
]
```

| campo | o que é |
|---|---|
| `assunto` | o identificador, que não muda: `seguranca`, `dependencias`, `testes`, `arquitetura`, `higiene` |
| `nome` | o nome como o relatório escreve |
| `nota` | `"A"` a `"E"`, ou **`null`** quando não há nota. `null` nunca é "A por falta de dado": é "a etapa não rodou, não terminou bem, ou a verificação ainda não existe" |
| `motivo` | por que esta nota, ou por que não há nota |
| `base` | em que a nota se baseou. Hoje só Segurança traz, sempre que tem nota: diz se ela saiu dos segredos, das regras de segurança do código, ou das duas |

Para quem consome o arquivo: **a nota não é o veredito.** O que aprova ou reprova o merge está em `politica`. Dá para ter nota E com o merge aprovado (o gate olha o que a branch piorou; a nota olha o que existe hoje).

O relatório mostra a nota que está no envelope, sem refazer a conta. Envelope sem o campo (corrida antiga) continua valendo: aí o relatório calcula na hora.

Quem lê um arquivo 1.3.0 lê um 1.4.0 do mesmo jeito, desde que não recuse campo que não conhece. O schema da 1.3.0 continua no repositório, e o `depsnitch relatorio <pasta>` continua refazendo corrida guardada nas duas versões.

### O que mudou da 1.2.0 para a 1.3.0

Só campos novos. Nenhum campo mudou de nome, de tipo ou de sentido: quem lê um arquivo 1.2.0 lê um 1.3.0 do mesmo jeito. O schema da 1.2.0 continua no repositório, para conferir arquivo antigo.

| campo novo | onde | o que traz |
|---|---|---|
| `depsnitch/correcao` | em cada achado de pacote vulnerável, nas `properties` | a correção em campos: `pacote`, `versaoEmUso`, `corrige`, `atualizarPara`, `referencia` (`direta` ou `transitiva`), `projeto`, `comando`, `ondeTrocar`, `fonte` e `resumo`. Como usar: [`pacote-vulneravel.md`](pacote-vulneravel.md) |
| `depsnitch/ferramenta` | em achado cuja ferramenta não é a da etapa | o nome dela. Exemplo: aviso do OSV dentro da etapa do `dotnet list` |
| `naoExecutadaPor` | em `etapas[]` | por que a etapa não executou |
| `incompletas` | em `politica` | as etapas fora dos gates que não terminaram: não bloqueiam, mas a leitura ficou incompleta |
| `artefatos` | na raiz | os arquivos da pasta da corrida |

Em `depsnitch/correcao`, `corrige` vazio quer dizer que o aviso não publicou versão que corrige; aí não há `comando`. `fonte: osv` quer dizer que só o OSV conhece o aviso; aí não há `referencia` nem `projeto`, porque o SBOM não diz.

Toda corrida valida o próprio arquivo contra o schema antes de gravar. Se não passar, o arquivo **não** é gravado, o depsnitch diz em que campo está o problema e sai com o código 3 (erro do depsnitch). A mensagem não repete o valor recusado, porque ele pode ser justamente um caminho local.

Para validar um arquivo à mão:

```powershell
.venv\Scripts\python -c "import json,sys; from depsnitch import envelope; print(envelope.validar(json.load(open(sys.argv[1], encoding='utf-8'))) or 'valido')" caminho\envelope.json
```

## A pasta `brutos/`

Ao lado do `envelope.json` fica a pasta `brutos/`, com o que cada ferramenta respondeu antes de o depsnitch interpretar. Use quando o número do relatório parecer estranho e você quiser ver o que a ferramenta disse.

| Arquivo | O que é |
|---|---|
| `segredos.gitleaks.json` | a resposta do gitleaks |
| `dependencias.osv-scanner.json` | a resposta do osv-scanner |
| `dependencias-dotnet.dotnet-list.txt` | a saída do `dotnet list package --vulnerable` |
| `sast.opengrep.json` | a resposta do Opengrep, com o id da regra sem o caminho da máquina (corrida antiga: `sast.semgrep.json`) |
| `sast-dotnet.build-analisadores.log` | o log do build com os analisadores ligados |
| `testes.build.log` | o log do build |
| `testes.testes-0.trx`, `testes.testes-1.trx`... | o resultado de cada projeto de teste, na ordem da configuração |
| `indice.json` | a lista dos arquivos, com a etapa e o código de saída de cada ferramenta |

O nome é sempre `<etapa>.<arquivo>`. As etapas `sbom` e `estrutura` não têm arquivo aqui: a resposta delas já fica na pasta da corrida (`sbom-dotnet.json`, `estrutura.json`).

Três coisas a saber:

1. **A resposta é limpa antes de ser gravada.** Sai sem autor, e-mail, mensagem e data de commit, sem nome de máquina e sem caminho de pasta local. Arquivo do repositório aparece com caminho relativo. Por isso o arquivo não é, byte a byte, o que a ferramenta escreveu. No TRX dos testes, ficam vazios os atributos que trazem usuário ou máquina: `computerName`, `runUser`, o `name` da corrida (`<TestRun name="...">`) e o `runDeploymentRoot`.
2. **Caminho de fora do repositório é cortado até o fim da linha** e vira `<caminho local>`. Em log de build, a linha que aponta para o SDK ou para o cache do NuGet perde o final.
3. **A resposta fica guardada mesmo quando a etapa falha.** É quando ela mais ajuda.

Só entra a resposta principal de cada etapa. Comando auxiliar (`dotnet restore`, `docker`, `git`) não entra.

## O que ainda não está no arquivo

- No bloco `testes`: o resultado do build (`build`). A cobertura (`coberturaCodigo`) sai quando a corrida roda a etapa `cobertura` ([`cobertura.md`](cobertura.md)); dentro dela, `linhasAlteradas` ainda é sempre `null`. Os totais por projeto (`projetos`) já saem quando a corrida tem testes; ver [`junit.md`](junit.md). Sem testes, o bloco é `null`.
- A comparação com a branch principal sem a esteira: hoje ela precisa do envelope da principal (`--comparar-com`); o depsnitch não roda as etapas no commit base para isso. A comparação de arquitetura, essa sim feita no commit base, está no `arquitetura.json`.
