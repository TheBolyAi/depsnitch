//! O que o app tira da saida do `depsnitch executar` (AB#11071).
//!
//! O contrato sao as linhas que o `depsnitch/__main__.py` imprime. `testes/test_app.py` confere que os dois lados
//! continuam usando os mesmos prefixos: mudou um, muda o outro.

use std::path::{Path, PathBuf};

pub const PREFIXO_RELATORIO: &str = "[depsnitch] relatorio: ";
pub const PREFIXO_JSON: &str = "[depsnitch] json     : ";
pub const PREFIXO_CLONE: &str = "[depsnitch] clone em ";
pub const PREFIXO_VEREDITO: &str = "[depsnitch] veredito: ";

#[derive(Debug, Default, Clone, PartialEq, serde::Serialize)]
pub struct Corrida {
    /// o relatorio HTML que a corrida gravou
    pub relatorio: Option<String>,
    /// a pasta da corrida (a do envelope.json)
    pub pasta: Option<String>,
    /// a frase do veredito, como o depsnitch escreveu
    pub veredito: Option<String>,
    /// a copia temporaria do repositorio; o app a apaga se a corrida for cancelada
    pub clone: Option<String>,
}

/// Le a saida inteira de uma corrida. Linha que nao e do contrato e ignorada.
pub fn ler(texto: &str) -> Corrida {
    let mut c = Corrida::default();
    for linha in texto.lines() {
        let linha = linha.trim_end_matches('\r');
        if let Some(resto) = linha.strip_prefix(PREFIXO_RELATORIO) {
            c.relatorio = Some(resto.trim().to_string());
        } else if let Some(resto) = linha.strip_prefix(PREFIXO_JSON) {
            c.pasta = Path::new(resto.trim()).parent().map(|p| p.display().to_string());
        } else if let Some(resto) = linha.strip_prefix(PREFIXO_VEREDITO) {
            c.veredito = Some(resto.trim().to_string());
        } else if let Some(resto) = linha.strip_prefix(PREFIXO_CLONE) {
            // "[depsnitch] clone em <pasta> · commit <sha>"
            let pasta = resto.split(" · commit ").next().unwrap_or(resto).trim();
            c.clone = Some(pasta.to_string());
        }
    }
    c
}

/// A pasta temporaria que o depsnitch criou para o clone (`depsnitch-*` dentro da pasta temporaria do sistema), ou None
/// quando o caminho nao tem essa forma. So ela pode ser apagada pelo app: qualquer outra coisa seria apagar o que nao e dele.
pub fn pasta_do_clone_para_apagar(clone: &Path, temporaria: &Path) -> Option<PathBuf> {
    let pai = clone.parent()?;
    let nome = pai.file_name()?.to_str()?;
    let dentro = pai.parent().map(|p| mesmo_caminho(p, temporaria)).unwrap_or(false);
    (nome.starts_with("depsnitch-") && dentro).then(|| pai.to_path_buf())
}

fn mesmo_caminho(a: &Path, b: &Path) -> bool {
    let norm = |p: &Path| p.canonicalize().unwrap_or_else(|_| p.to_path_buf());
    norm(a) == norm(b)
}

/// Guarda os bytes que chegam em pedacos e devolve so o que ja e texto UTF-8 completo: um acento partido entre dois
/// pedacos nao pode virar lixo na tela.
#[derive(Default)]
pub struct Utf8EmPedacos {
    resto: Vec<u8>,
}

impl Utf8EmPedacos {
    pub fn juntar(&mut self, bytes: &[u8]) -> String {
        self.resto.extend_from_slice(bytes);
        match std::str::from_utf8(&self.resto) {
            Ok(s) => {
                let s = s.to_string();
                self.resto.clear();
                s
            }
            Err(e) if e.error_len().is_none() => {
                // o fim e um caractere incompleto: entrega o comeco e espera o resto
                let ate = e.valid_up_to();
                let s = String::from_utf8_lossy(&self.resto[..ate]).into_owned();
                self.resto.drain(..ate);
                s
            }
            Err(_) => {
                let s = String::from_utf8_lossy(&self.resto).into_owned();
                self.resto.clear();
                s
            }
        }
    }
}

#[cfg(test)]
mod testes {
    use super::*;

    const SAIDA: &str = "[depsnitch] clone em C:\\Temp\\depsnitch-ab12\\alvo · commit 0123456789ab\r\n\
[depsnitch] segredos... executou, 0 achados, 3s\n\
\n\
[depsnitch] relatorio: C:\\Users\\x\\depsnitch\\relatorios\\loja-20261208-101500.html\n\
[depsnitch] json     : C:\\Users\\x\\depsnitch\\relatorios\\loja-20261208-101500\\envelope.json\n\
[depsnitch] veredito: APROVADO (codigo 0)\n";

    #[test]
    fn le_o_relatorio_a_pasta_o_veredito_e_o_clone() {
        let c = ler(SAIDA);
        assert_eq!(c.relatorio.as_deref(), Some("C:\\Users\\x\\depsnitch\\relatorios\\loja-20261208-101500.html"));
        assert_eq!(c.veredito.as_deref(), Some("APROVADO (codigo 0)"));
        assert_eq!(c.clone.as_deref(), Some("C:\\Temp\\depsnitch-ab12\\alvo"));
        assert!(c.pasta.unwrap().ends_with("loja-20261208-101500"));
    }

    #[test]
    fn saida_sem_as_linhas_do_contrato_nao_inventa_nada() {
        assert_eq!(ler("[depsnitch] erro interno: X\n"), Corrida::default());
    }

    #[test]
    fn so_apaga_a_pasta_depsnitch_dentro_da_temporaria() {
        let tmp = std::env::temp_dir();
        let clone = tmp.join("depsnitch-ab12").join("alvo");
        assert_eq!(pasta_do_clone_para_apagar(&clone, &tmp), Some(tmp.join("depsnitch-ab12")));
        assert_eq!(pasta_do_clone_para_apagar(&tmp.join("outra").join("alvo"), &tmp), None);
        assert_eq!(pasta_do_clone_para_apagar(Path::new("/home/x/depsnitch-ab12/alvo"), &tmp), None);
    }

    #[test]
    fn acento_partido_entre_dois_pedacos_chega_inteiro() {
        let texto = "não".as_bytes();
        let mut u = Utf8EmPedacos::default();
        let a = u.juntar(&texto[..2]); // "n" e o primeiro byte do "ã"
        let b = u.juntar(&texto[2..]);
        assert_eq!(a, "n");
        assert_eq!(b, "ão");
    }
}
