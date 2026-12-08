# Alcance: quanto cada etapa leu

Para quem viu no relatório a linha "Alcance: leu 5 de 6 projetos", ou a faixa "Leitura com lacuna", e quer saber o que fazer.

## O que é

Cada etapa do depsnitch diz **quanto leu** e, quando dá para saber, **quanto devia ler**. A diferença entre os dois é uma **lacuna**: algo que a etapa devia ter olhado e não olhou.

**Por que existe.** "Nenhum achado" só quer dizer alguma coisa se a etapa leu tudo. Uma etapa que pulou um projeto e não achou nada nele não provou que o projeto está limpo. Sem o número, as duas situações são iguais na tela.

## Onde aparece

**No relatório, em cada ferramenta:**

```text
roslyn   EXECUTOU
Alcance: leu 5 de 6 projetos.  com lacuna
  • o projeto Loja.Pagamentos devia ter sido lido e não foi
```

**No relatório, no topo, antes dos números**, quando há lacuna:

```text
Leitura com lacuna. A etapa executou, mas leu menos do que devia:
  • roslyn: o projeto Loja.Pagamentos devia ter sido lido e não foi
Ausência de achado no que não foi lido não é ausência de problema.
```

**No `envelope.json`**, em cada etapa (`etapas[].alcance`) e reunido em `resumo.lacunasDeAlcance`:

```json
"alcance": {
  "unidade": "projetos",
  "elegiveis": 6,
  "analisados": 5,
  "lacunas": ["o projeto Loja.Pagamentos devia ter sido lido e não foi"],
  "naoCobre": ["projetos fora da solution configurada", "..."]
}
```

## O que cada etapa conta

| etapa | conta | "devia ler" | "leu" |
|---|---|---|---|
| `segredos` | commits | não informado | os commits que o gitleaks diz ter lido |
| `dependencias` | arquivos de dependência | não informado | os arquivos que o osv-scanner diz ter lido |
| `dependencias-dotnet` | projetos | os projetos da solution | os que o `dotnet list` citou |
| `sast` | arquivos | não informado | os que o Opengrep leu; os lidos só em parte vão à parte |
| `sast-dotnet` | projetos | os projetos da solution | os que o build compilou |
| `testes` | projetos de teste | os projetos de teste do repositório | os que executaram ao menos um teste |
| `sbom` | componentes | não informado | os componentes do SBOM |
| `estrutura` | assemblies | os projetos da solution | os assemblies que o extrator leu |

### Por que "devia ler" às vezes não é informado

O depsnitch só mostra número que a ferramenta dá. Ele não estima.

- **`segredos`:** o gitleaks conta os commits que têm alguma diferença para ler. O git não tem um comando que dê o mesmo número. Medido num repositório real: o gitleaks leu 283 commits; o git contava 324 ao todo e 284 sem os de merge.
- **`dependencias` e `sast`:** é a própria ferramenta que decide o que é alvo. O depsnitch sabe o que ela leu, não o que ela deixou de considerar.
- **`sbom`:** componente não tem "quanto devia".

Nesses casos o `envelope.json` traz `null`, que quer dizer "não registrado", nunca zero.

## O que fazer com uma lacuna

1. **Leia o nome.** A lacuna diz qual projeto ficou de fora.
2. **Descubra por quê.** Os motivos prováveis estão abaixo. A lista é um ponto de partida: até 01/12/2026 nenhuma lacuna tinha aparecido num produto real, e ela vai ser corrigida com o uso.

   | lacuna | causa provável | o que fazer |
   |---|---|---|
   | "o projeto X devia ter sido lido e não foi", em `sast-dotnet` | o projeto está na solution mas não compila nesta configuração (desligado no build, plataforma diferente) | confira o projeto no Configuration Manager da solution, ou tire-o da solution |
   | o mesmo, em `dependencias-dotnet` | o `dotnet list` não cita o projeto: quase sempre projeto que não é de SDK (formato antigo) | veja a observação da etapa; projeto antigo fica fora do que o depsnitch atende |
   | "o projeto de teste X não executou nenhum teste" | o projeto não tem teste, ou o executor de testes não subiu | rode `dotnet test` no projeto e veja a mensagem |

3. **Rode de novo.** Sem a lacuna, a linha volta a "leu 6 de 6".

Se a lacuna estiver errada (o projeto foi lido e o depsnitch diz que não), leve para a Arquitetura: é defeito do depsnitch.

## As três faixas do que não foi olhado

No topo do relatório, antes dos números, podem aparecer três faixas. As três respondem à mesma pergunta, "o que ninguém olhou?", por motivos diferentes:

| faixa | quando aparece | o que quer dizer | o que fazer |
|---|---|---|---|
| **Leitura incompleta** | uma etapa não executou (falhou, passou do tempo, ferramenta indisponível) | aquela categoria inteira ficou sem olhar | resolva o motivo que a faixa mostra e rode de novo |
| **Leitura com lacuna** | a etapa executou, mas leu menos do que devia | um projeto ficou de fora | veja "O que fazer com uma lacuna", acima |
| **O que as ferramentas desta corrida nunca cobrem** | sempre que alguma etapa executou | os limites de desenho de cada ferramenta: valem mesmo quando ela lê tudo | nada a corrigir. É para você não tomar "nenhum achado" por "nenhum problema" |

A terceira vem recolhida, porque é igual em toda corrida: clique no título para abrir. Exemplo do que ela diz:

```text
O que as ferramentas desta corrida nunca cobrem (11)
  gitleaks  Segredos
    - segredo fora do repositório git (variáveis de ambiente, cofres, pipelines)
    - segredo cifrado ou codificado de um jeito que nenhuma regra reconhece
  depsnitch-estrutura  Arquitetura
    - projetos fora da solution configurada
    - dependência criada só em tempo de execução (reflexão, injeção por nome)
```

Etapa que não executou não aparece na terceira faixa: ela já está na primeira.

## O que a lacuna não faz

- **Não reprova.** A etapa continua "executou" e nenhum gate olha a lacuna. Ela é um aviso para quem lê.
- **Não substitui a etapa que falhou.** Etapa que não executou aparece na outra faixa, "Leitura incompleta", e essa sim pode barrar.
- **Não diz o que a ferramenta nunca cobre.** Isso é outra lista, `naoCobre`: limites de desenho, iguais em toda corrida (por exemplo, "dependência criada só em tempo de execução").

## Perguntas comuns

**Um projeto lido a mais é problema?** Não. O build compila projeto referenciado de fora da solution. Ler a mais não vira lacuna.

**Por que `testes` conta projeto e não teste?** O alcance diz se cada projeto de teste rodou. Quantos testes passaram está no achado do projeto e no [`junit.xml`](junit.md).

**A solution é um `.slnx`. Funciona?** Sim: `.sln` e `.slnx` são lidos. `dotnet.solution` também pode apontar para um `.csproj`: aí a corrida lê só esse projeto, e o alcance é de 1 projeto.
