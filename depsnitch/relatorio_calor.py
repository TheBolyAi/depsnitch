"""O mapa de calor do codigo: retangulos em que a area e o tamanho do tipo e a cor e a metrica escolhida.

Responde "onde o problema se concentra?" de relance: um retangulo grande e escuro e muito codigo com muito
problema. Os tipos ficam agrupados por namespace, e os namespaces por assembly. Sai do `arquitetura.json` da
corrida, sem consultar nada.

Como no mapa de dependencia, o Python so prepara o dado (`dados`) e a moldura (`html_do_calor`); o desenho e feito
no navegador. A conta dos retangulos (`DepsnitchCalor`) e JavaScript puro, sem pagina, e os testes a rodam no Node.
O dado vai compactado (gzip + base64): sao milhares de tipos. Sem JavaScript o cartao nao aparece; as listas de
"Onde mexer", logo abaixo, trazem os mesmos tipos em tabela.
"""
from __future__ import annotations

import base64
import gzip
import html
import json

from .arquitetura import metricas

METRICAS = (
    # (chave, rotulo, unidade, campo do tipo no arquitetura.json, limiar em `limiares` ou None)
    ("divida", "dívida técnica", "min", "dividaMinutos", None),
    ("complexidade", "complexidade do método mais complexo", "", "maiorComplexidadeDeFonte", "complexidadeDeFonte"),
    ("dependencias", "tipos de que depende", "", "ce", "dependenciasDoTipo"),
    ("coesao", "falta de coesão (LCOM)", "", "lcom", "lcom"),
)
# Divida nao tem limiar: as faixas sao de tempo de trabalho (meia hora, duas horas, um dia de 8 h, tres dias).
FAIXAS_DA_DIVIDA = (30, 120, 480, 1440)


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _n(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def dados(doc: dict) -> dict:
    """O que o navegador precisa, enxuto.

    - `asm`: os assemblies; `ns`: `[indice do assembly, nome do namespace]`;
    - `t`: um por tipo desenhado, `[indice do namespace, nome sem o namespace, linhas logicas, e um numero por
      metrica, na ordem de `METRICAS`]`. Numero que a corrida nao tem sai `null`, e o tipo fica sem cor naquela
      metrica: nunca como zero;
    - `lim`: o limiar de cada metrica (ou `null`), para a escala de cor;
    - `fora`: quantos tipos nao foram desenhados, e por que.

    Fica de fora o tipo sem linha de codigo (interface, enum: nao ha area para desenhar) e o gerado por ferramenta
    (ninguem o escreveu). A ordem e sempre a mesma.
    """
    # documento gravado antes de os limiares irem para o arquivo: valem os de partida, como no resto da aba
    limiares = {**metricas.LIMIARES_PADRAO, **(doc.get("limiares") or {})}
    tipos = sorted(doc.get("tipos") or [], key=lambda t: t["nome"])
    gerados = sum(1 for t in tipos if t.get("gerado"))
    sem_linha = sum(1 for t in tipos if not t.get("gerado") and not (t.get("pontosDeSequencia") or 0))
    desenhados = [t for t in tipos if not t.get("gerado") and (t.get("pontosDeSequencia") or 0) > 0]
    assemblies = sorted({t["assembly"] for t in desenhados})
    grupos = sorted({(t["assembly"], t["namespace"]) for t in desenhados})
    ia = {a: i for i, a in enumerate(assemblies)}
    ig = {g: i for i, g in enumerate(grupos)}

    def curto(t: dict) -> str:
        nome, ns = t["nome"], t["namespace"]
        return nome[len(ns) + 1:] if ns and nome.startswith(ns + ".") else nome

    def numero(v):
        return None if v is None else (round(v, 3) if isinstance(v, float) else v)

    return {"asm": assemblies, "ns": [[ia[a], ns] for a, ns in grupos],
            "t": [[ig[(t["assembly"], t["namespace"])], curto(t), t["pontosDeSequencia"], *[numero(t.get(m[3])) for m in METRICAS]] for t in desenhados],
            "lim": [limiares.get(m[4]) if m[4] else None for m in METRICAS],
            "fora": {"gerados": gerados, "semLinha": sem_linha}}


def compactar(d: dict) -> str:
    """gzip + base64, sem o `=` do fim (o navegador aceita, e o atributo fica so com letras, numeros, `+` e `/`)."""
    bruto = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(bruto, compresslevel=9, mtime=0)).decode("ascii").rstrip("=")


