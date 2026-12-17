# Depsnitch: referência

Para quem mantém perfis, revisa MRs com o depsnitch ou mexe no código dele. Para só rodar, veja o [`guia-rapido.md`](guia-rapido.md).

Conferido contra o código da `main` em 03/12/2026. As decisões citadas como ADR não estão neste repositório; o resumo de cada uma está em [`por-que.md`](por-que.md).

## 1. Como uma corrida funciona

1. **Perfil.** `perfis/<nome>.yml` é lido e a política é validada. Perfil inexistente ou inválido encerra com código 3.
2. **Clone limpo.** `git clone --no-hardlinks --branch <ref>` num diretório temporário (`%TEMP%\depsnitch-*\alvo`), apagado ao fim da corrida. O clone é **completo**, porque o gitleaks precisa do histórico. O hash completo do HEAD é guardado.
3. **Etapas.** Cada etapa do perfil roda em sequência. Uma etapa nunca derruba a corrida: ferramenta indisponível, timeout ou exceção vira um resultado com estado e motivo.
4. **Veredito.** As funções de `depsnitch/gates.py` avaliam os gates a partir dos resultados, do inventário do clone e do `.gitleaksignore`.
5. **Arquivos da corrida.** O `envelope.json` é gravado e validado, e o HTML é desenhado a partir dele (`depsnitch/relatorio_do_envelope.py`). A pasta `<rótulo>-<AAAAMMDD-HHMMSS>/` guarda o `envelope.json`, `brutos/`, `junit.xml`, `sbom-dotnet.json` e os arquivos de arquitetura; o HTML fica ao lado dela, com o mesmo nome. Onde isso fica: seção 2.
6. **Saída.** O processo termina com o código do veredito (seção 5).

| módulo | papel |
|---|---|
| `depsnitch/__main__.py` | CLI, laço das etapas, código de saída |
| `depsnitch/nucleo.py` | modelo (`Achado`, `Resultado`, `Estado`, `Severidade`), execução de processo, clone |
| `depsnitch/ferramentas.py` | uma função por ferramenta; prova de execução; inventário do clone |
| `depsnitch/gates.py` | política, G1, G2, G3, baseline, código de saída. Só funções puras |
| `depsnitch/ajuda.py` | o catálogo de ajuda por achado. Para acrescentar a ajuda de uma regra: uma entrada em `POR_REGRA`, com a chave igual ao `regra=` do achado |
| `depsnitch/relatorio.py` | o painel HTML |

Estados de uma etapa: `ok`, `falhou`, `indisponivel`, `timeout`, `pulada`. Severidades: `critica`, `alta`, `media`, `baixa`, `info`.

## 2. Linha de comando

```
python -m depsnitch executar [--repo <pasta>] [--so <etapa>] [--saida <pasta>] [--historico | --historico-arquivo <arquivo>] [--comparar-com <envelope>] [--manter-clone]
python -m depsnitch executar --perfil <nome> [--ref <branch|tag>] [--repo <url|caminho>] [--so <etapa>] [--saida <pasta>] [--manter-clone]
python -m depsnitch plano    --perfil <nome>
python -m depsnitch gancho   --instalar <caminho do repo>
python -m depsnitch doutor   [--repo <pasta>]
python -m depsnitch atualizar
python -m depsnitch relatorio <pasta da corrida> [--saida <arquivo.html>]
```

`relatorio` refaz o relatório de uma corrida guardada, a partir do `envelope.json` dela, sem rodar ferramenta: [`envelope.md`](envelope.md), "Refazer o relatório de uma corrida guardada".

`atualizar` baixa a base de avisos de vulnerabilidade para a máquina (usa rede); com ela a conferência dos pacotes roda sem rede: [`atualizar.md`](atualizar.md).

`doutor` confere se a máquina está pronta e diz o que falta, sem rodar nada: [`doutor.md`](doutor.md).

**Duas formas de rodar.**

- **Sem `--perfil` (a da V1):** o depsnitch analisa o repositório da pasta atual, ou o de `--repo`. A configuração vem do arquivo `.depsnitch.yml` na raiz desse repositório. Num monorepo, vale o `.depsnitch.yml` da pasta do módulo, e a corrida olha só essa pasta: [`monorepo.md`](monorepo.md). Ele olha **o que está commitado** no commit atual; alteração não commitada fica de fora, com aviso no terminal. O relatório vai para `depsnitch\relatorios` na pasta do usuário, ou para `--saida`.
- **Com `--perfil` (a antiga):** a configuração vem de `perfis/<nome>.yml`, no repositório do depsnitch, e o clone é feito pela URL do perfil. O relatório vai para `relatorios\` do depsnitch.

O `.depsnitch.yml` mínimo:

```yaml
dotnet:
  solution: Produto.sln
