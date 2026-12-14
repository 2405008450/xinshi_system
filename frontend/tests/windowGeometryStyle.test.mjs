import test from 'node:test'
import assert from 'node:assert/strict'
import {windowGeometryStyle,clampWindow} from '../src/composables/useWindowGeometry.js'

test('缩短窗口仍为搜索和固定操作区保留空间，并受视口边界限制',()=>{
 const viewport={width:1280,height:720}
 const short=clampWindow({x:20,y:20,width:420,height:140},viewport,{height:310})
 assert.equal(short.height,310)
 assert.ok(short.y+short.height<=viewport.height-8)
 const smallScreen=clampWindow({x:20,y:20,width:420,height:140},{width:400,height:250},{height:310})
 assert.equal(smallScreen.height,234)
 assert.ok(smallScreen.y+smallScreen.height<=242)
})

test('嵌入缩放页面的弹窗写回后保持屏幕尺寸与位置，重复拖动不再次缩小',()=>{
  for(const scale of [0.8,1,1.25]){
    const parent={offsetWidth:1600,offsetHeight:1125,clientLeft:0,clientTop:0,scrollLeft:0,scrollTop:0,
      getBoundingClientRect:()=>({left:40,top:20,width:1600*scale,height:1125*scale})}
    const element={parentElement:parent,ownerDocument:{defaultView:{getComputedStyle:()=>({transform:`scale(${scale})`})}}}
    const visual={x:160,y:100,width:800,height:600}
    for(let n=0;n<4;n++){
      const style=windowGeometryStyle(visual,element)
      assert.equal(Number.parseFloat(style.width)*scale,800)
      assert.equal(Number.parseFloat(style.height)*scale,600)
      assert.ok(Math.abs(Number.parseFloat(style.left)*scale+40-visual.x)<0.001)
      assert.ok(Math.abs(Number.parseFloat(style.top)*scale+20-visual.y)<0.001)
      visual.x+=15;visual.y+=10
    }
  }
})

test('传送到body的独立弹窗直接使用视口坐标，不套系统缩放补偿',()=>{
  const element={parentElement:null}
  const style=windowGeometryStyle({x:0,y:0,width:1280,height:900},element)
  assert.equal(style.width,'1280px');assert.equal(style.height,'900px')
  assert.equal(style.left,'0px');assert.equal(style.top,'0px')
  assert.deepEqual(windowGeometryStyle(null,element),{})
})
