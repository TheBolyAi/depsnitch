# 6. O que sai de uma corrida

Definido em 24/11/2026. Descreve a V1; hoje a corrida grava o relatório HTML, o `envelope.json` e a pasta `brutos/` (desde 26/11, ver [como ler](../envelope.md)), o SBOM, os dois arquivos de arquitetura e o `junit.xml` (desde 30/11, ver [como usar](../junit.md)). Desde 01/12 o relatório é desenhado a partir do `envelope.json`.

## Em uma frase

Toda corrida deixa uma pasta com um relatório para gente ler e um arquivo JSON para máquina ler. O HTML é gerado a partir do JSON: os dois nunca discordam.

## A pasta da corrida

| Arquivo | Para quem | O que tem |
|---|---|---|
| `<nome da corrida>.html` | dev e revisor | o veredito e tudo o que foi achado. Um arquivo só, abre sem internet. Fica **ao lado** da pasta, com o mesmo nome dela; `relatorio.html` dentro da pasta é o que o `depsnitch relatorio <pasta>` grava ao refazer |
| `envelope.json` | máquinas e auditoria | a corrida inteira: etapas, estado de cada uma, achados, gates, versões usadas |
| `sbom-dotnet.json` | segurança e jurídico | os componentes do produto e as licenças, em CycloneDX |
| `arquitetura.json` | Arquitetura | métricas por assembly, namespace e tipo, dependências, ciclos, dívida e o que a branch mudou. Ao lado ficam o `estrutura.json` (os fatos lidos do binário) e o `arquitetura-base.json` (o commit base) |
| `junit.xml` | GitLab | os testes, para aparecerem no merge request |
| `brutos/` | quem investiga uma dúvida | a resposta de cada ferramenta, sem interpretação e já sem dado pessoal |

## O relatório

Na ordem em que aparece:

1. **Veredito:** pode mergear ou não, e o estado de cada gate com o motivo.
2. **O que não foi olhado:** etapas que não rodaram e o que cada ferramenta não cobre. Vem antes dos números.
3. **Visão geral:** achados por severidade e onde estão os mais graves.
4. **Uma aba por área:** segredos, dependências, código, build e testes, SBOM, arquitetura.
5. **Arquitetura:** o grafo de dependências, a matriz de dependência e o gráfico de abstração por instabilidade, cada um com a mesma informação em tabela.
6. **Com o que rodou:** a imagem e a versão de cada ferramenta.

## O arquivo JSON

- Os achados seguem o padrão **SARIF 2.1.0**, que GitLab, GitHub e editores já leem.
- O SBOM segue o padrão **CycloneDX**.
- O que é próprio do depsnitch (estado de cada etapa, gates, o que não foi coberto) tem um schema publicado no repositório, com versão.
- Toda corrida valida o próprio arquivo contra o schema antes de terminar.

## O que nunca sai

Em nenhum arquivo da pasta, inclusive em `brutos/`:

- o valor de um segredo encontrado;
- nome ou e-mail de autor de commit;
- nome da máquina e caminho absoluto de pasta.

## O código de saída

O mesmo nos dois ambientes, descrito na página 4: 0 pode mergear, 1 reprovado, 2 aviso incompleto, 3 erro do depsnitch, 4 gate não executado.

## Onde a pasta vai parar

| Ambiente | Destino |
|---|---|
| Máquina do dev | pasta do usuário, fora do repositório |
| Kubernetes | artefatos do job no GitLab, ligados ao merge request |

## Em aberto

- **Por quanto tempo o GitLab guarda os artefatos** de cada job.
