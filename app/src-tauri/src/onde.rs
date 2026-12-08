//! Onde estao o depsnitch e o Python que o roda (AB#11071, AB#64).
//!
//! Nesta ordem: a variavel `DEPSNITCH_RAIZ`; a pasta indicada na tela; a pasta acima do executavel (o app compilado
//! dentro do repositorio do depsnitch); e, por ultimo, o depsnitch embutido no app instalado, com o Python portatil
//! (`recursos/`, montado por app/preparar_recursos.py). Quem indicou outra pasta continua usando a dela.

use std::path::{Path, PathBuf};

pub const VARIAVEL_DA_RAIZ: &str = "DEPSNITCH_RAIZ";

#[derive(Debug, Clone, PartialEq, serde::Serialize)]
pub struct Depsnitch {
    pub raiz: PathBuf,
    pub python: PathBuf,
    /// o que veio dentro do app (true) ou o da maquina (false)
    pub embutido: bool,
}

/// O depsnitch e o Python que vieram dentro do app, na pasta de recursos dele. None quando falta algum dos dois.
pub fn embutido(recursos: &Path) -> Option<Depsnitch> {
    let raiz = recursos.join("depsnitch");
    let python = if cfg!(windows) {
        recursos.join("python").join("python.exe")
    } else {
        recursos.join("python").join("bin").join("python3")
    };
    (e_raiz(&raiz) && python.is_file()).then_some(Depsnitch { raiz, python, embutido: true })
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

pub fn localizar(arquivo_da_indicada: Option<&Path>, recursos: Option<&Path>) -> Result<Depsnitch, String> {
    localizar_com(
        std::env::var(VARIAVEL_DA_RAIZ).ok(),
        arquivo_da_indicada.and_then(indicada),
        std::env::current_exe().ok(),
        recursos,
    )
}

pub fn localizar_com(
    variavel: Option<String>,
    indicada: Option<PathBuf>,
    executavel: Option<PathBuf>,
    recursos: Option<&Path>,
) -> Result<Depsnitch, String> {
    let tem_variavel = variavel.as_deref().is_some_and(|v| !v.trim().is_empty());
    match raiz_com(variavel, indicada, executavel) {
        Ok(r) => {
            let python = python(&r);
            Ok(Depsnitch { raiz: r, python, embutido: false })
        }
        Err(e) if tem_variavel => Err(e), // variavel errada e erro, nunca cai no embutido em silencio
        Err(e) => recursos.and_then(embutido).ok_or(e),
    }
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

    fn recursos_falsos(teste: &str) -> PathBuf {
        let base = std::env::temp_dir().join(format!("depsnitch-app-recursos-{}-{teste}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(base.join("depsnitch").join("depsnitch")).unwrap();
        std::fs::write(base.join("depsnitch").join("depsnitch").join("__main__.py"), "").unwrap();
        let py = if cfg!(windows) { base.join("python").join("python.exe") } else { base.join("python").join("bin").join("python3") };
        std::fs::create_dir_all(py.parent().unwrap()).unwrap();
        std::fs::write(&py, "").unwrap();
        base
    }

    #[test]
    fn o_embutido_vale_quando_nada_mais_acha_o_depsnitch() {
        let recursos = recursos_falsos("embutido");
        let longe = Some(PathBuf::from("/nao/existe/app.exe"));
        let d = localizar_com(None, None, longe.clone(), Some(&recursos)).unwrap();
        assert!(d.embutido && d.raiz == recursos.join("depsnitch"));
        // sem o Python embutido, nao ha embutido
        let _ = std::fs::remove_dir_all(recursos.join("python"));
        assert!(localizar_com(None, None, longe, Some(&recursos)).is_err());
        let _ = std::fs::remove_dir_all(&recursos);
    }

    #[test]
    fn a_pasta_do_dev_vale_antes_do_embutido_e_a_variavel_errada_nao_cai_nele() {
        let recursos = recursos_falsos("ordem");
        let base = depsnitch_falso("ordem");
        let exe = Some(base.join("app").join("target").join("release").join("depsnitch.exe"));
        let d = localizar_com(None, None, exe, Some(&recursos)).unwrap();
        assert!(!d.embutido && d.raiz == base);
        let erro = localizar_com(Some("/nao/existe".into()), None, None, Some(&recursos)).unwrap_err();
        assert!(erro.contains(VARIAVEL_DA_RAIZ));
        let _ = std::fs::remove_dir_all(&recursos);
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
