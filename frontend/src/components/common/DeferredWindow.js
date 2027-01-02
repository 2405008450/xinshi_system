import {defineComponent,Fragment,h,ref,watch} from 'vue'

// 尚未打开的业务窗口不创建实例；首次打开后保留实例和草稿，不因收起而销毁。
export default defineComponent({
  name:'DeferredWindow',props:{active:Boolean},
  setup(props,{slots}){
    const visited=ref(props.active)
    watch(()=>props.active,active=>{if(active)visited.value=true},{flush:'sync'})
    return()=>h(Fragment,null,visited.value?slots.default?.():[])
  },
})
