# SBOM e licenças: o inventário no relatório

**Para que serve.** Saber o que o build traz de fora: quais pacotes, com que licença, e por onde cada um entrou. É a tela para responder "de onde veio este pacote?" e "que licenças eu estou distribuindo?".

**De onde vem.** Do `sbom-dotnet.json` que a etapa `sbom` grava na pasta da corrida (formato CycloneDX). O relatório só mostra o que está nesse arquivo: não baixa nada e não consulta nenhum serviço.

## O que aparece

A aba **SBOM e licenças** abre com o cartão **Inventário de componentes**:

| parte | o que diz |
|---|---|
| os números | componentes; quantos são **diretos** e quantos **transitivos**; quantos são só de build ou teste; quantas licenças diferentes; quantos estão sem licença conhecida |
| **Licenças declaradas** | uma barra por licença, da mais comum para a menos |
| **Componentes** | uma linha por pacote: nome, versão, licença declarada e de onde vem. Rola dentro da caixa, com o cabeçalho fixo |

## Como ler

| você vê | quer dizer |
|---|---|
| **direto** | um projeto do produto referencia este pacote. É o que você controla no `.csproj` |
| **via Loja.Http, Loja.Json** | transitivo: veio junto com esses pacotes diretos. Para tirá-lo ou trocar a versão, é neles que se mexe. Com mais de três, aparecem três e "e mais N"; passe o mouse para ver todos |
| **transitivo, sem caminho no SBOM** | o arquivo lista o pacote, mas não o liga a nenhum pacote direto. Acontece em solution com vários projetos, quando o gerador só descreve as dependências de parte deles. O pacote está no build; o relatório só não sabe dizer por onde |
| **build ou teste** | o gerador marcou o pacote como fora do produto final (ferramenta de build, biblioteca de teste). Não vai junto na entrega |
| **conferir**, em laranja | o pacote não declara licença, ou declara só um endereço ("Unknown - See URL"). São os mesmos que a lista de achados aponta como `licenca-desconhecida` |

## Como usar

1. **Para achar um pacote**, digite parte do nome ou da licença na caixa de busca.
2. **Para ver só uma fatia**, use os botões: diretos, transitivos, sem licença conhecida, só de build ou teste.
3. **Para descobrir quem trouxe um transitivo**, ache o pacote e leia a coluna "De onde vem".

Sem JavaScript, a tabela aparece inteira, sem a busca e sem os botões.

## Três coisas para não ler errado

1. **A licença é a que o pacote declara.** O depsnitch não lê o texto da licença e não julga se ela serve ao seu caso. Dúvida sobre licença volta para a Arquitetura, que encaminha a quem decide.
2. **O inventário é do .NET.** Pacote do front-end (npm) não entra neste SBOM; as vulnerabilidades dele continuam na aba Dependências.
3. **É uma foto do build desta corrida.** Mudou um `.csproj`, o inventário muda na próxima.

## Quando o cartão não aparece

- A corrida não rodou a etapa `sbom`, ou ela falhou antes de gravar o arquivo.
- O relatório foi refeito (`depsnitch relatorio <pasta>`) de uma pasta sem o `sbom-dotnet.json`, ou com ele ilegível.

Nos dois casos a aba sai só com a lista de achados, como antes.

## Para quem mantém o depsnitch

`depsnitch/relatorio_sbom.py`: `resumo_do_sbom` (do CycloneDX para o resumo) e `secao` (a tela). Testes em `testes/test_relatorio_sbom.py`. Decisão: ADR-0048.
