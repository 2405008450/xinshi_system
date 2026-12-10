import test from 'node:test'
import assert from 'node:assert/strict'
import {financeManagerRoles,financeManagerRoleLines,financeManagerRoleText} from '../src/utils/financeManagerRoles.js'

test('区分客户主负责人和项目登记经理，兼容四类接口字段',()=>{
  for(const manager of [{clientManager:'乙'},{client_manager:'乙'},{client_manager_name:'乙'}]){
    assert.deepEqual(financeManagerRoleLines({...manager,client_primary_manager_names:['甲','丙']}),['客户主负责人：甲、丙','项目登记经理：乙'])
  }
  assert.deepEqual(financeManagerRoleLines({clientPrimaryManagerNames:['甲'],clientManager:'甲'}),['客户主负责人：甲'])
  assert.deepEqual(financeManagerRoleLines({clientPrimaryManagerNames:['甲','甲']}),['客户主负责人：甲'])
  assert.equal(financeManagerRoleText({clientManager:'乙'}),'项目登记经理：乙')
  assert.equal(financeManagerRoleText({}),'未设置')
})


test('同人仅显示主负责人，多人部分重叠只保留不同的登记经理',()=>{
 assert.deepEqual(financeManagerRoleLines({clientPrimaryManagerNames:['甲','乙'],clientManagers:['甲','丙']}),['客户主负责人：甲、乙','项目登记经理：丙'])
 assert.deepEqual(financeManagerRoleLines({client_primary_manager_names:[' 甲 ','甲'],client_managers:['甲',' 甲 ']}),['客户主负责人：甲'])
 assert.deepEqual(financeManagerRoleLines({clientManager:'乙'}),['项目登记经理：乙'])
 // 汇总窗口必须逐项目排除重复，不能先合并名单再比较。
 assert.deepEqual(financeManagerRoles({clientPrimaryManagerNames:['甲'],clientManager:'乙'}).registrars,['乙'])
 assert.deepEqual(financeManagerRoles({clientPrimaryManagerNames:['乙'],clientManager:'甲'}).registrars,['甲'])
})
