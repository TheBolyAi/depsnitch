# depsnitch

O depsnitch é o dedo-duro das dependências (`dep` de dependência, `snitch` de quem entrega). Ele analisa um repositório .NET na sua máquina, antes do merge, e conta o que o código deve, de quem depende e onde está o problema, independente da opinião de quem escreveu.

É uma alternativa aberta para quem quer ver dependências, ciclos, camadas e dívida técnica de um produto .NET sem pagar por uma ferramenta comercial. De quebra, confere segredos, pacotes vulneráveis, testes e gera o inventário de componentes.

**O que você recebe:** um relatório HTML de um arquivo só, que abre sem internet, e uma pasta com tudo o que a corrida leu, em JSON.

---

## O que ele confere

| Etapa | O que procura | Com o quê |
|---|---|---|
| `segredos` | senha, token ou chave no histórico do git | gitleaks |
| `dependencias-dotnet` | pacote NuGet com aviso de vulnerabilidade, e a versão que corrige | `dotnet list package` e a base OSV |
| `dependencias` | o mesmo, para arquivos de dependência do front | osv-scanner |
| `sast-dotnet` | problema de segurança e de qualidade no C# | analisadores do .NET SDK |
| `testes` | build quebrado e teste falhando | `dotnet build` e `dotnet test` |
| `sbom` | inventário de componentes e licenças | CycloneDX |
| `estrutura` | quem depende de quem, ciclos, camadas, dívida técnica, e o que a branch piorou | extrator próprio, sobre o binário compilado |
| `cobertura` (opcional) | quanto do código os testes executam, e onde não há teste nenhum | coverlet |
| `sast` (opcional) | problema de segurança no TypeScript e no JavaScript ([`docs/sast.md`](docs/sast.md)) | Opengrep, com regras do depsnitch |

Só .NET 6 ou mais novo.

---

## Começar

### 1. Diga ao depsnitch o que analisar

Na raiz do repositório do produto, crie o arquivo `.depsnitch.yml` e faça commit dele:

```yaml
dotnet:
  solution: Loja.sln
```

Só isso já roda as sete etapas de .NET, em modo relatório (mostra tudo, não barra nada). Para barrar o merge, veja "Gates" abaixo. Todas as opções estão em [`docs/referencia.md`](docs/referencia.md).

### 2. Rode

**Pela imagem** (só precisa de Docker ou Podman). O passo a passo está em [`docs/imagem.md`](docs/imagem.md):

```text
docker run --rm -v "${PWD}:/repo:ro" -v "${HOME}/depsnitch-relatorios:/saida" depsnitch:local executar
```

**Direto na máquina** (precisa de Python 3.11+, do SDK do .NET e de Docker para as ferramentas de fora). O passo a passo está em [`docs/guia-rapido.md`](docs/guia-rapido.md):

```text
pipx install git+https://github.com/TheBolyAi/depsnitch.git    # instala o comando depsnitch (docs/download.md)
depsnitch doutor      # confere se a máquina está pronta e diz o que falta
depsnitch executar    # de dentro do repositório do produto
```

**Pela janela** (em construção; por enquanto com o mesmo que o jeito direto pede): o app de desktop escolhe a pasta, roda a análise e mostra o relatório. Ver [`docs/app.md`](docs/app.md).

O depsnitch analisa **o que está commitado**. Ele copia o commit para uma pasta limpa e trabalha na cópia: alteração não commitada fica de fora, e nada é alterado no seu repositório.

### 3. Abra o relatório

O terminal diz onde ele ficou. No topo estão o veredito e os gates; depois, uma nota de A a E por assunto (segurança, dependências, testes, arquitetura) e uma aba para cada um.

O que cada aba mostra, com fotos de uma corrida real: [`docs/relatorio.md`](docs/relatorio.md).

![Visão geral do relatório](docs/img/relatorio/relatorio-visao-geral.png)

---

## Gates: quando ele barra o merge

Sem configuração, o depsnitch só mostra. Para ele decidir, ligue os gates no `.depsnitch.yml`:

```yaml
politica:
  modo: portao
  regras: [G1, G2, G3]
```

| Gate | Reprova quando |
|---|---|
| **G1** · build e testes | o build quebra ou algum teste falha |
| **G2** · segredos | há segredo fora da lista de aceitos (`.gitleaksignore`), ou a lista venceu |
| **G3** · arquitetura | a branch criou dependência proibida, pôs um namespace em ciclo ou passou de um limiar |

O G3 só olha o que **a branch piorou** em relação ao ponto de onde ela saiu. O que já estava lá não reprova ninguém.

| Código de saída | Quer dizer |
|---|---|
| 0 | aprovado, e tudo foi lido |
| 1 | algum gate reprovou |
| 2 | aprovado, mas alguma etapa que não é de gate não terminou |
| 3 | erro do depsnitch (configuração inválida, cópia que falhou) |
| 4 | algum gate não pôde ser avaliado |

Script que não conhece um código deve tratá-lo como falha.

---

## As três regras da casa

