// O app de desktop do depsnitch, fatia 1 (AB#11071). Sem framework e sem build: o Tauri injeta window.__TAURI__.
"use strict";

const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const { open } = window.__TAURI__.dialog;

const $ = (id) => document.getElementById(id);
const ROTULO = { ok: "executou", falhou: "falhou", indisponivel: "não rodou", timeout: "tempo esgotado", pulada: "pulada" };
const CHAVE_DA_PASTA = "depsnitch.pasta";

let pasta = null;
let texto = "";          // a saida da corrida atual, para a lista de etapas
let rodando = false;
let temDepsnitch = true;  // falso ate o dev indicar a pasta, quando o app nao a acha sozinho

// ------------------------------------------------------------------ guardar a ultima pasta (so conveniencia)
function lembrar(p) { try { localStorage.setItem(CHAVE_DA_PASTA, p); } catch (_) { /* sem armazenamento: tudo bem */ } }
function lembrada() { try { return localStorage.getItem(CHAVE_DA_PASTA); } catch (_) { return null; } }

// ------------------------------------------------------------------ avisos e estado dos botoes
function avisar(html, tipo) {
  const a = $("aviso");
  a.innerHTML = html || "";
  a.className = "aviso" + (tipo === "ok" ? " ok" : "");
  a.hidden = !html;
}

function escapar(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function atualizarBotoes(conferida) {
  $("analisar").disabled = rodando || !temDepsnitch || !pasta || !(conferida && conferida.e_git && conferida.tem_configuracao);
  $("doutor").disabled = rodando || !temDepsnitch;
  $("escolher").disabled = rodando;
  $("cancelar").hidden = !rodando;
}

async function escolherPasta(p) {
  pasta = p;
  $("pasta").textContent = p || "nenhuma pasta escolhida";
  $("pasta").title = p || "";
  if (!p) { atualizarBotoes(null); return; }
  lembrar(p);
  const c = await invoke("conferir_pasta", { caminho: p });
  if (!temDepsnitch) {
    // o aviso de indicar a pasta do depsnitch vem antes de qualquer outro
  } else if (!c.e_git) {
    avisar("Esta pasta não é um repositório git. O depsnitch analisa o último commit de um repositório: escolha a pasta que tem a <code>.git</code>.");
  } else if (!c.tem_configuracao) {
    avisar("Esta pasta não tem o arquivo <code>.depsnitch.yml</code>, que diz o que analisar (a solution, os projetos de teste, as etapas). "
      + "Crie o arquivo a partir do guia rápido do depsnitch (<code>docs/guia-rapido.md</code>) e escolha a pasta de novo.");
  } else {
    avisar("");
  }
  atualizarBotoes(c);
  return c;
}

// ------------------------------------------------------------------ a saida e as etapas
function acrescentar(pedaco, erro) {
  const log = $("log");
  const embaixo = log.scrollTop + log.clientHeight >= log.scrollHeight - 4;
  const span = document.createElement("span");
  if (erro) span.className = "erro";
  span.textContent = pedaco;
  log.appendChild(span);
  if (embaixo) log.scrollTop = log.scrollHeight;
  if (!erro) { texto += pedaco; desenharEtapas(); }
}

// "[depsnitch] segredos..." abre a etapa; " ok, 3 achados, 12s" na mesma linha fecha.
function etapasDoTexto(t) {
  const re = /\[depsnitch\] ([\w-]+)\.\.\.(?: (ok|falhou|indisponivel|timeout|pulada), (\d+) achados, (\d+)s)?/g;
  const etapas = [];
  for (let m; (m = re.exec(t));) {
    etapas.push({ nome: m[1], estado: m[2] || "rodando", achados: m[3], segundos: m[4] });
  }
  return etapas;
}

function desenharEtapas() {
  const etapas = etapasDoTexto(texto);
  const ol = $("etapas");
  if (!etapas.length) return;
  ol.innerHTML = etapas.map((e) => {
    const det = e.estado === "rodando" ? "rodando…"
      : `${ROTULO[e.estado] || e.estado} · ${e.achados} achado(s) · ${e.segundos}s`;
    return `<li class="${e.estado}"><span class="bola" aria-hidden="true"></span><span class="nome">${escapar(e.nome)}</span>`
      + `<span class="det">${escapar(det)}</span></li>`;
  }).join("");
}

function comecar() {
  rodando = true;
  texto = "";
  $("log").textContent = "";
  $("etapas").innerHTML = '<li class="nada">Preparando a cópia do repositório…</li>';
  atualizarBotoes(null);
}

// ------------------------------------------------------------------ o relatorio
// O relatorio roda num iframe isolado (sandbox sem allow-same-origin): ele nao alcanca o app. Os links dele chegam ao
// app por mensagem, e so https abre, no navegador da maquina.
const PONTE_DE_LINKS = `<script>document.addEventListener("click",function(e){var a=e.target.closest&&e.target.closest("a[href]");`
  + `if(!a)return;var h=a.getAttribute("href");if(h&&h.charAt(0)!=="#"){e.preventDefault();parent.postMessage({depsnitchLink:a.href},"*");}},true);<\/script>`;

async function mostrarRelatorio(corrida) {
  const html = await invoke("ler_relatorio");
  $("relatorio").srcdoc = html.replace(/<\/body>/i, PONTE_DE_LINKS + "</body>");
  const v = $("veredito");
  v.textContent = corrida.veredito ? `Veredito: ${corrida.veredito}` : "";
  v.className = "veredito " + (/NAO MERGEAR/.test(corrida.veredito || "") ? "reprovado" : /codigo 0\)/.test(corrida.veredito || "") ? "aprovado" : "");
  $("vazio").hidden = true;
  $("resultado").hidden = false;
}

