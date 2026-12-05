import test from 'node:test'
import assert from 'node:assert/strict'
import {computed} from 'vue'
import {financeManagerWindows,normalizeFinanceManagerDepartments,readFinanceManagerDepartments,financeManagerDepartment,saveFinanceManagerDepartments} from '../src/utils/financeManagerDepartments.js'

test('各窗口默认两部门，四类项目分别设置；无效项恢复默认且不保存未知窗口',()=>{
  const defaults=normalizeFinanceManagerDepartments(null)
  assert.equal(new Set(financeManagerWindows.map(row=>row.key)).size,financeManagerWindows.length)
  for(const module of ['translation','interpretation','annotation','recruitment']){
    for(const window of ['main','process','statement','special','invoice'])assert.equal(defaults[module+'.'+window],'both')
  }
  const normalized=normalizeFinanceManagerDepartments({'translation.main':'customer','interpretation.invoice':'sales','translation.statement':'invalid',unknown:'sales'})
  assert.equal(normalized['translation.main'],'customer')
  assert.equal(normalized['translation.invoice'],'both')
  assert.equal(normalized['interpretation.invoice'],'sales')
  assert.equal(normalized['translation.statement'],'both')
  assert.equal(normalized.unknown,undefined)
})

test('范围保存后实时生效，刷新读取、用户隔离、损坏配置回退及恢复默认',()=>{
  const storage=new Map([['user_id','alice']])
  globalThis.localStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}
  const value=computed(()=>financeManagerDepartment('translation.main'))
  assert.equal(value.value,'both')
  saveFinanceManagerDepartments({'translation.main':'customer','recruitment.statement':'sales'})
  assert.equal(value.value,'customer')
  assert.equal(readFinanceManagerDepartments()['recruitment.statement'],'sales')
  assert.equal(financeManagerDepartment('interpretation.main'),'both')
  storage.set('user_id','bob');assert.equal(financeManagerDepartment('translation.main'),'both')
  storage.set('finance-manager-departments:bob','{broken');assert.equal(readFinanceManagerDepartments()['translation.main'],'both')
  storage.set('user_id','alice');assert.equal(financeManagerDepartment('translation.main'),'customer')
  saveFinanceManagerDepartments({});assert.equal(value.value,'both')
  delete globalThis.localStorage
})