politica:
  modo: portao        # ou "relatorio": mostra tudo e não barra
  regras: [G1, G2]
```

Sem `etapas`, rodam todas as de .NET: `segredos`, `dependencias`, `dependencias-dotnet`, `sast-dotnet`, `testes`, `sbom` e `estrutura`. Sem `dotnet.test_projects`, roda todo projeto de teste do repositório. Etapa com nome errado, arquivo ausente ou inválido: o depsnitch para com código 3 e diz o que corrigir.

| opção | efeito |
|---|---|
| `--perfil` | nome do arquivo em `perfis/`, sem `.yml`; ou o caminho de um arquivo `.yml` em qualquer pasta, para perfil que não deve ficar no repositório do depsnitch |
| `--ref` | sobrescreve `repo.ref`. Vai para `git clone --branch`: aceita **branch ou tag**, não hash |
| `--repo` | sobrescreve `repo.url`. Aceita URL https ou caminho local |
| `--so` | roda só uma etapa. Nome de etapa que não existe encerra a corrida com código 3, antes de rodar qualquer coisa. Com política de portão, os gates cujas etapas não rodaram ficam NÃO EXECUTADO (código 4) |
| `--saida` | a pasta onde gravar o relatório e a pasta da corrida. Sem ela: `depsnitch\relatorios` na pasta do usuário (sem `--perfil`), `relatorios\` do depsnitch (com `--perfil`), ou `/saida` dentro da imagem |
| `--manter-clone` | não tenta apagar o clone no fim |
| `--permitir-ambiente` | libera uma variável de ambiente para o build e os testes do produto. Pode repetir. Ver seção 9 |
| `--historico` | só sem `--perfil`. Depois da corrida, grava o ponto do commit analisado em `depsnitch-historico.json`, na raiz do repositório. O commit do arquivo é seu. Ver `docs/arquitetura.md`, "Tendência" |
| `--comparar-com <envelope>` | o `envelope.json` (ou a pasta) da última corrida da branch principal. Cada achado sai marcado como novo ou já existente, e o G4 reprova pelo que é novo. Ver "G4: a branch não traz achado novo", abaixo |
| `--historico-arquivo <arquivo>` | para a esteira de CI. A tendência vem deste arquivo, fora do repositório, e o ponto desta corrida é gravado nele (cria o arquivo se não existe). Não junto com `--historico`. Ver `docs/arquitetura.md`, "Na esteira de CI" |

`plano` só mostra o que rodaria e se o Docker responde.

Autenticação do clone: o Git Credential Manager da máquina, ou a variável `DEPSNITCH_GIT_TOKEN` (um PAT com `read_repository`), que vai para o git como cabeçalho `Authorization`, fora da URL. Veja a seção 9.

`gancho --instalar` copia `ganchos/pre-push` para o repositório alvo. Ele varre segredo **só nos commits que estão saindo** naquele push, com o gitleaks em contêiner. Funciona no Git for Windows (ensaiado em 24/11/2026). Tem três resultados:

| o que apareceu | o que aconteceu | o push |
|---|---|---|
| `PUSH BLOQUEADO: segredo detectado` | o gitleaks achou segredo num commit que ia sair | bloqueado |
| `nenhum segredo nos commits que estao saindo` | varreu e não achou | liberado |
| `o gitleaks NAO rodou` ou `Docker fechado ou ausente` | a varredura não aconteceu | liberado, com o aviso |

Segredo antigo, que já está no servidor, não bloqueia o push: ele aparece no relatório completo (G2). Para pular uma vez: `DEPSNITCH_PULAR=1 git push`.

## 3. Perfil

```yaml
nome: Loja            # rótulo da corrida; vira nome de pasta: só letras, números, espaço, ponto, hífen e sublinhado

repo:
  url: https://gitlab.exemplo.com/loja/loja.git
  ref: master                 # padrão quando não há --ref ("main" se a chave faltar)

etapas:                       # rodam nesta ordem; "sbom" e "estrutura" sempre depois das outras
  - segredos
  - dependencias
  - dependencias-dotnet
  - sast-dotnet
  - testes
  - sbom

dotnet:
  solution: Loja.sln      # .sln ou .csproj, relativo à raiz do clone
  test_projects:                    # pastas (ou .csproj) dos projetos de teste; num módulo, pode ser fora da pasta dele (../tests/X)
    - Loja.Tests

sast:                         # só para a etapa "sast" (Opengrep), só front (ADR-0015, ADR-0063)
  caminho: src                # padrão "."; aponte para a pasta do front
  regras: [.depsnitch/regras/loja.yml]   # opcional: regras a mais, dentro do repositório (docs/sast.md); regra de C# é recusada

