import test from 'node:test'
import assert from 'node:assert/strict'
import {financeManagerRoleLines,financeManagerRoleText} from '../src/utils/financeManagerRoles.js'

test('区分客户主负责人和项目登记经理，兼容四类接口字段',()=>{
  for(const manager of [{clientManager:'乙'},{client_manager:'乙'},{client_manager_name:'乙'}]){
    assert.deepEqual(financeManagerRoleLines({...manager,client_primary_manager_names:['甲','丙']}),['客户经理：甲、丙','项目登记经理：乙'])
  }
  assert.deepEqual(financeManagerRoleLines({clientPrimaryManagerNames:['甲'],clientManager:'甲'}),['甲（客户经理／项目登记经理）'])
  assert.deepEqual(financeManagerRoleLines({clientPrimaryManagerNames:['甲','甲']}),['客户经理：甲'])
  assert.equal(financeManagerRoleText({clientManager:'乙'}),'项目登记经理：乙')
  assert.equal(financeManagerRoleText({}),'未设置')
})
