# Baixar o depsnitch

Há três jeitos de ter o depsnitch na máquina. Todos analisam do mesmo jeito; muda só o que você instala.

| jeito | para quem | o que baixa |
|---|---|---|
| **App de desktop** (Windows e Linux) | quem prefere janela a terminal: traz o depsnitch, o Python e as ferramentas dentro | o instalador, nas [versões publicadas](https://github.com/TheBolyAi/depsnitch/releases) |
| **Linha de comando** | quem roda no terminal ou numa esteira | o repositório, com `git clone` |
| **Imagem de contêiner** | quem não quer instalar Python nem SDK, só o Docker | `ghcr.io/thebolyai/depsnitch` |

O repositório é público: o app e a linha de comando se baixam sem conta. A imagem de contêiner ainda é **privada**: para baixar, sua conta do GitHub precisa de acesso à organização.

---

## App de desktop para Windows

**Versão atual:** 0.4.0, prévia, com o depsnitch 2026.12.11. [Página da versão](https://github.com/TheBolyAi/depsnitch/releases/tag/v2026.12.11). Os instaladores saem do GitHub Actions, a partir do commit da versão.

| arquivo | tamanho | SHA-256 |
|---|---|---|
| `depsnitch-app_0.4.0_x64-setup.exe` | 64 MB | `644f3770a7965ca0b5c45d53bdd277ead364f68a5316faa0d1065c131a2d8bef` |

**O que vem dentro.** O depsnitch, um Python portátil e as ferramentas (gitleaks, osv-scanner e Opengrep), nas mesmas versões da linha de comando e conferidos pelo SHA-256. Não precisa de Python, de Docker nem de clonar nada.

**O que a máquina precisa ter:** o SDK do .NET do produto que você vai analisar (o depsnitch compila e testa o produto com ele) e o runtime do framework dos projetos de teste. O botão **Conferir a máquina** diz o que falta.

### Instalar

1. Baixe o instalador na página da versão.
2. Confira que o arquivo é o publicado. No PowerShell, na pasta do download:

   ```powershell
   (Get-FileHash .\depsnitch-app_0.4.0_x64-setup.exe -Algorithm SHA256).Hash
   ```

   Tem de dar o SHA-256 da tabela acima (o PowerShell mostra em maiúsculas; é o mesmo número). Se não der, não instale: avise a Arquitetura.
3. Rode o instalador. Ele instala só para o seu usuário, sem pedir administrador, em `%LOCALAPPDATA%\depsnitch app`, e cria o atalho no menu Iniciar.

   **O Windows pode avisar "O Windows protegeu o computador".** O instalador ainda não tem assinatura digital. Clique em **Mais informações** e depois em **Executar assim mesmo**, depois de conferir o SHA-256.

### Primeiro uso

1. Abra o **depsnitch app** pelo menu Iniciar.
2. Clique em **Conferir a máquina**. Resolva o que aparecer como `falta`.
3. Clique em **Escolher pasta…**, escolha o repositório do produto (com o `.depsnitch.yml` commitado) e clique em **Analisar**.

Quem já usa o depsnitch pela linha de comando e quer que o app use esse, em vez do que vem dentro dele: defina a variável `DEPSNITCH_RAIZ` com a pasta do clone ([`app.md`](app.md), "Onde o app acha o depsnitch").

Como usar a janela: [`app.md`](app.md).

### Desinstalar

Pelo **Configurações > Aplicativos** do Windows, ou rodando `%LOCALAPPDATA%\depsnitch app\uninstall.exe`. O cache do depsnitch (`%LOCALAPPDATA%\depsnitch`) e os relatórios (`depsnitch\relatorios`, na sua pasta de usuário) não são apagados.

### macOS

O app ainda não tem instalador para macOS. Use a linha de comando ou a imagem.

---

## App de desktop para Linux

**Versão atual:** 0.4.0, prévia, na mesma [página da versão](https://github.com/TheBolyAi/depsnitch/releases/tag/v2026.12.11) do Windows. Para Linux de 64 bits (x86-64). Testado no Ubuntu 24.04.

| arquivo | para quem | tamanho | SHA-256 |
|---|---|---|---|
| `depsnitch-app_0.4.0_amd64.deb` | Ubuntu, Debian e derivados: instala com o gerenciador de pacotes | 133 MB | `72b070827b11d4391ceb3432aec07b09dec76b351219642d2e9f7229dde9650d` |
| `depsnitch-app_0.4.0_amd64.AppImage` | as outras distribuições: um arquivo só, sem instalar | 164 MB | `55537b5e2b15bce28508b11c937321faeecd080cac8bd252ca5e6c6ea6a69d61` |

Vem dentro o mesmo que no Windows: o depsnitch, um Python portátil, o gitleaks, o osv-scanner e o Opengrep. Da máquina, o app precisa do SDK do .NET do produto e do WebKitGTK (o `.deb` instala o WebKitGTK sozinho).

### Instalar

1. Baixe o arquivo na página da versão.
2. Confira que é o publicado, na pasta do download:

   ```text
   sha256sum depsnitch-app_0.4.0_amd64.deb
   ```

   Tem de dar o SHA-256 da tabela acima. Se não der, não instale: avise a Arquitetura.
3. Instale:

   ```text
   sudo apt install ./depsnitch-app_0.4.0_amd64.deb          o .deb: abre pelo menu ou com depsnitch-app
   chmod +x depsnitch-app_0.4.0_amd64.AppImage               o AppImage: marca como executável e abre
   ./depsnitch-app_0.4.0_amd64.AppImage
   ```

   Se o AppImage não abrir por falta do FUSE (comum em contêiner), rode com `--appimage-extract-and-run`.

O primeiro uso é o mesmo do Windows: **Conferir a máquina**, **Escolher pasta…** e **Analisar**.

### Desinstalar

`sudo apt remove depsnitch-app`, ou apague o AppImage. O cache do depsnitch (`~/.cache/depsnitch`) e os relatórios (`~/depsnitch/relatorios`) não são apagados.

---

## Linha de comando

**Com o pipx** (o jeito mais simples): instala o depsnitch num ambiente só dele e deixa o comando `depsnitch` no PATH.

```text
pipx install git+https://github.com/TheBolyAi/depsnitch.git
depsnitch --version
depsnitch doutor
```

Para fixar uma versão, use a tag dela (`...depsnitch.git@v2026.12.11`), ou baixe o arquivo `depsnitch-<versão>-py3-none-any.whl` da página da versão e rode `pipx install depsnitch-<versão>-py3-none-any.whl`. Para atualizar: `pipx upgrade depsnitch`. O pacote ainda não está no PyPI. Se não tiver o pipx: `python -m pip install --user pipx` e `python -m pipx ensurepath`.

Instalado assim, o depsnitch é o mesmo da pasta clonada: as ferramentas de fora (gitleaks, osv-scanner) continuam rodando no Docker, e o SDK do .NET é o da máquina.

**Com a pasta clonada** (para quem vai mexer no depsnitch):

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

Tudo vem dentro da imagem: Python, SDK do .NET, as ferramentas e o Opengrep da análise do front. Na máquina, só o Docker. Publicada em 11/12/2026, nas tags `main` e `ee1b3493864f` (depsnitch 2026.12.11). Como rodar e montar o repositório: [`imagem.md`](imagem.md).

---

## Configurar um projeto

Depois de instalado, o repositório do produto precisa de um `.depsnitch.yml`. Dois caminhos:

- à mão, pelo [`guia-rapido.md`](guia-rapido.md), passo 4;
- com um agente de IA, pela skill `configurar-depsnitch`: o agente lê o repositório, pergunta ao dono só o que é decisão e escreve o arquivo. O que baixar e como instalar: [`skills/README.md`](../skills/README.md).

## Versões publicadas

| versão | data | o que mudou |
|---|---|---|
| depsnitch 2026.12.11 e app 0.4.0 | 11/12/2026 | o mapa até o método; explorar (mapa e matriz lado a lado, métricas da seleção, link do ponto selecionado); buscar no código por formulário; método async e iterador sem complexidade no binário. Instaladores gerados no GitHub Actions |
| depsnitch 2026.12.10 e app 0.3.0 | 10/12/2026 | instalar com pipx; código duplicado e arquivos que mudam juntos; Vue e Svelte; testes do módulo fora da pasta dele; correções do SAST do front e do extrator. Windows, Linux, wheel e imagem do mesmo commit |
| app 0.2.0 para Linux | 08/12/2026 | o mesmo 0.2.0, em `.deb` e AppImage |
| app 0.2.0 | 08/12/2026 | o app traz o depsnitch, um Python portátil e as ferramentas dentro: não precisa de Python, de Docker nem do repositório clonado |
| app 0.1.0 | 08/12/2026 | primeira prévia do app de desktop: escolher a pasta, conferir a máquina, analisar, cancelar e ver o relatório. Usa o depsnitch da máquina |