politica:                     # sem o bloco = modo relatório (sem gates)
  modo: portao                # "relatorio" ou "portao"
  regras: [G1, G2]            # nomes fixos (G1, G2, G3, G4); outro nome = perfil inválido (código 3)
  g4:                         # opcional, só para o G4
    severidade_minima: alta   # a partir de qual severidade o achado novo reprova: critica, alta (padrão), media, baixa ou nota

arquitetura:                  # opcional; só para a etapa "estrutura"
  limiares:                   # cada chave é opcional; abaixo, o padrão de cada uma (os do NDepend)
    complexidade_de_fonte: 15
    complexidade_il: 20
    linhas_logicas: 20
    parametros: 5
    aninhamento: 4
    variaveis: 8
    profundidade_de_heranca: 6    # passa quem tem 6 ou mais
    dependencias_do_tipo: 50
    lcom: 0.8                 # de 0 a 1
    lcom_hs: 1.0              # de 0 a 2
    distancia: 0.7            # de 0 a 1
  divida:                     # opcional; os números da conta da dívida técnica. Abaixo, o padrão de cada um
    dias_por_mil_linhas: 18
    horas_por_dia: 8
    minutos_por_ligacao_proibida: 30
    minutos_por_tipo_com_dependencias_demais: 60
  camadas:                    # opcional; o nome de cada camada é livre. Guia: docs/camadas.md
    dominio:
      assemblies: [Produto.Dominio]         # nome exato do assembly
    api:
      namespaces: ["Produto.Api.*"]         # ".*" no fim pega o namespace e o que está abaixo
  proibido:                   # opcional; "de" não pode usar "para". Sem o G3, vira achado; com o G3 ligado, a ligação que a branch cria reprova
    - de: dominio
      para: [api]             # um nome ou uma lista; têm de ser camadas declaradas acima
      exceto:                 # opcional; tipos da camada "de" que podem quebrar esta regra
        - tipo: Produto.Dominio.Algum.Tipo      # nome completo, sem "*"
          motivo: por que este tipo pode        # obrigatório

timeouts:                     # segundos; padrões abaixo
  segredos: 1800
  dependencias: 1800
  sast: 5400                  # vale para "sast" e "sast-dotnet"
  testes: 3600                # cada projeto de teste; vale também para a etapa "cobertura"
  estrutura: 2700             # o build da etapa "estrutura"
  cobertura: 3600             # por projeto de teste medido; sem a chave, vale o de "testes"
