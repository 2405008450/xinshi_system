<template>
  <div ref="container" class="statement-canvas-container" :style="{width:viewportSize?.width ? viewportSize.width+'px' : '100%'}">
    <div ref="viewport" class="statement-canvas-scroll" :style="viewportStyle">
      <div class="statement-canvas-space" :style="{width:width*scale+'px',height:height*scale+'px'}">
        <div ref="canvas" class="statement-canvas" :style="{width:width+'px',height:height+'px',transform:'scale('+scale+')'}">
          <div v-for="board in items" :key="keyOf(board)" class="statement-canvas-frame"
            :style="frameStyle(board)" :data-history-statement="board.displayKey"
            @pointerdown.capture="start($event,board)">
            <HistoricalStatementDisplay :client-id="clientId" v-if="board.displayKey" :board="board" @remove="emit('remove',$event)" />
            <slot v-else :board="board" />
            <button type="button" class="statement-board-resize" :aria-label="'调整对账单大小：'+board.name"
              title="拖动调整单据大小，双击还原" @dblclick="resetSize(board)" @keydown="keyboardResize($event,board)" />
          </div>
        </div>
      </div>
    </div>
    <div class="statement-canvas-edge">
      <button type="button" class="statement-canvas-height" title="上下拖动调整展示区高度，双击还原"
        aria-label="调整对账单展示区高度" @pointerdown="start($event,null,'height')" @dblclick="resetSize()" @keydown="keyboardResize($event,null,true)" />
      <button type="button" class="statement-canvas-resize" title="拖动调整展示区大小，双击还原"
        aria-label="调整对账单展示区大小" @pointerdown="start($event,null,'viewport')" @dblclick="resetSize()" @keydown="keyboardResize($event)" />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import HistoricalStatementDisplay from './HistoricalStatementDisplay.vue'
import { canvasBoards, freeStatementPosition, relativeStatementPoint, statementFrameKey as keyOf } from '@/utils/statementCanvas'

const props = defineProps({
  boards: { type:Array, required:true },
  history: { type:Array, default:()=>[] },
  clientId: String,
  scale: { type:Number, default:1 },
  boardWidth: { type:Number, default:960 },
  boardHeight: { type:Number, default:720 },
  initialPosition: Function,
  savePosition: Function,
  disabled: Boolean,
})
const emit = defineEmits(['remove','drag'])
const container=ref(), viewport=ref(), canvas=ref(), active=ref('')
const viewportSize=ref(null)
const viewportStyle=computed(()=>viewportSize.value
  ? {height:viewportSize.value.height+'px',maxHeight:'none'}
  : {})
const items=computed(()=>canvasBoards(props.boards,props.history))
const layout=reactive(new Map())
const defaultSize=()=>({width:props.boardWidth,height:props.boardHeight})
let drag=null
watch(items, boards=>{
  const keys=new Set(boards.map(keyOf))
  if(drag?.board&&!keys.has(keyOf(drag.board)))cancel()
  for(const key of layout.keys())if(!keys.has(key))layout.delete(key)
  boards.forEach((board,index)=>{
    const key=keyOf(board)
    if(layout.has(key))return
    const size=defaultSize()
    const position=!board.displayKey && props.initialPosition?.(board,index)
    const origin=freeStatementPosition([...layout.values()],size,(size.width+20)*3,position)
    layout.set(key,{...size,x:origin.x,y:origin.y})
  })
},{immediate:true,flush:'sync'})
const width=computed(()=>Math.max(props.boardWidth,...[...layout.values()].map(r=>r.x+r.width))+20)
const height=computed(()=>Math.max(props.boardHeight,...[...layout.values()].map(r=>r.y+r.height))+20)
function frameStyle(board){
  const key=keyOf(board), rect=layout.get(key)
  return {left:rect.x+'px',top:rect.y+'px',width:rect.width+'px',height:rect.height+'px',zIndex:active.value===key?1:0}
}
function revealHistory(key){
  const node=[...canvas.value.querySelectorAll('[data-history-statement]')].find(el=>el.dataset.historyStatement===key)
  if(!node)return
  active.value='history:'+key
  node.scrollIntoView({behavior:'smooth',block:'nearest',inline:'nearest'})
}
defineExpose({viewport,revealHistory})

