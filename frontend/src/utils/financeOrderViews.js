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
  function begin(query, reuse) {
    const { paginate_children, count_parent_orders, expand_all_orders, order_expansion_ids, skip, ...filters } = query
    const next = JSON.stringify([['user_id', 'user_permissions', 'user_roles'].map(k => localStorage.getItem(k)), filters])
    const same = reuse && next === scope
    if (!same) reset()
    scope = next
    const version = generation
    const key = JSON.stringify([skip, paginate_children, count_parent_orders, expand_all_orders,
      [...(order_expansion_ids || [])].sort()])
    const data = pages.get(key)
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
