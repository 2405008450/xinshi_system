// 每个小条保存一个可恢复的会话上下文；多窗上下文作为整体保存。
export function createChatMinimizedTasks(state,{changed=()=>{},captureExtra=()=>null,restoreExtra=()=>{},limitReached=()=>{}}={}){
 let sequence=0
 const windows=()=>state.windows
 const byKey=key=>windows().find(row=>row.key===key)
 const visible=()=>state.layout==='workspace'
   ?(state.workspaceMinimized?[]:windows().filter(row=>row.key===state.activeKey))
   :windows().filter(row=>!row.minimized)
 function minimize(key=state.activeKey,wholeMode=true,hide=true,manual=true){
   const current=byKey(key)||visible()[0]
   if(!current&&!(state.layout==='workspace'&&state.workspaceOpened))return null
   const multi=wholeMode&&!!state.tileMode
   const members=multi?windows().filter(row=>!row.minimized):current?[current]:[]
   const keys=members.map(row=>row.key)
   const previous=state.minimizedTasks.find(task=>task.keys.length===keys.length&&keys.every(value=>task.keys.includes(value)))
   const remaining=state.minimizedTasks.filter(task=>keys.length?!task.keys.some(value=>keys.includes(value)):task.keys.length>0)
   if(manual&&!previous&&remaining.length>=(state.taskbarVisibleCount||10)){limitReached();return null}
   state.minimizedTasks=state.minimizedTasks.filter(task=>keys.length?!task.keys.some(value=>keys.includes(value)):task.keys.length>0)
   const snapshot={layout:state.layout,tileMode:multi?state.tileMode:'',activeKey:state.activeKey,
     workspaceSize:state.workspaceSize,workspaceMaximized:state.workspaceMaximized,maximizedFrom:state.maximizedFrom,
     workspaceX:state.workspaceX,workspaceY:state.workspaceY,workspaceReady:state.workspaceReady,
     workspaceRect:state.workspaceRect?{...state.workspaceRect}:null,
     windows:members.map(row=>({key:row.key,sizeMode:row.sizeMode,x:row.x,y:row.y,floatRect:row.floatRect?{...row.floatRect}:null})),extra:captureExtra()}
   const task={id:previous?.id||`chat-task-${++sequence}`,keys,snapshot}
   if(manual||previous)state.minimizedTasks.push(task)
   if(!hide){changed();return task.id}
   members.forEach(row=>{row.minimized=true})
   if(state.layout==='workspace'&&(!current||keys.includes(state.activeKey)))state.workspaceMinimized=true
   if(multi){state.tileMode='';state.workspaceOpened=false;state.layout='float';state.workspaceMaximized=false}
   if(keys.includes(state.activeKey))state.activeKey=windows().find(row=>!row.minimized)?.key||''
   changed();return task.id
 }
 function restore(id){
   const task=state.minimizedTasks.find(row=>row.id===id)
   if(!task)return null
   const members=task.keys.map(byKey).filter(Boolean)
   if(!members.length&&!(task.keys.length===0&&task.snapshot.layout==='workspace')){removeTask(id);return null}
   const snapshot=task.snapshot
   // 还原一个整体模式前，保留当前正在用的另一个上下文。
   if(snapshot.layout==='workspace'||snapshot.tileMode||state.layout==='workspace'||state.tileMode){
     const current=visible().filter(row=>!task.keys.includes(row.key))
     if(current.length){if(state.layout==='workspace'||state.tileMode)minimize(current[0].key,true,true,false);else current.forEach(row=>minimize(row.key,true,true,false))}
   }
   Object.assign(state,{layout:snapshot.layout,tileMode:snapshot.tileMode,pinnedKey:'',workspaceSize:snapshot.workspaceSize,
     workspaceMaximized:snapshot.workspaceMaximized,maximizedFrom:snapshot.maximizedFrom,workspaceX:snapshot.workspaceX,
     workspaceY:snapshot.workspaceY,workspaceReady:snapshot.workspaceReady,workspaceRect:snapshot.workspaceRect?{...snapshot.workspaceRect}:null,
     workspaceMinimized:false,workspaceOpened:snapshot.layout==='workspace',activeKey:members.some(row=>row.key===snapshot.activeKey)?snapshot.activeKey:members[0]?.key||''})
   for(const row of members){Object.assign(row,snapshot.windows.find(value=>value.key===row.key)||{});row.minimized=false}
   restoreExtra(snapshot.extra)
   changed();return state.activeKey||'__workspace__'
 }
 function restoreContaining(key){const task=state.minimizedTasks.find(row=>row.keys.includes(key));return task?(byKey(key)?.minimized?restore(task.id):key):null}
 function hide(id){
   const task=state.minimizedTasks.find(row=>row.id===id)
   if(!task)return
   task.keys.map(byKey).filter(Boolean).forEach(row=>{row.minimized=true})
   if(task.keys.includes(state.activeKey)||!task.keys.length){state.workspaceMinimized=true;state.workspaceOpened=false;state.workspaceMaximized=false;state.tileMode='';state.layout='float';state.activeKey=windows().find(row=>!row.minimized)?.key||''}
   changed()
 }
 function cycle(id){
   const task=state.minimizedTasks.find(row=>row.id===id)
   if(!task)return null
   const members=task.keys.map(byKey).filter(Boolean)
   const isVisible=members.some(row=>visible().includes(row)&&!row.minimized)||(!task.keys.length&&state.workspaceOpened&&!state.workspaceMinimized)
   if(isVisible&&state.workspaceMaximized){hide(id);return null}
   if(isVisible){
     Object.assign(state,{layout:'workspace',tileMode:'',pinnedKey:'',workspaceOpened:true,workspaceMinimized:false,workspaceMaximized:true,maximizedFrom:'float',activeKey:members[0]?.key||''})
   }else{
     Object.assign(state,{layout:members.length?'float':'workspace',tileMode:members.length>1?(task.snapshot.tileMode||'small'):'',pinnedKey:'',workspaceOpened:!members.length,workspaceMinimized:false,workspaceMaximized:false,activeKey:members[0]?.key||'',workspaceSize:'medium'})
     members.forEach(row=>Object.assign(row,{minimized:false,sizeMode:'small',floatRect:null}))
   }
   changed();return state.activeKey||'__workspace__'
 }
 function removeTask(id){state.minimizedTasks=state.minimizedTasks.filter(row=>row.id!==id);changed()}
 function removeKey(key){
   if (!state.minimizedTasks.some(task => task.keys.includes(key))) return
   state.minimizedTasks = state.minimizedTasks.flatMap(task => {
     if (!task.keys.includes(key)) return [task]
     const keys = task.keys.filter(value => value !== key)
     return keys.length ? [{ ...task, keys }] : []
   })
   changed()
 }
 return {minimize,restore,restoreContaining,removeTask,removeKey,hide,cycle}
}

export function splitChatTasks(tasks,mode){
 const count=mode==='collapsed'?0:tasks.length
 return {shown:count?tasks.slice(-count):[],hidden:tasks.slice(0,tasks.length-count)}
}

export function minimizedTaskTitle(task,windows){
 const members=task.keys.map(key=>windows.find(row=>row.key===key)).filter(Boolean)
 const titles=[...new Set(members.map(row=>row.title||row.subtitle||'会话'))]
 return (titles.join('、')||'会话')+(members.length>1?`（${members.length}窗）`:'')
}
