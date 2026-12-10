# Como contribuir com o depsnitch

Obrigado por querer ajudar. Este guia leva do clone ao pull request: como preparar a máquina, rodar a suíte, o que a casa pede num PR e como abrir uma issue que dá para reproduzir.

A documentação e o código do depsnitch estão em português. Escreva a issue e o PR em português também; se não der, inglês serve.

## 1. Preparar a máquina

| precisa | para quê | conferir |
|---|---|---|
| Git | clonar e rodar a suíte (vários testes criam repositórios de teste) | `git --version` |
| Python 3.11 ou mais novo | o depsnitch e a suíte | `python --version` |
| rede, na primeira vez | a suíte baixa o Opengrep da página oficial e confere o SHA-256 | |

Para **rodar a suíte** não precisa de Docker nem do SDK do .NET: ela reproduz respostas gravadas das ferramentas. Eles só são necessários para regravar essas respostas (seção 4) ou para usar o depsnitch de verdade ([`docs/guia-rapido.md`](docs/guia-rapido.md)).

## 2. Clonar e rodar a suíte

```text
git clone https://github.com/TheBolyAi/depsnitch.git
cd depsnitch
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt        (no Linux e no macOS: .venv/bin/python)
.venv\Scripts\python -m pytest
```

A suíte inteira roda em um ou dois minutos e tem de terminar **sem falha**. Dois testes saem pulados (`s`) se você não pedir: o que compila o extrator com o SDK do .NET (`DEPSNITCH_TESTE_DOTNET=1`) e o que roda a suíte num contêiner Linux (`DEPSNITCH_TESTE_LINUX=1`, precisa de Docker). `pytest -rs` mostra os pulados e o motivo. Antes de abrir o PR, rode a suíte inteira, não só os testes do que você mexeu.

Como a suíte funciona, as gravações e os golden: [`testes/LEIAME.md`](testes/LEIAME.md).

## 3. O que a casa pede num PR

**Um assunto por PR.** Correção e melhoria em PRs separados. PR pequeno é revisado mais rápido.

**Teste junto.** Toda mudança de comportamento vem com um teste que falhava antes dela. Correção de bug: primeiro o teste que reproduz, depois a correção. Regra de SAST nova ou alterada: exemplos em `testes/regras_sast/`, com `ruleid:` (tem de achar) e `ok:` (não pode achar).

**Documentação junto.** O que muda para quem usa muda em `docs/` no mesmo PR. O README só aponta; o detalhe fica em `docs/`.

**Exemplos fictícios.** Em código, testes, documentação e fotos, use a "Loja" (`Loja.Pedidos`, `Loja.Estoque`): nada de nome de empresa, produto, pessoa, máquina ou caminho de usuário. Segredo de teste é gerado na hora e é falso; nunca cole um valor real, nem expirado.

**As três regras do depsnitch valem para o código dele** ([`README.md`](README.md), "As três regras da casa"):

1. ferramenta que não rodou nunca vira "zero achados": a etapa diz que não rodou e por quê;
2. o relatório diz o que não foi olhado;
3. nada pessoal sai: valor de segredo, autor de commit, nome de usuário e caminho local ficam fora do relatório e dos arquivos da corrida.

**Versões fixas.** Ferramenta de fora entra com versão e SHA-256 conferidos (veja `depsnitch/opengrep.py` e `imagem/Dockerfile`). Pacote Python novo entra pinado em `requirements.txt`.

**Decisão de desenho.** Se o PR muda uma regra do depsnitch (o que reprova, o formato do `.depsnitch.yml`, o formato do JSON da corrida), explique no PR o que muda, por quê e o que foi descartado. Quem mantém o projeto registra a decisão.

**Mensagem de commit.** No formato `tipo(escopo): o que mudou`, em português, sem acento no título se preferir: `fix(sast): o update do hash nao e o do banco`. Tipos: `feat`, `fix`, `docs`, `test`, `chore`, `refactor`. Cite a issue no corpo (`#12`).

## 4. Quando a resposta de uma ferramenta muda

Se o seu PR muda o comando que o depsnitch passa a uma ferramenta (gitleaks, osv-scanner, Opengrep, `dotnet`), as gravações dos cenários de teste deixam de servir. Regrave com Docker ligado, o SDK do .NET instalado e rede:

```text
.venv\Scripts\python -m testes.gravar fx-main
```

Toda regravação muda arquivos em `testes/gravacoes/` e `testes/golden/`. Diga no PR o que mudou neles e por quê. Para a estrutura .NET das fixtures de arquitetura: `python -m testes.gravar_estrutura` (precisa só do SDK do .NET).

## 5. Abrir uma issue

Use um dos modelos (**Problema** ou **Ideia**) ao abrir a issue. Para um problema, o que mais ajuda:

- a versão do depsnitch (a linha "Com o que esta corrida rodou", no fim do relatório, ou `git log -1` na pasta do depsnitch);
- o que você rodou e o que esperava;
- a saída do terminal e, se puder, o trecho do `.depsnitch.yml`;
- um repositório mínimo que reproduz, com nomes fictícios.

Não anexe o relatório de um produto de verdade: ele traz nomes, caminhos e achados do produto.

**Falha de segurança no próprio depsnitch** não vai em issue pública. Use o aviso privado do GitHub: aba **Security**, **Report a vulnerability**.

## 6. Abrir o pull request

1. Crie uma branch a partir da `main` (`fix/descricao-curta`, `feat/descricao-curta`).
2. Rode a suíte inteira.
3. Abra o PR contra a `main` e preencha o modelo: o que muda, por quê, como foi testado e o que **não** foi testado.

## Licença

O depsnitch é MIT ([`LICENSE`](LICENSE)). Ao abrir um PR, você concorda que a sua contribuição entra sob a mesma licença.
