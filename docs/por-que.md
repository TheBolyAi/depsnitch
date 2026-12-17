# Por que o depsnitch é do jeito que é

Para quem quer entender uma escolha antes de discordar dela. Cada seção diz o que foi decidido, o que foi medido e o que isso custa.

## Por que não o SonarQube nem o Snyk

Porque o depsnitch já faz, de graça e sem o código sair da empresa, o que os planos gratuitos deles fazem. Ele também faz o que eles só fazem pagos: o merge request mostrando só o que a branch trouxe. E faz a arquitetura, que nenhum dos dois cobre. A decisão inteira, com o que cada um tem de bom, o que perdemos e quando rever: [`decisoes/0001-sem-sonarqube-e-snyk.md`](decisoes/0001-sem-sonarqube-e-snyk.md).

## Por que ele analisa uma cópia limpa

**O que é.** O depsnitch nunca analisa a sua pasta de trabalho. Ele copia o commit para uma pasta temporária e roda tudo lá.

**Por quê.** Rodar na pasta de trabalho mede a máquina de quem rodou: arquivo não commitado, pasta `bin/` de outro build, pacote restaurado há meses. O número que sai tem de ser o do repositório, não o do computador.

**O que custa.** A cópia e o build do zero levam tempo. E alteração não commitada não entra: o terminal avisa quando há.

## Por que "gate que não rodou nunca passa"

**O que é.** Toda etapa tem de provar o que leu. Sem prova, o resultado é "não executado", e um gate que depende dela não aprova.

**Por quê.** Ferramenta de análise falha em silêncio com mais frequência do que parece. Medido no próprio depsnitch, antes da regra existir:

| A checagem perguntava | A pergunta certa era | O estrago |
|---|---|---|
| a ferramenta rodou? | ela conseguiu **ler** o código? | 1 achado onde havia mais de três mil |
| o campo de licença está preenchido? | a licença é **conhecida**? | componentes com licença "Unknown" contados como licenciados |
| o comando saiu com código 0? | ele achou o repositório? | "nenhum segredo" numa pasta que nem era um repositório git |

Nos três casos a ferramenta respondeu, a resposta era formalmente verdadeira e queria dizer outra coisa.

**O que custa.** O depsnitch reprova por motivo que não é do seu código (Docker fechado, rede fora). O código de saída 4 existe para separar isso de uma reprovação de verdade.

## Por que ferramenta indisponível não derruba a corrida

Docker fechado, programa ausente ou tempo esgotado entram no relatório como "não executado", com o motivo, e a corrida segue. Numa corrida longa, perder tudo no fim porque uma ferramenta não subiu seria pior do que o problema que ela ia achar.

Isso não contradiz a regra anterior: a corrida termina, mas o gate daquela etapa não aprova.

## Por que a análise de C# não usa o semgrep (nem o Opengrep)

**O que foi medido.** Num produto .NET 10 de verdade, o semgrep gratuito leu só parte de dezenas de arquivos (erro de `PartialParsing`) e devolveu um achado. O leitor de C# dele parou numa versão antiga da linguagem; o leitor novo é da versão paga. Os mesmos arquivos, pelos analisadores do próprio compilador, deram milhares de achados em dezenas de regras.

**O que foi decidido.**

1. C# é lido pelos analisadores do .NET SDK. Com o compilador não existe "não consegui ler": se ele não lesse, o build não compilaria.
2. O front fica com o Opengrep e as regras do depsnitch ([`sast.md`](sast.md)). Em 08/12/2026 o Opengrep 2.1.0 leu um exemplo de C# 12 sem erro, mas o C# continua com o compilador: as regras de C# dele são as que o .NET mantém, e o depsnitch não tem regras de C# para o Opengrep.
3. O depsnitch **recusa** regra de C# na etapa `sast`, e a etapa sai "falhou" se algum `.cs` for lido só em parte.

**O que custa.** Os analisadores ligam tudo, inclusive regra de estilo. Por isso o relatório separa segurança de qualidade e dá peso por família de regra ([`codigo.md`](codigo.md)).

## Por que as ferramentas de fora têm versão fixa

Cada ferramenta é chamada numa versão exata. Subir uma versão é uma mudança com teste, porque a mesma entrada pode dar outro resultado. O relatório diz com que versões a corrida rodou, para duas corridas do mesmo commit poderem ser comparadas.

Na imagem do depsnitch, a base entra por digest e os programas baixados são conferidos por SHA-256 ([`imagem.md`](imagem.md)).

## Por que a arquitetura é lida do binário

**O que é.** A etapa de estrutura compila o produto e lê os assemblies. Não lê o código-fonte para descobrir dependência.

**Por quê.** O binário é o que o compilador entendeu: genéricos resolvidos, tipos de verdade, sem depender de como o arquivo foi escrito. É também como as ferramentas comerciais do ramo fazem, o que permite comparar os números.

**O que custa.** Produto que não compila não tem arquitetura a medir. E dependência criada só em tempo de execução (reflexão, injeção por nome) não aparece.

## Por que o gate de arquitetura só olha o que a branch piorou

Produto antigo tem ciclo, método grande e dependência torta. Reprovar por isso todo merge faria o gate ser desligado na primeira semana. O G3 compara a branch com o ponto de onde ela saiu e reprova só o que ela criou: dependência proibida nova, namespace que entrou em ciclo, método ou tipo que passou de um limiar.

O que já existia aparece no relatório, com a dívida estimada, e não reprova.

## Por que o construtor de record não conta como "parâmetros demais"

Num `record Pedido(Guid Id, string Cliente, ...)`, a lista entre parênteses é a lista de campos. O compilador faz dela um construtor, e um record com oito campos pareceria um método com oito parâmetros. Medido num produto real, mais da metade da dívida de um módulo vinha disso. Esses records aparecem numa lista própria, sem minutos ([`arquitetura.md`](arquitetura.md)).

## Por que a cobertura roda os testes de novo

Para medir cobertura, o coverlet troca os binários do produto por versões com contadores enquanto os testes rodam, e desfaz no fim. O gate de build e testes não pode depender disso: se a instrumentação quebrasse um teste, o gate reprovaria um código que está certo. Por isso a cobertura é uma etapa à parte, opcional, e a última a rodar. O custo é rodar os testes duas vezes ([`cobertura.md`](cobertura.md)).

## Por que nada pessoal vai para a saída

O relatório é feito para circular. Por isso ficam de fora: o valor de qualquer segredo, o autor e a data do commit onde ele está, o nome de usuário, o nome da máquina e os caminhos locais. Tudo o que vai para disco passa por um limpador, e há teste que confere os arquivos gravados.

## Por que o relatório é um arquivo só

Um HTML com tudo dentro abre em qualquer navegador, sem servidor e sem internet, e pode ser anexado. Os gráficos são feitos com o que o navegador já tem, sem biblioteca de terceiros. O custo é o tamanho: alguns megabytes num produto grande.

O relatório é desenhado só com os arquivos da pasta da corrida. Por isso dá para refazê-lo depois, com `depsnitch relatorio <pasta>`, sem rodar nenhuma etapa.

## Por que o gancho de pre-push só olha segredo

O gancho roda só a varredura de segredo, e só nos commits que estão saindo naquele push. É a única checagem barata o bastante para não atrapalhar, e a que mais se paga: segredo que chega ao servidor continua válido mesmo depois de apagado do código. Testes e análise de código no gancho seriam desligados na primeira semana.
