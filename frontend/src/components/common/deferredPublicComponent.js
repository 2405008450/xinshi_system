import {defineComponent,Fragment,h,nextTick,ref,shallowRef} from 'vue'

// 命令式编辑器按首次调用加载；保持原有 ref 方法与实例状态，不在列表进入时创建整套编辑器。
export function deferredPublicComponent(loader, methods, optional = []) {
  return defineComponent({
    name:'DeferredPublicComponent',inheritAttrs:false,
    setup(_, {attrs,slots,expose}){
      const component=shallowRef(null),inner=ref();let pending
      async function load(){
        if(!pending)pending=loader().then(module=>{component.value=module.default||module;return nextTick()}).catch(error=>{pending=null;throw error})
        await pending
        await nextTick()
        return inner.value
      }
      expose(Object.fromEntries([...methods.map(name=>[name,async(...args)=>{
        if(optional.includes(name)&&!component.value&&!pending)return
        const instance=await load()
        if(typeof instance?.[name]!=='function')throw new Error('窗口尚未准备好，请重新打开')
        return instance[name](...args)
      }]),['preload',()=>loader()]]))
      return()=>component.value?h(component.value,{...attrs,ref:inner},slots):h(Fragment)
    },
  })
}
