import test from 'node:test'
import assert from 'node:assert/strict'
import {createChatMinimizedTasks,minimizedTaskTitle,splitChatTasks} from '../src/utils/chatMinimizedTasks.js'
function setup(){
 const state={windows:[],minimizedTasks:[],layout:'workspace',tileMode:'',activeKey:'',workspaceOpened:true,workspaceMinimized:false,workspaceSize:'medium',workspaceMaximized:true,maximizedFrom:'float',workspaceX:30,workspaceY:40,workspaceRect:{width:900,height:700},workspaceReady:true}
 const engine=createChatMinimizedTasks(state)
 const add=(key,title=key)=>{const row={key,title,minimized:false,x:20,y:30,sizeMode:'small',floatRect:{width:450,height:650}};state.windows.push(row);state.activeKey=key;state.workspaceMinimized=false;return row}
 return {state,engine,add}
}
test('A、B、C依次最小化保留三个小条；同一会话恢复不重复',()=>{
 const {state,engine,add}=setup()
 for(const key of ['A','B','C']){add(key);engine.minimize()}
 assert.deepEqual(state.minimizedTasks.map(row=>minimizedTaskTitle(row,state.windows)),['A','B','C'])
 assert.equal(state.activeKey,'')
 engine.restoreContaining('A')
 assert.equal(state.activeKey,'A');assert.equal(state.minimizedTasks.length,3)
 assert.equal(state.workspaceMaximized,true);assert.deepEqual(state.workspaceRect,{width:900,height:700})
})
test('六窗平铺最小化为一个条，还原保留六窗和布局',()=>{
 const {state,engine,add}=setup();state.layout='float';state.workspaceMaximized=false;state.tileMode='small'
 for(let i=0;i<6;i++)add('P'+i)
 const id=engine.minimize('P2')
 assert.equal(state.minimizedTasks.length,1);assert.equal(state.tileMode,'');assert.ok(state.windows.every(row=>row.minimized))
 engine.restore(id)
 assert.equal(state.layout,'float');assert.equal(state.tileMode,'small');assert.equal(state.activeKey,'P5');assert.ok(state.windows.every(row=>!row.minimized))
})
test('另开一窗：同名副本一起最小化，还原两个不同窗口',()=>{
 const {state,engine,add}=setup();state.layout='float';state.tileMode='small';add('A','项目A');add('A:copy-1','项目A')
 const id=engine.minimize('A')
 assert.equal(minimizedTaskTitle(state.minimizedTasks[0],state.windows),'项目A（2窗）')
 engine.restore(id);assert.equal(state.windows.filter(row=>!row.minimized).length,2)
 assert.equal(state.activeKey,'A:copy-1')
})
test('恢复整体模式前保留当前另一个会话；关闭成员不会遗留空条',()=>{
 const {state,engine,add}=setup();state.layout='float';state.tileMode='medium';add('A');add('B');const group=engine.minimize()
 state.layout='workspace';add('C');engine.restore(group)
 assert.equal(state.tileMode,'medium');assert.equal(state.minimizedTasks.some(row=>row.keys.includes('C')),false);assert.equal(state.windows.find(row=>row.key==='C').minimized,true)
 engine.removeKey('C');assert.equal(state.minimizedTasks.length,1)
})
test('空会话工作区也能最小化和恢复，名称回退为会话',()=>{
 const {state,engine}=setup();const id=engine.minimize()
 assert.equal(minimizedTaskTitle(state.minimizedTasks[0],state.windows),'会话')
 assert.equal(engine.restore(id),'__workspace__');assert.equal(state.workspaceOpened,true)
})
test('项目名称异步补全后小条显示新名称',()=>{
 const {state,engine,add}=setup();const row=add('A');engine.minimize();row.title='真实会话名称'
 assert.equal(minimizedTaskTitle(state.minimizedTasks[0],state.windows),'真实会话名称')
})

test('会话条循环小窗、最大化、最小化，窗口关闭后仍保留同一条',()=>{
 const {state,engine,add}=setup();add('A');const id=engine.minimize()
 for(let i=0;i<2;i++){
  engine.cycle(id);assert.equal(state.layout,'float');assert.equal(state.windows[0].sizeMode,'small');assert.equal(state.windows[0].minimized,false)
  engine.cycle(id);assert.equal(state.workspaceMaximized,true);assert.equal(state.layout,'workspace')
  engine.cycle(id);assert.equal(state.windows[0].minimized,true);assert.equal(state.workspaceOpened,false)
  assert.equal(state.minimizedTasks.length,1);assert.equal(state.minimizedTasks[0].id,id)
 }
 engine.cycle(id);engine.hide(id);assert.equal(state.minimizedTasks.length,1)
 engine.cycle(id);assert.equal(state.windows[0].minimized,false)
})

test('部分折叠保留全部会话用于重叠显示，完全折叠才进入名单',()=>{
 for(let n=1;n<=10;n++){
  const tasks=Array.from({length:n},(_,id)=>({id}))
  const result=splitChatTasks(tasks,'partial')
  assert.equal(result.shown.length,n);assert.equal(result.hidden.length,0)
  assert.deepEqual([...result.hidden,...result.shown],tasks)
  assert.deepEqual(splitChatTasks(tasks,'collapsed').shown,[])
  assert.deepEqual(splitChatTasks(tasks,'expanded').shown,tasks)
 }
})

 test('自动隐藏窗口不生成新条，手动最小化才生成',()=>{
 const {state,engine,add}=setup();add('A');add('B')
 engine.minimize('A',false,true,false)
 assert.equal(state.minimizedTasks.length,0);assert.equal(state.windows[0].minimized,true)
 engine.minimize('B');assert.equal(state.minimizedTasks.length,1)
 })