window.addEventListener("message", (e) => {
  if (e.source !== $("relatorio").contentWindow) return;          // so o iframe do relatorio fala com o app
  const link = e.data && e.data.depsnitchLink;
  if (typeof link === "string" && link.startsWith("https://")) invoke("abrir_link", { url: link });
});

// ------------------------------------------------------------------ eventos do lado em Rust
listen("depsnitch://texto", (e) => acrescentar(e.payload.texto, e.payload.erro));

listen("depsnitch://fim", async (e) => {
  const f = e.payload;
  rodando = false;
  const c = pasta ? await invoke("conferir_pasta", { caminho: pasta }) : null;
  atualizarBotoes(c);
  if (f.cancelada) {
    avisar(f.sobrou
      ? `Análise cancelada, mas a cópia temporária do repositório não pôde ser apagada. Apague a pasta à mão, porque ela tem o histórico do repositório: <code>${escapar(f.sobrou)}</code>`
      : "Análise cancelada. A cópia temporária do repositório foi apagada.");
    return;
  }
  if (f.comando === "executar") {
    if (f.corrida.relatorio) {
      avisar("");
      await mostrarRelatorio(f.corrida);
    } else {
      avisar(`A análise terminou sem relatório (código ${f.codigo ?? "?"}). O motivo está na saída do depsnitch, à esquerda.`);
    }
  } else if (f.comando === "doutor") {
    $("etapas").innerHTML = '<li class="nada">Máquina conferida. O resultado está na saída, abaixo.</li>';
    if (f.codigo === 0) avisar("A máquina está pronta. Os avisos, se houver, estão na saída à esquerda.", "ok");
    else avisar("Falta alguma coisa na máquina. A saída à esquerda diz o que é e o que fazer.");
  }
});

// ------------------------------------------------------------------ botoes
$("escolher").addEventListener("click", async () => {
  const p = await open({ directory: true, multiple: false, title: "Pasta do repositório" });
  if (p) await escolherPasta(p);
});

$("analisar").addEventListener("click", async () => {
  comecar();
  try { await invoke("analisar", { pasta }); } catch (err) { rodando = false; atualizarBotoes(null); avisar(escapar(err)); }
});

$("doutor").addEventListener("click", async () => {
  comecar();
  $("etapas").innerHTML = '<li class="nada">Conferindo a máquina…</li>';
  try { await invoke("conferir_maquina", { pasta }); } catch (err) { rodando = false; atualizarBotoes(null); avisar(escapar(err)); }
});

$("cancelar").addEventListener("click", () => invoke("cancelar"));
$("navegador").addEventListener("click", () => invoke("abrir_no_navegador").catch((err) => avisar(escapar(err))));
$("pastaCorrida").addEventListener("click", () => invoke("abrir_pasta_da_corrida").catch((err) => avisar(escapar(err))));

// ------------------------------------------------------------------ onde esta o depsnitch
// Instalado, o app nao fica dentro da pasta do depsnitch: o dev indica a pasta uma vez, e o app guarda.
function pedirOdepsnitch(problema) {
  avisar(`O app não achou o depsnitch (${escapar(problema)}). `
    + `<button type="button" id="indicar">Indicar a pasta do depsnitch…</button>`);
  temDepsnitch = false;
  atualizarBotoes(null);
  $("indicar").addEventListener("click", async () => {
    const p = await open({ directory: true, multiple: false, title: "Pasta do depsnitch (a que tem depsnitch/__main__.py)" });
    if (!p) return;
    try {
      const d = await invoke("definir_depsnitch", { caminho: p });
      temDepsnitch = true;
      const c = pasta ? await escolherPasta(pasta) : null;
      atualizarBotoes(c);
      avisar(`Pronto: o app vai usar o depsnitch de <code>${escapar(d.raiz)}</code>.`, "ok");
    } catch (err) {
      pedirOdepsnitch(err);
    }
  });
}

// ------------------------------------------------------------------ comeco
(async () => {
  const i = await invoke("inicio");
  if (i.problema) pedirOdepsnitch(i.problema);
  const c = await escolherPasta(i.pasta || lembrada());
  if (i.analisar && c && c.e_git && c.tem_configuracao) $("analisar").click();
})();
