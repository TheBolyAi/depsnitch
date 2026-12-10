// Exemplos das regras de servidor (depsnitch/regras_sast/servidor.yml), lidos pelo `opengrep test`.
// `ruleid:` marca a linha que a regra TEM de achar; `ok:` a que ela NAO pode achar. Código fictício, da "Loja".
import express, { Request, Response } from 'express'
import * as fs from 'fs'
import * as path from 'path'
import * as vm from 'vm'
import * as cp from 'child_process'
import crypto from 'crypto'
import jwt from 'jsonwebtoken'
import pug from 'pug'
import cors from 'cors'
import serveIndex from 'serve-index'
import _ from 'lodash'
import axios from 'axios'
import https from 'https'

const app = express()

// ---------------------------------------------------------------- injecao de SQL
app.get('/produtos', (req: Request, res: Response) => {
  const termo = req.query.q
  // ruleid: depsnitch.security.injecao-de-sql
  db.query(`SELECT * FROM Produtos WHERE nome LIKE '%${termo}%'`)
  // ok: depsnitch.security.injecao-de-sql
  db.query('SELECT * FROM Produtos WHERE nome LIKE ?', [termo])
  // ok: depsnitch.security.injecao-de-sql
  db.query(`SELECT * FROM Produtos WHERE id = ${parseInt(req.query.id as string)}`)
})

function buscar (filtro: string) {
  // ruleid: depsnitch.security.injecao-de-sql
  return sequelize.query('SELECT * FROM Pedidos WHERE cliente = ' + filtro)
}
app.post('/pedidos', (req: Request, res: Response) => { buscar(req.body.cliente) })

// ---------------------------------------------------------------- NoSQL
app.get('/rastreio/:id', ({ params }: Request, res: Response) => {
  // ruleid: depsnitch.security.injecao-nosql
  pedidos.find({ $where: `this.numero === '${params.id}'` })
  // ruleid: depsnitch.security.injecao-nosql
  pedidos.findOne(params)
  // ok: depsnitch.security.injecao-nosql
  pedidos.findOne({ numero: String(params.id) })
  // ok: depsnitch.security.injecao-nosql
  lista.find((x: any) => x.numero === params.id)
  // O `update` do hash e do HMAC nao e o do banco (AB#80)
  // ok: depsnitch.security.injecao-nosql
  const marca = crypto.createHmac('sha256', chaveDaLoja).update(params.id).digest('hex')
  const resumo = crypto.createHash('sha256')
  // ruleid: depsnitch.security.injecao-nosql
  pedidos.findOne(params)
  // ok: depsnitch.security.injecao-nosql
  resumo.update(params.id)
  // ruleid: depsnitch.security.injecao-nosql
  pedidos.update(params, { visto: true })
  res.json({ marca, resumo: resumo.digest('hex') })
})

// ---------------------------------------------------------------- codigo e comando
app.post('/calcular', (req: Request, res: Response) => {
  // ruleid: depsnitch.security.execucao-de-codigo, depsnitch.security.codigo-montado-em-execucao
  eval(req.body.expressao)
  const contexto = { dados: req.body.linhas }
  // ruleid: depsnitch.security.execucao-de-codigo
  vm.runInContext('avaliar(dados)', contexto)
  // ok: depsnitch.security.execucao-de-codigo
  setTimeout(() => recalcular(req.body.linhas), 10)
  // ruleid: depsnitch.security.execucao-de-comando
  cp.exec('convert ' + req.body.arquivo)
  // ok: depsnitch.security.execucao-de-comando
  cp.execFile('convert', [req.body.arquivo])
})

function montar (usuario: string) {
  const codigo = usuario.substring(2)
  // ruleid: depsnitch.security.codigo-montado-em-execucao
  return eval(codigo)
}
// ok: depsnitch.security.codigo-montado-em-execucao
eval('1 + 1')

// ---------------------------------------------------------------- arquivo
app.get('/nota/:arquivo', ({ params }: Request, res: Response) => {
  // ruleid: depsnitch.security.caminho-de-arquivo
  res.sendFile(path.resolve('notas/', params.arquivo))
  // ok: depsnitch.security.caminho-de-arquivo
  res.sendFile(path.resolve('notas/', path.basename(params.arquivo)))
  // ok: depsnitch.security.caminho-de-arquivo
  res.sendFile(path.resolve('notas/indice.html'))
})
app.get('/foto', (req: Request, res: Response) => {
  const usuario = sessoes.get(req.cookies.token)
  // ok: depsnitch.security.caminho-de-arquivo
  fs.writeFile(`fotos/${usuario.id}.jpg`, 'x', () => {})
})

async function descompactar (zip: any) {
  for (const entrada of zip.files) {
    // ruleid: depsnitch.security.zip-slip
    await fs.createWriteStream('recebidos/' + entrada.path)
    // ok: depsnitch.security.zip-slip
    await fs.createWriteStream('recebidos/' + path.basename(entrada.path))
  }
}

