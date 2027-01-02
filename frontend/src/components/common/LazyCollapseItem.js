import {computed, defineComponent, h, inject, onBeforeUnmount, ref, watch} from 'vue'
import {ElCollapseItem, collapseContextKey, formContextKey} from 'element-plus'
import 'element-plus/es/components/collapse-item/style/css'
import {lazyFormSectionsKey,registerLazySection} from '@/utils/lazyFormSections.js'
let serial=0
export default defineComponent({
  name:'LazyCollapseItem',inheritAttrs:false,
  setup(_, {attrs,slots,expose}) {
    const collapse=inject(collapseContextKey,null),form=inject(formContextKey,null),sections=inject(lazyFormSectionsKey,null)
    const fallback=`lazy-collapse-${++serial}`,inner=ref(),visited=ref(!!form&&!sections)
    const materialize=()=>{if(visited.value)return false;visited.value=true;return true}
    const unregister=sections?.register(materialize)
    const unregisterRoot=registerLazySection(()=>inner.value?.$el,materialize,()=>inner.value?.$?.subTree)
    onBeforeUnmount(()=>{unregister?.();unregisterRoot()})
    const name=computed(()=>attrs.name??fallback)
    watch(()=>collapse?.activeNames.value.includes(name.value),active=>{if(active)visited.value=true},{immediate:true,flush:'sync'})
    expose({get isActive(){return inner.value?.isActive},get $el(){return inner.value?.$el}})
    return ()=>h(ElCollapseItem,{...attrs,name:name.value,ref:inner},{...slots,default:()=>visited.value?slots.default?.():[]})
  },
})
