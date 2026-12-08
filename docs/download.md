# Baixar o depsnitch

Há três jeitos de ter o depsnitch na máquina. Todos analisam do mesmo jeito; muda só o que você instala.

| jeito | para quem | o que baixa |
|---|---|---|
| **App de desktop** (Windows) | quem prefere janela a terminal | o instalador, nas [versões publicadas](https://github.com/TheBolyAi/depsnitch/releases) |
| **Linha de comando** | quem roda no terminal ou numa esteira | o repositório, com `git clone` |
| **Imagem de contêiner** | quem não quer instalar Python nem SDK, só o Docker | `ghcr.io/thebolyai/depsnitch` |

O repositório é público: o app e a linha de comando se baixam sem conta. A imagem de contêiner ainda é **privada**: para baixar, sua conta do GitHub precisa de acesso à organização.

---

## App de desktop para Windows

**Versão atual:** 0.1.0, prévia. [Página da versão](https://github.com/TheBolyAi/depsnitch/releases/tag/app-v0.1.0).

| arquivo | tamanho | SHA-256 |
|---|---|---|
| `depsnitch-app_0.1.0_x64-setup.exe` | 2 MB | `a79388290c0a84995f289dab4fbd0ad1c320dfa45588f5279c8540b94df0f0e3` |

**O que a prévia ainda pede.** O app é a janela; quem analisa é o depsnitch da linha de comando. Nesta versão, ele precisa estar instalado na máquina, com o que ele pede (Python, SDK do .NET e Docker). Instale primeiro pela [linha de comando](#linha-de-comando), abaixo. A próxima versão do app leva tudo junto.

### Instalar

1. Baixe o instalador na página da versão.
2. Confira que o arquivo é o publicado. No PowerShell, na pasta do download:

   ```powershell
   (Get-FileHash .\depsnitch-app_0.1.0_x64-setup.exe -Algorithm SHA256).Hash
   ```

   Tem de dar o SHA-256 da tabela acima (o PowerShell mostra em maiúsculas; é o mesmo número). Se não der, não instale: avise a Arquitetura.
3. Rode o instalador. Ele instala só para o seu usuário, sem pedir administrador, em `%LOCALAPPDATA%\depsnitch app`, e cria o atalho no menu Iniciar.

   **O Windows pode avisar "O Windows protegeu o computador".** O instalador ainda não tem assinatura digital. Clique em **Mais informações** e depois em **Executar assim mesmo**, depois de conferir o SHA-256.

### Primeiro uso

1. Abra o **depsnitch app** pelo menu Iniciar.
2. Na primeira vez, ele não sabe onde está o depsnitch. Clique em **Indicar a pasta do depsnitch…** e escolha a pasta em que você clonou o repositório dele (a que tem a pasta `depsnitch` dentro). O app guarda a escolha.
3. Clique em **Conferir a máquina**. Resolva o que aparecer como `falta`.
4. Clique em **Escolher pasta…**, escolha o repositório do produto (com o `.depsnitch.yml` commitado) e clique em **Analisar**.

Como usar a janela: [`app.md`](app.md).

### Desinstalar

Pelo **Configurações > Aplicativos** do Windows, ou rodando `%LOCALAPPDATA%\depsnitch app\uninstall.exe`. O cache do depsnitch (`%LOCALAPPDATA%\depsnitch`) e os relatórios (`depsnitch\relatorios`, na sua pasta de usuário) não são apagados.

### Linux e macOS

O app ainda não tem instalador para Linux nem para macOS. Use a linha de comando ou a imagem.

---

## Linha de comando

```text
git clone https://github.com/TheBolyAi/depsnitch.git
cd depsnitch
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt        (no Linux: .venv/bin/python)
.venv\Scripts\python -m depsnitch doutor
```

O passo a passo completo, com o que instalar antes (Git, Python 3.11 ou mais novo, SDK do .NET, Docker): [`guia-rapido.md`](guia-rapido.md).

Para atualizar: `git pull` na pasta do depsnitch.

---

## Imagem de contêiner

```text
docker login ghcr.io
docker pull ghcr.io/thebolyai/depsnitch:<versão>
```

Tudo vem dentro da imagem: Python, SDK do .NET e as ferramentas. Na máquina, só o Docker. A imagem publicada é de 02/12/2026, anterior à análise do front com o Opengrep; a próxima publicação a traz. Como rodar e montar o repositório: [`imagem.md`](imagem.md).

---

## Configurar um projeto

Depois de instalado, o repositório do produto precisa de um `.depsnitch.yml`. Dois caminhos:

- à mão, pelo [`guia-rapido.md`](guia-rapido.md), passo 4;
- com um agente de IA, pela skill `configurar-depsnitch`: o agente lê o repositório, pergunta ao dono só o que é decisão e escreve o arquivo. O que baixar e como instalar: [`skills/README.md`](../skills/README.md).

## Versões publicadas

| versão | data | o que mudou |
|---|---|---|
| app 0.1.0 | 08/12/2026 | primeira prévia do app de desktop: escolher a pasta, conferir a máquina, analisar, cancelar e ver o relatório. Usa o depsnitch da máquina |
