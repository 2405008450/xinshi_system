import {readFileSync,statSync} from 'node:fs'
import path from 'node:path'

// 仅缓存本机预览的带内容哈希 JS/CSS；不缓存 API、HTML 或用户附件。
export function createPreviewAssetCache(directory,headers={},assets){
 const root=path.resolve(directory,'assets'),cache=new Map();let size=0
 return (request,response,next)=>{
  if(!['GET','HEAD'].includes(request.method))return next()
  let pathname
  try{pathname=decodeURIComponent(new URL(request.url,'http://localhost').pathname)}catch{return next()}
  if(!pathname.startsWith('/assets/'))return next()
  if(assets&&!assets.has(pathname.slice(1)))return next()
  const hash=/-([\w-]{8})\.(js|css)$/.exec(pathname)
  if(!hash)return next()
  const filename=path.resolve(root,pathname.slice('/assets/'.length))
  if(!filename.startsWith(root+path.sep))return next()
  let entry=cache.get(filename)
  if(!entry){
   try{
    const stat=statSync(filename)
    if(!stat.isFile()||stat.size>8*1024*1024)return next()
    const body=readFileSync(filename)
    if(size+body.length>64*1024*1024){cache.clear();size=0}
    entry={body,etag:`"${hash[1]}-${body.length}"`,type:hash[2]==='js'?'text/javascript':'text/css'}
    cache.set(filename,entry);size+=body.length
   }catch{return next()}
  }
  response.setHeader('Content-Type',entry.type+'; charset=utf-8')
  response.setHeader('Cache-Control','public, max-age=31536000, immutable')
  response.setHeader('ETag',entry.etag)
  for(const [name,value]of Object.entries(headers))response.setHeader(name,value)
  if(request.headers['if-none-match']===entry.etag){response.statusCode=304;response.end();return}
  response.setHeader('Content-Length',entry.body.length)
  response.end(request.method==='HEAD'?undefined:entry.body)
 }
}
export default function previewAssetCache(){return{
 name:'local-preview-asset-cache',
 configurePreviewServer(server){
  if(!['127.0.0.1','localhost','::1'].includes(server.config.preview.host))return
  const directory=path.resolve(server.config.root,server.config.build.outDir)
  let assets
  try{
   const manifest=JSON.parse(readFileSync(path.join(directory,'.vite/manifest.json'),'utf8'))
   assets=new Set(Object.values(manifest).flatMap(entry=>[entry.file,...(entry.css||[])]).filter(file=>file?.startsWith('assets/')))
  }catch{return}
  server.middlewares.use(createPreviewAssetCache(directory,server.config.preview.headers,assets))
 },
}}
