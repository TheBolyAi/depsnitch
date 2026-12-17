# O `.depsnitch.yml`, chave por chave

Fonte da verdade: `depsnitch/configuracao.py` e `depsnitch/gates.py`, no repositório do depsnitch. Esta página os resume para quem escreve o arquivo.

## Regras gerais

- **Onde fica:** na raiz do repositório, ou na pasta de cada módulo num monorepo. Vale o mais perto de onde o depsnitch é chamado, subindo pasta por pasta.
- **Caminhos** dentro dele são relativos à pasta onde ele está.
- **Precisa estar commitado.** A corrida lê o arquivo do commit analisado. O `depsnitch doutor` lê do disco, para validar antes do commit.
- **Arquivo errado para a corrida antes de começar**, com código de saída 3 e a mensagem do que corrigir.
- **Chave desconhecida é recusada**, no primeiro nível e dentro de `dotnet`, `sast`, `politica`, `timeouts` e `arquitetura`. A mensagem sugere o nome parecido: `chaves desconhecidas no .depsnitch.yml: politca (quis dizer politica?)`.

## As chaves de primeiro nível

| chave | obrigatória | para que serve |
|---|---|---|
| `nome` | não | rótulo da corrida e nome do relatório |
| `etapas` | não | o que roda. Sem ela, as sete de partida |
| `dotnet` | quando alguma etapa de .NET roda | a solution e os projetos de teste |
| `sast` | não | a pasta do front para a etapa `sast` |
| `politica` | não | mostrar ou barrar, e com quais gates |
| `arquitetura` | não | camadas, dependências proibidas, limiares e números da dívida |
| `timeouts` | não | tempo máximo de algumas etapas, em segundos |

**Proibida:** `ambiente`. O arquivo é recusado (`a chave ambiente nao vale no .depsnitch.yml`). Variável para o build é liberada por quem roda: `--permitir-ambiente NOME`.

---

## `nome`

Texto de 1 a 80 caracteres: letras, números, espaço, ponto, hífen e sublinhado. Não pode ser só pontos e espaços (vira nome de pasta).

```yaml
nome: Loja
```

Erro: `nome so pode ter letras, numeros, espaco, ponto, hifen e sublinhado (ate 80 caracteres)`.

---

## `etapas`

Lista com ao menos uma etapa. Sem a chave, rodam as **sete de partida**.

| etapa | o que faz | de partida | precisa |
|---|---|---|---|
| `segredos` | gitleaks no histórico inteiro do git | sim | Docker (fora da imagem) |
| `dependencias` | osv-scanner nos arquivos de lock (`package-lock.json`, `packages.lock.json`...) | sim | Docker (fora da imagem) |
| `dependencias-dotnet` | `dotnet list package --vulnerable` na solution | sim | SDK, `dotnet.solution` |
| `sast` | Opengrep com as regras do depsnitch no TypeScript e no JavaScript | **não** | bloco `sast` |
| `sast-dotnet` | analisadores do .NET (Roslyn) no C# da solution | sim | SDK, `dotnet.solution` |
| `testes` | build e `dotnet test` de cada projeto de teste | sim | SDK, runtime do framework, `dotnet.solution` |
| `sbom` | inventário de pacotes e licenças (CycloneDX) | sim | `dotnet tool install --global CycloneDX`, `dotnet.solution` |
| `estrutura` | arquitetura: dependências, ciclos, camadas, métricas, dívida | sim | SDK, `dotnet.solution` |
| `cobertura` | cobertura de linhas e desvios pelos testes; roda os testes de novo, sempre por último | **não** | `dotnet tool install --global coverlet.console`, `dotnet.solution` |

Para ligar `sast` ou `cobertura`, escreva a lista **inteira**, com as de partida que devem continuar rodando.

```yaml
etapas: [segredos, dependencias, dependencias-dotnet, sast, sast-dotnet, testes, sbom, estrutura]
```

Erros:
- `etapas, quando existe, tem de ser uma lista com ao menos uma etapa`
- `etapas desconhecidas: <nomes> (aceitas: ...)`

---

## `dotnet`

| chave | tipo | o que é |
|---|---|---|
| `solution` | texto | `.sln`, `.slnx` ou `.csproj`, relativo à pasta do arquivo. Obrigatória quando roda alguma de `dependencias-dotnet`, `sast-dotnet`, `testes`, `sbom`, `estrutura` (ou quando `etapas` não existe). A `cobertura` também usa, porque roda junto com `testes` |
| `test_projects` | lista | pastas ou `.csproj` dos projetos de teste. Sem a chave, roda todo projeto de teste da pasta. Com ela, projeto de teste que existe e não está na lista deixa o `G1` NÃO EXECUTADO. No monorepo, pode apontar para fora da pasta do módulo (`../tests/X`), desde que dentro do repositório |

```yaml
dotnet:
  solution: Loja.sln
  test_projects:
    - tests/Loja.Testes
```

