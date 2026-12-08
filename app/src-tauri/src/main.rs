//! O app de desktop do depsnitch, fatia 1 (AB#11071): escolhe a pasta, confere a maquina, roda a analise e mostra o
//! relatorio. Quem analisa e o proprio depsnitch (`python -m depsnitch`); o app so o chama e mostra o que ele diz.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod onde;
mod saida;

use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;

use tauri::{AppHandle, Emitter, Manager, State};

const EVENTO_TEXTO: &str = "depsnitch://texto";
const EVENTO_FIM: &str = "depsnitch://fim";

#[derive(Default)]
struct Estado {
    /// o processo da corrida em andamento (so um por vez)
    pid: Mutex<Option<u32>>,
    cancelada: Mutex<bool>,
    /// o relatorio e a pasta da ultima corrida: so eles podem ser abertos pelo app
    ultima: Mutex<saida::Corrida>,
}

#[derive(Clone, serde::Serialize)]
struct Texto {
    texto: String,
    erro: bool,
}

#[derive(Clone, serde::Serialize)]
struct Fim {
    comando: String,
    codigo: Option<i32>,
    cancelada: bool,
    /// a copia do repositorio que nao deu para apagar depois do cancelar (o dev apaga a mao)
    sobrou: Option<String>,
    corrida: saida::Corrida,
}

#[derive(serde::Serialize)]
struct Pasta {
    caminho: String,
    e_git: bool,
    tem_configuracao: bool,
}

#[derive(serde::Serialize)]
struct Inicio {
    depsnitch: Option<onde::Depsnitch>,
    problema: Option<String>,
    /// `depsnitch-app <pasta>` ou `--analisar <pasta>`: a pasta ja vem escolhida
    pasta: Option<String>,
    analisar: bool,
}

fn argumentos(args: &[String]) -> (Option<String>, bool) {
    let mut analisar = false;
    let mut pasta = None;
    for a in args.iter().skip(1) {
        if a == "--analisar" {
            analisar = true;
        } else if !a.starts_with('-') {
            pasta = Some(a.clone());
        }
    }
    let analisar = analisar && pasta.is_some();
    (pasta, analisar)
}

const ARQUIVO_DA_RAIZ: &str = "pasta-do-depsnitch.txt";

fn arquivo_da_raiz(app: &AppHandle) -> Option<PathBuf> {
    app.path().app_config_dir().ok().map(|d| d.join(ARQUIVO_DA_RAIZ))
}

fn localizar(app: &AppHandle) -> Result<onde::Depsnitch, String> {
    onde::localizar(arquivo_da_raiz(app).as_deref(), app.path().resource_dir().ok().as_deref())
}

/// O dev indica na tela a pasta do depsnitch; o app guarda e usa nas proximas vezes (o app instalado nao fica dentro dela).
#[tauri::command]
fn definir_depsnitch(app: AppHandle, caminho: String) -> Result<onde::Depsnitch, String> {
    let p = PathBuf::from(&caminho);
    if !onde::e_raiz(&p) {
        return Err(format!("{caminho} nao tem o depsnitch: escolha a pasta que tem depsnitch/__main__.py"));
    }
    let arquivo = arquivo_da_raiz(&app).ok_or("nao achei a pasta de configuracao do app")?;
    if let Some(pai) = arquivo.parent() {
        std::fs::create_dir_all(pai).map_err(|e| e.to_string())?;
    }
    std::fs::write(&arquivo, &caminho).map_err(|e| e.to_string())?;
    localizar(&app)
}

#[tauri::command]
fn inicio(app: AppHandle) -> Inicio {
    let (pasta, analisar) = argumentos(&std::env::args().collect::<Vec<_>>());
    match localizar(&app) {
        Ok(d) => Inicio { depsnitch: Some(d), problema: None, pasta, analisar },
        Err(e) => Inicio { depsnitch: None, problema: Some(e), pasta, analisar: false },
    }
}

#[tauri::command]
fn conferir_pasta(caminho: String) -> Pasta {
    let p = PathBuf::from(&caminho);
    Pasta {
        e_git: p.join(".git").exists(),
        tem_configuracao: p.join(".depsnitch.yml").is_file(),
        caminho,
    }
}

