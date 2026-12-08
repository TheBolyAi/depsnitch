# Testes do depsnitch (Onda 0: rede de segurança)

A Onda 0 congela o que o depsnitch conclui **hoje** a partir das respostas das ferramentas, inclusive o
que está errado. As ondas seguintes mudam o comportamento de propósito, e cada mudança aparece no diff
de um teste ou de um golden, listada antes em `golden/CONHECIDOS.md`.

## Rodar

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

O pytest **não precisa** de Docker, SDK .NET nem rede: ele só reproduz respostas gravadas.

## Gravar (só quando um cenário ou uma ferramenta mudar)

```powershell
.venv\Scripts\python -m testes.gravar                     # os 4 cenários
.venv\Scripts\python -m testes.gravar fx-main             # só um
.venv\Scripts\python -m testes.gravar --sem-golden fx-main
```

Precisa de Docker ligado, do SDK .NET e de rede (NuGet, download do opengrep na primeira vez, base do osv), **fora do
proxy**. Se gravar com a rede quebrada, o erro de rede fica congelado como se fosse o normal.

Toda regravação muda `gravacoes/` e `golden/`. A diferença precisa ser explicada no commit.

## Peças

| arquivo | o quê |
|---|---|
| `gravacao.py` | o seam: troca `rodar`/`tem_executavel` em `nucleo` **e** em `ferramentas` (que importa por nome). A chave é o comando normalizado (caminhos → `<ALVO>`, `<SAIDA>`, `<HOME>`...). Chamada não gravada → `GravacaoAusente`. Na gravação, redige segredo e token e troca o usuário por `<USUARIO>`; o `salvar()` se recusa se sobrar algum |
| `fixtures/criar_fx.py` | gera a fixture num caminho com espaço e acento, com tokens **falsos** aleatórios a cada corrida |
| `cenarios.py` | `fx-main`, `fx-quebrado-cs`, `fx-env-vaza` e `fx-falhas` (F1-F6 da Fase 1: imagem inexistente, sem rede, C# quebrado, `dotnet` em pt-BR) |
| `golden/extrair.py` | HTML → estrutura do golden. `modo="contagens"` serve para repositório real, porque nunca guarda `arquivo:linha` |
| `gravar.py` | grava numa pasta e gera o golden **reproduzindo** em outra, para provar que os caminhos são independentes |
| `test_golden.py` | golden por cenário; toda chamada gravada foi usada; `token_visivel=0` no env-vaza (o build do produto não enxerga o token); gravação sem segredo e sem caminho do perfil |
| `test_gravacao.py` | o próprio seam |
| `test_funcoes_puras.py` | severidade, licenças, decodificação, duração, máscara e regex do Roslyn. O que está errado hoje é marcado `CONHECIDO:` |
| `golden/CONHECIDOS.md` | cada comportamento errado congelado, com o achado e a onda que corrige |

## Regras

- Nenhum segredo real em fixture, gravação ou golden. Os tokens da fixture são gerados na hora e
  redigidos antes de salvar.
- Golden de repositório real: só contagens, nunca o local de um segredo.
- Fora do seam: o `ganchos/pre-push` (shell). O critério dele é da Onda 1.

## Conferir no Linux (só quando o extrator em C# mudar)

O depsnitch roda numa imagem Linux. Depois de mexer em `estrutura/`, confira que o resultado é o mesmo lá:

```powershell
.venv\Scripts\python -m testes.gravar_estrutura
$env:DEPSNITCH_TESTE_LINUX = "1"; .venv\Scripts\python -m pytest testes/test_linux.py
```

Precisa de Docker ligado e de rede. O teste compila a fixture e o extrator num contêiner do SDK do .NET e exige
um `estrutura.json` idêntico, byte a byte, ao gravado no repositório.
