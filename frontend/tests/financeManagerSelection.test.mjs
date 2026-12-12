import test from 'node:test'
import assert from 'node:assert/strict'
import {financeManagerSelection,financeManagerBasisLabel} from '../src/utils/financeManagerSelection.js'
test('财务窗口保留三种经理口径与人员ID，兼容未知历史值',()=>{
 for(const basis of ['customer','project','either']){
  const ids=['甲','乙'];const result=financeManagerSelection({manager_ids:ids,manager_basis:basis})
  assert.equal(result.manager_basis,basis);assert.equal(result.only_mine,false)
  assert.deepEqual(result.manager_ids,ids);assert.notEqual(result.manager_ids,ids)
 }
 assert.equal(financeManagerSelection({manager_basis:'old'}).manager_basis,'customer')
 assert.equal(financeManagerSelection().only_mine,true)
 assert.equal(financeManagerSelection({only_mine:false,manager_basis:'either'}).manager_basis,'either')
 assert.equal(financeManagerBasisLabel('either'),'客户主负责人或项目登记经理')
})
