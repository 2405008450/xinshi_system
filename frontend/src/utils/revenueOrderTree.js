// 兼容已分组数据与旧版按 depth 返回的订单明细，不改变金额和待补计数。
export function revenueOrderTree(orders = []) {
  const roots = [], stack = []
  orders.forEach((order, index) => {
    const node = {...order, id:order.id||`${order.module||'order'}:${order.order_no||index}`, children:revenueOrderTree(order.children||[])}
    const depth = Math.max(0, Number(order.depth)||0)
    while(stack.length&&stack.at(-1).depth>=depth)stack.pop()
    if(depth&&stack.length)stack.at(-1).node.children.push(node)
    else roots.push(node)
    stack.push({depth,node})
  })
  return roots
}

export function visibleRevenueOrders(orders, expanded) {
  const result=[]
  function visit(nodes,prefix='',depth=0){
    nodes.forEach((node,index)=>{
      const sequence=prefix?`${prefix}.${index+1}`:String(index+1)
      const count=children=>children.reduce((total,child)=>total+1+count(child.children||[]),0)
      const {children,...fields}=node
      result.push({...fields,sequence,treeDepth:depth,childCount:count(children||[])})
      if(expanded.has(node.id))visit(node.children||[],sequence,depth+1)
    })
  }
  visit(orders)
  return result
}
