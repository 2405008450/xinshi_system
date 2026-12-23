import { keepsSplitChildren } from './financePageSplit.js'

// 从同一查询已读到的完整分支组装当前页。缺子单、跨页或不能确定总数时仍由服务器分页。
function composeOrderPage(pages,query) {
  if(query.skip || !query.paginate_children || !query.count_parent_orders)return
  const cached=[...pages.values()].filter(page=>Array.isArray(page?.items))
  const base=cached.find(page=>!page.paginationUnit)
  if(!base || !base.items.length || base.items.some(keepsSplitChildren))return
  if(query.expand_all_orders && base.total!==base.items.length)return
  const overrides=new Set(query.order_expansion_ids)
  const branches=new Map()
  function collect(row){
    const children=row.children||[]
    if(children.length && children.reduce((n,c)=>n+1+Number(c.childOrderCount||0),0)===row.childOrderCount)
      branches.set(row.id,children)
    children.forEach(collect)
  }
  for(const page of cached)page.items.forEach(collect)
  let index=0,missing=false
  function project(row){
    const pageIndex=++index
    const hasChildren=!!(row.childOrderCount || row.hasChildren || row.children?.length)
    const expand=keepsSplitChildren(row)||query.expand_all_orders!==overrides.has(row.id)
    overrides.delete(row.id)
    let children=[]
    if(hasChildren && expand){
      const branch=branches.get(row.id)
      if(!branch)missing=true
      else children=branch.map(project).filter(Boolean)
    }
    return pageIndex<=query.limit?{...row,hasChildren,pageIndex,children}:null
  }
  const items=base.items.map(project).filter(Boolean)
  if(missing || (overrides.size && base.total>base.items.length))return
  return {...base,items,displayOffset:0,paginationUnit:'child_orders',total:base.total+index-base.items.length}
}

// 仅限同一个财务窗口，不把价格、付款或表单草稿持久化到浏览器。
export function createFinanceOrderViews() {
  const pages = new Map()
  let generation = 0
  let scope
  function reset() {
    pages.clear()
    generation++
    scope = undefined
  }
  function begin(query, reuse, pageChanged = false) {
    const { paginate_children, count_parent_orders, expand_all_orders, order_expansion_ids, skip, ...filters } = query
    const next = JSON.stringify([['user_id', 'user_permissions', 'user_roles'].map(k => localStorage.getItem(k)), filters])
    // 翻页仍取最新明细，筛选范围未变时保留已加载或正在请求的跨页小计。
    const same = (reuse || pageChanged) && next === scope
    if (!same || pageChanged) reset()
    scope = next
    const version = generation
    const key = JSON.stringify([skip, paginate_children, count_parent_orders, expand_all_orders,
      [...(order_expansion_ids || [])].sort()])
    const data = pages.get(key) ?? (same ? composeOrderPage(pages,query) : undefined)
    return {
      same, data,
      save(value) {
        if (version !== generation) return
        pages.delete(key)
        pages.set(key, value)
        while (pages.size > 12) pages.delete(pages.keys().next().value)
      },
    }
  }
  return { begin, reset }
}
