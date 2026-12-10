# Monorepo: um `.depsnitch.yml` por módulo

Para quem tem, num repositório só, vários produtos lado a lado: cada um na sua pasta, com a sua solution.

## O que é

Num monorepo, o depsnitch roda **uma vez por módulo**. Módulo é a pasta que tem um `.depsnitch.yml`. Cada corrida olha só o que está dentro da pasta do módulo e dá o veredito dele.

```text
loja/
  pedidos/
    .depsnitch.yml              <- módulo "pedidos"
    Loja.Pedidos.slnx
    src/  tests/
  estoque/
    .depsnitch.yml              <- módulo "estoque"
    Loja.Estoque.slnx
    src/  tests/
  docs/                     <- sem .depsnitch.yml: não é módulo
```

**Por que por módulo, e não uma corrida para tudo.**

- **As regras são de cada módulo.** As camadas de `pedidos` não são as de `estoque`; cada um declara as suas no próprio arquivo.
- **O veredito fica com quem mexeu.** Um merge que só toca `estoque` não é barrado por um teste vermelho de `pedidos`.
- **A esteira roda só o que mudou**, em vez do repositório inteiro a cada merge.

Num repositório de um produto só, com o `.depsnitch.yml` na raiz, nada disso muda.

## Passo a passo

1. **Crie o `.depsnitch.yml` na pasta do módulo.** Os caminhos são relativos a essa pasta:

   ```yaml
   # pedidos/.depsnitch.yml
   dotnet:
     solution: Loja.Pedidos.slnx      # e não pedidos/Loja.Pedidos.slnx
   politica:
     modo: portao
     regras: [G1, G2]
   ```

2. **Commite.** O depsnitch analisa o que está commitado: um `.depsnitch.yml` que só existe na sua pasta de trabalho ainda não vale.

3. **Rode de dentro da pasta do módulo:**

   ```text
   cd pedidos
   python -m depsnitch executar
   ```

   Ou de qualquer lugar, apontando a pasta: `python -m depsnitch executar --repo C:\src\loja\pedidos`.

4. **Confira no terminal** a linha que diz qual módulo valeu:

   ```text
   [depsnitch] modulo pedidos: vale o .depsnitch.yml dessa pasta; a corrida olha so o que esta dentro dela.
   ```

   O relatório sai com o nome `loja-pedidos-<data>-<hora>`.

Repita para cada módulo. Para conferir antes de rodar: `python -m depsnitch doutor`, de dentro da pasta.

## Qual `.depsnitch.yml` vale

O **mais perto** de onde você chamou o depsnitch, subindo pasta por pasta até a raiz do repositório.

| você chama de | vale |
|---|---|
| `loja/pedidos` | `pedidos/.depsnitch.yml` |
| `loja/pedidos/src/Loja.Pedidos` | `pedidos/.depsnitch.yml` (sobe até achar) |
| `loja/docs` | o da raiz, se existir |
| `loja` | o da raiz. Se não existir, o depsnitch lista os módulos e pede para escolher um |

## O que a corrida de um módulo olha

| etapa | na corrida do módulo |
|---|---|
| `dependencias-dotnet`, `sast-dotnet`, `sbom`, `estrutura` | a solution do módulo |
| `testes` | o build da solution e **os projetos de teste que estão dentro da pasta do módulo**, ou os que `dotnet.test_projects` lista, mesmo fora dela (ver a pergunta "Os testes do módulo ficam em outra pasta") |
| `dependencias` | os arquivos de dependência de dentro da pasta |
| `sast` | a pasta de `sast.caminho`, relativa ao módulo |
| `segredos` | o histórico é do repositório inteiro, mas só ficam os segredos em arquivo de dentro da pasta. Os outros são contados na observação da etapa |
| histórico da tendência | `depsnitch-historico.json` fica na pasta do módulo |

**Segredo em outra pasta não some.** A observação diz, por exemplo: "2 segredo(s) em outras pastas do repositório não entram na corrida do módulo pedidos". Ele aparece na corrida do módulo onde está; se está fora de todo módulo (uma pasta `.github`, por exemplo), só uma corrida na raiz o mostra.

O `.gitleaksignore` continua sendo um só, na raiz do repositório: é onde o gitleaks o procura.

## Um `.depsnitch.yml` na raiz, só para segredos

A corrida de um módulo só mostra os segredos da pasta dele. O que está fora de todo módulo (`.github`, `docs`, os arquivos da raiz) precisa de uma corrida na raiz. Para isso, um `.depsnitch.yml` na raiz com uma etapa só:

```yaml
# .depsnitch.yml, na raiz do repositório
etapas: [segredos]
```

Sem etapa de .NET na lista, o arquivo não precisa declarar `dotnet.solution`. Rode da raiz: `python -m depsnitch executar`.

## O que não existe (ainda)

- **Um comando que roda todos os módulos de uma vez.** Rode um por um, ou deixe a esteira rodar os que o merge tocou.
- **Um relatório que junta os módulos.** Cada corrida tem o seu.
- **Regra entre módulos** ("`pedidos` não pode usar `estoque`"). As regras de camada valem dentro da solution de um módulo.

## Perguntas comuns

**Rodei na raiz e deu "não existe `.depsnitch.yml`".** A raiz não tem o arquivo e os módulos têm. A mensagem lista os módulos: entre na pasta de um deles.

**Posso ter `.depsnitch.yml` na raiz e nos módulos?** Pode. De dentro do módulo vale o dele; de qualquer outro lugar, o da raiz. O da raiz olha o repositório inteiro, inclusive os testes de todos os módulos.

**Um projeto de teste do módulo não está na solution. Ele roda?** Roda: vale a pasta, não a solution. Se não quiser, liste os que valem em `dotnet.test_projects`.

**Os módulos usam versões diferentes do executor de testes.** Funciona: o depsnitch vê o `global.json` de cada um. Ver [`junit.md`](junit.md), "O executor novo de testes do .NET".

**Criei o `.depsnitch.yml` do módulo e o depsnitch não achou.** Faltou commitar.

**A corrida disse "Módulo X sem nenhum projeto de teste na pasta dele", e o módulo tem testes.** Os testes dele ficam em outra pasta do repositório (uma pasta `tests` na raiz, por exemplo). Sem `dotnet.test_projects`, a corrida do módulo só procura teste na pasta dele. Veja a pergunta abaixo.

**Os testes do módulo ficam em outra pasta. Como entram na nota dele?** Liste-os em `dotnet.test_projects`, com o caminho a partir da pasta do módulo:

```yaml
# pedidos/.depsnitch.yml
dotnet:
  solution: Loja.Pedidos.slnx
  test_projects:
    - tests/Loja.Pedidos.Testes                       # dentro da pasta do módulo
    - ../tests/integracao/Loja.Pedidos.Integracao     # numa pasta comum do repositório
```

A corrida de `pedidos` passa a rodar os dois, e a nota de Testes conta os dois. O caminho tem de ficar dentro do repositório: `../../` que sai dele, ou caminho absoluto, faz o depsnitch parar com código 3. O projeto de fora continua rodando também na corrida do módulo em que ele está, se a pasta dele tiver um `.depsnitch.yml`. Valor de segredo e arquivo de dependência continuam sendo só os da pasta do módulo.