Erros:
- `falta dotnet.solution (o caminho da solution, a partir da raiz do repositorio); quem precisa dela: ...`
- `dotnet tem de ser um mapa de chaves (dotnet.solution, dotnet.test_projects)`
- `dotnet.test_projects, quando existe, tem de ser uma lista`
- no `doutor`: `Solution: <caminho> não existe no repositório`

---

## `sast`

Só para a etapa `sast` (front). Guia: `docs/sast.md` do depsnitch.

| chave | tipo | padrão | o que é |
|---|---|---|---|
| `caminho` | texto | `.` | a pasta do código do front, relativa à pasta do arquivo |
| `regras` | lista | nenhuma | arquivos ou pastas de regra **a mais**, no formato do Opengrep, **dentro** do repositório. As regras do depsnitch entram sempre |

```yaml
sast:
  caminho: web/src
```

Na corrida (não no `doutor`):
- regra com `csharp` no nome: a etapa **falha** sem rodar (o C# é da `sast-dotnet`);
- `p/typescript`, `p/react` e outros nomes do registro do semgrep: a etapa roda e avisa que eles ficaram sem uso;
- caminho de regra fora do repositório ou que não existe: a etapa **falha**;
- pasta sem TypeScript nem JavaScript: a etapa sai **pulada**.

---

## `politica`

| chave | valores | padrão |
|---|---|---|
| `modo` | `relatorio` (mostra, não barra) ou `portao` (os gates barram) | `relatorio` |
| `regras` | lista com `G1`, `G2`, `G3`, `G4` | nenhuma |
| `g4` | mapa com `severidade_minima`: `critica`, `alta`, `media`, `baixa` ou `nota` | `severidade_minima: alta` |

```yaml
politica:
  modo: portao
  regras: [G1, G2]
```

| gate | reprova quando | fica NÃO EXECUTADO quando |
|---|---|---|
| `G1` | erro de C# no build, ou teste vermelho (pelo TRX) | etapa `testes` não rodou; sem `dotnet.solution`; timeout; build que falha sem erro de C# (restore sem rede); projeto de teste fora de `test_projects`; nenhum projeto de teste |
| `G2` | segredo fora do `.gitleaksignore`, ou baseline vencida | etapa `segredos` não rodou; Docker fechado; bloco de baseline mal formado |
| `G3` | a branch cria dependência proibida, põe namespace em ciclo, ou faz método ou tipo passar de limiar | etapa `estrutura` não rodou ou falhou; sem linha de base (rodando na própria branch principal, base que não compila) |
| `G4` | a branch traz achado novo (segredo, pacote, código, teste, arquitetura) de severidade `g4.severidade_minima` ou pior, em relação ao envelope da principal | a corrida não recebeu `--comparar-com` (o envelope da última corrida da principal, que a esteira passa); o envelope é de outro projeto; uma etapa que rodou aqui não rodou ok na principal |

Código de saída: 0 pode mergear; 1 reprovado; 2 pode mergear com avisos que não rodaram; 3 erro de configuração ou do depsnitch; 4 algum gate não executado. **Gate que não rodou nunca passa.**

Erros:
- `politica tem de ser um mapa com modo e regras`
- `politica.modo desconhecido: '<x>' (aceitos: ...)`
- `politica.regras desconhecidas: [...] (aceitas: G1, G2, G3, G4)`
- `politica.g4 aceita so severidade_minima`
- `politica.g4.severidade_minima desconhecida: '<x>' (aceitas: critica, alta, media, baixa, nota)`
- `politica.modo = portao sem nenhuma regra`

---

## `arquitetura`

Só para a etapa `estrutura`. Chaves aceitas: `camadas`, `proibido`, `limiares`, `divida`. Qualquer outra é recusada. Guia: `docs/camadas.md` e `docs/arquitetura.md` do depsnitch.

### `arquitetura.camadas`

Mapa do nome da camada (livre) para `assemblies` e/ou `namespaces`, cada um uma lista de nomes.

| você escreve | entra na camada |
|---|---|
| `assemblies: [Loja.Dominio]` | todos os tipos do assembly, pelo nome exato. Sem `*` |
| `namespaces: ["Loja.Dominio"]` | só os tipos desse namespace |
| `namespaces: ["Loja.Dominio.*"]` | o namespace e todos os de baixo. O `.*` só vale no fim; ponha entre aspas |

```yaml
arquitetura:
  camadas:
    dominio:
      assemblies: [Loja.Dominio]
    api:
      namespaces: ["Loja.Api.*"]
```

Erros no arquivo: chave no singular (`assembly`), lista sem colchetes, camada sem nenhum nome, `*` em assembly, `*` fora do fim do namespace, o mesmo assembly em duas camadas.

Erros na corrida (a etapa `estrutura` falha): `camada(s) sem nenhum tipo: <nome>` (nome errado; a mensagem lista os assemblies do produto) e `N tipo(s) estao nas camadas 'a' e 'b' ao mesmo tempo` (padrões que se sobrepõem).

### `arquitetura.proibido`

Lista de regras: **`de` não pode usar `para`**. Cada um é o nome de uma camada declarada, ou uma lista de nomes.

| chave | obrigatória | o que é |
|---|---|---|
| `de` | sim | camada (ou lista) que não pode usar |
| `para` | sim | camada (ou lista) que não pode ser usada |
| `exceto` | não | lista de `{tipo, motivo}`: tipos da camada `de` que podem quebrar esta regra |

Em cada exceção, `tipo` é o nome completo do tipo **que usa**, sem `*`; `motivo` é obrigatório.

```yaml
  proibido:
    - de: dominio
      para: [aplicacao, infra, api]
    - de: api
      para: infra
      exceto:
        - tipo: Loja.Api.Program
          motivo: ponto de montagem da injeção de dependência
```

Erros: `de e para sao obrigatorios`; `camada nao declarada em arquitetura.camadas: <nome> (declaradas: ...)`; `<nome> aparece em de e em para`; `arquitetura.proibido tem de ser uma lista de regras` (faltou o `-`); exceção sem `tipo`, sem `motivo`, com `*`, ou repetida.

### `arquitetura.limiares`

Troca os limiares de partida, que são os do NDepend. Só com pedido do time. Cada valor é um número maior que zero.

| chave | padrão | mede |
|---|---|---|
| `complexidade_de_fonte` | 15 | desvios escritos no método |
| `complexidade_il` | 20 | desvios no binário |
| `linhas_logicas` | 20 | instruções do método |
| `parametros` | 5 | parâmetros do método |
| `aninhamento` | 4 | comandos de controle um dentro do outro |
| `variaveis` | 8 | variáveis locais do método |
| `profundidade_de_heranca` | 6 | passa quem tem 6 ou mais |
| `dependencias_do_tipo` | 50 | tipos de que um tipo depende |
| `lcom` | 0.8 | falta de coesão, de 0 a 1 |
| `lcom_hs` | 1.0 | falta de coesão (Henderson-Sellers), de 0 a 2 |
| `distancia` | 0.7 | distância do equilíbrio do pacote, de 0 a 1 |

Erros: `limiares desconhecidos em arquitetura.limiares: ...`; `tem de ser um numero maior que zero`; `vai de 0 a <teto>`.

### `arquitetura.divida`

Os números da conta da dívida técnica. Só com pedido do time.

| chave | padrão |
|---|---|
| `dias_por_mil_linhas` | 18 |
| `horas_por_dia` | 8 (no máximo 24) |
| `minutos_por_ligacao_proibida` | 30 |
| `minutos_por_tipo_com_dependencias_demais` | 60 |

---

## `timeouts`

Segundos. Chaves e padrões:

| chave | padrão | vale para |
|---|---|---|
| `segredos` | 1800 | `segredos` |
| `dependencias` | 1800 | `dependencias` |
| `sast` | 5400 | `sast` e `sast-dotnet` |
| `testes` | 3600 | cada projeto de teste; também a `cobertura`, se ela não tiver o dela |
| `estrutura` | 2700 | o build da etapa `estrutura` |
| `cobertura` | o de `testes` | cada projeto de teste medido pela `cobertura` |

Valor que não é número maior que zero é recusado. Os tempos de clone, restore, `dotnet list` e do build das outras etapas são fixos no depsnitch.

---

## O `.gitleaksignore` (fora do `.depsnitch.yml`)

Na raiz do repositório, commitado. Cada linha é um fingerprint `commit:arquivo:regra:linha` (copie do relatório, aba Segredos).

```text
# depsnitch:baseline card=AB#1234 valido-ate=2026-12-31
3e0b8424038ba4963372f35b70a2302142498f26:config/app.settings.json:gitlab-pat:3

# AB#1234 rotacionado em 2026-11-20
5f1c2a9e7d0b4c3a8e6f1d2b9c0a7e5f3d1b8c6a:config/outro.json:generic-api-key:7
```

- Bloco de baseline: `card=AB#<número>` e `valido-ate=AAAA-MM-DD` obrigatórios; vale até a primeira linha em branco. Vencido, reprova o `G2`. Mal formado, deixa o `G2` NÃO EXECUTADO.
- Comentário **na linha de cima**, nunca na mesma linha do fingerprint.
- O fingerprint inclui a linha do arquivo: se o segredo mudar de linha, a supressão deixa de casar.
- Num monorepo, o `.gitleaksignore` é um só, na raiz do repositório.

## Opções de quem roda (não vão no arquivo)

| opção | para que |
|---|---|
| `--permitir-ambiente NOME` | liberar uma variável de ambiente para o build e os testes do produto |
| `--so <etapa>` | rodar uma etapa só (por exemplo `--so estrutura` para conferir as camadas) |
| `--historico` | gravar o ponto da corrida em `depsnitch-historico.json`, para a tendência |
| `--saida <pasta>` | onde gravar o relatório |
| `--repo <pasta>` | analisar outra pasta sem entrar nela |
