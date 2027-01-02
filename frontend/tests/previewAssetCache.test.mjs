import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import {createServer,request} from 'node:http'
import {fileURLToPath} from 'node:url'
import {createPreviewAssetCache} from '../plugins/previewAssetCache.js'

test('预览缓存仅提供哈希资源，支持条件请求且不暴露 API 或目录外文件',async()=>{
 const parent=fileURLToPath(new URL('../tmp/',import.meta.url));fs.mkdirSync(parent,{recursive:true})
 const directory=fs.mkdtempSync(path.join(parent,'preview-cache-'))
 fs.mkdirSync(path.join(directory,'assets'));fs.writeFileSync(path.join(directory,'assets/example-Abcd1234.js'),'export default 1')
 fs.writeFileSync(path.join(directory,'private-Abcd1234.js'),'private')
 fs.writeFileSync(path.join(directory,'assets/hidden-Abcd1234.js'),'not in manifest')
 const middleware=createPreviewAssetCache(directory,{},new Set(['assets/example-Abcd1234.js']))
 const server=createServer((req,res)=>middleware(req,res,()=>{res.statusCode=404;res.end()}))
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
 const get=(url,method='GET',headers={})=>new Promise((resolve,reject)=>{
  const req=request({hostname:'127.0.0.1',port:server.address().port,path:url,method,headers},res=>{let body='';res.on('data',data=>body+=data);res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,body}))})
  req.on('error',reject);req.end()
 })
 try{
  const asset=await get('/assets/example-Abcd1234.js')
  assert.equal(asset.status,200);assert.equal(asset.body,'export default 1');assert.match(asset.headers['cache-control'],/immutable/)
  assert.equal((await get('/assets/example-Abcd1234.js','GET',{'if-none-match':asset.headers.etag})).status,304)
  assert.equal((await get('/assets/example-Abcd1234.js','HEAD')).body,'')
  assert.equal((await get('/assets/%2e%2e%2fprivate-Abcd1234.js')).status,404)
  assert.equal((await get('/api/example-Abcd1234.js')).status,404)
  assert.equal((await get('/assets/hidden-Abcd1234.js')).status,404)
 }finally{
  await new Promise(resolve=>server.close(resolve))
  const target=path.resolve(directory)
  assert.ok(target.startsWith(path.resolve(parent)+path.sep))
  fs.rmSync(target,{recursive:true,force:true})
 }
})
