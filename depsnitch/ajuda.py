"""Ajuda para o dev, por achado: o que e, por que importa e como corrigir (ADR-0030).

O relatorio aponta o problema; quem recebe precisa saber o que fazer com ele sem sair procurando. Cada grupo de
achados ganha um bloco curto, tirado deste catalogo.

Como o catalogo e consultado, do mais especifico para o mais geral:

1. a regra exata, para as regras que o proprio depsnitch emite (`build-quebrado`, `dependencia-proibida`...);
2. a familia da regra, para as regras das ferramentas: sao centenas, e o que muda de uma para outra esta na
   documentacao da propria regra, para onde o relatorio ja aponta;
3. a categoria do achado, quando a ferramenta nao da regra nenhuma.

Sem entrada, nao ha ajuda, e o relatorio nao mostra bloco vazio.

PARA ACRESCENTAR AJUDA A UMA REGRA: ponha uma entrada em `POR_REGRA`, com a chave igual ao `regra=` do `Achado`.
Regra que decide gate TEM de ter entrada: `testes/test_ajuda.py` falha se faltar.

Texto: frases curtas, na segunda pessoa, com o passo que o dev da. Nada de "considere" ou "avalie": diga o que fazer.
Referencia a documento do depsnitch vai como caminho (`docs/camadas.md`), porque o relatorio circula fora do repositorio.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Ajuda:
    o_que: str                                   # o que o achado quer dizer, em uma ou duas frases
    por_que: str                                 # o que acontece se ficar como esta
    como: tuple[str, ...]                        # os passos, na ordem
    ler: tuple[str, ...] = field(default=())     # onde ler mais: caminhos na documentacao do depsnitch


# ------------------------------------------------------------------ regras que o proprio depsnitch emite
POR_REGRA: dict[str, Ajuda] = {
    # ---- build e testes (gate G1)
    "build-quebrado": Ajuda(
        "O produto não compila no commit analisado: o compilador do C# devolveu erro.",
        "Sem build não há o que testar nem o que entregar, e as outras verificações que dependem do binário não rodam.",
        ("Rode `dotnet build` na raiz, na mesma branch, e leia o primeiro `error CS`: os seguintes costumam ser consequência dele.",
         "Corrija, faça commit e rode o depsnitch de novo. O depsnitch olha o que está commitado, não o que está só salvo."),
        ("docs/referencia.md, seção 5, \"G1: build e testes\"",)),
    "teste-vermelho": Ajuda(
        "Ao menos um teste automatizado falhou.",
        "Teste vermelho é o produto dizendo que um comportamento esperado mudou. Mergear assim esconde a quebra de quem vier depois.",
        ("Rode `dotnet test` no projeto indicado e leia a mensagem do teste que falhou.",
         "Decida o que está errado: o código (corrija o código) ou a expectativa (corrija o teste, e diga no merge request por quê).",
         "Não desligue o teste para passar. Se ele é instável, abra um card e marque com `Skip` e o número do card."),
        ("docs/referencia.md, seção 5, \"G1: build e testes\"",)),
    "build-nao-executou": Ajuda(
        "O build não chegou a compilar o código: falhou antes, sem erro de C#. O caso típico é o restore de pacotes sem rede (`NU1301`).",
        "O depsnitch não sabe se o produto compila. Por isso o gate fica \"não executado\", e não \"aprovado\".",
        ("Leia a mensagem do achado: ela traz a primeira linha de erro.",
         "Se for restore (`NU13xx`), confira a rede e o `nuget.config`, e rode `dotnet restore` à mão.",
         "Rode o depsnitch de novo."),
        ("docs/referencia.md, seção 5, \"G1: build e testes\"",)),
    "teste-nao-executou": Ajuda(
        "Os testes não rodaram até o fim: o `dotnet test` não deixou o arquivo de resultado (TRX), ou estourou o tempo.",
        "Sem o resultado não dá para dizer se os testes passam. O gate fica \"não executado\".",
        ("Rode `dotnet test` no projeto indicado e veja se o processo de teste sobe.",
         "Se demora demais, aumente o tempo em `timeouts` no `.depsnitch.yml`, ou investigue o teste lento.",
         "Se o detalhe fala em Microsoft.Testing.Platform: o projeto usa o executor novo de testes e não gravou o resultado. "
         "Com MSTest ou NUnit, acrescente o pacote `Microsoft.Testing.Extensions.TrxReport` ao projeto de teste."),
        ("docs/referencia.md, seção 5, \"G1: build e testes\"", "docs/junit.md, \"O executor novo de testes do .NET\"")),
    "zero-testes": Ajuda(
        "O projeto de teste rodou e executou zero testes.",
        "Um projeto de teste que não testa nada passa sempre. O gate não aceita isso como aprovação.",
        ("Confira se os testes têm o atributo do framework (`[Fact]`, `[Test]`, `[TestMethod]`) e se a classe é pública.",
         "Confira se o adaptador do framework está referenciado no `.csproj` (por exemplo `xunit.runner.visualstudio`)."),
        ("docs/referencia.md, seção 5, \"G1: build e testes\"",)),
    "teste-fora-do-perfil": Ajuda(
        "O repositório tem um projeto de teste que não está na lista `dotnet.test_projects` do `.depsnitch.yml`.",
        "Esse projeto não rodou. O depsnitch não finge que rodou: o gate fica \"não executado\".",
        ("Acrescente o projeto em `dotnet.test_projects`, ou apague a chave: sem ela, o depsnitch roda todo projeto de teste que achar.",),
        ("docs/referencia.md, seção 3, \"Perfil\"",)),
    "teste-ausente-no-clone": Ajuda(
        "O `.depsnitch.yml` lista um projeto de teste que não existe no commit analisado.",
        "O teste que o perfil promete não rodou.",
        ("Confira o caminho em `dotnet.test_projects`: ele é relativo à raiz do repositório.",
         "Se o projeto foi renomeado ou apagado, atualize a lista no mesmo merge request."),
        ("docs/referencia.md, seção 3, \"Perfil\"",)),
    "sem-projeto-de-teste": Ajuda(
        "O repositório é .NET e não tem nenhum projeto de teste.",
        "Sem teste, o gate de build e testes não tem como aprovar: ele não confunde \"não há teste\" com \"os testes passam\".",
        ("Crie um projeto de teste (`dotnet new xunit`) com ao menos um teste do caminho principal do produto.",
         "Para o depsnitch, projeto de teste é o `.csproj` que referencia `Microsoft.NET.Test.Sdk`."),
        ("docs/referencia.md, seção 5, \"G1: build e testes\"",)),

    # ---- cobertura de teste
    "cobertura-com-teste-falhando": Ajuda(
        "Os testes deste projeto falharam enquanto a cobertura era medida.",
        "Teste que falha para no meio e executa menos código. A cobertura desta corrida está menor do que seria com os testes passando.",
        ("Corrija os testes que falharam: eles estão listados na mesma aba, no grupo `teste-vermelho`.",
         "Rode de novo. Só compare a cobertura de duas corridas quando as duas tiveram os testes passando."),
        ("docs/cobertura.md",)),
    "cobertura-nao-medida": Ajuda(
        "A cobertura deste projeto de teste não foi medida.",
        "O número de cobertura da corrida não inclui o que só este projeto de teste exercita. Ele está menor do que o real.",
        ("Leia o motivo no título do achado.",
         "\"sem binário compilado\": o projeto não compilou; veja o build.",
         "\"passou do tempo\": algum teste não termina; rode os testes do projeto sozinhos para achar qual.",
         "\"o coverlet não gravou a cobertura\": abra `brutos/` na pasta da corrida e leia a saída do coverlet deste projeto."),
        ("docs/cobertura.md, \"O que fazer quando...\"",)),

    # ---- licencas
    "licenca-copyleft": Ajuda(
        "Um pacote do produto usa uma licença copyleft forte (da família GPL ou AGPL).",
        "Esse tipo de licença pode exigir que o código do produto que a incorpora seja aberto nos mesmos termos. "
        "Em produto entregue a cliente, a decisão é jurídica, não técnica.",
        ("Não decida sozinho: leve o nome do pacote e a licença para a Arquitetura.",
         "Enquanto espera, veja se há um pacote equivalente com licença permissiva (MIT, Apache-2.0, BSD).",
         "Se o pacote só é usado em teste ou em ferramenta de build, diga isso: muda a análise."),
        ("docs/referencia.md, seção 4, \"Etapas\"",)),
    "licenca-desconhecida": Ajuda(
        "Um pacote declara a licença com um texto que não identifica nenhuma licença conhecida.",
        "Sem saber a licença não dá para saber se o produto pode distribuir o pacote.",
        ("Abra a página do pacote no nuget.org e ache o arquivo de licença ou o repositório de origem.",
         "Anote qual é a licença no card, ou troque o pacote se não houver nenhuma."),
        ("docs/referencia.md, seção 4, \"Etapas\"",)),

    # ---- arquitetura
    "ciclo-de-namespace": Ajuda(
        "Estes namespaces dependem uns dos outros em círculo: A usa B, e B usa A (direto ou passando por outros).",
        "Nenhum deles pode ser entendido, testado ou movido sem os outros. Um ciclo cresce: cada tipo novo num deles herda a amarra.",
        ("Na aba Arquitetura, seção Estrutura, ache na matriz a célula vermelha com ↺ entre os dois namespaces: ela diz quantos tipos fazem a ligação para trás.",
         "Corte essa ligação: mova o tipo para o namespace de quem o usa, crie uma interface no namespace mais básico, ou passe o dado por parâmetro.",
         "Se o ciclo já existia, ele não reprova a sua branch. Só o namespace que entra em ciclo agora reprova, e só com o gate G3."),
        ("docs/arquitetura.md, \"Ciclo novo: o que a sua branch mudou\"",)),
    "dotnet-sem-suporte": Ajuda(
        "O projeto foi feito para uma versão do .NET que a Microsoft parou de manter.",
        "Versão sem suporte não recebe correção de segurança: a falha descoberta hoje fica aberta para sempre. "
        "Não é um pacote que se troca; é a base em que o produto roda.",
        ("Escolha a versão de destino: a mais nova que o achado lista como \"com suporte\".",
         "Troque `<TargetFramework>` no `.csproj`, em todos os projetos da solution de uma vez.",
         "Atualize os pacotes `Microsoft.*` que acompanham a versão, e a imagem base do `Dockerfile`, se houver.",
         "Rode `dotnet build` e `dotnet test`.",
         "Não dá para subir agora? É decisão de produto: leve para a Arquitetura."),
        ("docs/dotnet-sem-suporte.md, \"Como corrigir\"",)),
    "dependencia-proibida": Ajuda(
        "Um tipo de uma camada usa um tipo de outra camada, e o `.depsnitch.yml` deste repositório proíbe essa dependência.",
        "É o desenho combinado pelo time sendo furado. Cada ligação a mais torna mais caro voltar ao desenho.",
        ("Na aba Arquitetura, seção Camadas e regras, abra \"Ver as ligações\" da regra: cada linha diz quem usa, o que usa e o arquivo.",
         "As marcadas como **nova** são da sua branch. Desfaça: crie uma interface na camada que usa (ou no domínio), implemente na outra e injete.",
         "Se o tipo precisa mesmo quebrar a regra (o ponto de montagem da injeção de dependência, por exemplo), declare a exceção no `.depsnitch.yml`, com o motivo."),
        ("docs/camadas.md, \"A regra quebrou. E agora?\" e \"Abrir uma exceção\"",)),
}

# ------------------------------------------------------------------ familias: as regras das ferramentas
SEGREDO = Ajuda(
    "O histórico do repositório tem uma credencial: senha, token ou chave.",
    "Quem tem acesso ao repositório tem a credencial. **Apagar do código não resolve:** ela continua nos commits antigos, e continua valendo.",
    ("Troque a credencial no serviço que a emitiu (rotacione). É isso que a invalida.",
     "Tire o valor do código: use variável de ambiente ou o cofre de segredos do ambiente.",
     "Depois de rotacionar, registre o achado no `.gitleaksignore`, com o número do card na linha de cima, por merge request."),
    ("docs/referencia.md, seção 6, \"Segredos: .gitleaksignore, baseline e rotação\"",))

PACOTE_VULNERAVEL = Ajuda(
    "O produto usa uma versão de pacote com vulnerabilidade conhecida e publicada.",
    "A falha é pública: quem ataca sabe o pacote, a versão e, muitas vezes, como explorar.",
    ("Veja a linha do achado, abaixo: quando o depsnitch achou a versão que corrige, ela traz \"Corrige na\" e o comando pronto. Copie e rode.",
     "Sem \"Corrige na\": abra o aviso (o link está no identificador, acima), ache a versão que corrige (\"Patched versions\") "
     "e rode `dotnet add <projeto> package <pacote> --version <versão corrigida>`.",
     "Se o pacote não está no seu `.csproj`, ele vem por outro pacote. Atualize o pacote que o traz, ou referencie a versão corrigida direto.",
     "Rode os testes: mudança de versão maior pode quebrar o que usa o pacote."),
    ("docs/pacote-vulneravel.md, \"Como ler a linha do achado\"", "docs/referencia.md, seção 4, \"Etapas\""))

ROSLYN = Ajuda(
    "O analisador do .NET apontou um trecho que quebra uma regra de qualidade ou de segurança do código.",
    "Cada regra tem o seu motivo. A documentação da regra (o link está no identificador, acima) diz qual é e mostra o código errado e o certo.",
    ("Abra a documentação da regra e vá em \"How to fix violations\".",
     "Corrija no arquivo e na linha indicados.",
     "Se for falso positivo, suprima só aquele ponto, com a justificativa escrita: "
     "`[SuppressMessage(\"categoria\", \"CAxxxx\", Justification = \"...\")]`. Supressão sem justificativa não passa na revisão."),
    ("docs/referencia.md, seção 4, \"Etapas\"",))

ROSLYN_SEGURANCA = Ajuda(
    "O analisador do .NET achou um padrão de código com risco de segurança: dado que vem de fora chegando a um ponto sensível, "
    "ou uso de criptografia fraca.",
    "É o tipo de trecho que vira injeção de SQL, de comando ou de script, ou dado mal protegido. A documentação da regra "
    "(o link está no identificador, acima) descreve o ataque.",
    ("Abra a documentação da regra e veja o exemplo de código vulnerável e o corrigido.",
     "Para dado que vem de fora: use parâmetro na consulta, em vez de montar o texto; valide e codifique na saída.",
     "Para criptografia: troque o algoritmo pelo que a regra recomenda.",
     "Não suprima por conta própria. Se parecer falso positivo, leve o caso para a Arquitetura, que decide e aciona quem for preciso."),
    ("docs/referencia.md, seção 4, \"Etapas\"",))

SEMGREP = Ajuda(
    "O semgrep achou no código do front um padrão que a regra marca como arriscado ou errado.",
    "A página da regra (o link está no identificador, acima) explica o risco e mostra o padrão.",
    ("Abra a página da regra e compare com o trecho indicado.",
     "Corrija no arquivo e na linha indicados.",
     "Se for falso positivo, suprima só aquela linha com `// nosemgrep: <id da regra>`, dizendo o motivo no comentário."),
    ("docs/referencia.md, seção 4, \"Etapas\"",))

# desde 08/12/2026 (ADR-0063) o front e lido pelo Opengrep, com as regras do proprio depsnitch
OPENGREP = Ajuda(
    "O Opengrep achou no código do front um trecho que uma regra do depsnitch marca como risco de segurança.",
    "A mensagem do achado diz o risco e o que fazer. Quando a regra é de fluxo de dado, o dado que entrou pela "
    "requisição ou pela URL chega até a linha indicada, mesmo passando por outra função do mesmo arquivo.",
    ("Leia a mensagem e siga o caminho do dado até a linha indicada.",
     "Corrija como a mensagem orienta: parâmetro na consulta, sanitização antes do HTML, lista do que é permitido.",
     "Se for falso positivo, suprima só aquela linha com `// nosemgrep: <id da regra>`, dizendo o motivo no comentário. "
     "Na dúvida, leve o caso para a Arquitetura."),
    ("docs/sast.md",))

_REGRA_DE_SEGURANCA_DO_ROSLYN = re.compile(r"CA(2100|3\d{3}|5\d{3})$")
_REGRA_DO_ROSLYN = re.compile(r"CA\d{4}$")
_AVISO_DE_PACOTE = re.compile(r"(GHSA-|CVE-|[A-Za-z]+-\d{4}-)")


def de_seguranca(regra: str, ferramenta: str = "") -> bool:
    """A regra de analise de codigo e de seguranca? Serve para o relatorio separar seguranca de qualidade e estilo.

    No analisador do .NET, sao as familias que a Microsoft publica como "Security": CA2100, CA3xxx e CA5xxx.
    No semgrep e no opengrep, a regra diz no proprio identificador (`...security...`). O que nao cai em nenhum dos dois e
    tratado como qualidade: errar para esse lado so deixa o achado na lista maior, nao o esconde.
    """
    if _REGRA_DE_SEGURANCA_DO_ROSLYN.match(regra or ""):
        return True
    return ferramenta in ("semgrep", "opengrep") and ".security." in f".{(regra or '').lower()}."


def para(categoria: str, regra: str = "", ferramenta: str = "") -> Ajuda | None:
    """A ajuda para um achado, ou None quando o catalogo nao tem o que dizer sobre ele."""
    if regra in POR_REGRA:
        return POR_REGRA[regra]
    if categoria == "segredos":
        return SEGREDO
    if categoria == "dependencias" or _AVISO_DE_PACOTE.match(regra):
        return PACOTE_VULNERAVEL
    if _REGRA_DE_SEGURANCA_DO_ROSLYN.match(regra):
        return ROSLYN_SEGURANCA
    if _REGRA_DO_ROSLYN.match(regra):
        return ROSLYN
    if ferramenta == "opengrep":
        return OPENGREP
    if ferramenta == "semgrep":                 # corrida de antes de 08/12/2026
        return SEMGREP
    return None
