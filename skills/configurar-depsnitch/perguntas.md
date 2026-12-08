# O que o dono do projeto responde

Cada pergunta abaixo tem: **por que existe**, **o que a IA já sabe antes de perguntar**, **a sugestão padrão** e **o que a resposta muda no `.depsnitch.yml`**.

Regra: só pergunte o que a descoberta (fase 1) não respondeu. Pergunta cuja resposta está no código é tempo do dono jogado fora. Faça todas juntas, numeradas, com a sugestão ao lado, para ele poder responder "ok para todas".

---

## 1. Nome do produto

**Por que:** o nome vira o rótulo da corrida, o nome da pasta e do arquivo do relatório (`loja-20261208-101500.html`).

**A IA já sabe:** o nome da solution e do repositório.

**Sugestão:** o nome da solution, sem extensão.

**No arquivo:**

```yaml
nome: Loja
```

Só letras, números, espaço, ponto, hífen e sublinhado, até 80 caracteres. Sem a chave, o rótulo é o nome da pasta.

---

## 2. Módulos (só em monorepo)

**Por que:** num repositório com vários produtos, o depsnitch roda **uma vez por módulo**, e módulo é a pasta que tem um `.depsnitch.yml`. Cada módulo tem as suas regras e o seu veredito: um merge que só toca `estoque` não é barrado por um teste vermelho de `pedidos`.

**A IA já sabe:** as pastas que têm solution própria.

**Pergunte:** quais módulos entram agora? Quer também um `.depsnitch.yml` na raiz, só para segredos (pega o que está fora de todo módulo: `.github`, `docs`, arquivos da raiz)?

**Sugestão:** todos os módulos com solution, e o da raiz só com segredos.

**No arquivo:** um `.depsnitch.yml` por pasta de módulo, com caminhos relativos a ela (`modelos/monorepo-modulo.yml`); e, se ele quiser, o da raiz (`modelos/monorepo-raiz.yml`).

---

## 3. A solution

