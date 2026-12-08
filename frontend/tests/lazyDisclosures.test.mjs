import test from 'node:test'
import assert from 'node:assert/strict'
import {parse,compileTemplate} from '@vue/compiler-sfc'
import {transformLazyDisclosures} from '../plugins/lazyDisclosures.js'

test('原生与嵌套折叠只包裹正文，保留 summary、ref、事件和原始 DOM 结构',()=>{
  const source='<template><details ref="panel" @toggle="changed"><summary>{{count}} 个项目</summary><section><details><summary>历史</summary><RemoteHistory /></details></section></details></template><script setup>const literal="<details>正文</details>"</script>'
  const result=transformLazyDisclosures(source)
  assert.match(result,/<details ref="panel" @toggle="changed"><summary>{{count}} 个项目<\/summary><LazyDisclosureBody>/)
  assert.equal((result.match(/<LazyDisclosureBody>/g)||[]).length,2)
  assert.ok(result.endsWith('<script setup>const literal="<details>正文</details>"</script>'))
  assert.equal(transformLazyDisclosures(result),null)
  const {descriptor}=parse(result)
  assert.equal(compileTemplate({source:descriptor.template.content,filename:'test.vue',id:'test'}).errors.length,0)
})
test('动态 details/div 保留原来的开关和汇总，正文统一延迟，普通布局不处理',()=>{
  const result=transformLazyDisclosures('<template><component :is="expanded?\'div\':\'details\'" :open="opened"><summary v-if="!expanded">金额：{{amount}}</summary><HeavyFiles /></component></template>')
  assert.match(result,/<summary v-if="!expanded">金额：{{amount}}<\/summary><LazyDisclosureBody><HeavyFiles \/><\/LazyDisclosureBody>/)
  assert.equal(transformLazyDisclosures('<template><div><Report /></div></template>'),null)
})
