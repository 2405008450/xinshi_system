import test from 'node:test'
import assert from 'node:assert/strict'
import {isIllustratorFile,checkIllustratorFile,illustratorMaxBytes} from '../src/utils/illustratorFiles.js'
import {chatFileSupported,chatFileCategory,chatFileMaxBytes} from '../src/utils/chatFileTypes.js'
test('AI文件忽略大小写，归类为普通附件，保留20MB大小限制',()=>{
 for(const name of ['画稿.ai','包装.AI']){assert.ok(isIllustratorFile(name));assert.ok(chatFileSupported(name));assert.equal(chatFileCategory(name),'file');assert.equal(chatFileMaxBytes(name),20*1024*1024);checkIllustratorFile({name,size:20})}
 assert.equal(isIllustratorFile('file.ai.exe'),false)
 assert.throws(()=>checkIllustratorFile({name:'file.ai',size:0}))
 assert.throws(()=>checkIllustratorFile({name:'file.ai',size:illustratorMaxBytes+1}))
})