```

Tempos fixos no código: clone 1.800 s, `dotnet restore` 1.800 s, `dotnet list` 900 s, build 2.700 s.

**Teste que não termina.** A saída do `dotnet test` de cada projeto fica em `brutos/testes.testes-<n>.log`, na pasta da corrida. Quando o executor novo aborta com teste parado, o achado diz quantos não terminaram, em vez de falar de pacote que falta. Diminua `timeouts.testes` para a corrida não ficar uma hora esperando.

**Modelos:** `perfis/_modelo-dotnet.yml` e `perfis/_modelo-react.yml`. O cabeçalho de cada um lista o que ele não cobre. Produto com back e front em repositórios separados tem dois perfis.

**Erros comuns de perfil:**
- pôr `sast` num repositório sem TypeScript nem JavaScript: o Opengrep não abre nenhum arquivo e a etapa sai **pulada**, com o motivo;
- pôr regra de C# (`p/csharp` ou qualquer nome com `csharp`) em `sast.regras`: a etapa sai **falhou** sem rodar. O C# é da etapa `sast-dotnet`, com o compilador (ADR-0015);
- deixar `p/typescript` ou `p/react` em `sast.regras` (perfil de antes de 08/12/2026): a etapa roda, e a observação avisa que esses nomes ficaram sem uso. Tire-os;
- esquecer um projeto de teste em `test_projects`: o G1 fica NÃO EXECUTADO ("Projeto de teste fora do perfil");
- apontar `solution` para um `.csproj` só: build, Roslyn e SBOM cobrem só aquele projeto;
  A etapa `estrutura` também lê só esse projeto: os projetos que ele referencia não entram nas métricas de arquitetura;
- estranhar a primeira corrida de uma branch mais lenta: a etapa `estrutura` lê também o commit base, uma vez, e guarda em cache (`docs/arquitetura.md`, "Linha de base");
- declarar em `arquitetura.camadas` uma camada que não pega tipo nenhum (nome digitado errado), ou duas camadas que pegam o mesmo tipo: a etapa `estrutura` sai **falhou** e diz qual. Correção de cada caso: `docs/camadas.md`, "Deu erro";
- errar o nome de uma chave em qualquer nível (por exemplo `politca:` ou `dotnet.solucao`): o arquivo é inválido (código 3), e a mensagem sugere o nome parecido (`politca (quis dizer politica?)`). O `doutor` diz o mesmo antes do commit. Desde 08/12/2026 (AB#79); antes, a chave errada era ignorada em silêncio;
- errar o nome de um limiar em `arquitetura.limiares` (por exemplo `complexidade`): o perfil é inválido (código 3). O depsnitch não ignora limiar que não conhece. Como usar: `docs/arquitetura.md`, "Trocar os limiares".

## 4. Etapas

| etapa | ferramenta e versão | como roda | o que cobre | severidade |
|---|---|---|---|---|
| `segredos` | gitleaks `v8.30.1` (imagem pinada) | `detect` sobre o clone, somente leitura | o histórico inteiro, qualquer linguagem | sempre `critica` |
| `dependencias` | osv-scanner `v1.9.1` (imagem pinada) | `--recursive` sobre o clone | os lockfiles que ele reconhece (`package-lock.json` etc.). Prova de leitura: saída em JSON, ao menos um arquivo lido e código coerente; a observação lista os arquivos lidos | a do advisory; sem rótulo vira `media` |
| `dependencias-dotnet` | `dotnet list package --vulnerable --include-transitive` | nativo, depois de `dotnet restore` | o grafo restaurado da `solution`. Prova de leitura: código 0 e ao menos um projeto citado; a observação lista os projetos. Com a etapa `sbom` na mesma corrida, o depsnitch confere os pacotes no OSV: cada achado ganha a versão que corrige e o comando para atualizar, e o aviso que só o OSV conhece entra como achado desta etapa. Guia: [`pacote-vulneravel.md`](pacote-vulneravel.md). A etapa também avisa, por projeto, a versão do .NET que já saiu de suporte (regra `dotnet-sem-suporte`, média): [`dotnet-sem-suporte.md`](dotnet-sem-suporte.md) | a que o comando informa (`Critical`, `High`, `Moderate`, `Low`); palavra desconhecida vira `alta` |
| `sast` | Opengrep `2.1.0` (binário conferido por SHA-256; [`sast.md`](sast.md)) | nativo, `scan --taint-intrafile` em `sast.caminho` com as regras do depsnitch e as de `sast.regras` | TypeScript e JavaScript: React, Angular, DOM, Node/Express. **Não C#:** regra de C# ou `.cs` lido em parte = `falhou` | `ERROR` alta, `WARNING` média, `INFO` baixa |
| `sast-dotnet` | analisadores do .NET SDK (Roslyn) | `dotnet build` com `AnalysisMode=All` | C# da `solution`. Prova de leitura: build com código 0 e ao menos uma linha `Projeto -> ….dll` | `CA5xxx` e regras de injeção/cripto alta; correção média; estilo baixa |
| `testes` | `dotnet build --no-incremental` e `dotnet test --logger trx`. Projeto no executor novo do .NET (Microsoft.Testing.Platform, pedido no `global.json`) roda com `dotnet test --project`, da pasta do `global.json`: ver [`junit.md`](junit.md), "O executor novo de testes do .NET" | nativo | a `solution` e cada projeto de `test_projects` | ver G1 |
| `sbom` | `dotnet CycloneDX` (tool global) | nativo | componentes NuGet e licenças | copyleft alta; licença não identificada baixa |
| `estrutura` | extrator próprio, `estrutura/` (C#, Mono.Cecil `0.11.6`) | nativo, depois de `dotnet build` | o binário de cada projeto da `solution`, menos os de teste. Prova de leitura: build com código 0, ao menos um assembly e um tipo lidos, e o resumo do extrator igual ao arquivo gravado | ciclo entre namespaces média; dependência proibida entre camadas média (`docs/camadas.md`); o resto é dado em `arquitetura.json`. Ver `docs/arquitetura.md` |
| `cobertura` | `coverlet` (tool global `coverlet.console`) | nativo, depois de `dotnet build`; sempre a última etapa | linhas e desvios do produto executados pelos testes. Não está nas etapas de partida: precisa ser pedida em `etapas`. Prova de leitura: ao menos um projeto de teste gravou cobertura de classe do repositório. Guia: [`cobertura.md`](cobertura.md) | nenhuma: é medida, não achado |

**Limites conhecidos** (lista completa em `testes/golden/CONHECIDOS.md`):
- **osv não lê NuGet sem `packages.lock.json`.** Num repositório .NET sem lockfile a etapa sai **pulada**, com o motivo, e entra no aviso "Leitura incompleta". Quem cobre o NuGet é o `dotnet list`. Gerar o lockfile no clone é da Onda 4.
- **osv sem rede ou com imagem que não sobe** sai **falhou**, com o motivo.
- **Opengrep que não baixou** (primeira corrida sem rede) sai **não rodou**, com o motivo. Regra que não carrega sai **falhou**. Se ele não abrir nenhum arquivo (repositório sem front com a etapa ligada), sai **pulada**.
- **O fluxo de dado do Opengrep não sai do arquivo.** A entrada que chega na rota e vira SQL em outro arquivo não é seguida ([`sast.md`](sast.md), "Limites").
- **Roslyn com erro de compilação** aparece como **falhou**, com a primeira linha `error CS…` (ADR-0015). Os achados CA lidos antes da falha continuam no relatório.
- **O fluxo de dado do Roslyn (CA3001 a CA3012) não atravessa assembly.** Uma entrada que chega na API e vira SQL num projeto de repositório separado não é seguida (ADR-0015).
- **Não existem:** `npm audit`, SBOM npm, testes de front, DAST.
- **Versões não pinadas:** o .NET SDK e o `dotnet-CycloneDX` são os da máquina.

## 5. Gates e código de saída

Decisão: ADR-0013. Princípio: **gate que não rodou nunca passa.**

### G1: build e testes

| estado | quando |
|---|---|
| **NÃO SE APLICA** | o clone não tem `.sln` nem `.csproj` |
| **REPROVADO** | o build falha com erro de C# (`error CS…`), ou o TRX de um projeto tem `failed > 0` |
| **NÃO EXECUTADO** | o clone tem `.csproj` e o perfil não declara `dotnet.solution`; a etapa `testes` não rodou; timeout de build ou de teste; build que falha sem erro de C# (por exemplo `NU1301`, restore sem rede); `dotnet test` sem TRX (testhost que não sobe); TRX com 0 executados; projeto de `test_projects` ausente no clone; projeto de teste do clone fora de `test_projects`; repositório .NET sem nenhum projeto de teste |
| **PASSOU** | build ok e pelo menos um projeto de teste verde, com TRX |

Projeto de teste, para o depsnitch, é um `.csproj` que referencia `Microsoft.NET.Test.Sdk`. O resultado vem dos contadores do TRX (`total`, `executed`, `passed`, `failed`), não do texto do console, então não depende do idioma do SDK.

### G2: segredos

| estado | quando |
|---|---|
| **REPROVADO** | o gitleaks acha segredo fora do `.gitleaksignore`; ou há baseline vencida |
| **NÃO EXECUTADO** | a etapa `segredos` não rodou; Docker fechado; timeout; gitleaks **sem prova de leitura**; bloco de baseline mal formado |
| **PASSOU** | o gitleaks provou que leu e não há achado |

**Prova de leitura do gitleaks.** As três coisas precisam bater:
1. o log tem `N commits scanned` com N > 0;
2. a saída é uma lista JSON;
3. o código de saída é coerente: 0 com lista vazia e `no leaks found`, ou 1 com N itens e `leaks found: N`.

Isso existe porque o gitleaks já respondeu "0 achados" com a imagem inexistente e numa pasta sem `.git`.

### G3: a arquitetura não piorou

Decisões: ADR-0024, ADR-0025 e ADR-0026. Compara com o commit base três coisas: as regras de `arquitetura.proibido`, os ciclos entre namespaces e os limiares de método e de tipo. Guia do dev: `docs/camadas.md`, "Barrar o merge: o gate G3".

| estado | quando |
|---|---|
| **REPROVADO** | a branch criou ao menos uma ligação que quebra uma regra de dependência proibida e que não existia no commit base; ou pôs em ciclo ao menos um namespace que não estava em ciclo nenhum no commit base; ou fez ao menos um método ou tipo passar de um limiar de que ele não passava no commit base |
| **NÃO EXECUTADO** | a etapa `estrutura` não rodou ou não terminou ok; não há linha de base (commit na própria branch principal, base que não compila, repositório sem branch principal); o `arquitetura.json` não tem as regras |
| **PASSOU** | as regras, os ciclos e os limiares foram conferidos contra o commit base, e a branch não criou ligação proibida, não pôs namespace em ciclo e não fez método ou tipo passar de limiar. O que já existia não reprova; o que já estava acima do limiar e piorou também não |

- **Renomeação não reprova.** A ligação nova que tem, na mesma regra, uma corrigida com o mesmo tipo usado é tratada como renomeação; o cartão do gate diz quais.
- `G3` funciona sem nenhuma regra em `arquitetura.proibido`: confere só os ciclos e os limiares.
- Os limiares são os de `arquitetura.limiares` da branch (ou os de partida), aplicados aos dois lados. Mudar a assinatura de um método, ou mover o tipo dele, não faz o método parecer novo.
- Ciclo que cresceu só reprova pelo namespace que entrou. Não há exceção para ciclo.
- Com `G3` ligado, a etapa `estrutura` deixa de ser só aviso: se ela não termina ok, o gate fica NÃO EXECUTADO (código 4), e não "aviso incompleto" (código 2).
- O `G3` não olha ciclo entre tipos nem a distância dos pacotes (zona da dor e da inutilidade).

### G4: a branch não traz achado novo

Decisão: ADR-0079. Para o merge request: em vez de todos os achados (num produto grande, milhares do Roslyn), só o que a branch trouxe. A base é o envelope da última corrida da branch principal, que a esteira guarda e passa com `--comparar-com`.

| estado | quando |
|---|---|
| **REPROVADO** | a branch traz ao menos um achado novo de severidade `g4.severidade_minima` ou pior (padrão: alta). O cartão lista até 10, com regra, texto e arquivo |
| **NÃO EXECUTADO** | a corrida não recebeu `--comparar-com`; o envelope dado não existe, não é de uma corrida, é de antes da 1.3.0, ou é de outro repositório ou módulo; uma etapa que terminou ok aqui não terminou ok na principal (não há com o que comparar) |
| **PASSOU** | a comparação foi completa e nenhum achado novo chega à severidade mínima |

- **Novo é o que não está na principal**, pela identidade do achado (`depsnitch/v1`), que não usa o número da linha: editar o arquivo acima do achado não o torna novo. Achado repetido conta pela quantidade: duas vezes na principal e três na branch, um é novo.
- **O que sumiu foi corrigido pela branch.** Entra só na contagem (`resumo.porEstadoDeBase.corrigidos`), não como achado.
- **A base é a ponta da principal**, e não o ponto de onde a branch saiu. Se a principal corrigiu algo depois que a branch saiu, esse achado aparece como novo na branch até ela ser atualizada com a principal.
- **Na própria principal** (sem `--comparar-com`), o G4 fica NÃO EXECUTADO, como o G3 sem linha de base. Ligue o G4 só na corrida do merge request.
- **Sem o G4**, a marcação vale igual: com `--comparar-com`, o relatório mostra a marca **novo** em cada achado que a branch trouxe e, sob o veredito, quantos são novos, quantos já existiam e quantos foram corrigidos.

### Código de saída

| código | significado | frase no topo |
|---|---|---|
| 0 | gates aprovados (ou não se aplicam) e todas as etapas completas | PODE MERGEAR |
| 1 | algum gate reprovado | NAO MERGEAR: reprovado |
| 2 | gates aprovados, alguma etapa de aviso não terminou `ok` | PODE MERGEAR; ver os avisos que nao rodaram |
| 3 | erro do depsnitch: perfil inexistente ou inválido, clone que falhou, erro interno | (não há relatório) |
| 4 | algum gate não executado | NAO MERGEAR: verificacao incompleta, veja o motivo em cada gate |

- Precedência: **3 > 1 > 4 > 2 > 0**.
- Sem `politica` (modo relatório), só existem 0, 2 e 3.
- Script que não conhece um código deve tratá-lo como falha.
- No código 4, o cartão de cada gate diz por que ele não rodou. Às vezes basta rodar de novo (Docker fechado, rede); às vezes a causa é configuração (bloco de baseline mal formado, perfil incompleto) e rodar de novo não muda nada.

## 6. Segredos: `.gitleaksignore`, baseline e rotação

O gitleaks lê o `.gitleaksignore` da **raiz** do repositório, na ref analisada. Como o depsnitch clona, o arquivo precisa estar **commitado**.

Cada linha é um fingerprint, no formato `commit:arquivo:regra:linha`. O fingerprint de cada achado aparece no detalhe dele, na aba Segredos do relatório.

### Segredo antigo: baseline com prazo

Segredo achado na primeira verificação de um repositório entra num bloco de baseline, por MR:

```
# depsnitch:baseline card=AB#1234 valido-ate=2026-12-31
3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3
```

- `card=` é o card de rotação no ADO (`AB#` + número). `valido-ate=` é a data do card; não há prazo padrão.
- O bloco vale para os fingerprints logo abaixo, até uma linha em branco ou outro comentário.
- **Baseline vencida reprova o G2**, mesmo sem segredo novo.
- Bloco sem `card=AB#<n>` ou com data inválida: G2 NÃO EXECUTADO.
- O topo do relatório mostra a baseline em vigor: quantidade, card e validade.

