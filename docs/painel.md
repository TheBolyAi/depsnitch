# Painel por assunto: a nota de A a E

**Para que serve.** Responder, numa tela, "como está o projeto?". A Visão geral do relatório abre com o cartão **Como está o projeto**: uma nota de **A** (melhor) a **E** para cada assunto, com o motivo escrito ao lado. Clicar no cartão leva para a aba do assunto.

**O que a nota não é.** Não é gate. Quem aprova ou reprova o merge são os gates (G1, G2, G3), logo acima. A nota não muda veredito, não muda achado e não reprova ninguém. É um retrato.

## A regra

**A nota é o pior item presente.** Não é média. Um segredo vazado dá E em Segurança, mesmo que todo o resto esteja limpo. Assim um problema grave não some no meio de mil coisas boas, e qualquer pessoa confere a nota abrindo a aba.

| Assunto | E | D | C | B | A |
|---|---|---|---|---|---|
| **Segurança** | segredo fora da lista de aceitos | achado crítico em regra de segurança do código | achado alto | só médio ou baixo | nada |
| **Dependências** | aviso crítico | aviso alto | aviso médio | aviso baixo | nada |
| **Testes** | teste falhando ou build quebrado | nenhum teste executado | mais de 5% pulados | algum pulado | todos passaram |
| **Arquitetura** | a nota de dívida técnica, um degrau abaixo se a branch piorou | | | | |

A mesma tabela está no relatório, em "Como cada nota é dada".

## Assunto por assunto

**Segurança.** Junta duas coisas: os segredos (aba Segredos) e as regras de segurança da análise de código (aba Código; ver [`codigo.md`](codigo.md) para o que conta como regra de segurança). Regra de estilo não entra. Se uma das duas etapas não rodou, a nota sai só com a outra, e o cartão diz ("Com base em só segredos...").

**Dependências.** O aviso mais grave entre os pacotes que o produto usa, do .NET e do front.

**Testes.** Sai do `junit.xml` da corrida. Teste pulado não reprova, mas tira nota: com algum pulado é B; com mais de 5% dos testes pulados é C.

**Arquitetura.** Parte da nota de dívida técnica que a aba Arquitetura já mostra. Cai um degrau se a branch piorou o que o gate G3 olha: dependência proibida nova, namespace que entrou em ciclo, ou método ou tipo que passou de um limiar. Tipo novo e ligação nova entre tipos são trabalho normal de uma branch e não rebaixam.

**Higiene do repositório.** Ainda sem nota: o depsnitch não verifica este assunto. O cartão está lá para dizer isso.

## A nota melhorou ou piorou?

Cada cartão pode trazer uma linha de comparação com o ponto anterior do histórico:

| você vê | quer dizer |
|---|---|
| **↑ melhorou: era D em 28/11/2026** | a nota subiu desde o último ponto registrado |
| **↓ piorou: era B em 28/11/2026** | a nota caiu |
| **= igual ao ponto de 28/11/2026** | a mesma nota |
| "no ponto de 28/11/2026 este assunto não tinha nota" | naquele dia a etapa não rodou; não há com o que comparar |
| "foi medido com outra régua" (só em Arquitetura) | os limiares, os números da dívida ou o número de regras de camada mudaram desde então; ou o ponto é de antes de 02/12/2026, quando o construtor de record deixou de contar |

**De onde vem.** Do `depsnitch-historico.json` do repositório, o mesmo arquivo da tendência da dívida (ver [`arquitetura.md`](arquitetura.md), seção "Tendência"). Quando você registra um ponto, ele passa a guardar também a nota de cada assunto daquela corrida.

**Como ter a comparação.**

1. Na `main`, rode `python -m depsnitch executar --historico`. O depsnitch grava o ponto no `depsnitch-historico.json`.
2. Faça commit do arquivo.
3. A partir da corrida seguinte, o painel compara com esse ponto.

Enquanto não houver ponto com as notas, os cartões saem sem a linha, e o painel diz como registrar.

**Três coisas para não ler errado.**

1. **Compara com o último ponto registrado, não com a branch principal de agora.** Se o último ponto é de um mês atrás, a seta fala de um mês.
2. **Ponto registrado antes de 02/12/2026 não tem as notas.** Ele continua valendo para a tendência da dívida; só não serve para a seta.
3. **A comparação precisa da etapa de arquitetura** (`estrutura`), porque é ela que lê o histórico. Sem ela, não há seta.

## Quando o assunto fica sem nota

O cartão mostra um traço no lugar da letra, com o motivo:

| motivo | o que fazer |
|---|---|
| a corrida não rodou a etapa que dá a nota | é o `.depsnitch.yml`: a etapa não está na lista |
| a etapa não terminou bem (falhou, estourou o tempo) | veja o aviso da etapa na aba dela e rode de novo |
| a corrida não tem a nota de dívida técnica (só em Arquitetura) | o produto não tem linha lógica para medir, ou a pasta é de uma corrida antiga: rode de novo |

Nota em cima de etapa que não leu o código enganaria: "A em Segurança" com a etapa de segredos fora do ar seria mentira. Por isso o depsnitch prefere não dar nota.

## Perguntas comuns

**A nota E quer dizer que o merge está reprovado?** Não. Pode haver E com os gates passando (o gate só olha o que a branch piorou; a nota olha o que existe hoje), e pode haver gate reprovado com nota boa.

**Por que não é média?** Porque média esconde. Mil achados baixos e um segredo vazado dariam "B". A pergunta que a nota responde é "qual é o pior problema deste assunto?".

**Dá para trocar a régua?** Hoje não: é a mesma para todos os repositórios, para as notas serem comparáveis. Se a régua não servir ao seu caso, leve para a Arquitetura.

**A nota está no `envelope.json`?** Está, no campo `notas`: ver [`envelope.md`](envelope.md). É de lá que o relatório lê.

**Corrida antiga refeita tem o painel?** Tem, com o que a pasta da corrida guardou. Sem o `junit.xml`, Testes sai D ("nenhum teste executado para contar") se a etapa rodou; refaça a corrida para ter o número certo.

## Para quem mantém o depsnitch

`depsnitch/relatorio_painel.py`: `notas` (a régua) e `secao` (a tela). Testes em `testes/test_relatorio_painel.py`. Decisão: ADR-0052.
