import test from 'node:test'
import assert from 'node:assert/strict'
import {decodeBlobApiError,normalizeApiError} from '../src/utils/errorMessages.js'
test('附件下载失败的Blob错误体保留后端具体原因',async()=>{
 const error={response:{status:404,data:new Blob([JSON.stringify({detail:'附件文件不在本机，请检查存储源站'})],{type:'application/json'})}}
 await decodeBlobApiError(error)
 assert.equal(normalizeApiError(error).detail,'附件文件不在本机，请检查存储源站')
})
test('非JSON及过大的错误体不抛出解析错误',async()=>{
 for(const data of [new Blob(['<html>server error</html>']),new Blob(['x'.repeat(70000)])]){
  const error={response:{status:502,data}};await decodeBlobApiError(error);assert.equal(error.response.data,data)
 }
})