### Depois de rotacionar

O fingerprint sai do bloco de baseline e fica numa linha comum, com o comentário **na linha de cima**:

```
# AB#1234 rotacionado em 2026-11-20
3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3
```

### Duas armadilhas medidas

- **Comentário na mesma linha do fingerprint não funciona.** O gitleaks trata a linha inteira como chave (medido no 8.21.2; não refeito no 8.30.1), não suprime nada e não avisa. O depsnitch lista essa linha como aviso no cartão do G2.
- **O mesmo MR pode trazer o segredo e a linha que o ignora.** O cartão do G2 lista as linhas do `.gitleaksignore` **alteradas nesta branch** em relação à branch principal. Quem confere é o revisor.

O fingerprint inclui a linha. Se o arquivo mudar e o segredo trocar de linha, a supressão deixa de casar.

## 7. O relatório

Decisão: ADR-0014. Um arquivo HTML, autocontido: nenhum CSS, fonte, imagem ou script externo; um script embutido.

| parte | conteúdo |
|---|---|
| cabeçalho | perfil, ref, **hash completo** (com link para o commit no GitLab), repositório sem credencial, data e duração |
| abas | Visão geral e uma por categoria, com a contagem de achados |
| veredito | a frase, o código de saída e um cartão por gate, com motivo e detalhes |
| visão geral | cartões por severidade (clicáveis), composição por severidade, "o que olhar primeiro", 10 regras e 10 arquivos com mais achados, tabela de etapas (estado, composição, tempo) |
| abas de categoria | por ferramenta: estado, observação e os achados **agrupados por regra**, recolhidos; busca e filtro por severidade |
| alcance | em cada ferramenta que executou: quanto ela leu e, quando dá para saber, quanto devia ler. Se leu menos, a lista do que ficou de fora, e a faixa "Leitura com lacuna" no topo. Guia: [`alcance.md`](alcance.md) |
| o que nunca é coberto | no topo, antes dos números, recolhido: os limites de desenho de cada ferramenta que executou. Guia: [`alcance.md`](alcance.md), "As três faixas do que não foi olhado" |
| ajuda do achado | ao abrir um grupo, antes da lista de ocorrências: **o que é**, **por que importa** e **como corrigir**, em passos, e onde ler mais |

