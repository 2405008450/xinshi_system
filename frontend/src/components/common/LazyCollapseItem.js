import {computed, defineComponent, h, inject, ref, watch} from 'vue'
import {ElCollapseItem, collapseContextKey, formContextKey} from 'element-plus'
import 'element-plus/es/components/collapse-item/style/css'
let serial=0
export default defineComponent({
  name:'LazyCollapseItem',inheritAttrs:false,
  setup(_, {attrs,slots,expose}) {
    const collapse=inject(collapseContextKey,null),form=inject(formContextKey,null)
    const fallback=`lazy-collapse-${++serial}`,inner=ref(),visited=ref(!!form)
    const name=computed(()=>attrs.name??fallback)
    watch(()=>collapse?.activeNames.value.includes(name.value),active=>{if(active)visited.value=true},{immediate:true,flush:'sync'})
    expose({get isActive(){return inner.value?.isActive},get $el(){return inner.value?.$el}})
    return ()=>h(ElCollapseItem,{...attrs,name:name.value,ref:inner},{...slots,default:()=>visited.value?slots.default?.():[]})
  },
})
