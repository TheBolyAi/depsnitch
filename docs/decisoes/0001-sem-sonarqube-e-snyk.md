# Decisão 0001: não trocar o depsnitch pelo SonarQube nem pelo Snyk

- Data: 17/12/2026
- Estado: aceita
- Revisar quando: aparecer uma das condições de "Quando rever", no fim

## A pergunta

"Por que não usar o SonarQube ou o Snyk, que todo mundo conhece?"

## A resposta curta

O depsnitch já faz, de graça e dentro da nossa rede, o que esses dois fazem nos planos gratuitos, e também o que eles só fazem nos planos pagos:
- a análise do merge request, mostrando só o que a branch trouxe;
- a arquitetura, que nenhum dos dois cobre.

Trocar custaria dinheiro, ou mandaria o código para fora, e perderia a parte de arquitetura. Nada impede usar o SonarQube for IDE (o antigo SonarLint), que é grátis, no editor de quem quiser. Ele não conflita.

## O que levou à decisão

1. **Custo zero.** O depsnitch nasceu para quem não pode pagar ferramenta comercial.
2. **O código não sai da empresa.** Tudo roda na máquina do dev ou no runner da esteira.
3. **O merge request precisa dizer o que a branch trouxe**, e não despejar milhares de achados antigos.
4. **A arquitetura é tão importante quanto a segurança:** camadas, dependências, ciclos e dívida técnica, como o NDepend mede.
5. **Um relatório só, e um código de saída só,** que a esteira entende.

## As opções

### SonarQube

- **Community Build** (grátis, instalado no nosso servidor):
  - analisa só a branch principal;
  - a análise de branch e de pull request, e o bloqueio do merge pelo quality gate no PR, só existem a partir da edição Developer ("Adds branch/PR analysis, more languages, and stronger security on top of SonarQube Community Build");
  - a detecção de injeção (o rastreio do dado do usuário até a consulta) aparece na lista a partir da Developer.
- **Developer e acima:** pagas, cobradas por instância e por ano, pela quantidade de linhas de código ("All editions are licensed per instance per year based on Lines of Code"). O preço é por consulta.
- **SonarQube Cloud:** grátis até 50 mil linhas em projeto privado; o pago começa em US$ 34 por mês para até 100 mil linhas. O código é analisado na nuvem deles.
- **O que ele tem de bom:**
  - um conjunto grande de regras de C#;
  - o painel com o histórico de todos os projetos num servidor só;
  - a integração no editor.
- **O que ele não faz:** camadas declaradas, mapa de dependência, ciclos entre namespaces e a régua de dívida do NDepend.

### Snyk

- **É um serviço na nuvem.** O plano grátis tem limite mensal de testes: 200 de pacotes, 100 de código, 100 de contêiner e 300 de infraestrutura como código.
- **O plano Team começa em US$ 25 por mês**, para times de até 10 desenvolvedores; acima disso, o Enterprise, por contrato.
- **O que ele tem de bom:**
  - a base de vulnerabilidades com curadoria;
  - a análise de imagem de contêiner e de infraestrutura como código;
  - o pull request de correção automático.
- **O que ele não faz:** arquitetura, nem build e testes. O inventário de licenças existe, mas nos planos pagos.

### Continuar com o depsnitch (escolhida)

O que ele usa, todas ferramentas abertas, na versão fixa e conferidas por SHA-256 na imagem:

| o que confere | com o quê | licença |
|---|---|---|
| segredo no histórico do git | gitleaks 8.30.1 | MIT |
| pacote vulnerável do front (`package-lock.json` e outros) | osv-scanner 1.9.1, com a base pública do OSV | Apache 2.0 |
| pacote vulnerável do .NET, e a versão que corrige | `dotnet list package --vulnerable`, completado pela base do OSV | do .NET SDK |
| segurança e qualidade do C# | os analisadores do próprio compilador (Roslyn), com todas as regras ligadas | do .NET SDK (MIT) |
| segurança do TypeScript e do JavaScript (React, Angular, Node, Vue, Svelte) | Opengrep 2.1.0, com 31 regras próprias do depsnitch | LGPL 2.1 (o Opengrep); MIT (as regras) |
| build e testes, com `junit.xml` | `dotnet build` e `dotnet test` | do .NET SDK |
| inventário de componentes e licenças (SBOM) | CycloneDX para .NET | Apache 2.0 |
| arquitetura: camadas, dependências, ciclos, métricas, dívida, mapa navegável | extrator próprio, que lê o binário (Mono.Cecil) e conta a complexidade no fonte (Roslyn) | MIT |
| cobertura de testes (opcional) | coverlet | MIT |

Como ele é usado:
- **Na máquina do dev**, antes de abrir o merge request: pela linha de comando, pela imagem de contêiner ou pelo app de desktop.
- **Na esteira de CI:**
  - na branch principal, o relatório de todo o código;
  - no merge request, com `--comparar-com`, só o que a branch trouxe, e o gate G4 barra o achado novo grave (ver [`referencia.md`](../referencia.md), "G4").
- **Gates:**
  - G1, build e testes;
  - G2, segredo;
  - G3, a arquitetura não piorou;
  - G4, nenhum achado novo grave.
  
  Cada projeto liga os gates que quiser no `.depsnitch.yml`.
- **Saída:**
  - um relatório HTML de um arquivo só, que abre sem internet;
  - o `envelope.json` (SARIF 2.1.0), que a esteira lê e converte para o relatório de qualidade do merge request;
  - o `junit.xml`.

## O que a decisão custa

Com o depsnitch, ficamos sem:
- **análise de imagem de contêiner e de infraestrutura como código**: o depsnitch não olha `Dockerfile` construído nem Terraform;
- **painel central com o histórico de todos os projetos**: cada corrida tem o seu relatório, e a tendência é por projeto;
- **análise no editor enquanto se digita**: o SonarQube for IDE cobre isso de graça, sem servidor;
- **pull request automático de correção de pacote**: o depsnitch diz a versão que corrige e o comando, mas não abre o PR;
- **um fornecedor para cobrar**: quem mantém é o time.

## Quando rever

- Se a empresa passar a exigir análise de imagem de contêiner ou de infraestrutura como código. Antes de pagar, avaliar uma ferramenta aberta, como o Trivy, numa etapa nova.
- Se surgir orçamento e a exigência de um painel central único para auditoria.
- Se um cliente ou norma pedir uma ferramenta comercial nomeada.

## Fontes (lidas em 17/12/2026)

- [Edições do SonarQube Server](https://docs.sonarsource.com/sonarqube-server/discovering/sonarqube-server-editions)
- [Preço do SonarQube Cloud](https://www.sonarsource.com/products/sonarqube/cloud/pricing/)
- [Planos do Snyk](https://snyk.io/plans/)
- O que o depsnitch mede e por quê: [`por-que.md`](../por-que.md) e [`referencia.md`](../referencia.md)
