import {ref, onBeforeUnmount} from 'vue'

export function navigationStorageKey(scope, userId) {
  return `xinshi.hiddenNavigation.${scope}.${userId || 'anonymous'}`
}
export function normalizeHiddenNavigation(value) {
  return Array.isArray(value) ? [...new Set(value.filter(key => typeof key === 'string' && key.length > 0 && key.length < 200))] : []
}
export function useHiddenNavigation(scope) {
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
    if(event.detail?.key===key)hiddenKeys.value=normalizeHiddenNavigation(event.detail.keys)
    else if(event.key===key||event.key===null)read()
  }
  window.addEventListener('storage',changed)
  window.addEventListener('navigation-hidden-changed',changed)
  onBeforeUnmount(()=>{window.removeEventListener('storage',changed);window.removeEventListener('navigation-hidden-changed',changed)})
  return {hiddenKeys,isHidden:key=>hiddenKeys.value.includes(key),hide:key=>update([...hiddenKeys.value,key]),restore:key=>update(hiddenKeys.value.filter(value=>value!==key)),restoreAll:()=>update([])}
}