def descompactar(texto: str) -> dict:
    return json.loads(gzip.decompress(base64.b64decode(texto + "=" * (-len(texto) % 4))).decode("utf-8"))


def html_do_calor(doc: dict) -> str:
    """O cartao do mapa de calor. Vazio quando nao ha tipo com linha de codigo para desenhar."""
    d = dados(doc)
    if not d["t"]:
        return ""
    opcoes = "".join(f"<option value='{i}'>{_e(m[1])}</option>" for i, m in enumerate(METRICAS))
    fora = d["fora"]
    nota_fora = " ".join(filter(None, [
        f"{_n(fora['semLinha'])} tipo(s) sem linha de código (interface, enum) não têm área para desenhar." if fora["semLinha"] else "",
        f"{_n(fora['gerados'])} tipo(s) gerado(s) por ferramenta ficam de fora." if fora["gerados"] else ""]))
    return (
        "<div class='cartao largo arq-calor' hidden><h3>Mapa de calor do código</h3>"
        "<p class='cartao-sub'>Cada retângulo é um tipo. A <b>área</b> é o tamanho dele, em linhas lógicas; a <b>cor</b> é a métrica "
        "escolhida: quanto mais escuro, pior. Os tipos ficam juntos por namespace, e os namespaces por assembly. "
        "Retângulo grande e escuro é muito código com muito problema: comece por ele.</p>"
        "<div class='arq-calor-ctl'><label>Cor por <select class='arq-calor-metrica' aria-label='métrica que dá a cor'>"
        f"{opcoes}</select></label><span class='arq-calor-legenda' aria-hidden='true'></span></div>"
        f"<div class='arq-calor-palco' data-calor='{compactar(d)}'><svg class='arq-calor-svg' role='img' "
        "aria-label='Mapa de calor do código. Os mesmos tipos estão nas tabelas abaixo.'></svg></div>"
        "<p class='arq-nota arq-calor-ficha' aria-live='polite'>Passe o mouse num retângulo para ver o tipo; clique para fixar o nome aqui.</p>"
        f"<p class='arq-nota'>{_e(nota_fora)} Sem cor (hachurado): a corrida não tem aquele número para o tipo.</p></div>")


CSS = r"""
.js [hidden].arq-calor{display:block}
.arq-calor-ctl{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin:8px 0 10px;font-size:.84rem;color:var(--texto-sutil)}
.arq-calor-ctl select{font:inherit;font-weight:600;color:var(--texto);background:var(--superficie);border:1px solid var(--borda);
border-radius:var(--r1);padding:5px 8px;margin-left:6px}
.arq-calor-legenda{display:inline-flex;flex-wrap:wrap;gap:4px 12px;align-items:center}
.arq-calor-legenda i{display:inline-block;width:14px;height:14px;border-radius:3px;vertical-align:-2px;margin-right:5px;border:1px solid var(--borda)}
.arq-calor-palco{border:1px solid var(--borda);border-radius:var(--r2);background:var(--fundo);overflow:hidden}
.arq-calor-svg{display:block;width:100%;height:auto;font-family:var(--fonte)}
.cl-t{stroke:var(--superficie);stroke-width:.6;cursor:pointer}.cl-t:hover,.cl-t.cl-fixo{stroke:var(--texto);stroke-width:2}
.cl-0{fill:color-mix(in srgb,var(--ok) 26%,var(--superficie))}.cl-1{fill:color-mix(in srgb,var(--aviso) 30%,var(--superficie))}
.cl-2{fill:color-mix(in srgb,var(--aviso) 68%,var(--superficie))}.cl-3{fill:color-mix(in srgb,var(--erro) 58%,var(--aviso))}
.cl-4{fill:var(--erro)}.cl-x{fill:url(#cl-hachura)}
i.cl-0{background:color-mix(in srgb,var(--ok) 26%,var(--superficie))}i.cl-1{background:color-mix(in srgb,var(--aviso) 30%,var(--superficie))}
i.cl-2{background:color-mix(in srgb,var(--aviso) 68%,var(--superficie))}i.cl-3{background:color-mix(in srgb,var(--erro) 58%,var(--aviso))}i.cl-4{background:var(--erro)}
.cl-ns{fill:none;stroke:var(--texto-sutil);stroke-width:1;pointer-events:none}
.cl-asm{fill:none;stroke:var(--texto);stroke-width:2;pointer-events:none}
.cl-rot{font-size:11px;font-weight:700;fill:var(--texto);pointer-events:none;paint-order:stroke;stroke:var(--fundo);stroke-width:3px}
.cl-hachura-l{stroke:var(--texto-sutil);stroke-width:1}
"""

