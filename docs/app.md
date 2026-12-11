# O app de desktop

**Para que serve.** Usar o depsnitch sem terminal: uma janela para Windows e Linux que escolhe a pasta do repositório, confere a máquina, roda a análise e mostra o relatório. É o mesmo depsnitch da linha de comando. O app não analisa nada sozinho: ele chama `python -m depsnitch` e mostra o que sai.

**Estado.** Fatia 1 de 4 (Feature AB#11070):

| fatia | o quê | estado |
|---|---|---|
| 1 | janela: escolher a pasta, conferir a máquina, analisar, cancelar, ver o relatório | feita |
| 2 | o app leva junto o Python, o depsnitch e as ferramentas: instala e roda sem nada na máquina e sem Docker | feita (0.2.0: AB#64 e AB#65 no Windows, AB#66 no Linux) |
| 3 | navegação como a do NDepend: grafo, matriz e métricas lado a lado | a fazer |
| 4 | busca em código | a fazer |

Desde a 0.2.0, o app traz dentro dele o depsnitch, um Python portátil e o gitleaks, o osv-scanner e o Opengrep. Da máquina, ele precisa só do SDK do .NET (com ele o produto é compilado e testado). O botão **Conferir a máquina** diz o que falta.

## Usar

1. Abra o app e clique em **Escolher pasta…**. A pasta precisa ser um repositório git com o arquivo `.depsnitch.yml` ([`guia-rapido.md`](guia-rapido.md)). Sem ele, o app diz o que falta e não deixa analisar.
2. Na primeira vez, clique em **Conferir a máquina**. É o `depsnitch doutor` ([`doutor.md`](doutor.md)).
3. Clique em **Analisar**. À esquerda, cada etapa aparece quando começa e quando termina, com o estado, os achados e o tempo; embaixo, a saída do depsnitch, como no terminal.
4. No fim, o relatório abre dentro da janela, com o veredito em cima. **Abrir no navegador** abre o mesmo arquivo no navegador da máquina; **Mostrar a pasta da corrida** abre a pasta com o `envelope.json`, os `brutos/` e o `junit.xml`.

**Cancelar** para a análise e tudo o que ela chamou (o `dotnet`, o `docker`, o `opengrep`) e apaga a cópia temporária do repositório, que tem o histórico inteiro. Se a cópia não puder ser apagada, o app diz o caminho, para você apagar à mão.

O app lembra a última pasta escolhida.

**Pela linha de comando:**

```text
depsnitch-app C:\repos\loja               abre com a pasta escolhida
depsnitch-app --analisar C:\repos\loja    abre e já começa a analisar
```

## Onde o app acha o depsnitch

Nesta ordem:

1. a variável `DEPSNITCH_RAIZ`, com a pasta do depsnitch (a que tem `depsnitch/__main__.py`);
2. a pasta indicada na tela: quando o app não acha o depsnitch, ele mostra o botão **Indicar a pasta do depsnitch…** e guarda a escolha em `%APPDATA%\dev.depsnitch.app\pasta-do-depsnitch.txt` (no Linux, `~/.config/dev.depsnitch.app/`). Enquanto o depsnitch não é achado, **Conferir a máquina** e **Analisar** ficam desligados;
3. a primeira pasta acima do executável que tem o depsnitch. O app compilado dentro do repositório do depsnitch acha o próprio repositório;
4. **o depsnitch que veio dentro do app** (AB#64): o instalador leva um Python portátil (CPython 3.13, do python-build-standalone) e o depsnitch, com o extrator em C# já compilado. É o caminho normal de quem instala: o app não pede pasta nenhuma.

Quem já indicou uma pasta continua usando a dela. Para voltar ao depsnitch do app, apague `pasta-do-depsnitch.txt`.

**Instalar:** [`download.md`](download.md). O instalador do Windows põe o app em `%LOCALAPPDATA%\depsnitch app`, fora da pasta do cache do depsnitch (`%LOCALAPPDATA%\depsnitch`), para desinstalar o app nunca mexer no cache.

Nos casos 1 a 3, o Python é o do ambiente virtual da pasta (`.venv`); sem ele, o `python` da máquina (`python3` no Linux). No caso 4, é o Python que veio no app. O app chama o Python com `-E -s`: ele não lê as variáveis `PYTHON*` nem os pacotes do usuário da máquina.

**As ferramentas do app** (AB#65): o gitleaks, o osv-scanner e o Opengrep vão em `programas/`, na pasta do depsnitch do app, nas mesmas versões da linha de comando e conferidos pelo SHA-256 no preparo. O app põe essa pasta no PATH, e o depsnitch, reconhecendo a distribuição, roda as ferramentas como programa, como faz dentro da imagem: sem Docker. Pela linha de comando, o depsnitch continua usando o Docker.

## Compilar

Precisa do Rust (`rustup`, versão estável), do Node e, no Windows, das ferramentas de C++ do Visual Studio; no Linux, das bibliotecas do WebKitGTK que o Tauri pede (`libwebkit2gtk-4.1-dev` e as outras da página de pré-requisitos do Tauri).

```text
cd app
npm install
npx tauri build --no-bundle                                                  o executável, para desenvolver
npx tauri build --bundles nsis --config src-tauri/tauri.distribuicao.json   o instalador, com o Python e o depsnitch dentro
```

**No Linux**, o build roda num contêiner, que já tem o SDK do .NET, o Rust, o Node e as bibliotecas do WebKitGTK. Gera o `.deb` e o AppImage, a partir do último commit (o que não está commitado fica de fora):

```text
docker build -t depsnitch-app-linux app/linux
docker run --rm -v "<repositório>:/src:ro" -v "<saída>:/saida" depsnitch-app-linux bash /src/app/linux/gerar.sh /saida
```

Na `<saída>` ficam `depsnitch-app_<versão>_amd64.deb`, `depsnitch-app_<versão>_amd64.AppImage` e o `SHA256SUMS`. O `.deb` instala o app em `/usr/lib/depsnitch app/` e o comando `depsnitch-app` em `/usr/bin`.

O build de distribuição roda antes o `preparar_recursos.py`, que monta `app/recursos/`: baixa o Python portátil (versão e SHA-256 fixos no script), instala nele o `requirements.txt`, compila o extrator e copia o depsnitch com a marca `depsnitch-versao.txt` (o commit de onde saiu). Com a marca, o depsnitch não compila o extrator nem lê o `git` na máquina de quem usa. Precisa de rede e do SDK do .NET. Gere a partir de um commit limpo: a marca diz quando havia alteração local.

**No GitHub Actions** (AB#126): o workflow `app` gera os três instaladores a partir de um commit, sem a máquina de ninguém. Só roda quando alguém pede, pelo botão "Run workflow" na aba Actions ou com:

```text
gh workflow run app.yml --ref main
```

Os instaladores ficam como artefato da execução (`app-windows` e `app-linux`), com o `SHA256SUMS` de cada lado. O lado do Windows confere a marca: o instalador só sai se ela disser o commit da execução, sem alteração local. Subir os arquivos para uma release continua sendo feito à mão. O build automático é a condição da assinatura gratuita para open source (AB#71), que ainda não está ligada: até lá, o Windows avisa ao abrir o instalador.

Os testes do app ficam no lado em Rust (`cd app/src-tauri && cargo test`) e, para o contrato com o depsnitch, em `testes/test_app.py`, que roda com a suíte do Python.

## Como é feito

- **Tauri 2**, com a WebView do sistema (WebView2 no Windows, WebKitGTK no Linux). As versões são fixas em `app/src-tauri/Cargo.toml` e `app/package.json`.
- **A tela** (`app/ui/`) é HTML, CSS e JavaScript sem framework e sem etapa de build.
- **O lado em Rust** (`app/src-tauri/src/`) roda o depsnitch, repassa a saída para a tela em pedaços e lê, no fim, as linhas que dizem onde ficou o relatório. Essas linhas são o contrato entre os dois lados: mudou uma no `__main__.py`, mude em `saida.rs`. O `testes/test_app.py` confere.
- **O relatório** abre num quadro isolado (`iframe` com `sandbox`, sem acesso ao app). Os links dele chegam ao app por mensagem, e só `https` abre, no navegador da máquina.
- **A tela pede pouco ao sistema:** só a caixa de escolher pasta. Abrir o relatório e a pasta da corrida é feito pelo lado em Rust, e só para a corrida que o próprio app rodou.
- **Sem janela preta.** No Windows, o depsnitch chama cada programa (`dotnet`, `git`, `docker`) sem janela de console, para que nada pisque na tela enquanto o app roda.

Decisão: ADR-0064.
