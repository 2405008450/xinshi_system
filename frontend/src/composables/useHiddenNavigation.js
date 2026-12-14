import {ref, onBeforeUnmount} from 'vue'

export function navigationStorageKey(scope, userId) {
  return `xinshi.hiddenNavigation.${scope}.${userId || 'anonymous'}`
}
export function normalizeHiddenNavigation(value) {
  return Array.isArray(value) ? [...new Set(value.filter(key => typeof key === 'string' && key.length > 0 && key.length < 200))] : []
}
export function orderNavigation(items, keys) {
  const index = new Map(items.map(item => [item.key, item]))
  const ordered = []
  for (const key of keys) {
    if (index.has(key)) ordered.push(index.get(key))
    index.delete(key)
  }
  return ordered.concat([...index.values()])
}

export function useHiddenNavigation(scope, source) {
  const orderKey = 'xinshi.navigationOrder.' + scope + '.' + (localStorage.getItem('user_id') || localStorage.getItem('user_name') || 'anonymous')
  const order = ref([])
  function readOrder() {
    try { order.value = normalizeHiddenNavigation(JSON.parse(localStorage.getItem(orderKey))) }
    catch { order.value = [] }
  }
  readOrder()
  function saveOrder(keys) {
    order.value = keys
    try { localStorage.setItem(orderKey, JSON.stringify(keys)) } catch { /* 当前窗口仍生效 */ }
    window.dispatchEvent(new CustomEvent('navigation-order-changed', {detail: {orderKey, keys}}))
  }
  function move(from, to) {
    const keys = orderNavigation(source(), order.value).map(item => item.key)
    const start = keys.indexOf(from)
    const end = keys.indexOf(to)
    if (start < 0 || end < 0 || start === end) return
    keys.splice(start, 1)
    keys.splice(end, 0, from)
    saveOrder(keys)
  }
  let dragging = ''
  const clear = event => { event.currentTarget.style.removeProperty('box-shadow') }
  function dragProps(id) {
    return {
      draggable: true,
      onDragstart(event) {
        if (event.target.closest('a')) return
        dragging = id
        event.dataTransfer.effectAllowed = 'move'
        event.dataTransfer.setData('application/x-navigation-key', id)
        event.stopPropagation()
      },
      onDragover(event) {
        if (!dragging || dragging === id) return
        event.preventDefault()
        event.stopPropagation()
        const items = orderNavigation(source(), order.value).map(item => item.key)
        const down = items.indexOf(dragging) < items.indexOf(id)
        event.currentTarget.style.boxShadow = 'inset 0 ' + (down ? -3 : 3) + 'px #409eff'
      },
      onDragleave: clear,
      onDrop(event) {
        if (!dragging) return
        event.preventDefault()
        event.stopPropagation()
        clear(event)
        move(dragging, id)
        dragging = ''
      },
      onDragend(event) { dragging = ''; clear(event) }
    }
  }
  const key = navigationStorageKey(scope, localStorage.getItem('user_id'))
  const hiddenKeys = ref([])
  const read = () => { try {hiddenKeys.value=normalizeHiddenNavigation(JSON.parse(localStorage.getItem(key)||'[]'))} catch {hiddenKeys.value=[]} }
  read()
  function update(keys) {
    hiddenKeys.value=normalizeHiddenNavigation(keys)
    try {localStorage.setItem(key,JSON.stringify(hiddenKeys.value))} catch {/* 本次修改仍生效。 */}
    window.dispatchEvent(new CustomEvent('navigation-hidden-changed',{detail:{key,keys:hiddenKeys.value}}))
  }
  function changed(event){
    if (event.detail?.orderKey === orderKey) order.value = normalizeHiddenNavigation(event.detail.keys)
    if (event.key === orderKey || event.key === null) readOrder()
    if(event.detail?.key===key)hiddenKeys.value=normalizeHiddenNavigation(event.detail.keys)
    else if(event.key===key||event.key===null)read()
  }
  window.addEventListener('navigation-order-changed', changed)
  onBeforeUnmount(() => window.removeEventListener('navigation-order-changed', changed))
  window.addEventListener('storage',changed)
  window.addEventListener('navigation-hidden-changed',changed)
  onBeforeUnmount(()=>{window.removeEventListener('storage',changed);window.removeEventListener('navigation-hidden-changed',changed)})
  return {order, sorted: items => orderNavigation(items, order.value), move, dragProps, resetOrder: () => saveOrder([]), hiddenKeys,isHidden:key=>hiddenKeys.value.includes(key),hide:key=>update([...hiddenKeys.value,key]),restore:key=>update(hiddenKeys.value.filter(value=>value!==key)),restoreAll:()=>update([])}
}
