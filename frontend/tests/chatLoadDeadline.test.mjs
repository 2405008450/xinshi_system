import test from 'node:test'
import assert from 'node:assert/strict'
import {chatLoadDeadline} from '../src/utils/chatLoadDeadline.js'
test('successful load finishes without aborting the controller',async()=>{
 const controller=new AbortController()
 assert.equal(await chatLoadDeadline(()=>Promise.resolve('ready'),controller,20),'ready')
 await new Promise(resolve=>setTimeout(resolve,25));assert.equal(controller.signal.aborted,false)
})
test('a stalled queued or adapter request exits loading and is aborted',async()=>{
 const controller=new AbortController()
 await assert.rejects(chatLoadDeadline(()=>new Promise(()=>{}),controller,5),{code:'CHAT_LOAD_TIMEOUT'})
 assert.equal(controller.signal.aborted,true)
})
test('network errors remain available for retry',async()=>{
 const controller=new AbortController(),error=new Error('network')
 await assert.rejects(chatLoadDeadline(()=>Promise.reject(error),controller),error)
})