/// Roda `python -m depsnitch <argumentos>` e manda a saida para a tela, pedaco a pedaco.
fn rodar(app: AppHandle, estado: &Estado, comando: &str, args: Vec<String>) -> Result<(), String> {
    let mut pid = estado.pid.lock().unwrap();
    if pid.is_some() {
        return Err("ja ha uma corrida em andamento".into());
    }
    let d = localizar(&app)?;
    let mut cmd = Command::new(&d.python);
    // -E e -s: o Python embutido nao le PYTHON* nem os pacotes do usuario da maquina; -u: a saida chega sem esperar
    cmd.args(["-E", "-s", "-u", "-X", "utf8", "-m", "depsnitch"])
        .args(&args)
        .current_dir(&d.raiz)
        .env("PYTHONUNBUFFERED", "1")
        .env("PYTHONUTF8", "1")
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if d.embutido {
        // o gitleaks, o osv-scanner e o Opengrep que vieram no app: o depsnitch os acha no PATH (AB#65)
        let programas = d.raiz.join("programas");
        let caminho = std::env::var_os("PATH").unwrap_or_default();
        let novo = std::env::join_paths(std::iter::once(programas).chain(std::env::split_paths(&caminho)))
            .map_err(|e| e.to_string())?;
        cmd.env("PATH", novo);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0); // para o cancelar levar junto o que o depsnitch chamou
    }
    let mut filho = cmd
        .spawn()
        .map_err(|e| format!("nao consegui rodar {}: {e}", d.python.display()))?;
    *pid = Some(filho.id());
    *estado.cancelada.lock().unwrap() = false;
    drop(pid);

    let tudo = Arc::new(Mutex::new(String::new()));
    let mut leitores = Vec::new();
    for (fluxo, erro) in [
        (filho.stdout.take().map(|s| Box::new(s) as Box<dyn Read + Send>), false),
        (filho.stderr.take().map(|s| Box::new(s) as Box<dyn Read + Send>), true),
    ] {
        let Some(mut fluxo) = fluxo else { continue };
        let (app, tudo) = (app.clone(), tudo.clone());
        leitores.push(thread::spawn(move || {
            let mut utf8 = saida::Utf8EmPedacos::default();
            let mut buf = [0u8; 4096];
            while let Ok(n) = fluxo.read(&mut buf) {
                if n == 0 {
                    break;
                }
                let texto = utf8.juntar(&buf[..n]);
                if texto.is_empty() {
                    continue;
                }
                tudo.lock().unwrap().push_str(&texto);
                let _ = app.emit(EVENTO_TEXTO, Texto { texto, erro });
            }
        }));
    }

    let comando = comando.to_string();
    thread::spawn(move || {
        for l in leitores {
            let _ = l.join();
        }
        let codigo = filho.wait().ok().and_then(|s| s.code());
        let estado = app.state::<Estado>();
        *estado.pid.lock().unwrap() = None;
        let cancelada = std::mem::take(&mut *estado.cancelada.lock().unwrap());
        let corrida = saida::ler(&tudo.lock().unwrap());
        let sobrou = if cancelada { apagar_o_clone(&corrida) } else { None };
        if corrida.relatorio.is_some() {
            *estado.ultima.lock().unwrap() = corrida.clone();
        }
        let _ = app.emit(EVENTO_FIM, Fim { comando, codigo, cancelada, sobrou, corrida });
    });
    Ok(())
}

/// Corrida cancelada nao chega ao `finally` do depsnitch: a copia do repositorio (com o historico inteiro) ficaria na
/// pasta temporaria. O app apaga, mas so a pasta `depsnitch-*` que o proprio depsnitch criou ali.
fn apagar_o_clone(corrida: &saida::Corrida) -> Option<String> {
    let pasta = corrida
        .clone
        .as_deref()
        .and_then(|c| saida::pasta_do_clone_para_apagar(Path::new(c), &std::env::temp_dir()))?;
    {
        // o processo recem-encerrado pode ainda segurar a pasta por alguns instantes (medido em 08/12/2026: sobrava a
        // pasta vazia); tenta de novo por ate 5 s
        for _ in 0..20 {
            if std::fs::remove_dir_all(&pasta).is_ok() || !pasta.exists() {
                break;
            }
            thread::sleep(std::time::Duration::from_millis(250));
        }
    }
    pasta.exists().then(|| pasta.display().to_string())
}

