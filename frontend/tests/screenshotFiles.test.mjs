import assert from 'node:assert/strict'
import test from 'node:test'
import { clipboardScreenshotFiles,screenshotFileError } from '../src/utils/screenshotFiles.js'

test('剪贴板 items 与 files 同时存在时只取一份截图，忽略文字和非图片文件',()=>{
 const image={name:'image.png',type:'image/png',size:20},text={name:'a.txt',type:'text/plain',size:2}
 assert.deepEqual(clipboardScreenshotFiles({items:[{kind:'string',type:'text/plain'},{kind:'file',type:'image/png',getAsFile:()=>image}],files:[image,text]}),[image])
 assert.deepEqual(clipboardScreenshotFiles({items:[{kind:'file',type:'image/png',getAsFile:()=>null}],files:[image,text]}),[image])
 assert.deepEqual(clipboardScreenshotFiles({files:[text]}),[])
 assert.deepEqual(clipboardScreenshotFiles(null),[])
})
test('文件选择与粘贴共用类型、空文件及大小校验，5MB边界允许',()=>{
 const types=['image/png','image/jpeg','image/webp'],limit=5*1024*1024
 assert.equal(screenshotFileError({type:'image/png',size:limit},types,limit),'')
 assert.match(screenshotFileError({type:'image/png',size:limit+1},types,limit),/5MB/)
 assert.match(screenshotFileError({type:'image/png',size:0},types,limit),/不能为空/)
 assert.match(screenshotFileError({type:'application/pdf',size:10},types,limit),/格式/)
})
