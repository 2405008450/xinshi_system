import { onBeforeUnmount, reactive, watch } from 'vue'
import { notifyWindowAnchors } from '../utils/windowAnchorPosition.js'

// 状态和鼠标始终使用视口像素；写回 fixed 样式前再转换到其包含块坐标。
// append-to-body=false 的窗口可能处于 #app 的 transform:scale() 内。
export function windowGeometryStyle(rect, element){
  if(!rect)return {}
  const win=element?.ownerDocument?.defaultView
  let x=0,y=0,sx=1,sy=1
  for(let parent=element?.parentElement;parent&&win;parent=parent.parentElement){
    const style=win.getComputedStyle(parent)
    if((style.transform&&style.transform!=='none')||(style.perspective&&style.perspective!=='none')||/paint|layout|strict|content/.test(style.contain||'')||/transform|perspective/.test(style.willChange||'')){
      const bounds=parent.getBoundingClientRect()
      sx=parent.offsetWidth?bounds.width/parent.offsetWidth:1
      sy=parent.offsetHeight?bounds.height/parent.offsetHeight:1
      x=bounds.left+((parent.clientLeft||0)-(parent.scrollLeft||0))*sx
      y=bounds.top+((parent.clientTop||0)-(parent.scrollTop||0))*sy
      break
    }
  }
  return {position:'fixed',left:`${(rect.x-x)/sx}px`,top:`${(rect.y-y)/sy}px`,width:`${rect.width/sx}px`,height:`${rect.height/sy}px`,margin:0,transform:'none',boxSizing:'border-box'}
}

export function clampWindow(rect, viewport={width:window.innerWidth,height:window.innerHeight}, minimum={}){
  const width=Math.min(Math.max(280,rect.width),Math.max(1,viewport.width-16)),height=Math.min(Math.max(minimum.height||140,rect.height),Math.max(1,viewport.height-16))
  return {width,height,x:Math.max(8,Math.min(rect.x,viewport.width-width-8)),y:Math.max(8,Math.min(rect.y,viewport.height-height-8))}
}
export function moveWindow(initial,edge,dx,dy,viewport){
  const r={...initial}
  if(edge==='move'){r.x+=dx;r.y+=dy}else{
    if(edge.includes('e'))r.width+=dx;if(edge.includes('s'))r.height+=dy
    if(edge.includes('w')){r.x+=dx;r.width-=dx}if(edge.includes('n')){r.y+=dy;r.height-=dy}
    if(r.width<280){if(edge.includes('w'))r.x=initial.x+initial.width-280;r.width=280}
    if(r.height<140){if(edge.includes('n'))r.y=initial.y+initial.height-140;r.height=140}
  }
  return clampWindow(r,viewport)
}
export function useWindowGeometry(element,options={}){
  const state=reactive({rect:null,maximized:false,dragging:false}),saved={rect:null}
  let stop=()=>{}
  let anchorFrame = null
  // post 保证窗口样式已更新；每帧最多刷新一次，拖动、缩放、最大化及复位共用。
  const stopAnchors = watch(() => state.rect, () => {
    if (anchorFrame !== null) return
    anchorFrame = window.requestAnimationFrame(() => {
      notifyWindowAnchors(element())
      // 外层浮层先完成渲染，再校正其中已展开的二级下拉。
      anchorFrame = window.requestAnimationFrame(() => {
        anchorFrame = null
        notifyWindowAnchors(element())
      })
    })
  }, { flush: 'post', deep: true })
  function measure(){const r=element()?.getBoundingClientRect();return r?{x:r.left,y:r.top,width:r.width,height:r.height}:null}
  const clamp=rect=>clampWindow(rect,undefined,{height:options.minimumHeight?.()||140})
  function set(rect){state.rect=clamp(rect)}
  function fit(){
    if(state.maximized)return
    const rect=measure();if(!rect)return
    if(rect.x<0||rect.y<0||rect.x+rect.width>window.innerWidth||rect.y+rect.height>window.innerHeight)set(rect)
  }
  function reset(){stop();state.rect=null;state.maximized=false;saved.rect=null}
  function fullscreenRect(){return options.maximizeBounds?.()||{x:0,y:0,width:window.innerWidth,height:window.innerHeight}}
  function maximize(){if(state.maximized)return;stop();saved.rect=state.rect||measure();state.maximized=true;state.rect=fullscreenRect()}
  function restore(){if(state.maximized){state.maximized=false;state.rect=saved.rect?clamp(saved.rect):null}else reset()}
  function start(event,edge='move'){
    if(event.button!==0||state.maximized)return
    const initial=measure();if(!initial)return
    event.preventDefault();event.stopPropagation();stop()
    const x=event.clientX,y=event.clientY,oldSelect=document.body.style.userSelect
    // 只在实际移动后改变几何尺寸，点击标题或轻微抖动不触发布局重算。
    const move=e=>{
      const dx=e.clientX-x,dy=e.clientY-y
      if(!state.dragging&&Math.max(Math.abs(dx),Math.abs(dy))<3)return
      document.body.style.userSelect='none';state.dragging=true
      set(moveWindow(initial,edge,dx,dy))
    }
    stop=()=>{window.removeEventListener('mousemove',move);window.removeEventListener('mouseup',stop);window.removeEventListener('blur',stop);document.body.style.userSelect=oldSelect;state.dragging=false}
    window.addEventListener('mousemove',move);window.addEventListener('mouseup',stop,{once:true});window.addEventListener('blur',stop,{once:true})
  }
  const viewportChanged=()=>{if(state.maximized){const rect=fullscreenRect();if(!state.rect||Object.keys(rect).some(key=>rect[key]!==state.rect[key]))state.rect=rect}else if(state.rect)set(state.rect);else fit()}
  window.addEventListener('resize',viewportChanged)
  onBeforeUnmount(()=>{stop();stopAnchors();if(anchorFrame!==null)window.cancelAnimationFrame(anchorFrame);window.removeEventListener('resize',viewportChanged)})
  return {state,reset,maximize,restore,start,fit,refreshBounds:viewportChanged}
}
