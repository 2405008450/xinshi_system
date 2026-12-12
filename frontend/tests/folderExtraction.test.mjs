import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {documentCountOptions,folderExtractionValues,folderCountableFile} from '../src/utils/folderExtraction.js'
import {applyFileWordCountValue} from '../src/utils/wordCountMatrix.js'
test('A 模式的两项独立可选，B 模式不沿用字数设置',()=>{
  assert.deepEqual(documentCountOptions(), {extraction_mode:'full',include_hidden:false,include_extra:false})
  for(const includeHidden of [false,true])for(const includeExtra of [false,true]){
    const options={includeHidden,includeExtra}
    assert.deepEqual(documentCountOptions('full',options),{extraction_mode:'full',include_hidden:includeHidden,include_extra:includeExtra})
    assert.deepEqual(documentCountOptions('pages_only',options),{extraction_mode:'pages_only',include_hidden:false,include_extra:false})
  }
})
test('回填页数、字数互不覆盖，保留已有份数与时长，未知页数不写零',()=>{
  for(const dimension of ['company','preliminary']){
    const counts={words:14,pages:2,documents:1,hours:2}
    const withPages=applyFileWordCountValue(counts,dimension,'pages',6)
    assert.equal(withPages.words,14)
    assert.equal(withPages.pages,6)
    const withWords=applyFileWordCountValue(withPages,dimension,'words',30)
    assert.deepEqual([withWords.pages,withWords.words,withWords.documents,withWords.hours],[6,30,1,2])
    assert.deepEqual(applyFileWordCountValue(withWords,dimension,'pages',null),withWords)
  }
})
const words=result=>result?.status==='counted'?{words:result.words,characters_no_spaces:result.characters_no_spaces,cjk_chars_korean_words:result.cjk_chars_korean_words}:{}
test('A模式保留字数并加入页数',()=>{
  const result=folderExtractionValues({status:'counted',words:20,pages:3},'full',words)
  assert.equal(result.words,20);assert.equal(result.pages,3)
})
test('B模式即使收到旧字数结果也只保留页数',()=>{
  assert.deepEqual(folderExtractionValues({status:'counted',words:20,pages:3},'pages_only',words),{pages:3})
})
test('页数未知保持未填，不能回填为零；实际零值仍保留',()=>{
  assert.deepEqual(folderExtractionValues({pages:null},'pages_only',words),{})
  assert.deepEqual(folderExtractionValues({pages:0},'pages_only',words),{pages:0})
})
test('字数失败但页数成功时可应用页数',()=>{
  assert.deepEqual(folderExtractionValues({status:'needs_ocr',pages:2},'full',words),{pages:2})
})
test('文件提取入口接受WPS专有格式及现有格式',()=>{
  for(const name of ['file.wps','file.et','file.dps','file.docx','file.pdf','file.tiff'])assert.equal(folderCountableFile.test(name),true)
  assert.equal(folderCountableFile.test('file.exe'),false)
})

const apiSource=readFileSync(new URL('../src/api/documentWordCounts.js',import.meta.url),'utf8')
const waitCode=apiSource.slice(apiSource.indexOf('export async function waitForDocumentCount'),apiSource.indexOf('export const inspectSingleSharedSource')).replace('export ','')
test('切换模式取消等待时，同时取消已创建的后端任务',async()=>{
  const controller=new AbortController(),cancelled=[]
  const wait=runInNewContext(`${waitCode};waitForDocumentCount`,{
    cancelDocumentCount:id=>{cancelled.push(id);return Promise.resolve()},
    api:{get:(_url,{signal})=>new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>reject(new Error('aborted')),{once:true}))},setTimeout,
  })
  const pending=wait('old-job',controller.signal)
  controller.abort()
  await assert.rejects(pending,/aborted/)
  assert.deepEqual(cancelled,['old-job'])
})
test('取得任务号前已经取消，也不会留下未取消的已知任务',async()=>{
  const controller=new AbortController(),cancelled=[];controller.abort()
  const wait=runInNewContext(`${waitCode};waitForDocumentCount`,{
    cancelDocumentCount:id=>{cancelled.push(id);return Promise.resolve()},api:{get:()=>assert.fail('不能继续轮询')},setTimeout,
  })
  await wait('late-job',controller.signal)
  assert.deepEqual(cancelled,['late-job'])
})
