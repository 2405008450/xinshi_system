import test from 'node:test'
import assert from 'node:assert/strict'
import {routeSupportChunks} from '../tools/route-support-chunks.mjs'

const project='/repo/src/views/project/translation/ProjectDetails.vue'
const finance='/repo/src/views/project/translation/CustomerFinance.vue'
const context=graph=>({getModuleInfo:id=>({importers:graph[id]||[]})})
test('同一组列表使用的小模块合并，不依赖引用者顺序',()=>{
 const group=routeSupportChunks().groups[0],a='/repo/src/utils/a.js',b='/repo/src/utils/b.js'
 const graph=context({[a]:[project,finance],[b]:[finance,project]})
 assert.ok(group.name(a,graph));assert.equal(group.name(a,graph),group.name(b,graph))
 assert.equal(group.includeDependenciesRecursively,false)
})
test('登录入口、工作台已有依赖不额外归入业务包；只由异步窗口使用的模块不提前加载',()=>{
 for(const owner of ['/repo/src/main.js','/repo/src/views/schedule/WorkDashboard.vue']){
  const group=routeSupportChunks().groups[0]
  assert.equal(group.name('common',context({common:[project,owner]})),null)
 }
 assert.equal(routeSupportChunks().groups[0].name('dialog-only',context({'dialog-only':['closed-dialog']})),null)
})
test('静态依赖存在环时仍终止，环中的模块得到一致分组',()=>{
 const group=routeSupportChunks().groups[0],graph=context({a:['b',project],b:['a']})
 assert.equal(group.name('a',graph),group.name('b',graph))
})
test('其他模块的依赖也参与划分，避免打开个人中心时多加载项目列表组件',()=>{
 const group=routeSupportChunks().groups[0],profile='/repo/src/views/profile/Profile.vue'
 const graph=context({a:[project,profile],b:[project]})
 assert.notEqual(group.name('a',graph),group.name('b',graph))
})
