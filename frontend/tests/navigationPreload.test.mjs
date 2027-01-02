import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import {createMemoryHistory,createRouter} from 'vue-router'

const code=(await fs.readFile(new URL('../src/utils/navigationPreload.js',import.meta.url),'utf8'))
 .replace("from 'vue-router'",`from '${import.meta.resolve('vue-router')}'`)
 .replace("import { canAccessRoute, hasPermission } from './permission.js'","const hasPermission=()=>true;const canAccessRoute=route=>route.meta.allowed!==false")
const {resolvePreloadRoute,preloadNavigation,workbenchPreloadSection}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'))
globalThis.localStorage={getItem:()=> 'test-token'}

test('子系统根入口先解析重定向，再预取实际模块；保留查询参数',()=>{
 const router=createRouter({history:createMemoryHistory(),routes:[{path:'/resources',redirect:'/resources/talents'},{path:'/resources/talents',component:{}}]})
 const route=resolvePreloadRoute(router,'/resources?section=logs')
 assert.equal(route.path,'/resources/talents');assert.equal(route.query.section,'logs')
})
test('预取只加载代码一次，不创建页面实例；不预取无权限模块',async()=>{
 let loads=0,mounts=0,denied=0
 const router=createRouter({history:createMemoryHistory(),routes:[
  {path:'/allowed-test',component:async()=>{loads++;return {mounted(){mounts++},render(){}}}},
  {path:'/denied-test',meta:{allowed:false},component:async()=>{denied++;return {}}},
 ]})
 await Promise.all([preloadNavigation(router,'/allowed-test'),preloadNavigation(router,'/allowed-test'),preloadNavigation(router,'/denied-test')])
 assert.equal(loads,1);assert.equal(mounts,0);assert.equal(denied,0)
})
test('重定向循环不会无限预取',()=>{
 const router=createRouter({history:createMemoryHistory(),routes:[{path:'/loop',redirect:'/loop'}]})
 assert.equal(resolvePreloadRoute(router,'/loop'),null)
})
test('工作台预取遵循上次页签、明确入口和账号权限，不提前载入其他页签',()=>{
 const storage={getItem:()=> 'daily-report'}
 assert.equal(workbenchPreloadSection({query:{}},storage,()=>true),'daily-report')
 assert.equal(workbenchPreloadSection({query:{section:'attendance'}},storage,()=>true),'monthly-shift')
 assert.equal(workbenchPreloadSection({query:{}},storage,()=>false),'monthly-shift')
 assert.equal(workbenchPreloadSection({query:{}},{getItem:()=>null},()=>true),'my-tasks')
})
