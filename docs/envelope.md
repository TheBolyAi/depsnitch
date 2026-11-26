# O JSON da corrida (`envelope.json`)

Toda corrida grava um arquivo `envelope.json` na pasta dela. É a corrida inteira num formato que uma máquina lê: as etapas, o estado de cada uma, os achados, os gates e as versões usadas.

O relatório HTML continua sendo o que você abre para ler. O JSON é para a esteira, para scripts e para auditoria.

## Onde ele fica

Ao terminar, o prumo mostra o caminho:

```text
[prumo] relatorio: ...\relatorios\meu-produto-20261126-141012.html
[prumo] json     : ...\relatorios\meu-produto-20261126-141012\envelope.json
```

## Como conferir uma corrida pelo JSON

1. Abra o arquivo e vá ao bloco `politica`. O campo `codigo` é o código de saída da corrida e `frase` é o veredito.
2. Ainda em `politica`, leia `gates`: cada gate traz `estado` e `motivo`.
3. Vá ao bloco `resumo`. Se `completo` for `false`, a lista `etapasIncompletas` diz qual etapa não olhou o código e por quê.
4. Só depois leia os números, em `resumo.porCategoria`.

A ordem importa: número de achados de uma etapa que não rodou não quer dizer nada.

## O que tem dentro

| Bloco | O que traz |
|---|---|
| `schemaVersion` | a versão do formato. Hoje, `1.2.0` |
| `corrida` | quando rodou, quanto durou, qual repositório, branch e commit |
| `etapas` | uma entrada por etapa: ferramenta, estado, duração e o que a etapa nunca cobre |
| `resumo` | se a leitura foi completa, o que ficou incompleto e a contagem por categoria e severidade |
| `politica` | os gates, o veredito e o código de saída |
| `achados` | tudo o que foi achado, no padrão SARIF 2.1.0, com um `run` por etapa |
| `pesos` | as severidades que o prumo fixa, e o motivo de cada uma |
| `versoes` | com o que a corrida rodou: prumo, sistema, SDK e ferramentas |

## Estado de uma etapa

| Estado | Quer dizer |
|---|---|
| `ok` | a ferramenta rodou e provou que leu o código |
| `falhou` | rodou e não conseguiu provar que leu |
| `timeout` | passou do tempo |
| `naoExecutada` | não olhou o código: Docker fechado, ou nada para ela ler neste repositório |

Toda etapa que não está `ok` traz o campo `motivo`.

## Regras do formato

- **`null` quer dizer "não registrado", nunca zero.** Em `etapas[].alcance`, os campos `elegiveis` e `analisados` ainda saem `null`: as etapas dizem quanto leram em texto (campo `nota`), não em número.
- **Nenhum dado pessoal.** Autor e data de commit, nome da máquina e caminho de pasta local não entram. Caminho de arquivo é sempre relativo à raiz do repositório.
- **Segredo nunca aparece.** O achado de segredo traz a regra, o arquivo, a linha e o commit. O valor, não.
- **Cada achado tem uma identidade**, em `partialFingerprints["prumo/v1"]`. Ela não usa o número da linha, então o mesmo achado continua o mesmo quando o arquivo é editado acima dele.

## O schema

O formato está descrito em [`prumo/schema/envelope-1.2.0.schema.json`](../prumo/schema/envelope-1.2.0.schema.json).

Toda corrida valida o próprio arquivo contra o schema antes de gravar. Se não passar, o arquivo **não** é gravado, o prumo diz em que campo está o problema e sai com o código 3 (erro do prumo). A mensagem não repete o valor recusado, porque ele pode ser justamente um caminho local.

Para validar um arquivo à mão:

```powershell
.venv\Scripts\python -c "import json,sys; from prumo import envelope; print(envelope.validar(json.load(open(sys.argv[1], encoding='utf-8'))) or 'valido')" caminho\envelope.json
```

## O que ainda não está no arquivo

- A saída original de cada ferramenta, na pasta `brutos/`.
- O número de arquivos, projetos ou commits que cada etapa leu (`alcance.elegiveis` e `alcance.analisados`).
- O bloco `testes`, com os totais por projeto. Hoje sai `null`; os testes aparecem como achados da etapa `testes`.
- A comparação com a branch principal (`corrida.linhaDeBase`).

O relatório HTML ainda é montado direto dos resultados das etapas. O passo seguinte é ele ser gerado a partir deste arquivo.
