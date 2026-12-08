// Exemplos das regras de navegador (depsnitch/regras_sast/navegador.yml), lidos pelo `opengrep test`.
// `ruleid:` marca a linha que a regra TEM de achar; `ok:` a que ela NAO pode achar. Código fictício, da "Loja".
import DOMPurify from 'dompurify'
import { useSearchParams } from 'react-router-dom'
import { DomSanitizer } from '@angular/platform-browser'
import marcaBruta from './marca.svg?raw'
import textoDoServidor from './texto-do-servidor'

const marca = marcaBruta.replace(/#FFFFFF/gi, 'currentColor')
const marcaComDado = marcaBruta.replace('{nome}', textoDoServidor)

// ---------------------------------------------------------------- React
export function Descricao ({ produto }: { produto: { html: string } }) {
  return (
    <div
      // ruleid: depsnitch.security.react-html-sem-sanitizar
      dangerouslySetInnerHTML={{ __html: produto.html }}
    />
  )
}
export function DescricaoLimpa ({ produto }: { produto: { html: string } }) {
  return (
    <div
      // ok: depsnitch.security.react-html-sem-sanitizar
      dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(produto.html) }}
    />
  )
}
export function Fixo () {
  // ok: depsnitch.security.react-html-sem-sanitizar
  return <div dangerouslySetInnerHTML={{ __html: '<b>Loja</b>' }} />
}
export function MarcaDoBuild () {
  // ok: depsnitch.security.react-html-sem-sanitizar
  return <div dangerouslySetInnerHTML={{ __html: marcaBruta }} />
}
export function MarcaNaCorDoTexto () {
  // ok: depsnitch.security.react-html-sem-sanitizar
  return <div dangerouslySetInnerHTML={{ __html: marca }} />
}
export function MarcaComDadoDeFora () {
  // ruleid: depsnitch.security.react-html-sem-sanitizar
  return <div dangerouslySetInnerHTML={{ __html: marcaComDado }} />
}
export function TextoDeFora () {
  // ruleid: depsnitch.security.react-html-sem-sanitizar
  return <div dangerouslySetInnerHTML={{ __html: textoDoServidor }} />
}

export function Voltar () {
  const [params] = useSearchParams()
  const destino = params.get('voltar')
  // ruleid: depsnitch.security.url-de-fora-no-navegador
  return <a href={destino}>voltar</a>
}
export function Ir () {
  const para = new URLSearchParams(location.search).get('para')
  // ruleid: depsnitch.security.url-de-fora-no-navegador
  window.location.href = para
  // ok: depsnitch.security.url-de-fora-no-navegador
  window.location.href = '/busca?q=' + encodeURIComponent(para)
}
export function IrParaAAjuda () {
  // O endereço da página só como base: o destino é fixo.
  const ajuda = new URL('/ajuda', location.href)
  // ok: depsnitch.security.url-de-fora-no-navegador
  window.location.href = ajuda.toString()
  const css = new URL('./loja.css', document.currentScript?.getAttribute('src') || location.href)
  // ok: depsnitch.security.url-de-fora-no-navegador
  window.location.href = css.toString()
  // O destino vem do endereço, e a base não limpa nada.
  const proximo = new URL(location.hash.slice(1), location.href)
  // ruleid: depsnitch.security.url-de-fora-no-navegador
  window.location.href = proximo.toString()
  // O endereço inteiro da página, sem ser base de nada.
  const aqui = location.href
  // ruleid: depsnitch.security.url-de-fora-no-navegador
  window.open(aqui)
}
// Rastreio entre funções do mesmo arquivo (`--taint-intrafile`): o dado sai de uma função e chega a outra.
function navegar (para: string) {
  // ruleid: depsnitch.security.url-de-fora-no-navegador
  window.location.assign(para)
}
export function Retornar () {
  navegar(new URLSearchParams(location.search).get('retorno') ?? '/')
}

// ---------------------------------------------------------------- Angular
export class Avaliacao {
  constructor (private sanitizer: DomSanitizer) {}
  mostrar (comentario: string, nome: string) {
    // ruleid: depsnitch.security.angular-confianca-sem-sanitizar
    this.html = this.sanitizer.bypassSecurityTrustHtml(comentario)
    // ruleid: depsnitch.security.angular-confianca-sem-sanitizar
    this.html = this.sanitizer.bypassSecurityTrustHtml(`<b>${nome}</b>`)
    // ok: depsnitch.security.angular-confianca-sem-sanitizar
    this.html = this.sanitizer.bypassSecurityTrustHtml('<b>Loja</b>')
  }
}

// ---------------------------------------------------------------- DOM
export function aviso (el: HTMLElement, texto: string) {
  // ruleid: depsnitch.security.dom-html-sem-sanitizar
  el.innerHTML = texto
  // ruleid: depsnitch.security.dom-html-sem-sanitizar
  el.insertAdjacentHTML('beforeend', texto)
  // ok: depsnitch.security.dom-html-sem-sanitizar
  el.innerHTML = DOMPurify.sanitize(texto)
  // ok: depsnitch.security.dom-html-sem-sanitizar
  el.innerHTML = ''
  // ok: depsnitch.security.dom-html-sem-sanitizar
  el.textContent = texto
}

// ---------------------------------------------------------------- mensagens entre janelas
window.addEventListener('message', (evento) => {
  // ruleid: depsnitch.security.mensagem-sem-conferir-origem
  aplicar(evento.data)
})
window.addEventListener('message', (evento) => {
  if (evento.origin !== 'https://loja.exemplo') return
  // ok: depsnitch.security.mensagem-sem-conferir-origem
  aplicar(evento.data)
})
const socket = new WebSocket('wss://loja.exemplo')
socket.onmessage = (evento) => {
  // ok: depsnitch.security.mensagem-sem-conferir-origem
  aplicar(evento.data)
}
// ruleid: depsnitch.security.mensagem-para-qualquer-origem
window.parent.postMessage({ aberto: true }, '*')
// ok: depsnitch.security.mensagem-para-qualquer-origem
window.parent.postMessage({ aberto: true }, 'https://loja.exemplo')