1. **Gate que não rodou nunca passa.** Ferramenta indisponível, tempo esgotado ou resposta ilegível entram no relatório como "não executado", com o motivo. Toda etapa tem de provar o que leu; "zero achados" sem prova de leitura é falha.
2. **O relatório diz o que não foi olhado**, antes dos números.
3. **Nada pessoal sai.** Valor de segredo, autor de commit, nome de usuário, nome de máquina e caminho local não vão para o relatório nem para os arquivos da corrida.

O porquê de cada escolha, com as medições, está em [`docs/por-que.md`](docs/por-que.md). Por que não o SonarQube nem o Snyk: [`docs/decisoes/0001-sem-sonarqube-e-snyk.md`](docs/decisoes/0001-sem-sonarqube-e-snyk.md).

---

## O que ele não faz

- Não analisa outra linguagem de back-end além de C#.
- Não roda teste de front, nem barra por cobertura mínima (a cobertura é medida, mas é só leitura).
- Não faz teste dinâmico (DAST): o alvo dele é a aplicação no ar, não o repositório.
- Não olha infraestrutura como código, nem imagem de contêiner.
- Não corrige nada sozinho. Quando há correção conhecida (a versão de um pacote), ele mostra o comando.

---

## Documentação

**Para contribuir:** [`CONTRIBUTING.md`](CONTRIBUTING.md), do clone ao pull request.

**Para usar**

- [`docs/download.md`](docs/download.md): baixar o app de desktop, a linha de comando ou a imagem.
- [`docs/guia-rapido.md`](docs/guia-rapido.md): instalar, rodar e ler o relatório.
- [`docs/relatorio.md`](docs/relatorio.md): o relatório aba por aba, com fotos.
- [`docs/imagem.md`](docs/imagem.md): rodar pela imagem de contêiner.
- [`docs/app.md`](docs/app.md): o app de desktop, para Windows e Linux.
- [`docs/sast.md`](docs/sast.md): a análise do front e as regras do depsnitch.
- [`docs/doutor.md`](docs/doutor.md): conferir se a máquina está pronta.
- [`docs/atualizar.md`](docs/atualizar.md): guardar a base de avisos na máquina, para conferir pacotes sem rede.
- [`docs/monorepo.md`](docs/monorepo.md): repositório com vários produtos.
- [`docs/referencia.md`](docs/referencia.md): todas as opções, etapas, gates, códigos de saída e a lista de segredos aceitos.

**Para ler o relatório**

- [`docs/painel.md`](docs/painel.md): a nota de A a E de cada assunto.
- [`docs/arquitetura.md`](docs/arquitetura.md): dependências, ciclos, dívida técnica e como trocar os limiares.
- [`docs/camadas.md`](docs/camadas.md): declarar as camadas do produto e as dependências proibidas.
- [`docs/codigo.md`](docs/codigo.md): a aba Código, com segurança separada de estilo.
- [`docs/cobertura.md`](docs/cobertura.md): a cobertura de teste: como ligar e como ler.
- [`docs/pacote-vulneravel.md`](docs/pacote-vulneravel.md): ler um achado de pacote e corrigir com o comando do relatório.
- [`docs/sbom.md`](docs/sbom.md): o inventário de componentes e licenças.
- [`docs/dotnet-sem-suporte.md`](docs/dotnet-sem-suporte.md): o aviso de projeto em versão do .NET sem suporte.
- [`docs/alcance.md`](docs/alcance.md): quanto cada etapa leu, e o que fazer quando há lacuna.

**Para agentes de IA**

- [`skills/README.md`](skills/README.md): o que baixar e como instalar as skills.
- [`skills/configurar-depsnitch/`](skills/configurar-depsnitch/SKILL.md): criar o `.depsnitch.yml` de um projeto, em conversa com o dono dele.
- [`skills/merge-review/`](skills/merge-review/SKILL.md): revisar um merge antes de integrar, medindo com o depsnitch.

**Para integrar**

- [`docs/envelope.md`](docs/envelope.md): o `envelope.json` de toda corrida.
- [`docs/junit.md`](docs/junit.md): o `junit.xml`, para a esteira mostrar os testes.

**Para entender o depsnitch por dentro**

- [`docs/c4/`](docs/c4/README.md): a arquitetura dele, do contexto ao código, em 21 diagramas.
- [`docs/por-que.md`](docs/por-que.md): as decisões que explicam o jeito dele.
- [`docs/v1/`](docs/v1/README.md): o plano da primeira versão e o que falta.
- [`testes/LEIAME.md`](testes/LEIAME.md): como rodar os testes do próprio depsnitch.

---

## Licença

MIT. O texto está em [`LICENSE`](LICENSE). Pode usar, copiar, alterar e distribuir, inclusive em produto comercial; só mantenha o aviso de copyright.

As ferramentas que o depsnitch chama (gitleaks, osv-scanner, Opengrep, CycloneDX, SDK do .NET) têm cada uma a sua licença. As regras de SAST em `depsnitch/regras_sast/` são do depsnitch, sob a mesma licença MIT.
