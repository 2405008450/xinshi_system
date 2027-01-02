import { nextTick } from 'vue'

export const lazyFormSectionsKey = Symbol('lazy-form-sections')
const forms = new Set()
const detachedSections = new Set()

export function registerLazySection(getRoot, reveal, getVNode) {
  const entry={getRoot,reveal,getVNode}
  detachedSections.add(entry)
  return ()=>detachedSections.delete(entry)
}

export function createLazyFormSections() {
  const sections = new Set()
  return {
    register(reveal) { sections.add(reveal); return () => sections.delete(reveal) },
    async ensureAll() {
      // 展开后才挂载的嵌套折叠也会注册进来，逐层补齐后再校验。
      for (let depth = 0; depth < 64; depth++) {
        let changed = false
        for (const reveal of [...sections]) changed = reveal() || changed
        if (!changed) return
        await nextTick()
      }
      throw new Error('表单分区层级过深，未执行保存，请联系管理员')
    },
  }
}

export function registerLazyFormRoot(getRoot, sections, getVNode) {
  const entry = { getRoot, sections, getVNode }
  forms.add(entry)
  return () => forms.delete(entry)
}

export async function settleFormComponents(vnode) {
  const pending=[]
  function collect(node){
    if(!node)return
    if(node.type?.__asyncLoader&&!node.type.__asyncResolved)pending.push(node.type.__asyncLoader())
    if(node.component)collect(node.component.subTree)
    if(Array.isArray(node.children))node.children.forEach(collect)
  }
  collect(vnode)
  if(!pending.length)return false
  await Promise.all(pending)
  await nextTick()
  return true
}

export async function materializeFormSections(root) {
  if (!root) return
  for(let depth=0;depth<64;depth++){
    let changed=false
    for(const entry of detachedSections){
      const section=entry.getRoot()
      if(section&&(root===section||root.contains(section))){
        changed=entry.reveal()||changed
        changed=await settleFormComponents(entry.getVNode?.())||changed
      }
    }
    for (const entry of forms) {
      const form = entry.getRoot()
      if (form && (root === form || root.contains(form))){
        await entry.sections.ensureAll()
        changed=await settleFormComponents(entry.getVNode?.())||changed
      }
    }
    if(!changed)return
    await nextTick()
  }
}
