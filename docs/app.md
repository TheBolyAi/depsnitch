# O app de desktop

**Para que serve.** Usar o depsnitch sem terminal: uma janela para Windows e Linux que escolhe a pasta do repositório, confere a máquina, roda a análise e mostra o relatório. É o mesmo depsnitch da linha de comando. O app não analisa nada sozinho: ele chama `python -m depsnitch` e mostra o que sai.

**Estado.** Fatia 1 de 4 (Feature AB#11070):

| fatia | o quê | estado |
|---|---|---|
| 1 | janela: escolher a pasta, conferir a máquina, analisar, cancelar, ver o relatório | feita |
| 2 | o app leva junto o Python, o depsnitch e as ferramentas: instala e roda sem nada na máquina e sem Docker | a fazer |
| 3 | navegação como a do NDepend: grafo, matriz e métricas lado a lado | a fazer |
| 4 | busca em código | a fazer |

Até a fatia 2, o app precisa do que a linha de comando precisa: Python, o depsnitch com o ambiente virtual, o SDK do .NET e o Docker para o gitleaks e o osv-scanner. O botão **Conferir a máquina** diz o que falta.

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

Nesta fatia, nesta ordem:

1. a variável `DEPSNITCH_RAIZ`, com a pasta do depsnitch (a que tem `depsnitch/__main__.py`);
2. a pasta indicada na tela: quando o app não acha o depsnitch, ele mostra o botão **Indicar a pasta do depsnitch…** e guarda a escolha em `%APPDATA%\dev.depsnitch.app\pasta-do-depsnitch.txt` (no Linux, `~/.config/dev.depsnitch.app/`). Enquanto o depsnitch não é achado, **Conferir a máquina** e **Analisar** ficam desligados;
3. a primeira pasta acima do executável que tem o depsnitch. O app compilado dentro do repositório do depsnitch acha o próprio repositório.

**Instalar:** [`download.md`](download.md). O instalador do Windows põe o app em `%LOCALAPPDATA%\depsnitch app`, fora da pasta do cache do depsnitch (`%LOCALAPPDATA%\depsnitch`), para desinstalar o app nunca mexer no cache.

O Python é o do ambiente virtual dessa pasta (`.venv`); sem ele, o `python` da máquina (`python3` no Linux). Se não achar, o app avisa na tela.

## Compilar

Precisa do Rust (`rustup`, versão estável), do Node e, no Windows, das ferramentas de C++ do Visual Studio; no Linux, das bibliotecas do WebKitGTK que o Tauri pede (`libwebkit2gtk-4.1-dev` e as outras da página de pré-requisitos do Tauri).

```text
cd app
npm install
npx tauri build --no-bundle      o executável: app/src-tauri/target/release/depsnitch-app(.exe)
npx tauri build --bundles nsis   o instalador do Windows: app/src-tauri/target/release/bundle/nsis/
```

Os testes do app ficam no lado em Rust (`cd app/src-tauri && cargo test`) e, para o contrato com o depsnitch, em `testes/test_app.py`, que roda com a suíte do Python.

## Como é feito

- **Tauri 2**, com a WebView do sistema (WebView2 no Windows, WebKitGTK no Linux). As versões são fixas em `app/src-tauri/Cargo.toml` e `app/package.json`.
- **A tela** (`app/ui/`) é HTML, CSS e JavaScript sem framework e sem etapa de build.
- **O lado em Rust** (`app/src-tauri/src/`) roda o depsnitch, repassa a saída para a tela em pedaços e lê, no fim, as linhas que dizem onde ficou o relatório. Essas linhas são o contrato entre os dois lados: mudou uma no `__main__.py`, mude em `saida.rs`. O `testes/test_app.py` confere.
- **O relatório** abre num quadro isolado (`iframe` com `sandbox`, sem acesso ao app). Os links dele chegam ao app por mensagem, e só `https` abre, no navegador da máquina.
- **A tela pede pouco ao sistema:** só a caixa de escolher pasta. Abrir o relatório e a pasta da corrida é feito pelo lado em Rust, e só para a corrida que o próprio app rodou.
- **Sem janela preta.** No Windows, o depsnitch chama cada programa (`dotnet`, `git`, `docker`) sem janela de console, para que nada pisque na tela enquanto o app roda.

Decisão: ADR-0064.
