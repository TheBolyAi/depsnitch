//! Onde estao o depsnitch e o Python que o roda (AB#11071).
//!
//! Nesta fatia o app usa o que esta na maquina: a pasta do depsnitch (a que tem `depsnitch/__main__.py`) e o Python do
//! ambiente virtual dela. A fatia 2 leva tudo junto com o app.

use std::path::{Path, PathBuf};

pub const VARIAVEL_DA_RAIZ: &str = "DEPSNITCH_RAIZ";

#[derive(Debug, Clone, PartialEq, serde::Serialize)]
pub struct Depsnitch {
    pub raiz: PathBuf,
    pub python: PathBuf,
}

pub fn e_raiz(p: &Path) -> bool {
    p.join("depsnitch").join("__main__.py").is_file()
}

/// A raiz do depsnitch, nesta ordem: a variavel `DEPSNITCH_RAIZ`; a pasta que o dev indicou na tela (guardada pelo app);
/// a primeira pasta acima do executavel que tem o pacote (o app compilado dentro do repositorio do depsnitch).
pub fn raiz(variavel: Option<String>, executavel: Option<PathBuf>) -> Result<PathBuf, String> {
    raiz_com(variavel, None, executavel)
}

pub fn raiz_com(variavel: Option<String>, indicada: Option<PathBuf>, executavel: Option<PathBuf>) -> Result<PathBuf, String> {
    if let Some(v) = variavel.filter(|v| !v.trim().is_empty()) {
        let p = PathBuf::from(v.trim());
        return if e_raiz(&p) {
            Ok(p)
        } else {
            Err(format!("{VARIAVEL_DA_RAIZ} aponta para {}, que nao tem o depsnitch (falta depsnitch/__main__.py)", p.display()))
        };
    }
    if let Some(p) = indicada.filter(|p| e_raiz(p)) {
        return Ok(p);
    }
    let mut atual = executavel.as_deref().and_then(Path::parent).map(Path::to_path_buf);
    while let Some(p) = atual {
        if e_raiz(&p) {
            return Ok(p);
        }
        atual = p.parent().map(Path::to_path_buf);
    }
    Err(format!(
        "nao achei o depsnitch. Indique a pasta dele (a que tem depsnitch/__main__.py), ou defina a variavel {VARIAVEL_DA_RAIZ}"
    ))
}

/// O Python do ambiente virtual da raiz, se existir; senao o da maquina.
pub fn python(raiz: &Path) -> PathBuf {
    let venv = if cfg!(windows) {
        raiz.join(".venv").join("Scripts").join("python.exe")
    } else {
        raiz.join(".venv").join("bin").join("python")
    };
    if venv.is_file() {
        venv
    } else if cfg!(windows) {
        PathBuf::from("python")
    } else {
        PathBuf::from("python3")
    }
}

/// A pasta indicada na tela, guardada num arquivo de texto na pasta de configuracao do app.
pub fn indicada(arquivo: &Path) -> Option<PathBuf> {
    std::fs::read_to_string(arquivo).ok().map(|s| PathBuf::from(s.trim())).filter(|p| !p.as_os_str().is_empty())
}

pub fn localizar(arquivo_da_indicada: Option<&Path>) -> Result<Depsnitch, String> {
    let r = raiz_com(
        std::env::var(VARIAVEL_DA_RAIZ).ok(),
        arquivo_da_indicada.and_then(indicada),
        std::env::current_exe().ok(),
    )?;
    let python = python(&r);
    Ok(Depsnitch { raiz: r, python })
}

#[cfg(test)]
mod testes {
    use super::*;

    fn depsnitch_falso(teste: &str) -> PathBuf {
        let base = std::env::temp_dir().join(format!("depsnitch-app-teste-{}-{teste}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(base.join("depsnitch")).unwrap();
        std::fs::write(base.join("depsnitch").join("__main__.py"), "").unwrap();
        std::fs::create_dir_all(base.join("app").join("target").join("release")).unwrap();
        base
    }

    #[test]
    fn acha_a_raiz_subindo_a_partir_do_executavel() {
        let base = depsnitch_falso("sobe");
        let exe = base.join("app").join("target").join("release").join("depsnitch.exe");
        assert_eq!(raiz(None, Some(exe)).unwrap(), base);
        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn a_variavel_manda_e_errada_diz_o_que_falta() {
        let base = depsnitch_falso("variavel");
        assert_eq!(raiz(Some(base.display().to_string()), None).unwrap(), base);
        let erro = raiz(Some(std::env::temp_dir().display().to_string()), None).unwrap_err();
        assert!(erro.contains("falta depsnitch/__main__.py"));
        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn a_pasta_indicada_vale_antes_da_busca_e_so_se_tiver_o_depsnitch() {
        let base = depsnitch_falso("indicada");
        let longe = Some(PathBuf::from("/nao/existe/app.exe"));
        assert_eq!(raiz_com(None, Some(base.clone()), longe.clone()).unwrap(), base);
        assert!(raiz_com(None, Some(std::env::temp_dir()), longe).is_err()); // pasta sem o depsnitch nao vale
        let arquivo = base.join("raiz.txt");
        std::fs::write(&arquivo, format!("  {}  \n", base.display())).unwrap();
        assert_eq!(indicada(&arquivo), Some(base.clone()));
        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn sem_variavel_e_longe_do_depsnitch_diz_como_resolver() {
        let erro = raiz(None, Some(PathBuf::from("/nao/existe/depsnitch"))).unwrap_err();
        assert!(erro.contains(VARIAVEL_DA_RAIZ));
    }

    #[test]
    fn sem_ambiente_virtual_usa_o_python_da_maquina() {
        let base = depsnitch_falso("python");
        let esperado = if cfg!(windows) { "python" } else { "python3" };
        assert_eq!(python(&base), PathBuf::from(esperado));
        let _ = std::fs::remove_dir_all(&base);
    }
}