# A conta dos retangulos ("squarified treemap": Bruls, Huizing e van Wijk, 2000). Funcao pura, sem pagina.
NUCLEO_JS = r"""
var DepsnitchCalor=(function(){
// reparte o retangulo (x,y,w,h) entre os itens, na proporcao do valor de cada um, buscando retangulos perto do quadrado
function repartir(itens,x,y,w,h){
  var saida=[],resto=itens.filter(function(i){return i.v>0}).sort(function(a,b){return b.v-a.v||a.k-b.k});
  var total=resto.reduce(function(s,i){return s+i.v},0);
  if(!total||w<=0||h<=0)return saida;
  var escala=w*h/total;
  function pior(linha,lado){
    var soma=0,maior=0,menor=Infinity;
    linha.forEach(function(i){var a=i.v*escala;soma+=a;maior=Math.max(maior,a);menor=Math.min(menor,a)});
    return Math.max(lado*lado*maior/(soma*soma),soma*soma/(lado*lado*menor));
  }
  while(resto.length){
    var lado=Math.min(w,h),linha=[resto[0]],n=1;
    while(n<resto.length&&pior(linha.concat([resto[n]]),lado)<=pior(linha,lado)){linha.push(resto[n]);n++}
    var area=linha.reduce(function(s,i){return s+i.v*escala},0),esp=area/lado,pos=0;
    linha.forEach(function(i){
      var c=i.v*escala/esp;
      if(w>=h)saida.push({k:i.k,x:x,y:y+pos,w:esp,h:c});else saida.push({k:i.k,x:x+pos,y:y,w:c,h:esp});
      pos+=c;
    });
    if(w>=h){x+=esp;w-=esp}else{y+=esp;h-=esp}
    resto=resto.slice(n);
  }
  return saida;
}
// d: o dado do Python. Devolve os retangulos de assembly, de namespace e de tipo, em tres niveis
function arrumar(d,W,H,borda,cab){
  var porNs={},porAsm={},somaNs=[],somaAsm=[],i;
  for(i=0;i<d.ns.length;i++)somaNs.push(0);
  for(i=0;i<d.asm.length;i++)somaAsm.push(0);
  d.t.forEach(function(t,k){(porNs[t[0]]=porNs[t[0]]||[]).push(k);somaNs[t[0]]+=t[2];somaAsm[d.ns[t[0]][0]]+=t[2]});
  d.ns.forEach(function(g,k){(porAsm[g[0]]=porAsm[g[0]]||[]).push(k)});
  var r={asm:[],ns:[],t:[]};
  repartir(d.asm.map(function(_,k){return {k:k,v:somaAsm[k]}}),0,0,W,H).forEach(function(a){
    r.asm.push(a);
    var temCab=a.h>cab*2.2&&a.w>60;
    repartir((porAsm[a.k]||[]).map(function(k){return {k:k,v:somaNs[k]}}),a.x+borda,a.y+(temCab?cab:borda),
             Math.max(a.w-2*borda,0),Math.max(a.h-borda-(temCab?cab:borda),0)).forEach(function(g){
      r.ns.push(g);
      repartir((porNs[g.k]||[]).map(function(k){return {k:k,v:d.t[k][2]}}),g.x,g.y,g.w,g.h).forEach(function(t){r.t.push(t)});
    });
  });
  return r;
}
// a faixa de cor (0 a 4) de um valor; -1 quando a corrida nao tem o numero
function faixa(v,limiar,faixasSemLimiar){
  if(v===null||v===undefined)return -1;
  if(limiar===null||limiar===undefined){
    if(v<=0)return 0;
    for(var i=0;i<faixasSemLimiar.length;i++)if(v<faixasSemLimiar[i])return i===0?0:i;
    return 4;
  }
  var p=v/limiar;
  return p<=.5?0:p<=1?1:p<=1.5?2:p<=2?3:4;
}
return {repartir:repartir,arrumar:arrumar,faixa:faixa};
})();
if(typeof module!=='undefined')module.exports=DepsnitchCalor;
"""

