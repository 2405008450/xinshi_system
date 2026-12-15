import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {ref} from 'vue'

function harness(){
  const data=new Map([['user_id','alice']]),window=new EventTarget(),cleanup=[]
  let blocked=false
  const localStorage={getItem:key=>data.get(key)??null,setItem:(key,value)=>{if(blocked)throw Error('blocked');data.set(key,value)}}
  class CustomEvent extends Event{constructor(type,options){super(type);this.detail=options.detail}}
  const source=readFileSync(new URL('../src/composables/useHiddenNavigation.js',import.meta.url),'utf8').replace(/^import .*\r?\n/gm,'').replaceAll('export function ','function ')
  const api=runInNewContext(source+'\n;({useHiddenNavigation,navigationStorageKey,normalizeHiddenNavigation})',{ref,onBeforeUnmount:fn=>cleanup.push(fn),window,localStorage,CustomEvent})
  return {api,data,window,block:()=>blocked=true,dispose:()=>cleanup.forEach(fn=>fn())}
}
test('隐藏配置区分系统、会话和账号，重新挂载保留并可恢复',()=>{
  const h=harness(),system=h.api.useHiddenNavigation('system'),chat=h.api.useHiddenNavigation('chat')
  system.hide('clients');system.hide('clients');chat.hide('summary')
  assert.equal(system.isHidden('clients'),true);assert.equal(chat.isHidden('clients'),false)
  assert.equal(system.hiddenKeys.value.length,1)
  const second=h.api.useHiddenNavigation('system');assert.equal(second.isHidden('clients'),true)
  second.restore('clients');assert.equal(system.isHidden('clients'),false)
  chat.restoreAll();assert.equal(chat.hiddenKeys.value.length,0)
  h.data.set('user_id','bob');assert.equal(h.api.useHiddenNavigation('system').hiddenKeys.value.length,0)
  h.dispose()
})
test('损坏历史配置安全回退，跨标签同步；禁用本地存储时本次修改仍有效',()=>{
  const h=harness(),key=h.api.navigationStorageKey('chat','alice')
  h.data.set(key,'{bad');const prefs=h.api.useHiddenNavigation('chat');assert.equal(prefs.hiddenKeys.value.length,0)
  h.data.set(key,JSON.stringify(['summary',null,5,'summary','']))
  h.window.dispatchEvent(Object.assign(new Event('storage'),{key}))
  assert.equal(prefs.hiddenKeys.value.length,1);assert.equal(prefs.isHidden('summary'),true)
  h.block();prefs.hide('contacts');assert.equal(prefs.isHidden('contacts'),true)
  prefs.restoreAll();assert.equal(prefs.hiddenKeys.value.length,0)
  h.dispose()
})

test('跨组排序支持恢复、隐藏、刷新、用户和导航隔离', () => {
  const h = harness()
  const source = () => ['company', 'sales', 'chat'].map(key => ({ key }))
  const prefs = scope => h.api.useHiddenNavigation(scope, source)
  const labels = p => p.sorted(source()).map(i => i.key).join(',')
  const system = prefs('system')
  system.hide('sales')
  system.move('chat', 'company')
  assert.equal(labels(prefs('system')), 'chat,company,sales')
  assert.equal(labels(prefs('chat')), 'company,sales,chat')
  system.restore('sales')
  assert.equal(labels(system), 'chat,company,sales')
  h.data.set('user_id', 'bob')
  assert.equal(labels(prefs('system')), 'company,sales,chat')
  system.resetOrder()
  assert.equal(labels(system), 'company,sales,chat')
  h.dispose()
})