**Por que:** as etapas de .NET (pacotes, análise do C#, testes, SBOM, arquitetura) leem a solution. Apontar um `.csproj` só faz todas elas olharem só aquele projeto.

**A IA já sabe:** os `.sln` e `.slnx` do repositório.

**Pergunte só se houver mais de uma** na mesma pasta (por exemplo `Loja.sln` e `Loja.Completa.sln`).

**Sugestão:** a que tem todos os projetos de produção.

**No arquivo:**

```yaml
dotnet:
  solution: Loja.sln
```

---

## 4. Projetos de teste

**Por que:** o gate `G1` reprova teste vermelho. Teste que precisa de banco, fila, navegador ou serviço externo falha numa máquina comum, e o `G1` reprovaria por motivo que não é do código.

**A IA já sabe:** os `.csproj` que referenciam `Microsoft.NET.Test.Sdk` e quais parecem de integração (nome, `Testcontainers`, string de conexão no `appsettings` de teste).

**Pergunte:** estes projetos rodam numa máquina comum, sem nada além do SDK? Algum precisa de banco, fila ou serviço externo?

**Sugestão:** rodar só os de unidade.

**No arquivo:**

```yaml
dotnet:
  solution: Loja.sln
  test_projects:
    - tests/Loja.Testes            # pasta ou .csproj, relativo à pasta do .depsnitch.yml
```

Sem `test_projects`, roda **todo** projeto de teste do repositório. Com a lista, o projeto de teste que existe e **não** está nela deixa o `G1` como NÃO EXECUTADO ("Projeto de teste fora do perfil"): é de propósito, para teste novo não ficar sem rodar sem ninguém saber. Se o dono quer deixar um de fora de vez, registre no resumo final que isso vai acontecer, e sugira separar os de integração numa solution ou pasta própria.

---

## 5. Front

**Por que:** a etapa `sast` lê TypeScript e JavaScript (React, Angular, Node/Express) com o Opengrep e as regras do depsnitch: XSS, injeção, caminho de arquivo de fora, chave no código. Ela não liga sozinha.

**A IA já sabe:** se há `package.json` e arquivos `.ts`, `.tsx`, `.js`, e em que pasta.

**Pergunte:** o front em `<pasta>` deve ser analisado?

**Sugestão:** sim, apontando a pasta do código-fonte (`web/src`), não a raiz (que tem `node_modules` e build).

**No arquivo:** a lista `etapas` inteira, com `sast`, e o bloco `sast`:

```yaml
etapas: [segredos, dependencias, dependencias-dotnet, sast, sast-dotnet, testes, sbom, estrutura]
sast:
  caminho: web/src
```

Não ponha `p/typescript`, `p/react` nem regra de C# em `sast.regras`: os primeiros são do registro do semgrep (ficam sem uso), e regra de C# faz a etapa falhar (o C# é da etapa `sast-dotnet`).

---

## 6. Mostrar ou barrar

**Por que:** é a decisão mais importante. Em modo `relatorio`, o depsnitch mostra tudo e o veredito é sempre "pode mergear". Em modo `portao`, os gates ligados reprovam o merge.

**A IA já sabe:** nada. É política do time.

**Pergunte:** por enquanto o depsnitch só mostra, ou já barra o merge? Se barra, com quais gates?

| resposta | quando faz sentido |
|---|---|
| só mostrar | o time nunca rodou o depsnitch e quer ver o tamanho da dívida antes de assumir compromisso |
| `G1` e `G2` | o padrão para começar a barrar: build quebrado, teste vermelho e segredo novo |
| `G1`, `G2` e `G3` | depois que as camadas foram conferidas numa corrida |

**Sugestão:** `G1` e `G2`. O `G3` depois da primeira corrida.

**No arquivo:**

```yaml
politica:
  modo: portao          # ou "relatorio"
  regras: [G1, G2]
```

Sem o bloco, vale o modo relatório. `modo: portao` sem nenhuma regra é recusado.

---

## 7. Camadas

**Por que:** o depsnitch sabe quem usa quem no binário, mas não sabe **o que o time chama de camada**. Declarando, o relatório mostra quantas ligações há de uma camada para outra, e as regras da pergunta 8 passam a valer.

**A IA já sabe:** os nomes dos assemblies (o nome do `.csproj` sem extensão) e os namespaces. Pelos nomes, ela propõe (`*.Domain`, `*.Dominio` → `dominio`; `*.Application`, `*.Aplicacao` → `aplicacao`; `*.Infra*`, `*.Infrastructure`, `*.Data`, `*.Dados` → `infra`; `*.Api`, `*.Web` → `api`).

**Pergunte:** estas camadas estão certas? Falta alguma?

**Sugestão:** a proposta pelos nomes. Projeto que não cabe em nenhuma fica sem camada (é contado no relatório, não é erro).

**No arquivo:** por assembly quando há um projeto por camada; por namespace quando é um projeto só com pastas:

```yaml
arquitetura:
  camadas:
    dominio:
      assemblies: [Loja.Dominio]
    api:
      namespaces: ["Loja.Api.*"]       # ".*" no fim pega o namespace e os de baixo; sempre entre aspas
```

O mesmo assembly em duas camadas é recusado. Camada que não pega nenhum tipo faz a etapa `estrutura` falhar na corrida (quase sempre é nome digitado errado). Projeto de teste não entra em camada.

---

## 8. Dependências proibidas

**Por que:** é onde o time escreve o combinado ("o domínio não conhece o banco"). O depsnitch aponta cada ligação que quebra a regra, com o tipo e o arquivo; com o `G3`, reprova a que a branch **cria**.

**A IA já sabe:** as camadas aceitas na pergunta 7.

**Pergunte:** que dependência entre camadas o time proíbe?

**Sugestão:** comece com uma ou duas regras claras. A mais comum: o domínio não usa nenhuma outra camada. A segunda: a aplicação não usa a infraestrutura.

**No arquivo:**

```yaml
arquitetura:
  proibido:
    - de: dominio
      para: [aplicacao, infra, api]
    - de: aplicacao
      para: infra
```

Lê-se "`de` não pode usar `para`". A regra tem sentido: proibir `aplicacao` → `infra` não proíbe `infra` → `aplicacao`. Os nomes têm de ser camadas declaradas.

---

## 9. Exceções

**Por que:** às vezes um tipo **precisa** quebrar a regra, e isso é o desenho. O caso clássico é o ponto de montagem da injeção de dependência (`Program`, `Startup`), que conhece a infraestrutura para registrá-la.

**A IA já sabe:** quais tipos registram serviços (`AddScoped`, `AddDbContext`, `services.Add...`) e em que camada estão.

**Pergunte:** este tipo pode quebrar a regra? Por quê? (O motivo é dele, com as palavras dele.)

**Sugestão:** nenhuma exceção, a não ser o ponto de montagem confirmado pelo dono.

**No arquivo:**

```yaml
    - de: api
      para: infra
      exceto:
        - tipo: Loja.Api.Program                         # nome completo do tipo que USA, sem "*"
          motivo: ponto de montagem da injeção de dependência
```

`motivo` é obrigatório. Sem motivo, sem exceção.

---

## 10. Cobertura de teste

**Por que:** mostra quanto do código os testes exercitam e onde não há teste. Roda os testes uma segunda vez, então a corrida demora mais. Não é gate.

**A IA já sabe:** se o `coverlet.console` está instalado (`depsnitch doutor` mostra).

**Pergunte:** quer medir cobertura?

**Sugestão:** não, na primeira configuração.

**No arquivo:** `cobertura` na lista `etapas` (ela sempre roda por último). Precisa do `coverlet.console` na máquina: `dotnet tool install --global coverlet.console`.

---

## 11. Tempo dos testes

**Por que:** cada projeto de teste tem até 3.600 s. Teste que trava segura a corrida por uma hora.

**A IA já sabe:** nada, a não ser que o projeto tenha CI com tempos.

**Pergunte:** algum teste demora mais de uma hora? Algum costuma travar?

**Sugestão:** não mexer.

**No arquivo:**

```yaml
timeouts:
  testes: 1800        # segundos, por projeto de teste
```

Chaves aceitas: `segredos`, `dependencias`, `sast` (vale para `sast` e `sast-dotnet`), `testes` (vale também para `cobertura`).

---

## Perguntas que NÃO viram chave no arquivo

| pergunta | por que fica fora | o que fazer |
|---|---|---|
| O build precisa de alguma variável de ambiente (feed NuGet privado, chave de licença)? | o `.depsnitch.yml` recusa a chave `ambiente`: o produto não escolhe quais variáveis de quem roda ele lê | quem roda libera: `depsnitch executar --permitir-ambiente NOME`. Anote no resumo |
| Os segredos achados ainda valem? Quem rotaciona, qual o card, até quando? | é decisão de segurança, depois da primeira corrida | `.gitleaksignore`, com baseline (`SKILL.md`, fase 5) |
| Quer guardar a tendência das notas a cada corrida? | é uma opção de quem roda | `depsnitch executar --historico` grava `depsnitch-historico.json` no repositório; o commit é do dono |
| Quer trocar os limiares de complexidade, tamanho ou parâmetros? | os de partida são os do NDepend; trocar é decisão de time, com motivo | só com pedido explícito: `arquitetura.limiares` (`referencia-do-arquivo.md`) |