function start(event,board,mode){
  if(event.button!==0||drag||props.disabled)return
  if(board){
    active.value=keyOf(board)
    if(event.target.closest('.statement-board-resize'))mode='size'
    else if(event.target.closest('[data-board-drag-handle]') ||
      (!event.target.closest('button,input,label,a,select,textarea,summary,[contenteditable],.el-select,.statement-ui')
       && event.target.closest('.statement-board-header,.statement-paper>h2,.statement-paper>h3')))mode='move'
    else return
  }
  event.preventDefault()
  event.stopPropagation()
  const element=board?canvas.value:container.value
  drag={board,mode,element,pointer:event.pointerId,initial:relativeStatementPoint(event,element),
    origin:board?{...layout.get(keyOf(board))}:viewportRect(),previous:viewportSize.value}
  window.addEventListener('pointermove',move)
  window.addEventListener('pointerup',finish)
  window.addEventListener('pointercancel',cancel)
  window.addEventListener('blur',cancel)
}
function viewportRect(){
  return {width:container.value.offsetWidth,height:viewport.value.offsetHeight}
}
function resize(board,origin,dx,dy,heightOnly){
  if(board){
    Object.assign(layout.get(keyOf(board)),{
      width:Math.min(4000,Math.max(680,origin.width+dx)),
      height:Math.min(5000,Math.max(440,origin.height+dy)),
    })
  }else{
    viewportSize.value={
      width:heightOnly?viewportSize.value?.width:Math.min(container.value.parentElement.clientWidth,Math.max(320,origin.width+dx)),
      height:Math.max(220,Math.min(5000,origin.height+dy)),
    }
  }
}
function resetSize(board){
  if(board)Object.assign(layout.get(keyOf(board)),defaultSize())
  else viewportSize.value=null
}
function keyboardResize(event,board,heightOnly=false){
  if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.key)||props.disabled)return
  event.preventDefault()
  const dx=event.key==='ArrowLeft'?-20:event.key==='ArrowRight'?20:0
  const dy=event.key==='ArrowUp'?-20:event.key==='ArrowDown'?20:0
  resize(board,board?layout.get(keyOf(board)):viewportRect(),dx,dy,heightOnly)
}
function move(event){
  if(!drag||drag.pointer!==event.pointerId)return
  const {board,mode,element,initial,origin}=drag
  if(board){
    const bounds=viewport.value.getBoundingClientRect()
    viewport.value.scrollBy(event.clientX>bounds.right?20:event.clientX<bounds.left?-20:0,
                            event.clientY>bounds.bottom?20:event.clientY<bounds.top?-20:0)
  }
  const point=relativeStatementPoint(event,element)
  const dx=Math.round(point.x-initial.x),dy=Math.round(point.y-initial.y)
  if(mode==='move'){
    if(Math.abs(dx)+Math.abs(dy)<4&&!drag.moved)return
    drag.moved=true
    Object.assign(layout.get(keyOf(board)),{x:Math.min(20000,Math.max(0,origin.x+dx)),y:Math.min(20000,Math.max(0,origin.y+dy))})
    emit('drag')
  }else resize(board,origin,dx,dy,mode==='height')
}
function stop(){
  drag=null
  window.removeEventListener('pointermove',move)
  window.removeEventListener('pointerup',finish)
  window.removeEventListener('pointercancel',cancel)
  window.removeEventListener('blur',cancel)
}
function cancel(){
  if(!drag)return
  if(drag.board)layout.set(keyOf(drag.board),drag.origin)
  else viewportSize.value=drag.previous
  stop()
}
async function finish(event){
  if(!drag||drag.pointer!==event.pointerId)return
  const {board,mode,origin}=drag
  stop()
  if(mode!=='move'||board.displayKey||!props.savePosition)return
  const rect=layout.get(keyOf(board))
  if(rect.x===origin.x&&rect.y===origin.y)return
  if(!await props.savePosition(board,{x:rect.x,y:rect.y}))Object.assign(rect,origin)
}
onBeforeUnmount(stop)
</script>

<style scoped>
.statement-canvas-container{min-width:0;max-width:100%}
.statement-canvas-scroll{box-sizing:border-box;overflow:auto;max-height:72vh;background:#eef2f6;border:1px solid var(--el-border-color)}
.statement-canvas-space{overflow:clip;min-width:100%}
.statement-canvas{position:relative;transform-origin:top left}
.statement-canvas-frame{position:absolute;min-width:0}
.statement-canvas-edge{position:relative;display:flex;justify-content:center;align-items:center;height:18px;background:var(--el-fill-color-light)}
.statement-canvas-height,.statement-board-resize,.statement-canvas-resize{touch-action:none;border:none;background:transparent;color:#7a8ea7;display:grid;place-items:center;padding:0}
.statement-canvas-height{width:100%;height:100%;cursor:ns-resize}
.statement-canvas-height:before{content:"";width:58px;height:4px;border-block:1px solid currentColor}
.statement-board-resize,.statement-canvas-resize{position:absolute;right:0;bottom:0;cursor:nwse-resize;width:22px;height:18px}
.statement-board-resize{background:var(--el-bg-color);border-radius:6px;width:26px;height:26px}
.statement-board-resize:before,.statement-canvas-resize:before{content:"";width:14px;height:14px;background:repeating-linear-gradient(135deg,transparent 0 2px,currentColor 2px 4px);clip-path:polygon(100% 0,100% 100%,0 100%)}
.statement-canvas-height:hover,.statement-board-resize:hover,.statement-canvas-resize:hover{color:var(--el-color-primary)}
</style>
