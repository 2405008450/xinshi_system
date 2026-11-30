import test from 'node:test'
import assert from 'node:assert/strict'
import {requestAttachmentCloudLogin} from '../src/utils/attachmentCloudLogin.js'
test('并发附件请求共用一个登录弹窗，完成后可以重新请求',async()=>{
 const oldWindow=globalThis.window,oldEvent=globalThis.CustomEvent,events=[]
 globalThis.CustomEvent=class {constructor(type,options){this.type=type;this.detail=options.detail}}
 globalThis.window={dispatchEvent:event=>events.push(event)}
 try{
  const a=requestAttachmentCloudLogin({origin:'https://cloud.example'}),b=requestAttachmentCloudLogin({origin:'https://cloud.example'})
  assert.equal(a,b);assert.equal(events.length,1)
  events[0].detail.resolve();await Promise.all([a,b])
  const c=requestAttachmentCloudLogin({});assert.equal(events.length,2);events[1].detail.reject(new Error('cancel'));await assert.rejects(c,/cancel/)
 }finally{globalThis.window=oldWindow;globalThis.CustomEvent=oldEvent}
})
