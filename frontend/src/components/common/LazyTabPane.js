import {defineComponent,h,inject,onBeforeUnmount,ref,watch} from 'vue'
import {ElTabPane,tabsRootContextKey} from 'element-plus'
import {lazyFormSectionsKey,registerLazySection} from '@/utils/lazyFormSections.js'

// 保留原生页签外壳与标签，不创建从未访问的正文；返回已访问页签时保留输入。
export default defineComponent({
  name:'LazyTabPane',inheritAttrs:false,
  setup(_, {attrs,slots}) {
    const tabs=inject(tabsRootContextKey,null),sections=inject(lazyFormSectionsKey,null)
    const visited=ref(attrs.name==null||attrs.lazy===false),inner=ref()
    const reveal=()=>{if(visited.value)return false;visited.value=true;return true}
    const unregister=sections?.register(reveal)
    const unregisterRoot=registerLazySection(()=>inner.value?.$el,reveal,()=>inner.value?.$?.subTree)
    onBeforeUnmount(()=>{unregister?.();unregisterRoot()})
    watch(()=>tabs?.currentName.value===attrs.name,active=>{if(active)visited.value=true},{immediate:true,flush:'sync'})
    return ()=>h(ElTabPane,{...attrs,lazy:false,ref:inner},{...slots,default:()=>visited.value?slots.default?.():[]})
  },
})
