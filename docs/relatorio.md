# O relatório, aba por aba

**Para que serve.** Mostrar o que o relatório do depsnitch traz antes de você rodar, e onde olhar primeiro em cada aba. As fotos são de uma corrida real num produto .NET 10 com 4 projetos, 355 tipos e 1.263 testes, e mais um módulo com 12 projetos na aba Código. Os nomes do produto foram trocados pelos da "Loja" fictícia; os números são os da corrida.

O relatório é um arquivo HTML só, que abre sem internet. O terminal diz onde ele ficou no fim da corrida. Cada aba tem um número ao lado: quantos achados ela tem.

## Visão geral

![Visão geral: veredito, notas por assunto, achados por severidade e etapas](img/relatorio/relatorio-visao-geral.png)

De cima para baixo:

- **O veredito.** Sem o bloco `politica` no `.depsnitch.yml`, a corrida é só leitura: mostra tudo e não barra nada. Com os gates ligados, aqui aparece quem reprovou e por quê ([`README.md`](../README.md), "Gates").
- **O que as ferramentas nunca cobrem.** Aberto antes dos números de propósito: o que não foi olhado não pode parecer aprovado ([`alcance.md`](alcance.md)).
- **Como está o projeto.** Uma nota de A a E por assunto. A nota é o pior item presente: um problema grave não some atrás de uma média ([`painel.md`](painel.md)).
- **Achados por severidade** e **o que olhar primeiro**: os críticos e altos, com link para a aba.
- **Etapas.** Cada ferramenta, se rodou, quantos achados e quanto tempo levou. Barra vazia com "executou" só é limpeza se a ferramenta provou que leu.
- **Com o que esta corrida rodou.** As versões de tudo. Duas corridas do mesmo commit só se comparam se estas versões forem as mesmas.

## Código

![Aba Código: 626 achados do Roslyn agrupados por regra, separados em segurança e qualidade](img/relatorio/relatorio-codigo.png)

Os analisadores do próprio .NET (Roslyn) no C#, e o Opengrep no front ([`sast.md`](sast.md)). No alto, o total separado em **segurança** e **qualidade e estilo**: achado de segurança aponta risco de ataque; os de qualidade, como os 626 da foto, apontam manutenção. Os achados vêm agrupados por regra, com quantas ocorrências e em quantos arquivos; **só segurança** filtra o resto. Ver [`codigo.md`](codigo.md).

## Build e testes

![Aba Build e testes: 1.263 testes, por projeto, com a soma dos tempos](img/relatorio/relatorio-testes.png)

Os números dos testes, por projeto de teste: quantos rodaram, passaram, falharam e foram pulados, e quanto tempo levou cada projeto. **Os 20 testes mais lentos** abre a lista dos que mais pesam na corrida. Teste que falhou aparece como achado, com a mensagem de erro. Ver [`junit.md`](junit.md) para levar o resultado a outra ferramenta.

## SBOM e licenças

![Aba SBOM e licenças: 148 componentes, diretos e transitivos, e as licenças declaradas](img/relatorio/relatorio-sbom.png)

Tudo o que o build traz de fora: quantos componentes, quais o produto referencia direto e quais vieram junto, as licenças declaradas e os pacotes sem licença conhecida (com **conferir** ao lado). A coluna **de onde vem** diz por qual pacote direto o transitivo entrou. Ver [`sbom.md`](sbom.md).

## Arquitetura

A aba mais longa. Os botões no alto (**Esta branch**, **Dívida e tendência**, **Camadas e regras**, **Estrutura**, **Onde mexer**) pulam para cada parte. Tudo sobre ela: [`arquitetura.md`](arquitetura.md).

### Esta branch

![O que esta branch mudou: ligações proibidas novas, namespaces em ciclo e limiares, com a linha de base](img/relatorio/relatorio-arquitetura-branch.png)

O que a sua branch mudou em relação ao commit de onde ela saiu: ligações proibidas novas, namespaces que entraram em ciclo e métodos ou tipos que passaram de um limiar. É o que o gate `G3` olha. Embaixo, a linha de base: qual commit foi usado na comparação. Se ele não for o commit de onde a branch saiu, a comparação mostra mudanças que não são da branch; veja que a `main` do repositório está atualizada antes de rodar.

### Dívida técnica

![Dívida técnica: nota B, razão de 9,2%, tempo para corrigir, por tipo de problema e os que mais devem](img/relatorio/relatorio-arquitetura-divida.png)

Quanto custaria corrigir o que a aba aponta, comparado com o custo de reescrever o produto. A nota vai de A a E pela razão entre os dois. À direita, os tipos e métodos que mais devem, com o arquivo e a linha. Ver [`arquitetura.md`](arquitetura.md), "Dívida técnica".

### Camadas e regras

![Camadas declaradas no .depsnitch.yml, quem usa quem, e as regras cumpridas](img/relatorio/relatorio-arquitetura-camadas.png)

As camadas que o repositório declarou no `.depsnitch.yml`, quantas ligações existem de uma para outra, e cada regra de dependência proibida com o resultado. Ver [`camadas.md`](camadas.md).

### Equilíbrio dos pacotes

![Gráfico de abstração por instabilidade, por assembly e por namespace](img/relatorio/relatorio-arquitetura-equilibrio.png)

Cada ponto é um assembly ou namespace. Perto da linha tracejada está o equilíbrio. No canto de baixo, à esquerda (vermelho), fica o que é concreto e muito usado: mexer ali atinge o resto.

### Matriz de dependência

![Matriz de dependência entre namespaces, com os ciclos marcados](img/relatorio/relatorio-arquitetura-matriz.png)

Cada linha usa as colunas marcadas; o número é quantos tipos. Num código em camadas, tudo fica abaixo da diagonal. Célula vermelha com `↺`, acima da diagonal, é dependência para trás: só existe dentro de um ciclo.

### Mapa de dependência

![Grafo de dependência navegável: assemblies que abrem em namespaces e classes](img/relatorio/relatorio-arquitetura-mapa.png)

O produto num desenho só. Cada caixa é um assembly; dois cliques abrem os namespaces dele, e cada namespace abre as classes. **Destacar o que a branch mudou** apaga o resto e deixa em laranja o que é novo. Ver [`arquitetura.md`](arquitetura.md), "O mapa de dependência".

### Mapa de calor

![Mapa de calor do código: cada retângulo é um tipo, a área é o tamanho e a cor é a dívida](img/relatorio/relatorio-arquitetura-calor.png)

Cada retângulo é um tipo: a área é o tamanho em linhas, a cor é a métrica escolhida em **Cor por** (dívida técnica, complexidade do método mais complexo, tipos de que depende ou falta de coesão). Retângulo grande e escuro é muito código com muito problema: comece por ele.

### Pontos quentes

![Pontos quentes: arquivos que mudam muito e têm dívida](img/relatorio/relatorio-arquitetura-pontos-quentes.png)

Dívida parada num arquivo que ninguém toca custa pouco; a mesma dívida num arquivo mexido toda semana custa a cada mudança. A lista junta as duas coisas: quantas vezes o arquivo mudou nos últimos 12 meses e quanto ele deve. O primeiro da lista é onde arrumar rende mais. Ver [`arquitetura.md`](arquitetura.md), "Pontos quentes".

## As abas que não aparecem aqui

**Segredos** e **Dependências** não têm foto: nesta corrida elas não tinham achado. A aba de dependências, com os grupos por aviso e a versão que corrige, está em [`guia-rapido.md`](guia-rapido.md) e em [`pacote-vulneravel.md`](pacote-vulneravel.md).
