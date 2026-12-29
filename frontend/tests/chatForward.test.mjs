import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {File} from 'node:buffer'
import {buildMessageMenu} from '../src/utils/chatMessageMenu.js'
import {screenshotPattern,screenshotPreview} from '../src/utils/screenshotReferences.js'
import {customEmojiPattern} from '../src/utils/chatEmojiTokens.js'

const script=readFileSync(new URL('../src/utils/chatForward.js',import.meta.url),'utf8')
  .replace(/^import .*$/gm,'').replace(/^export /gm,'')
function setup(){
  const calls=[]
  const blob=new Blob(['sample'],{type:'application/octet-stream'})
  const api={
    get:async(url,options)=>{
      calls.push(url)
      return options.params?.info?{name:'原文.xliff'}:blob
    },
    post:async(url,data)=>{
      calls.push([url,data])
      return {id:'new-file'}
    },
  }
  const result=runInNewContext(script+';({sendForward,forwardable})',{
    api,File,FormData,screenshotPattern,screenshotPreview,customEmojiPattern,createUuid:()=> 'unique-id',
    getProjectChatAttachmentBlob:async id=>{calls.push(id);return blob},
    createProjectChatMessage:async(id,data,kind)=>calls.push([id,data,kind]),
    chatRequest:async(url,{data})=>calls.push([url,data]),
    uploadEditorFile:async file=>{calls.push(file.name);return {reference:'screenshot://new'}},
    uploadEditorScreenshot:async()=>({reference:'screenshot://new'}),
    readChatEmoji:async(id,mid,kind)=>{calls.push([id,mid,kind]);return new Blob(['img'],{type:'image/png'})},
  })
  return {...result,calls}
}
const file={id:'old',originalName:'原文.xliff',contentType:'application/octet-stream'}
const source={kind:'direct',projectId:'dm'}
const check=()=>{}
test('附件、表情、文字均可转发，撤回、系统和发送中的消息不可选',()=>{
  const {forwardable}=setup()
  for(const row of [{attachments:[file]},{content:'🐱'},{content:'内容'},{content:'已撤回',recalledAt:'x'},
    {content:'系统',messageType:'system'},{content:'发送中',optimisticStatus:'sending'}]){
    const message={id:'m',...row}
    const expected=!row.recalledAt&&!row.messageType&&!row.optimisticStatus
    assert.equal(forwardable(message),expected)
    assert.equal(buildMessageMenu(message,{handlers:{forward:true}}).some(item=>item.id==='forward'),expected)
  }
})
test('私聊附件转讨论群，重试不重复上传、不转发原提及和引用',async()=>{
  const {sendForward,calls}=setup()
  const job={message:{id:'1',content:'@所有人',mentionAll:true,replyToId:5,attachments:[file]},target:{kind:'discussion',projectId:'group'}}
  await sendForward(job,source,check)
  await sendForward(job,source,check)
  assert.equal(calls[0],'/chat/direct/dm/files/old')
  assert.equal(calls[1][0],'/chat/discussions/group/files')
  assert.equal(calls[1][1].get('file').name,file.originalName)
  assert.equal(calls[2][1].content,'@所有人\n[附件](discussion-file://new-file)')
  assert.equal(calls[2][1].mentionAll,false)
  assert.equal(calls[2][1].replyToId,undefined)
  assert.deepEqual(calls[2],calls[3])
})
test('讨论附件发送至各类会话时绑定目标附件编号',async()=>{
  for(const [kind,path] of [['direct','chat/direct'],['translation','project-chat/translation'],['annotation','project-chat/annotation']]){
    const {sendForward,calls}=setup()
    const message={id:'1',content:'[附件](discussion-file://aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa)'}
    await sendForward({message,target:{kind,projectId:'target'}},{kind:'discussion',projectId:'group'},check)
    assert.equal(calls[2][0],'/'+path+'/target/files')
    assert.equal(calls[3][1].attachmentIds[0],'new-file')
    assert.equal(calls[3][1].content,'')
  }
})
test('财务子会话收到新授权的图片和附件，保留流水及根消息标识',async()=>{
  const {sendForward,calls}=setup()
  const message={id:'1',content:'[表情#aaaaaaaaaaaaaaaaaaaaaa]',attachments:[file]}
  const target={kind:'thread',projectId:'finance',threadRef:'ref',receipt:'receipt',rootId:'123'}
  await sendForward({message,target},source,check)
  const [url,data]=calls.at(-1)
  assert.equal(url,'/incoming-threads/finance/ref/reply')
  assert.equal(data.root_id,'123')
  assert.equal(data.receipt,'receipt')
  assert.equal(data.text,'![截图](screenshot://new)\n![截图](screenshot://new)')
})
