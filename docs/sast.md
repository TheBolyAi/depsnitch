# A etapa `sast`: o código do front

**Para que serve.** A etapa `sast` lê o TypeScript e o JavaScript do repositório (React, Angular, Node/Express) e o HTML dos templates de Vue e Svelte e aponta o trecho que vira falha de segurança: injeção de SQL, XSS, execução de código, caminho de arquivo escolhido de fora, chave escrita no código. O C# não passa por aqui: ele é lido pela etapa `sast-dotnet`, com o compilador ([`por-que.md`](por-que.md)).

**Com o quê.** Com o [Opengrep](https://github.com/opengrep/opengrep) (licença LGPL) e as regras do próprio depsnitch, que ficam em `depsnitch/regras_sast/` (licença MIT, como o resto do repositório). Até 08/12/2026 a etapa usava o semgrep com os pacotes do registro dele (`p/typescript`), que têm licença própria e mudavam sem aviso de uma corrida para outra.

## O que muda para quem roda

- **Nada a instalar.** Fora da imagem, a primeira corrida da etapa baixa o Opengrep da página oficial de versões, confere o SHA-256 e guarda no cache da máquina. Para baixar antes: `python -m depsnitch atualizar`. Dentro da imagem do depsnitch ele já vem instalado.
- **Sem Docker.** O Opengrep roda direto na máquina.
- **O mesmo código dá o mesmo resultado.** As regras mudam só quando o depsnitch muda. O resultado não depende da pasta de onde se roda: o depsnitch passa ao Opengrep o caminho absoluto, porque com o relativo ele segue menos o dado de uma função para outra, e devolve no relatório os caminhos relativos ao repositório.
- **`sast.regras` com `p/typescript` ou `p/react`** (perfil antigo) não quebra a corrida: a observação da etapa avisa que esses nomes ficaram sem uso. Tire-os do perfil.

## Como as regras acham

Há dois tipos de regra:

1. **Fluxo de dado.** A regra segue o dado que entra pela requisição (`req.body`, `req.query`, `req.params`, cookies e cabeçalhos) ou pela URL do navegador (`location`, `useSearchParams`, `ActivatedRoute`, `event.data`) até um ponto perigoso: a consulta SQL, o `eval`, o `res.sendFile`, o `fetch`. O dado é seguido de uma função para outra **dentro do mesmo arquivo**. Conversão para número, `path.basename` e função com nome de escape ou sanitização (`escapeHtml`, `DOMPurify.sanitize`, `validar...`) contam como limpeza. O que sai de um mapa ou do banco por uma chave de fora (`sessoes.get(token)`, `findByPk(id)`) também conta: é dado do sistema, não de quem chamou. O endereço da própria página usado só como base de `new URL(x, location.href)` não conta como dado de fora: quem decide o destino é o `x`, que continua sendo seguido.
2. **Padrão.** A regra aponta o trecho perigoso por si: `dangerouslySetInnerHTML` com conteúdo que não é fixo (arquivo do próprio build importado como texto, com `?raw`, conta como fixo, também depois de um `.replace` por texto fixo), `bypassSecurityTrustHtml`, verificação de TLS desligada, `md5`, JWT com chave no código.

## As regras

**Servidor (Node, Express, Koa, Next)**, em `depsnitch/regras_sast/servidor.yml`:

| regra | o que acha | severidade |
|---|---|---|
| `injecao-de-sql` | dado de fora no texto de uma consulta (`query`, `raw`, `$queryRawUnsafe`...) | alta |
| `injecao-nosql` | dado de fora em `$where`, ou como o filtro inteiro de uma consulta | alta |
| `execucao-de-codigo` | dado de fora em `eval`, `Function`, `setTimeout` com texto, ou no módulo `vm` | alta |
| `execucao-de-comando` | dado de fora em `exec`, ou em `spawn` com `shell: true` | alta |
| `caminho-de-arquivo` | dado de fora escolhe o arquivo lido ou gravado (`sendFile`, `fs.*`) | alta |
| `zip-slip` | o nome de um arquivo de dentro do zip escolhe onde ele é gravado | alta |
| `requisicao-forjada-no-servidor` | dado de fora escolhe o endereço que o servidor acessa (`fetch`, `axios`, `http.get`) | alta |
| `desserializacao-insegura` | dado de fora em biblioteca que executa código ao desserializar | alta |
| `template-de-fora` | dado de fora vira o próprio template (`pug.render`, `ejs.render`...) | alta |
| `redirecionamento-aberto` | dado de fora escolhe para onde o usuário é mandado | média |
| `xss-refletido` | dado de fora volta na resposta como HTML (`res.send`), sem escape | média |
| `expressao-regular-de-fora` | dado de fora vira expressão regular (trava o processo) | média |
| `poluicao-de-prototipo` | objeto de fora mesclado em outro (`_.merge`) | média |
| `template-montado-em-execucao` | o texto do template é montado em tempo de execução | média |
| `codigo-montado-em-execucao` | `eval` ou `Function` com texto que não é fixo | média |
| `listagem-de-pasta` | `serve-index` mostra o conteúdo da pasta | média |
| `hash-fraco` | MD5 ou SHA-1 | média |
| `tls-sem-verificacao` | verificação do certificado desligada | alta |
| `cors-aberto-com-credencial` | qualquer origem, com credencial | alta |
| `jwt-com-segredo-no-codigo` | JWT assinado ou conferido com chave escrita no código | alta |
| `jwt-sem-algoritmo` | JWT que aceita o algoritmo `none` | alta |
| `cifra-fraca` | DES, RC4, Blowfish ou modo ECB | alta |
| `xml-com-entidade-externa` | XML lido com entidades externas ligadas (XXE) | alta |

**Navegador (React, Angular, Vue, Svelte, DOM)**, em `depsnitch/regras_sast/navegador.yml`:

| regra | o que acha | severidade |
|---|---|---|
| `url-de-fora-no-navegador` | dado da URL ou de outra janela chega em `href`, `src`, `location`, `innerHTML` ou `eval` | alta |
| `react-html-sem-sanitizar` | `dangerouslySetInnerHTML` com conteúdo que não é fixo nem sanitizado | média |
| `angular-confianca-sem-sanitizar` | `bypassSecurityTrust...` com conteúdo que não é fixo | média |
| `vue-html-sem-sanitizar` | `v-html` (ou `:innerHTML`) num `.vue` com conteúdo que não é fixo nem sanitizado | média |
| `svelte-html-sem-sanitizar` | `{@html}` num `.svelte` com conteúdo que não é fixo nem sanitizado | média |
| `dom-html-sem-sanitizar` | `innerHTML`, `insertAdjacentHTML` ou `document.write` com HTML que não é fixo | média |
| `mensagem-sem-conferir-origem` | tratador de `message` da janela que usa o dado sem conferir `event.origin` | média |
| `mensagem-para-qualquer-origem` | `postMessage` com `'*'` | média |

O id completo de cada regra é `depsnitch.security.<regra>`. Cada uma tem a mensagem que aparece no relatório e o CWE correspondente.

**Alta e média.** Regra de fluxo de dado que provou que o dado veio de fora é alta (exceto as de efeito menor). Regra de padrão que não sabe de onde veio o conteúdo é média: pode ser texto do próprio sistema.

## O que foi medido

Em 08/12/2026, antes da troca, as duas ferramentas leram o mesmo código:

| onde | semgrep com `p/typescript`, `p/react`, `p/javascript` | Opengrep com as regras do depsnitch |
|---|---|---|
| OWASP Juice Shop (aplicação feita de propósito com falhas conhecidas; 18 tipos de falha que dá para achar lendo o código) | 10 dos 18 | 18 dos 18 |
| o front de um produto real (245 arquivos) | 0 achados, 1 erro de leitura | 2 achados, nenhum erro de leitura |

No Juice Shop, o que o semgrep não achou: XSS no Angular (`bypassSecurityTrustHtml`), injeção em `$where`, execução de código pelo `vm`, endereço de fora no `fetch` do servidor, zip slip, template montado em execução, XXE e MD5 de senha.

No produto real, os dois achados: um `dangerouslySetInnerHTML` com um texto do próprio sistema (médio; confira e suprima com o motivo) e um `postMessage` com `'*'`. O primeiro era um SVG do próprio build importado com `?raw`, que desde AB#85 conta como fixo.

### A análise entre arquivos do Opengrep (AB#80)

Em 10/12/2026, as mesmas regras rodaram nos dois modos do Opengrep 2.1.0: dentro do arquivo (`--taint-intrafile`, o de hoje) e entre arquivos (`--enable-interfile`, com `taint_interfile` nas regras de fluxo):

| onde | achados dentro do arquivo | entre arquivos | tempo | memória |
|---|---|---|---|---|
| OWASP Juice Shop (537 arquivos) | 83 | 83: 4 novos, todos falsos, e 4 verdadeiros perdidos | 72 s → 39 s | 1,0 → 2,6 GB |
| front de um produto real (247 arquivos) | 0 | 0 | 25 s → 71 s | 1,8 → 6,3 GB |
| outro front do mesmo produto (5 arquivos) | 1 | 1 | 5 s → 12 s | 0,7 → 3,9 GB |

**Decisão: o modo entre arquivos fica desligado.** Ele só lê os arquivos que entram no grafo do projeto TypeScript: no Juice Shop, 404 arquivos ficaram de fora, e neles as regras de fluxo **não rodaram**, sem falha nenhuma na etapa. Os 4 verdadeiros perdidos estavam ali. Os 4 novos eram um `vm.runInContext` com código fixo e três `update` do hash (`crypto.createHash(...).update(dado)`), que a regra de NoSQL confundia com o `update` do banco. Esse segundo caso também podia aparecer dentro do arquivo, e a regra foi corrigida. Medir de novo quando sair versão nova do Opengrep.

## Suprimir um falso positivo

Na linha do achado, ou na de cima:

```ts
res.sendFile(caminhoConferido) // nosemgrep: depsnitch.security.caminho-de-arquivo -- conferido contra a pasta na linha 12
```

O Opengrep aceita `nosemgrep` e `noopengrep`. Diga o motivo no comentário. Na dúvida, leve o caso para a Arquitetura.

**Falsos positivos que se conhecem:**
- conferência feita com `if` (`if (!caminho.startsWith(pasta)) return`): a regra não entende a conferência e acusa o uso logo depois;
- extensão escolhida de uma lista fixa (`['jpg', 'png'].includes(ext) ? ext : 'jpg'`): a regra vê só que o texto veio da URL.

## Regras do próprio repositório

O produto pode somar regras às do depsnitch, no formato do Opengrep (o mesmo do semgrep), em arquivos dentro do repositório:

```yaml
sast:
  caminho: web/src
  regras:
    - .depsnitch/regras/loja.yml     # arquivo ou pasta, dentro do repositório
```

Caminho fora do repositório, ou que não existe, faz a etapa sair **falhou** sem rodar. As regras do depsnitch entram sempre.

## Limites

- **O dado é seguido dentro do mesmo arquivo.** Uma entrada que chega na rota e vira SQL num repositório em outro arquivo não é seguida. O modo entre arquivos do Opengrep foi medido e ficou desligado: ver "A análise entre arquivos do Opengrep", acima.
- **Dado salvo no banco e lido depois** não é tratado como dado de fora pelas regras de fluxo. As regras de padrão (`codigo-montado-em-execucao`, `template-montado-em-execucao`, as de HTML) cobrem parte disso.
- **Vue e Svelte: só o HTML do template.** As regras de `v-html` e `{@html}` leem o texto do arquivo, não seguem o dado: dizem que o conteúdo não é fixo, não de onde ele veio. O código dentro de `<script>` de um `.vue` ou `.svelte` não passa pelas outras regras.
- **Não é DAST.** Nada aqui roda a aplicação.

## Para quem mantém o depsnitch

- **As regras** ficam em `depsnitch/regras_sast/`. Cada regra tem exemplos em `testes/regras_sast/`: a linha com `// ruleid: <id>` é a que a regra tem de achar; a com `// ok: <id>`, a que ela não pode achar. A suíte roda o Opengrep nesses exemplos (`testes/test_regras_sast.py`) e exige os dois tipos de exemplo para toda regra.
- **O bloco de fontes** se repete em cada regra de fluxo do servidor, porque o formato não aceita referência. A suíte confere que as cópias são iguais: mudou uma, mude todas.
- **Subir a versão do Opengrep:** troque `VERSAO` e os SHA-256 em `depsnitch/opengrep.py` (estão na página da versão, em `digest`) e os dois `ARG OPENGREP_*` do `imagem/Dockerfile`. A suíte confere que imagem e código usam o mesmo.
- **Onde o binário fica:** `%LOCALAPPDATA%\depsnitch\programas\` no Windows, `~/.cache/depsnitch/programas/` no Linux e no macOS, ou a pasta em `DEPSNITCH_PROGRAMAS`. Só vale o binário cujo SHA-256 bateu.
- Decisão: ADR-0063.
