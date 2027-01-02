import {defineComponent, Fragment, getCurrentInstance, h, inject, onBeforeUnmount, onMounted, ref} from 'vue'
import {formContextKey} from 'element-plus'
import {lazyFormSectionsKey,registerLazySection} from '@/utils/lazyFormSections.js'

// Fragment 保留 details 的原有 DOM 层级、ref 和 CSS 选择器。
export default defineComponent({
  name:'LazyDisclosureBody',
  setup(_, {slots}) {
    const instance=getCurrentInstance(),form=inject(formContextKey,null),sections=inject(lazyFormSectionsKey,null)
    const visited=ref(!!form&&!sections)
    const materialize=()=>{if(visited.value)return false;visited.value=true;return true}
    const unregister=sections?.register(materialize)
    let disclosure
    const unregisterRoot=registerLazySection(()=>disclosure,materialize,()=>instance.subTree)
    const reveal=()=>{if(disclosure?.open)visited.value=true}
    onMounted(()=>{
      disclosure=instance.subTree.el?.parentElement?.closest('details')
      if(!disclosure)visited.value=true
      reveal();disclosure?.addEventListener('toggle',reveal)
    })
    onBeforeUnmount(()=>{unregister?.();unregisterRoot();disclosure?.removeEventListener('toggle',reveal)})
    return ()=>h(Fragment,{},visited.value?slots.default?.():[])
  },
})
