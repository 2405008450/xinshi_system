import {createVNode,defineAsyncComponent,nextTick,onBeforeUnmount,render,unref} from 'vue'
const MainTableTools=defineAsyncComponent(()=>import('@/components/common/MainTableTools.vue'))
import {filterAndSortRows} from './mainTableTransforms.js'

const instances=new WeakMap()
export function mountMainTableTools(table){
   if(table.$.isUnmounted||instances.has(table)||table.$attrs['data-main-table-tools']==='off')return
   onBeforeUnmount(()=>unmountMainTableTools(table),table.$)
   let host,stopped=false,unwatch,collapsed=false
   const childrenKey=()=>table.$props.treeProps?.children||'children'
   const flatten=rows=>rows.flatMap(row=>[row,...flatten(Array.isArray(row[childrenKey()])?row[childrenKey()]:[])])
   const cache=new Map()
   const cacheKey=row=>{const key=table.$props.rowKey;return typeof key==='function'?key(row):typeof key==='string'?key.split('.').reduce((v,k)=>v?.[k],row):row}
   const columns=()=>unref(table.store?.states?.columns)||[]
   const rows=()=>table.$props.data||[]
   const capture=()=>{const visible=flatten(unref(table.store?.states?.data)||rows());const elements=[...table.$el.querySelectorAll('.el-table__body-wrapper tbody>tr.el-table__row')].filter(el=>el.closest('.el-table')===table.$el);elements.forEach((tr,index)=>{const row=visible[index];if(!row)return;const values={};[...tr.children].forEach((cell,i)=>{const column=columns().find(c=>cell.classList.contains(c.id))||columns()[i];if(column)values[column.id]=cell.innerText.trim()});cache.set(cacheKey(row),values)})}
   const value=(row,id)=>{const rendered=cache.get(cacheKey(row))?.[id];if(rendered!==undefined&&rendered!=='')return rendered;const column=columns().find(c=>c.id===id),prop=column?.property;const direct=prop?prop.split('.').reduce((v,key)=>v?.[key],row):undefined;return direct==null||typeof direct==='object'?cache.get(cacheKey(row))?.[id]||JSON.stringify(direct??''):direct}
   const bridge={columns,rows,capture,apply(conditions,field,direction){capture();const visit=(source,inherited=false)=>{const output=[];for(const row of source){const matches=inherited||filterAndSortRows([row],conditions,'',direction,value).length>0;const children=Array.isArray(row[childrenKey()])?visit(row[childrenKey()],matches):[];if(matches||children.length)output.push(Array.isArray(row[childrenKey()])?{...row,[childrenKey()]:children}:row)}return filterAndSortRows(output,[],field,direction,value)};const data=visit(rows());table.store.commit('setData',data);if(collapsed)nextTick(()=>bridge.toggle(false));return {shown:data.length,total:rows().length}},toggle(expanded){collapsed=!expanded;for(const row of flatten(rows()))table.toggleRowExpansion(row,expanded)}}
   async function refresh(){await nextTick();if(stopped||!table.$el?.parentElement)return;const main=(columns().length>=5||rows().length>=10)&&!!table.$el.closest('.main-content')&&!table.$el.closest('.el-dialog,.el-drawer,.el-popover,.el-popper');const hierarchy=columns().some(c=>c.type==='expand')||rows().some(row=>row[childrenKey()]?.length||row.hasChildren||row.has_children)
    if(!main&&!hierarchy)return
    if(!host){host=document.createElement('div');host.className='app-table-tools-host';table.$el.parentElement.insertBefore(host,table.$el)}
    const vnode=createVNode(MainTableTools,{bridge,main,hierarchy});vnode.appContext=table.$.appContext;render(vnode,host)
    if(collapsed)bridge.toggle(false)
   }
   unwatch=table.$watch(()=>table.$props.data,()=>{cache.clear();refresh()},{flush:'post'});void refresh()
   instances.set(table,{destroy(){stopped=true;unwatch?.();if(host){render(null,host);host.remove()}}})
}
export function unmountMainTableTools(table){instances.get(table)?.destroy();instances.delete(table)}
export function installMainTableTools(app){app.mixin({mounted(){if(this.$options.name==='ElTable')mountMainTableTools(this)},beforeUnmount(){unmountMainTableTools(this)}})}
