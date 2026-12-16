import test from 'node:test'
import assert from 'node:assert/strict'
import {applyTextFormat,formatText,formatRuns,rebaseTextFormat,runStyle,hasTextFormatting,documentFromRuns,messageTextFormat} from '../src/utils/chatTextFormat.js'
import {screenshotText,screenshotValue,screenshotIds} from '../src/utils/screenshotReferences.js'
import {discussionMessagePayload} from '../src/utils/discussionMessagePayload.js'

test('普通文字、引用和截图不生成空格式字段，旧失败草稿重试也清除空格式',()=>{
 const content='@同事 [截图](screenshot://11111111-1111-4111-8111-111111111111?sig=test)'
 assert.equal(rebaseTextFormat(null,'',content),null)
 const plain=documentFromRuns([{text:content,marks:[]}])
 assert.equal(hasTextFormatting(plain),false)
 const result=discussionMessagePayload({content,contentJson:plain,clientMessageId:'same-id',replyToId:'123',mentionedUserIds:['colleague']})
 assert.equal(Object.hasOwn(result,'contentJson'),false)
 assert.equal(result.content,content)
 assert.equal(result.clientMessageId,'same-id')
 assert.equal(result.replyToId,'123')
 assert.deepEqual(result.mentionedUserIds,['colleague'])
 const formatted=applyTextFormat(content,null,0,3,'bold')
 assert.deepEqual(discussionMessagePayload({content,contentJson:formatted}).contentJson,formatted)
})
test('文字颜色、高亮与下划线颜色可独立叠加，清除不改变正文',()=>{
 let doc=applyTextFormat('测试文字',null,0,2,'textColor','#dc2626')
 doc=applyTextFormat('测试文字',doc,0,4,'underline','#2563eb')
 doc=applyTextFormat('测试文字',doc,1,3,'highlight','#dbeafe')
 assert.equal(formatText(doc),'测试文字')
 assert.ok(formatRuns(doc).some(r=>r.marks.length===3))
 assert.equal(runStyle(formatRuns(doc)[1].marks).textDecorationColor,'#2563eb')
 const clear=applyTextFormat('测试文字',doc,0,4,'clear')
 assert.ok(formatRuns(clear).every(r=>!r.marks.length))
})
test('文字编辑与插入提及时格式范围正确移动，删除后无残留',()=>{
 const doc=applyTextFormat('前重点后',null,1,3,'bold')
 const changed=rebaseTextFormat(doc,'前重点后','@所有人 前重点后')
 assert.equal(formatText(changed),'@所有人 前重点后')
 assert.equal(formatRuns(changed).filter(r=>r.marks.length).map(r=>r.text).join(''),'重点')
 assert.equal(rebaseTextFormat(changed,'@所有人 前重点后',''),null)
 assert.deepEqual(runStyle([{type:'textColor',attrs:{color:'url(bad)'}}]),{})
})

test('替换及插入表情时，即使只共享 UTF-16 代理对的一半也要保持每个格式节点完整',()=>{
 for(const [before,after] of [
  ['甲😀','甲😡'],
  ['甲😀乙','甲😃😀乙'],
  ['甲😀😃乙','甲😃乙'],
  ['甲🗺乙','甲🧺乙'], // 两个字符具有相同的低代理码元
  ['😀重点','😡重点'],
 ]){
  const doc=applyTextFormat(before,null,0,before.length,'bold')
  const changed=rebaseTextFormat(doc,before,after)
  const payload=discussionMessagePayload({content:after,contentJson:changed})
  assert.equal(formatText(payload.contentJson),after)
  assert.ok(formatRuns(payload.contentJson).every(run=>run.text.isWellFormed()),after)
 }
})

test('格式选区边界落入代理对时覆盖整个表情，不影响相邻文字',()=>{
 for(const [start,end] of [[1,2],[2,3],[1,3]]){
  const doc=applyTextFormat('甲😀乙',null,start,end,'bold')
  assert.deepEqual(formatRuns(doc).map(run=>[run.text,run.marks.length]),[['甲',0],['😀',1],['乙',0]])
 }
})

test('截图引用整理后发送格式与最终正文一致，保留正文、附件及前后文字格式',()=>{
 const reference='![截图](screenshot://11111111-1111-4111-8111-111111111111)'
 const original=`重点${reference}后续`
 const doc=applyTextFormat(original,null,0,2,'bold')
 const content=screenshotValue(screenshotText(original),screenshotIds(original))
 assert.notEqual(formatText(doc),content) // 原发送路径会被后端拒绝。
 const result=messageTextFormat(content,doc)
 assert.equal(formatText(result),content)
 assert.equal(formatRuns(result).find(run=>run.text==='重点').marks[0].type,'bold')
 assert.ok(content.includes(reference))
 assert.equal(formatText(doc),original)
})

test('追加截图与旧失败讨论重试同步格式，不更改幂等编号、引用或提及',()=>{
 const content='@同事 重点\n![截图](screenshot://11111111-1111-4111-8111-111111111111)'
 const doc=applyTextFormat('@同事 重点',null,4,6,'textColor','#dc2626')
 const result=discussionMessagePayload({content,contentJson:doc,clientMessageId:'same-id',replyToId:'reply',mentionedUserIds:['colleague']})
 assert.equal(formatText(result.contentJson),content)
 assert.equal(result.content,content)
 assert.equal(result.clientMessageId,'same-id')
 assert.equal(result.replyToId,'reply')
 assert.deepEqual(result.mentionedUserIds,['colleague'])
 assert.deepEqual(discussionMessagePayload(result),result)
 assert.equal(messageTextFormat('',doc),null)
 assert.equal(messageTextFormat('普通文字',null),null)
})

test('四类项目及私聊的实际发送接口均校准旧失败消息格式',async()=>{
 const {readFileSync}=await import('node:fs')
 const helper=new URL('../src/utils/chatTextFormat.js',import.meta.url).href
 const source=readFileSync(new URL('../src/api/projectChat.js',import.meta.url),'utf8')
   .replace("import api from './index'","const api={post:(url,data)=>Promise.resolve({url,...data})}")
   .replace("'@/utils/chatTextFormat'",JSON.stringify(helper))
 const api=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
 const doc=applyTextFormat('重点',null,0,2,'bold')
 const content='重点\n![截图](screenshot://11111111-1111-4111-8111-111111111111)'
 const payload={content,contentJson:doc,clientMessageId:'same-id',replyToMessageId:'reply',attachmentIds:['file']}
 for(const module of ['translation','interpretation','annotation','recruitment','direct']){
   const result=await api.createProjectChatMessage('project',payload,module)
   assert.equal(formatText(result.contentJson),content,module)
   assert.equal(result.clientMessageId,'same-id')
   assert.equal(result.replyToMessageId,'reply')
   assert.deepEqual(result.attachmentIds,['file'])
 }
 assert.equal(formatText(payload.contentJson),'重点')
})
