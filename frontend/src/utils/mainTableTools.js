import {createVNode,defineAsyncComponent,nextTick,onBeforeUnmount,render,unref} from 'vue'
const MainTableTools=defineAsyncComponent(()=>import('@/components/common/MainTableTools.vue'))
import {filterAndSortRows} from './mainTableTransforms.js'

const SEARCH_BAR_SELECTOR='.project-list-search-form, .search-form, .workbench-search-form, .search-bar, .search-area, .filter-bar, .filters'
const BOUNDARY_SELECTOR='.el-card__body, .el-tab-pane, .viewport-list-panel, .project-arrangement-main, .el-dialog__body, .el-drawer__body, .main-content'

function isVisibleElement(el){
  if(!el||el.nodeType!==1)return false
  const style=window.getComputedStyle(el)
  return style.display!=='none'&&style.visibility!=='hidden'
}

function resolveToolbarTarget(candidate){
  if(!candidate||!isVisibleElement(candidate))return null
  if(candidate.matches('form.el-form--inline, .project-list-search-form, .workbench-search-form'))return candidate
  const directForm=[...candidate.children].find(child=>child.matches('form.el-form--inline, .search-form, .search-form-inline, .project-list-search-form')&&isVisibleElement(child))
  return directForm||candidate
}

function findToolbarPlacement(tableEl,main){
  if(!tableEl)return {target:null,mode:'fallback'}
  if(main){
    let current=tableEl
    for(let depth=0;depth<5&&current?.parentElement;depth++){
      let sibling=current.previousElementSibling
      while(sibling){
        if(sibling.matches(SEARCH_BAR_SELECTOR)){
          const target=resolveToolbarTarget(sibling)
          if(target)return {target,mode:'inline'}
        }
        sibling=sibling.previousElementSibling
      }
      if(current.matches(BOUNDARY_SELECTOR))break
      current=current.parentElement
    }
    const card=tableEl.closest('.el-card')
    if(card&&!card.querySelector('.el-tab-pane')){
      const headerActions=card.querySelector(':scope > .el-card__header .header-actions')
      if(headerActions&&isVisibleElement(headerActions))return {target:headerActions,mode:'header'}
    }
  }
  return {target:tableEl.parentElement,mode:'fallback'}
}

const instances=new WeakMap()
export function mountMainTableTools(table){
   if(table.$.isUnmounted||instances.has(table)||table.$attrs['data-main-table-tools']==='off')return
   onBeforeUnmount(()=>unmountMainTableTools(table),table.$)
   let host,stopped=false,unwatch,collapsed=false,expandedOverride=null
   const childrenKey=()=>table.$props.treeProps?.children||'children'
   const flatten=rows=>rows.flatMap(row=>[row,...flatten(Array.isArray(row[childrenKey()])?row[childrenKey()]:[])])
   const cache=new Map()
   const cacheKey=row=>{const key=table.$props.rowKey;return typeof key==='function'?key(row):typeof key==='string'?key.split('.').reduce((v,k)=>v?.[k],row):row}
   const columns=()=>unref(table.store?.states?.columns)||[]
   const rows=()=>table.$props.data||[]
   const isExpanded=()=>{
     if(expandedOverride!==null)return expandedOverride
     if(table.$props.defaultExpandAll)return true
     const expandRows=unref(table.store?.states?.expandRows)
     if(Array.isArray(expandRows)&&expandRows.length>0)return true
     const treeData=unref(table.store?.states?.treeData)
     if(treeData&&Object.values(treeData).some(item=>item?.expanded))return true
     return false
   }
   const capture=()=>{const visible=flatten(unref(table.store?.states?.data)||rows());const elements=[...table.$el.querySelectorAll('.el-table__body-wrapper tbody>tr.el-table__row')].filter(el=>el.closest('.el-table')===table.$el);elements.forEach((tr,index)=>{const row=visible[index];if(!row)return;const values={};[...tr.children].forEach((cell,i)=>{const column=columns().find(c=>cell.classList.contains(c.id))||columns()[i];if(column)values[column.id]=cell.innerText.trim()});cache.set(cacheKey(row),values)})}
   const value=(row,id)=>{const rendered=cache.get(cacheKey(row))?.[id];if(rendered!==undefined&&rendered!=='')return rendered;const column=columns().find(c=>c.id===id),prop=column?.property;const direct=prop?prop.split('.').reduce((v,key)=>v?.[key],row):undefined;return direct==null||typeof direct==='object'?cache.get(cacheKey(row))?.[id]||JSON.stringify(direct??''):direct}
   const bridge={columns,rows,capture,isExpanded,apply(conditions,field,direction){capture();const visit=(source,inherited=false)=>{const output=[];for(const row of source){const matches=inherited||filterAndSortRows([row],conditions,'',direction,value).length>0;const children=Array.isArray(row[childrenKey()])?visit(row[childrenKey()],matches):[];if(matches||children.length)output.push(Array.isArray(row[childrenKey()])?{...row,[childrenKey()]:children}:row)}return filterAndSortRows(output,[],field,direction,value)};const data=visit(rows());table.store.commit('setData',data);if(collapsed)nextTick(()=>bridge.toggle(false));return {shown:data.length,total:rows().length}},toggle(expanded){collapsed=!expanded;expandedOverride=!!expanded;for(const row of flatten(rows()))table.toggleRowExpansion(row,expanded)}}
   async function refresh(){
     await nextTick()
     if(stopped||!table.$el?.parentElement)return
     const main=(columns().length>=5||rows().length>=10)&&!!table.$el.closest('.main-content')&&!table.$el.closest('.el-dialog,.el-drawer,.el-popover,.el-popper')
     const manualTree=table.$el.hasAttribute('data-manual-tree-tools')||!!table.$el.closest('[data-manual-tree-tools]')
     const hierarchy=!manualTree&&(columns().some(c=>c.type==='expand')||rows().some(row=>row[childrenKey()]?.length||row.hasChildren||row.has_children))
     if(!main&&!hierarchy){
       if(host){render(null,host);host.remove();host=null}
       return
     }
     const {target,mode}=findToolbarPlacement(table.$el,main)
     if(!target)return
     if(!host)host=document.createElement('div')
     host.className=`app-table-tools-host app-table-tools-host--${mode}`
     if(mode==='inline'){
       if(host.parentElement!==target)target.appendChild(host)
     }else if(mode==='header'){
       if(host.parentElement!==target)target.insertBefore(host,target.firstChild)
     }else{
       if(host.parentElement!==target||host.nextElementSibling!==table.$el)target.insertBefore(host,table.$el)
     }
     const vnode=createVNode(MainTableTools,{bridge,main,hierarchy,inline:mode!=='fallback'})
     vnode.appContext=table.$.appContext
     render(vnode,host)
     if(collapsed)bridge.toggle(false)
   }
   unwatch=table.$watch(()=>table.$props.data,()=>{cache.clear();expandedOverride=null;refresh()},{flush:'post'});void refresh()
   instances.set(table,{destroy(){stopped=true;unwatch?.();if(host){render(null,host);host.remove()}}})
}
export function unmountMainTableTools(table){instances.get(table)?.destroy();instances.delete(table)}
export function installMainTableTools(app){app.mixin({mounted(){if(this.$options.name==='ElTable')mountMainTableTools(this)},beforeUnmount(){unmountMainTableTools(this)}})}
