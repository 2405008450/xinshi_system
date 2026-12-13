import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {documentCountOptions,extractedDocuments,folderExtractionMetrics,folderExtractionValues,folderCountableFile} from '../src/utils/folderExtraction.js'
import {applyFileWordCountValue, FILE_WORD_COUNT_METRICS} from '../src/utils/wordCountMatrix.js'
test('A 模式的两项独立可选，B 模式不沿用字数设置',()=>{
  assert.deepEqual(documentCountOptions(), {extraction_mode:'full',image_mode:'detect',include_hidden:false,include_extra:false})
  for(const includeHidden of [false,true])for(const includeExtra of [false,true]){
    const options={includeHidden,includeExtra}
    assert.deepEqual(documentCountOptions('full',options),{extraction_mode:'full',image_mode:'detect',include_hidden:includeHidden,include_extra:includeExtra})
    assert.deepEqual(documentCountOptions('pages_only',options),{extraction_mode:'pages_only',image_mode:'off',include_hidden:false,include_extra:false})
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
const fullFile = {status:'counted',words:20,characters_no_spaces:45,cjk_chars_korean_words:12,foreign_words:6,pages:3}
test('A 模式的单文件和目录预览与工作量弹窗使用相同口径，外文字数独立回填',()=>{
  const metrics = folderExtractionMetrics('full')
  assert.deepEqual(metrics.map(item => item.key).sort(), FILE_WORD_COUNT_METRICS.map(item => item.key).sort())
  assert.equal(metrics.find(item => item.key === 'foreign_words').label, '外文字数')
  assert.deepEqual(folderExtractionValues(fullFile,'full'),{
    words:20,characters_no_spaces:45,cjk_chars_korean_words:12,foreign_words:6,pages:3,documents:1,
  })
})
test('A 模式保留实际的 0 外文字数，缺失或无效的统计留空',()=>{
  assert.equal(folderExtractionValues({...fullFile,foreign_words:0},'full').foreign_words,0)
  for (const foreign_words of [undefined,null,-1,2.5,'6']) {
    const result = folderExtractionValues({...fullFile,foreign_words},'full')
    assert.equal('foreign_words' in result,false)
    assert.equal(result.words,20)
  }
  for (const status of ['failed','cancelled','needs_ocr']) {
    assert.deepEqual(folderExtractionValues({...fullFile,status},'full'),{pages:3})
  }
})
test('B 模式只保留份数和页数，页数未知时也计一份',()=>{
  assert.deepEqual(folderExtractionValues(fullFile,'pages_only'),{pages:3,documents:1})
  assert.deepEqual(folderExtractionValues({...fullFile,pages:null},'pages_only'),{documents:1})
  assert.deepEqual(folderExtractionMetrics('pages_only').map(item=>item.key),['pages','documents'])
})
test('仅成功文件计一份，失败、取消或待识别的结果不填份数',()=>{
  assert.equal(extractedDocuments({status:'counted',pages:40,documents:1}),1)
  for (const status of ['cancelled','failed','needs_ocr',undefined]) {
    assert.equal(extractedDocuments({status,documents:1}),null)
    assert.deepEqual(folderExtractionValues({status,documents:1},'pages_only'),{})
  }
})
test('多文件回填字数或页数会补齐空白份数，已填的份数须主动选择才改写',()=>{
  for (const dimension of ['company','preliminary']) {
    for (const metric of ['words','foreign_words','pages']) {
      const filled = applyFileWordCountValue({},dimension,metric,10,3)
      assert.equal(filled.documents,3)
      assert.equal(filled[metric],10)
      for (const documents of [0,5]) {
        assert.equal(applyFileWordCountValue({documents},dimension,metric,10,3).documents,documents)
      }
      assert.equal(applyFileWordCountValue({},dimension,metric,10,0).documents,null)
      assert.equal(applyFileWordCountValue({},dimension,metric,null,2).documents,null)
    }
    const changed = applyFileWordCountValue({documents:5,pages:2},dimension,'documents',3,3)
    assert.deepEqual([changed.documents,changed.pages],[3,2])
  }
})
test('页数未知保持未填，不能回填为零；实际零值仍保留',()=>{
  assert.deepEqual(folderExtractionValues({pages:null},'pages_only'),{})
  assert.deepEqual(folderExtractionValues({pages:0},'pages_only'),{pages:0})
})
test('字数失败但页数成功时可应用页数',()=>{
  assert.deepEqual(folderExtractionValues({status:'needs_ocr',pages:2},'full'),{pages:2})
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
