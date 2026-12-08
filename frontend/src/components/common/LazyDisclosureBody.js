import {defineComponent, Fragment, getCurrentInstance, h, inject, onBeforeUnmount, onMounted, ref} from 'vue'
import {formContextKey} from 'element-plus'

// Fragment 保留 details 的原有 DOM 层级、ref 和 CSS 选择器。
export default defineComponent({
  name:'LazyDisclosureBody',
  setup(_, {slots}) {
    const instance=getCurrentInstance(),form=inject(formContextKey,null)
    const visited=ref(!!form)
    let disclosure
    const reveal=()=>{if(disclosure?.open)visited.value=true}
    onMounted(()=>{
      disclosure=instance.subTree.el?.parentElement?.closest('details')
      if(!disclosure)visited.value=true
      reveal();disclosure?.addEventListener('toggle',reveal)
    })
    onBeforeUnmount(()=>disclosure?.removeEventListener('toggle',reveal))
    return ()=>h(Fragment,{},visited.value?slots.default?.():[])
  },
})