PAGINA_JS = r"""
(function(){
var METRICAS=__METRICAS__,FAIXAS=__FAIXAS__;
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function n(v){return typeof v==='number'?(Math.round(v*100)/100).toLocaleString('pt-BR'):'sem número'}
[].forEach.call(document.querySelectorAll('.arq-calor'),function(cx){
  var palco=cx.querySelector('.arq-calor-palco'),svg=cx.querySelector('.arq-calor-svg'),sel=cx.querySelector('.arq-calor-metrica');
  var ficha=cx.querySelector('.arq-calor-ficha'),legenda=cx.querySelector('.arq-calor-legenda'),d=null,fixo=null,W=1200,H=620;
  function falhou(){cx.querySelector('.arq-calor-ctl').hidden=true;palco.hidden=true;
    ficha.textContent='Este navegador não desenha o mapa de calor. Os mesmos tipos estão nas tabelas abaixo.'}
  function texto(k){var t=d.t[k],g=d.ns[t[0]],m=+sel.value;
    return (g[1]?g[1]+'.':'')+t[1]+' · '+d.asm[g[0]]+' · '+n(t[2])+' linhas lógicas · '+METRICAS[m][0]+': '+n(t[3+m])+(METRICAS[m][1]?' '+METRICAS[m][1]:'')
      +(typeof d.lim[m]==='number'?' (limiar '+n(d.lim[m])+')':'')}
  function desenhar(){
    var m=+sel.value,r=DepsnitchCalor.arrumar(d,W,H,3,16),p=[];
    p.push("<defs><pattern id='cl-hachura' width='6' height='6' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>"
      +"<line class='cl-hachura-l' x1='0' y1='0' x2='0' y2='6'/></pattern></defs>");
    r.t.forEach(function(t){var f=DepsnitchCalor.faixa(d.t[t.k][3+m],d.lim[m],FAIXAS);
      p.push("<rect class='cl-t cl-"+(f<0?'x':f)+(t.k===fixo?' cl-fixo':'')+"' data-k='"+t.k+"' x='"+t.x.toFixed(1)+"' y='"+t.y.toFixed(1)
        +"' width='"+t.w.toFixed(1)+"' height='"+t.h.toFixed(1)+"'><title>"+esc(texto(t.k))+"</title></rect>")});
    r.ns.forEach(function(g){p.push("<rect class='cl-ns' x='"+g.x.toFixed(1)+"' y='"+g.y.toFixed(1)+"' width='"+g.w.toFixed(1)+"' height='"+g.h.toFixed(1)+"'/>")});
    r.asm.forEach(function(a){
      p.push("<rect class='cl-asm' x='"+(a.x+1).toFixed(1)+"' y='"+(a.y+1).toFixed(1)+"' width='"+Math.max(a.w-2,0).toFixed(1)+"' height='"+Math.max(a.h-2,0).toFixed(1)+"'/>");
      if(a.h>35&&a.w>60){var nome=d.asm[a.k],cabe=Math.floor((a.w-10)/6.6);
        p.push("<text class='cl-rot' x='"+(a.x+6).toFixed(1)+"' y='"+(a.y+12).toFixed(1)+"'>"+esc(nome.length>cabe?nome.slice(0,Math.max(cabe-1,1))+'…':nome)+"</text>")}
    });
    svg.setAttribute('viewBox','0 0 '+W+' '+H);svg.innerHTML=p.join('');
    var lim=d.lim[m],rot=typeof lim==='number'
      ?['até metade do limiar','até o limiar ('+n(lim)+')','até 1,5 vez','até 2 vezes','mais de 2 vezes o limiar']
      :['menos de 30 min','até 2 h','até 1 dia de trabalho','até 3 dias','mais de 3 dias'];
    legenda.innerHTML=rot.map(function(t,i){return "<span><i class='cl-"+i+"'></i>"+esc(t)+"</span>"}).join('');
  }
  svg.addEventListener('click',function(ev){var k=ev.target.getAttribute('data-k');if(k===null)return;
    fixo=fixo===+k?null:+k;ficha.textContent=fixo===null?'Passe o mouse num retângulo para ver o tipo; clique para fixar o nome aqui.':texto(fixo);desenhar()});
  sel.addEventListener('change',function(){desenhar();if(fixo!==null)ficha.textContent=texto(fixo)});
  if(typeof DecompressionStream==='undefined'){falhou();return}
  try{
    var z=palco.getAttribute('data-calor');z+='==='.slice(0,(4-z.length%4)%4);
    var bin=atob(z),u=new Uint8Array(bin.length);for(var i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);
    new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text().then(function(t){
      d=JSON.parse(t);palco.removeAttribute('data-calor');desenhar()},falhou);
  }catch(e){falhou()}
});
})();
""".replace("__METRICAS__", json.dumps([[m[1], m[2]] for m in METRICAS], ensure_ascii=False)).replace("__FAIXAS__", json.dumps(list(FAIXAS_DA_DIVIDA)))

JS = NUCLEO_JS + PAGINA_JS
