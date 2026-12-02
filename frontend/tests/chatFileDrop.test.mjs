import test from 'node:test'
import assert from 'node:assert/strict'
import {createChatFileDrop,handleChatHeaderFiles} from '../src/utils/chatFileDrop.js'

function harness(){let active=false,enabled=true;const batches=[];const handlers=createChatFileDrop({enabled:()=>enabled,setActive:value=>active=value,addFiles:files=>batches.push(files)});return{handlers,batches,get active(){return active},disable(){enabled=false}}}
function event(files=[],types=['Files']){return{dataTransfer:{files,types},prevented:false,stopped:false,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true}}}
test('混合拖入图片、PDF及普通文件只交给附件入口一次，并阻止输入框截走',()=>{
 const h=harness(),files=[{name:'a.png',type:'image/png'},{name:'b.pdf',type:'application/pdf'},{name:'c.zip',type:'application/zip'}],e=event(files)
 h.handlers.dragEnter(e);assert.equal(h.active,true);h.handlers.drop(e)
 assert.deepEqual(h.batches,[files]);assert.equal(e.prevented,true);assert.equal(e.stopped,true);assert.equal(h.active,false)
})
test('在聊天内部跨子元素拖动不闪退，离开窗口及切换会话可清除提示',()=>{
 const h=harness();h.handlers.dragEnter(event());h.handlers.dragEnter(event());h.handlers.dragLeave();assert.equal(h.active,true);h.handlers.dragLeave();assert.equal(h.active,false)
 h.handlers.dragEnter(event());h.handlers.reset();assert.equal(h.active,false)
})
test('发送中或窗口不可用时阻止浏览器打开文件，但不添加附件',()=>{
 const h=harness();h.disable();const e=event([{name:'a.pdf'}]);h.handlers.dragOver(e);assert.equal(e.dataTransfer.dropEffect,'none');h.handlers.drop(e);assert.equal(h.batches.length,0);assert.equal(e.prevented,true)
})
test('拖动会话条、选中文字或链接不作为文件上传，也不拦截原拖动',()=>{
 const h=harness(),e=event([],['application/x-xinshi-chat-session']);h.handlers.dragEnter(e);h.handlers.dragOver(e);h.handlers.drop(e);assert.equal(h.batches.length,0);assert.equal(e.prevented,false);assert.equal(e.stopped,false)
})
test('小窗、最大化及桌面置顶标题栏的文件转交当前会话，拖过时不提前上传',()=>{
 const files=[{name:'a.pdf'}],batches=[],e=event(files);e.type='dragover';handleChatHeaderFiles(e,items=>batches.push(items));assert.equal(e.prevented,true);assert.equal(batches.length,0)
 e.type='drop';handleChatHeaderFiles(e,items=>batches.push(items));assert.deepEqual(batches,[files]);assert.equal(e.stopped,true)
})