- **Ajuda do achado.** O texto vem de um catálogo do depsnitch (`depsnitch/ajuda.py`). Toda regra que o depsnitch emite tem a sua (build quebrado, teste vermelho, dependência proibida, ciclo, licença...). As regras das ferramentas têm ajuda por família: segredo, pacote com vulnerabilidade, regra do analisador do .NET (`CA…`; as de segurança têm texto próprio) e regra do semgrep. Achado sem entrada no catálogo aparece sem o bloco. A ajuda diz o caminho geral; o detalhe daquela regra está no link do identificador, na linha do grupo.
- **Links** (só `href`, nada é carregado): regra `CA…` na Microsoft; `GHSA-…` no GitHub Advisories; `CVE-…` na NVD; outros ids no OSV; regra do semgrep (corrida antiga; as do depsnitch não têm link: a mensagem é a explicação); arquivo no GitLab, na linha e no commit analisado. O link de arquivo só existe para repositório GitLab por https.
- **Sem script** (pré-visualização do Teams e do e-mail): a página aparece empilhada, com os grupos recolhidos, sem abas nem busca.
- **"Leitura incompleta":** faixa que lista toda etapa que não terminou `ok`. Ausência de achado numa etapa que não rodou não é ausência de problema.
- **O relatório é desenhado a partir do `envelope.json` da corrida.** O que não está no JSON não aparece no HTML: os dois não têm como discordar. Formato do JSON: [`envelope.md`](envelope.md).
- **O que o relatório não traz:** o valor de nenhum segredo; o autor e a data do commit do segredo; nome de máquina e caminho de pasta local. **O que traz:** arquivo, linha, commit e fingerprint de cada segredo. Ainda assim, trate como interno do time: ele diz onde estão os segredos.
- `?tema=claro` ou `?tema=escuro` na URL força o tema.

