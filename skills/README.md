# Skills do depsnitch para agentes de IA

Uma **skill** é um conjunto de instruções que um agente de IA (Claude Code, por exemplo) segue para fazer uma tarefa do jeito certo. As skills daqui ensinam o agente a usar o depsnitch num projeto seu.

| skill | o que o agente faz com ela | quando usar |
|---|---|---|
| [`configurar-depsnitch`](configurar-depsnitch/SKILL.md) | cria o `.depsnitch.yml` do projeto conversando com você: lê o repositório, pergunta só o que é decisão, escreve o arquivo, valida, roda a primeira análise e entrega um resumo | o projeto ainda não tem `.depsnitch.yml`, ou você quer revisar o que tem |
| [`merge-review`](merge-review/SKILL.md) | revisa um merge antes de integrar, com veredito de aprova ou reprova, medindo com o depsnitch | antes de aprovar um merge request. É um modelo: troque os exemplos pelos do seu produto |

## Antes de começar

1. **O depsnitch instalado na sua máquina.** O agente usa o depsnitch para validar o arquivo e rodar a primeira análise. Instale pela linha de comando: [`docs/download.md`](../docs/download.md), "Linha de comando". Guarde a pasta em que você clonou: o agente vai perguntar por ela se não achar sozinho.
2. **Um agente que leia skills.** No Claude Code, as skills ficam numa pasta `.claude/skills`. Em outro agente, use a pasta de instruções dele: o `SKILL.md` é Markdown comum.
3. **O repositório do projeto** clonado na máquina, com permissão sua para o agente criar uma branch nele.

## Baixar a skill

O repositório é público: não precisa de conta.

**Com git (Windows, PowerShell)**, baixando só a pasta das skills:

```powershell
git clone --depth 1 --filter=blob:none --sparse https://github.com/TheBolyAi/depsnitch.git "$env:TEMP\depsnitch-skills"
git -C "$env:TEMP\depsnitch-skills" sparse-checkout set skills
```

**Com git (Linux, macOS, Git Bash):**

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/TheBolyAi/depsnitch.git /tmp/depsnitch-skills
git -C /tmp/depsnitch-skills sparse-checkout set skills
```

**Sem git:** na página do repositório no GitHub, **Code > Download ZIP**, e extraia. A pasta é `skills/configurar-depsnitch`.

## Instalar

Copie a pasta **inteira** da skill (o `SKILL.md` e o que está ao lado dele) para a pasta de skills do agente.

| quer a skill | copie para |
|---|---|
| só neste projeto | `<repositório do projeto>\.claude\skills\configurar-depsnitch\` |
| em todos os projetos da sua máquina | `%USERPROFILE%\.claude\skills\configurar-depsnitch\` (no Linux e no macOS, `~/.claude/skills/configurar-depsnitch/`) |

No PowerShell, de dentro do repositório do projeto:

```powershell
New-Item -ItemType Directory -Force .claude\skills | Out-Null
Copy-Item -Recurse -Force "$env:TEMP\depsnitch-skills\skills\configurar-depsnitch" .claude\skills\
```

O `SKILL.md` tem de ficar **direto** dentro de `configurar-depsnitch` (`.claude\skills\configurar-depsnitch\SKILL.md`), não numa pasta a mais. Abra uma sessão nova do agente depois de copiar.

**Versionar ou não a skill no projeto:** se ela ficar em `.claude/skills` do repositório, o time inteiro ganha a skill pelo git. Se não quiser, ponha `.claude/skills/configurar-depsnitch/` no `.gitignore` do projeto, ou instale na pasta do usuário.

## Usar

De dentro do repositório do projeto, abra o agente e peça:

> configura o depsnitch neste projeto

O que acontece, em ordem:

1. **O agente lê o repositório**, sem mudar nada: a solution, os projetos de teste, o front, as versões do .NET e os nomes dos projetos.
2. **Ele mostra o que achou e faz perguntas numeradas**, cada uma com a sugestão dele. Responda "ok" para aceitar todas, ou corrija só o número que quiser. As perguntas, e o porquê de cada uma, estão em [`configurar-depsnitch/perguntas.md`](configurar-depsnitch/perguntas.md). As principais:
   - quais projetos de teste rodam numa máquina comum (os que precisam de banco ou de outro serviço ficam de fora);
   - se o depsnitch só **mostra** ou já **barra** o merge, e com quais verificações;
   - quais são as camadas do projeto e que dependência entre elas o time proíbe.
3. **Ele cria uma branch, escreve o `.depsnitch.yml`, valida com o `depsnitch doutor` e faz o commit.** Não envia nada ao servidor e não abre merge request sem você pedir.
4. **Ele roda a primeira análise** e corrige o que for de configuração.
5. **Se a análise achar senha ou token no histórico**, ele para e pergunta o que fazer: quem vai trocar, qual o card e até quando. Ele nunca esconde segredo sozinho.
6. **Ele entrega um resumo:** o que foi configurado, o resultado da análise, o que depende de você e o que falta instalar na máquina.

Leva uns 15 minutos, quase todos esperando o build e os testes do projeto.

## Depois

- Leia o resumo do agente e o relatório da análise (o caminho está no resumo).
- Revise o `.depsnitch.yml` na branch: cada bloco tem um comentário dizendo por que está ali.
- Abra o merge request da branch, quando estiver de acordo.
- Para rodar de novo sem o agente: `python -m depsnitch executar`, de dentro do repositório (pela pasta do depsnitch), ou pelo app de desktop ([`docs/download.md`](../docs/download.md)).

## Deu problema

| aconteceu | o que fazer |
|---|---|
| o agente não usa a skill | confira o caminho (`.claude\skills\configurar-depsnitch\SKILL.md`) e abra uma sessão nova. Ou peça pelo nome: "use a skill configurar-depsnitch" |
| o agente diz que não achou o depsnitch | diga a pasta em que você clonou o depsnitch, ou defina a variável `DEPSNITCH_RAIZ` com ela |
| o `doutor` aponta `falta` na máquina (SDK, Docker, runtime) | instale o que ele diz e peça ao agente para seguir. É da máquina, não do arquivo |
| a análise reprovou por teste vermelho ou build quebrado | não é configuração: é o estado do projeto. O agente lista no resumo |
| o agente e a mensagem do depsnitch discordam | vale a mensagem do depsnitch. Avise a Arquitetura, para a skill ser corrigida |

## Atualizar a skill

A skill acompanha as versões do depsnitch. Para atualizar, baixe de novo e copie por cima. As mudanças ficam no histórico do repositório, na pasta `skills/`.