#[tauri::command]
fn analisar(app: AppHandle, estado: State<Estado>, pasta: String) -> Result<(), String> {
    let p = PathBuf::from(&pasta);
    if !p.join(".depsnitch.yml").is_file() {
        return Err("esta pasta nao tem .depsnitch.yml".into());
    }
    rodar(app, &estado, "executar", vec!["executar".into(), "--repo".into(), pasta])
}

#[tauri::command]
fn conferir_maquina(app: AppHandle, estado: State<Estado>, pasta: Option<String>) -> Result<(), String> {
    let mut args = vec!["doutor".to_string()];
    if let Some(p) = pasta.filter(|p| !p.is_empty()) {
        args.extend(["--repo".to_string(), p]);
    }
    rodar(app, &estado, "doutor", args)
}

#[tauri::command]
fn cancelar(estado: State<Estado>) -> Result<(), String> {
    let Some(pid) = *estado.pid.lock().unwrap() else {
        return Ok(());
    };
    *estado.cancelada.lock().unwrap() = true;
    // a arvore inteira: o depsnitch, e o docker, o dotnet e o opengrep que ele chamou
    #[cfg(windows)]
    let r = {
        use std::os::windows::process::CommandExt;
        Command::new("taskkill")
            .args(["/T", "/F", "/PID", &pid.to_string()])
            .creation_flags(0x0800_0000)
            .output()
    };
    #[cfg(unix)]
    let r = Command::new("kill").args(["-KILL", &format!("-{pid}")]).output();
    r.map(|_| ()).map_err(|e| format!("nao consegui parar a corrida: {e}"))
}

/// O HTML do relatorio da ultima corrida, para a tela mostrar. So o da corrida que o app rodou.
#[tauri::command]
fn ler_relatorio(estado: State<Estado>) -> Result<String, String> {
    let caminho = estado.ultima.lock().unwrap().relatorio.clone().ok_or("nenhuma corrida terminou ainda")?;
    std::fs::read_to_string(&caminho).map_err(|e| format!("nao consegui ler {caminho}: {e}"))
}

#[tauri::command]
fn abrir_no_navegador(app: AppHandle, estado: State<Estado>) -> Result<(), String> {
    use tauri_plugin_opener::OpenerExt;
    let caminho = estado.ultima.lock().unwrap().relatorio.clone().ok_or("nenhuma corrida terminou ainda")?;
    app.opener().open_path(caminho, None::<&str>).map_err(|e| e.to_string())
}

#[tauri::command]
fn abrir_pasta_da_corrida(app: AppHandle, estado: State<Estado>) -> Result<(), String> {
    use tauri_plugin_opener::OpenerExt;
    let ultima = estado.ultima.lock().unwrap().clone();
    let alvo = ultima.relatorio.ok_or("nenhuma corrida terminou ainda")?;
    app.opener().reveal_item_in_dir(alvo).map_err(|e| e.to_string())
}

/// Link do relatorio (a regra na Microsoft, o aviso no GitHub): abre no navegador da maquina. So https.
#[tauri::command]
fn abrir_link(app: AppHandle, url: String) -> Result<(), String> {
    use tauri_plugin_opener::OpenerExt;
    if !url.starts_with("https://") {
        return Err("o app so abre link https".into());
    }
    app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Estado::default())
        .invoke_handler(tauri::generate_handler![
            inicio,
            conferir_pasta,
            analisar,
            conferir_maquina,
            cancelar,
            ler_relatorio,
            abrir_no_navegador,
            abrir_pasta_da_corrida,
            abrir_link,
            definir_depsnitch
        ])
        .run(tauri::generate_context!())
        .expect("o app do depsnitch nao abriu");
}

#[cfg(test)]
mod testes {
    use super::argumentos;

    fn a(v: &[&str]) -> Vec<String> {
        std::iter::once("depsnitch").chain(v.iter().copied()).map(String::from).collect()
    }

    #[test]
    fn a_pasta_pode_vir_na_linha_de_comando() {
        assert_eq!(argumentos(&a(&[])), (None, false));
        assert_eq!(argumentos(&a(&["C:\\loja"])), (Some("C:\\loja".into()), false));
        assert_eq!(argumentos(&a(&["--analisar", "C:\\loja"])), (Some("C:\\loja".into()), true));
        assert_eq!(argumentos(&a(&["--analisar"])), (None, false)); // analisar o que?
    }
}