**Fora do relatório, na pasta da corrida:** o `junit.xml`, com os testes no formato que o GitLab lê. Sai sempre que a etapa `testes` roda. Como ligar no merge request: [`junit.md`](junit.md).

## 8. Protocolos

### Revisor de um MR

1. Na pasta do repositório, na branch a conferir: `python -m depsnitch executar`. (Na forma antiga: `--perfil <produto> --ref <branch>`.) Se a mudança toca mais de um repositório ou módulo, rode em cada um.
2. Confira que o **hash do topo** é o último commit do MR.
3. Leia o veredito:
   - código 0: siga;
   - código 2: leia quais avisos não rodaram e decida;
   - código 1: devolva ao autor, com o motivo do cartão;
   - código 4: resolva a causa (Docker, runtime, rede, perfil) e rode de novo.
4. Se o cartão do G2 mostrar **"ALTERADO NESTA BRANCH"**, confira cada linha no diff do MR: tem card? o segredo foi mesmo rotacionado ou está na baseline com prazo?
5. Leia os avisos da visão geral (críticas e altas primeiro).
6. Anexe o HTML ao card do ADO.
7. Se o terminal mostrou `AVISO: nao consegui apagar o clone`, apague a pasta indicada (comando no guia rápido).

### Primeira verificação de um repositório com segredo antigo

