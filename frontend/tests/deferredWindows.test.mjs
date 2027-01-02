import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {fileURLToPath} from 'node:url'
import {parse,compileTemplate} from '@vue/compiler-sfc'
import {transformDeferredWindows,canDeferWindowLifecycle} from '../plugins/deferredWindows.js'

const fixture=template=>`<template>${template}</template><script setup>import WorkReportDialog from '@/components/common/WorkReportDialog.vue'\nconst reportVisible=false</script>`
test('关闭的业务窗口拆成异步模块，首次打开后保留实例和数据',()=>{
 const result=transformDeferredWindows(fixture('<WorkReportDialog v-model="reportVisible" />'),'test.vue')
 assert.match(result,/<DeferredWindow :active="reportVisible">/)
 assert.match(result,/const WorkReportDialog=__deferWindowAsync/)
 const {descriptor}=parse(result)
 assert.equal(compileTemplate({source:descriptor.template.content,filename:'test.vue',id:'test'}).errors.length,0)
 assert.equal(transformDeferredWindows(result,'test.vue'),null)
})
test('保留显式 v-if；不改造命令式 ref、v-show、非窗口模型和其他导入',()=>{
 const conditional=transformDeferredWindows(fixture('<WorkReportDialog v-if="reportVisible" v-model="reportVisible" />'),'test.vue')
 assert.ok(conditional);assert.doesNotMatch(conditional,/<DeferredWindow/)
 for(const template of ['<WorkReportDialog ref="report" v-model="reportVisible" />','<WorkReportDialog v-show="reportVisible" v-model="reportVisible" />','<WorkReportDialog v-model="text" />'])assert.equal(transformDeferredWindows(fixture(template),'test.vue'),null)
})
test('仅对有明确打开意图的按钮预取窗口代码，不提前挂载或请求业务数据',()=>{
 const result=transformDeferredWindows(fixture('<button @click="reportVisible=true">报告</button><WorkReportDialog v-model="reportVisible" />'),'test.vue')
 assert.match(result,/@pointerenter="WorkReportDialog\.__asyncLoader\(\)/)
 assert.match(result,/@focus="WorkReportDialog\.__asyncLoader\(\)/)
 const {descriptor}=parse(result)
 assert.equal(compileTemplate({source:descriptor.template.content,filename:'test.vue',id:'test'}).errors.length,0)
})

test('折叠正文与浮层正文延迟加载，reference 入口和命令式 ref 保持同步',()=>{
 const body=fixture('<WindowPopover><template #reference><WorkReportDialog ref="entry" /></template><WorkReportDialog /></WindowPopover>')
 // 同一组件有常驻入口或 ref，不能擅自拆分。
 assert.equal(transformDeferredWindows(body,'test.vue'),null)
 const deferred=transformDeferredWindows(fixture('<FinanceSettingsDisclosure><WorkReportDialog /></FinanceSettingsDisclosure>'),'test.vue')
 assert.match(deferred,/const WorkReportDialog=__deferWindowAsync/)
 assert.doesNotMatch(deferred,/<DeferredWindow/)
})
test('带常驻监听的窗口适配层不延后初始化',()=>{
 const source=fixture('<WorkReportDialog v-model="reportVisible" />').replaceAll('WorkReportDialog','TranslationStatisticsDialog').replace('@/components/common/TranslationStatisticsDialog.vue','@/views/project/translation/components/TranslationStatisticsDialog.vue')
 const result=transformDeferredWindows(source,'test.vue')
 assert.equal(result,null)
 const conditional=transformDeferredWindows(source.replace('v-model="reportVisible"','v-if="reportVisible" v-model="reportVisible"'),'test.vue')
 assert.match(conditional,/const TranslationStatisticsDialog=__deferWindowAsync/)
 assert.doesNotMatch(conditional,/<DeferredWindow/)
})
test('生命周期安全的纯窗口适配层保留按需加载与关闭后的实例',()=>{
 const directory=fileURLToPath(new URL('../tmp/',import.meta.url));fs.mkdirSync(directory,{recursive:true})
 const proxy=fileURLToPath(new URL('../tmp/PerformanceSafeWindowProxy.vue',import.meta.url))
 fs.writeFileSync(proxy,`<template><WorkReportDialog v-bind="$attrs" /></template><script setup>import WorkReportDialog from '@/components/common/WorkReportDialog.vue'</script>`)
 try{
  const source=fixture('<WorkReportDialog v-model="reportVisible" />').replace('@/components/common/WorkReportDialog.vue','@/../tmp/PerformanceSafeWindowProxy.vue')
  const result=transformDeferredWindows(source,'test.vue')
  assert.match(result,/<DeferredWindow :active="reportVisible">/)
  assert.match(result,/const WorkReportDialog=__deferWindowAsync/)
 }finally{fs.unlinkSync(proxy)}
})
test('延后书写的静态 import 仍可在前面的组件映射中使用，避免转换后出现暂时性死区',()=>{
 const source=fixture('<WorkReportDialog v-model="reportVisible" />').replace('<script setup>','<script setup>const editorType=WorkReportDialog;\n')
 const result=transformDeferredWindows(source,'test.vue')
 assert.ok(result.indexOf('const WorkReportDialog=__deferWindowAsync')<result.indexOf('const editorType=WorkReportDialog'))
})
test('已经声明为异步的窗口也不在关闭时创建；已有条件和命令式 ref 保持原样',()=>{
 const fixture=template=>`<template>${template}</template><script setup>import {defineAsyncComponent} from 'vue';const WorkReportDialog=defineAsyncComponent(()=>import('@/components/common/WorkReportDialog.vue'));const reportVisible=false</script>`
 const result=transformDeferredWindows(fixture('<WorkReportDialog v-model="reportVisible" />'),'test.vue')
 assert.match(result,/<DeferredWindow :active="reportVisible">/)
 assert.equal((result.match(/const WorkReportDialog=/g)||[]).length,1)
 assert.equal(transformDeferredWindows(result,'test.vue'),null)
 for(const template of ['<WorkReportDialog ref="editor" v-model="reportVisible" />','<WorkReportDialog v-if="reportVisible" v-model="reportVisible" />','<DeferredWindow :active="reportVisible"><WorkReportDialog v-model="reportVisible" /></DeferredWindow>'])assert.equal(transformDeferredWindows(fixture(template),'test.vue'),null)
})
test('依赖关闭到打开变化初始化、或承担常驻监听的窗口保留原来的生命周期',()=>{
 const make=script=>`<template><DraggableFormDialog /></template><script setup>${script}</script>`
 assert.equal(canDeferWindowLifecycle(make("import {watch} from 'vue';watch(()=>props.modelValue,open=>load(open))")),false)
 assert.equal(canDeferWindowLifecycle(make("import {watch} from 'vue';const visible=computed(()=>props.modelValue);watch(visible,load)")),false)
 assert.equal(canDeferWindowLifecycle(make("import {watch} from 'vue';watch(()=>props.modelValue,load,{immediate:true})")),true)
 assert.equal(canDeferWindowLifecycle(make("import {watch} from 'vue';const props=defineProps({modelValue:Boolean,module:String});watch(()=>props.module,load)")),true)
 assert.equal(canDeferWindowLifecycle(make("window.addEventListener('open-window',open)")),false)
})
test('含弹窗的常驻字段不能作为整窗延迟，避免字段或入口消失',()=>{
 const source=fixture('<WorkReportDialog v-model="showClientWindow" />').replace('@/components/common/WorkReportDialog.vue','@/components/common/ProjectSubClientFields.vue')
 assert.equal(transformDeferredWindows(source,'test.vue'),null)
})
test('对账单、邮件和子订单窗口首次以打开状态挂载时仍执行初始化',()=>{
 for(const component of ['@/components/common/CustomerStatementDialog.vue','@/components/common/BusinessMailComposer.vue','@/views/project/translation/components/PendingSubOrderManager.vue','@/views/project/translation/components/ReuseTranslationProjectDialog.vue']){
  const source=fixture('<WorkReportDialog v-model="reportVisible" />').replace('@/components/common/WorkReportDialog.vue',component)
  const result=transformDeferredWindows(source,'test.vue')
  assert.match(result,/<DeferredWindow :active="reportVisible">/)
  assert.match(result,/const WorkReportDialog=__deferWindowAsync/)
  assert.equal(canDeferWindowLifecycle(fs.readFileSync(fileURLToPath(new URL('../src/'+component.slice(2),import.meta.url)),'utf8')),true)
 }
})