// ---------------------------------------------------------------- rede
app.post('/avatar', async (req: Request, res: Response) => {
  // ruleid: depsnitch.security.requisicao-forjada-no-servidor
  await fetch(req.body.url)
  // ruleid: depsnitch.security.requisicao-forjada-no-servidor
  await axios.get(req.body.url)
  // ok: depsnitch.security.requisicao-forjada-no-servidor
  await fetch('https://loja.exemplo/api/avatar')
  // ok: depsnitch.security.requisicao-forjada-no-servidor
  cache.get(req.body.url)
})
app.get('/ir', ({ query }: Request, res: Response) => {
  // ruleid: depsnitch.security.redirecionamento-aberto
  res.redirect(query.para as string)
  // ok: depsnitch.security.redirecionamento-aberto
  res.redirect('/pedidos/' + query.id)
})
app.get('/ola', (req: Request, res: Response) => {
  // ruleid: depsnitch.security.xss-refletido
  res.send('<h1>Olá, ' + req.query.nome + '</h1>')
  // ok: depsnitch.security.xss-refletido
  res.send({ nome: req.query.nome })
  // ok: depsnitch.security.xss-refletido
  res.write(JSON.stringify({ nome: req.query.nome }))
  // ok: depsnitch.security.xss-refletido
  res.send('<h1>Olá, ' + escapeHtml(req.query.nome) + '</h1>')
})
app.get('/filtro', (req: Request, res: Response) => {
  // ruleid: depsnitch.security.expressao-regular-de-fora
  const re = new RegExp(req.query.padrao as string)
  // ok: depsnitch.security.expressao-regular-de-fora
  const re2 = new RegExp(escapeRegExp(req.query.padrao as string))
  // ruleid: depsnitch.security.poluicao-de-prototipo
  _.merge({}, req.body)
  // ok: depsnitch.security.poluicao-de-prototipo
  _.merge({}, PADROES)
  // ruleid: depsnitch.security.desserializacao-insegura
  serializador.unserialize(req.body.estado)
  // ok: depsnitch.security.desserializacao-insegura
  JSON.parse(req.body.estado)
  // ruleid: depsnitch.security.template-de-fora, depsnitch.security.template-montado-em-execucao
  pug.render(req.body.modelo)
  // ok: depsnitch.security.template-de-fora
  pug.renderFile('views/ola.pug', { nome: req.body.nome })
})

// ---------------------------------------------------------------- template
function perfil (modelo: string, nome: string) {
  const texto = modelo.replace('_nome_', nome)
  // ruleid: depsnitch.security.template-montado-em-execucao
  return pug.compile(texto)
}
// ok: depsnitch.security.template-montado-em-execucao
pug.compile('p Olá #{nome}')
// ok: depsnitch.security.template-montado-em-execucao
pug.compile(fs.readFileSync('views/perfil.pug', 'utf8'))

// ---------------------------------------------------------------- configuracao
// ruleid: depsnitch.security.listagem-de-pasta
app.use('/arquivos', serveIndex('arquivos'))
// ok: depsnitch.security.listagem-de-pasta
app.use('/arquivos', express.static('arquivos'))
// ruleid: depsnitch.security.tls-sem-verificacao
const agente = new https.Agent({ rejectUnauthorized: false })
// ruleid: depsnitch.security.tls-sem-verificacao
process.env.NODE_TLS_REJECT_UNAUTHORIZED = '0'
// ok: depsnitch.security.tls-sem-verificacao
const agenteComCa = new https.Agent({ ca: certificadoDaLoja })
// ruleid: depsnitch.security.cors-aberto-com-credencial
app.use(cors({ origin: true, credentials: true }))
// ok: depsnitch.security.cors-aberto-com-credencial
app.use(cors({ origin: ['https://loja.exemplo'], credentials: true }))

const segredo = 'chave-da-loja'
// ruleid: depsnitch.security.jwt-com-segredo-no-codigo
jwt.sign({ id: 1 }, segredo)
// ruleid: depsnitch.security.jwt-com-segredo-no-codigo
jwt.verify(token, 'chave-da-loja')
// ok: depsnitch.security.jwt-com-segredo-no-codigo
jwt.sign({ id: 1 }, process.env.CHAVE_JWT as string)
// ruleid: depsnitch.security.jwt-sem-algoritmo
jwt.verify(token, chave, { algorithms: ['HS256', 'none'] })
// ok: depsnitch.security.jwt-sem-algoritmo
jwt.verify(token, chave, { algorithms: ['HS256'] })

// ruleid: depsnitch.security.hash-fraco
const h = crypto.createHash('md5').update(senha).digest('hex')
// ok: depsnitch.security.hash-fraco
const h2 = crypto.createHash('sha256').update(arquivo).digest('hex')
// ok: depsnitch.security.hash-fraco
const assinatura = crypto.createHmac('sha1', chave).update(texto).digest('hex')
// ruleid: depsnitch.security.cifra-fraca
crypto.createCipheriv('aes-128-ecb', chave, null)
// ok: depsnitch.security.cifra-fraca
crypto.createCipheriv('aes-256-gcm', chave, iv)

// ruleid: depsnitch.security.xml-com-entidade-externa
libxml.parseXml(xml, { noent: true })
// ok: depsnitch.security.xml-com-entidade-externa
libxml.parseXml(xml, { noent: false })