1. Rode o depsnitch. O G2 reprova e lista os segredos, com os fingerprints.
2. Abra o card de rotação no ADO, com dono e data.
3. Num MR, crie o `.gitleaksignore` com o bloco de baseline (`card=` e `valido-ate=` do card) e os fingerprints.
4. O revisor confere o diff desse arquivo. O G2 passa a mostrar a baseline em vigor.
5. Rotacione as credenciais dentro do prazo e mova os fingerprints para linhas comuns, com `# AB#<card> rotacionado em <data>` na linha de cima.

### Produto novo

1. Crie o `.depsnitch.yml` na raiz do repositório do produto (o mínimo está na seção 2) e faça commit.
2. `python -m depsnitch doutor`, para conferir a máquina e o arquivo.
3. Uma corrida completa na branch principal: `python -m depsnitch executar`.
4. Trate os segredos antigos pelo protocolo acima.

## 9. Segurança ao rodar

- **O clone é apagado ao fim da corrida.** O depsnitch tira o atributo somente-leitura dos arquivos do `.git` antes de remover e confere que a pasta sumiu. Se não sumir, sai o aviso `nao consegui apagar o clone em <pasta>`: apague à mão, porque ela tem o histórico inteiro e os segredos dele. Com `--manter-clone` a pasta fica de propósito.
- **`DEPSNITCH_GIT_TOKEN` não vai para a URL nem para o disco.** O git recebe o token como cabeçalho `Authorization`, só para o servidor do repositório, por configuração passada em variável de ambiente (`GIT_CONFIG_COUNT`). Nada é gravado no `.git/config`, e o Gerenciador de Credenciais do Windows fica desligado nesse clone. Conferido em 24/11/2026 com um token falso: o cabeçalho é enviado, o servidor responde 401 e o clone falha sem cair no gerenciador. **Ainda não conferido com um token válido.** Use só `read_repository`, com validade curta.
- **O build e os testes do repositório analisado executam código desse repositório**, com o seu usuário. Eles recebem só uma lista fixa de variáveis de ambiente (as que git, dotnet, MSBuild, NuGet e Docker precisam; a lista está em `depsnitch/nucleo.py`). `DEPSNITCH_GIT_TOKEN`, credenciais de nuvem e tokens de outras ferramentas não passam. Medido em 24/11/2026: o espião da fixture passou de `token_visivel=24` para `token_visivel=0`. Isso reduz o que o código vê no ambiente; não impede que ele leia arquivos do seu usuário. Rode o depsnitch só contra repositórios em que você confia para executar código.
- **Se o build do produto precisar de uma variável que não está na lista**, quem roda libera, na linha de comando:

  ```text
  python -m depsnitch executar --permitir-ambiente NOME_DA_VARIAVEL
  ```

  Pode repetir a opção, ou separar os nomes por vírgula. O terminal diz quais variáveis foram liberadas. Na forma antiga, o perfil ainda aceita o bloco `ambiente.permitir`, porque o perfil fica no repositório do depsnitch.

  **O `.depsnitch.yml` do produto não aceita a chave `ambiente`** (a configuração sai inválida, código 3). Ele está no repositório analisado: uma branch poderia acrescentar o nome de uma credencial de quem roda, e o build dela passaria a lê-la.

  Nomes que começam com `DEPSNITCH_` nunca passam, nem liberados.
- Os contêineres montam o clone como somente leitura.

## 10. Testes do próprio depsnitch

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

- Não precisa de Docker, SDK nem rede: os testes reproduzem respostas gravadas das ferramentas (`testes/gravacoes/`).
- `testes/golden/` congela o que o depsnitch conclui de cada cenário da fixture. Toda mudança de golden precisa estar listada **antes** em `testes/golden/CONHECIDOS.md`.
- `testes/test_gates.py` tem um teste por linha da tabela do veredito, mais a prova do gitleaks, o TRX, a baseline e o painel.
- Regravar (`python -m testes.gravar`) precisa de Docker, SDK e rede, fora de proxy. Detalhes em `testes/LEIAME.md`.
- O extrator dos golden lê a estrutura do HTML do painel: mudar a marcação quebra os golden mesmo sem mudar o conteúdo.

## 11. O que ainda não existe

- Modo rápido (só o que a branch mudou).
- Gate de cobertura (mínima, ou do que a branch mudou). A medida já existe: [`cobertura.md`](cobertura.md).
- Infraestrutura como código e imagem de contêiner.
- `npm audit`, SBOM do front e testes de front.
- Teste dinâmico (DAST): o alvo dele é a aplicação no ar, não o repositório.
- Comparação com a corrida anterior para segurança e código ("novo, já existia, corrigido"). Para arquitetura ela já existe, contra o commit base.

Já existem, e não estavam nas primeiras versões deste documento: o `envelope.json`, o `.depsnitch.yml` no repositório do produto, os diagramas de arquitetura, as regras de camada, o gate G3, a dívida técnica e a imagem de contêiner.
