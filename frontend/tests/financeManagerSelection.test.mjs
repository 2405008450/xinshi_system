import test from 'node:test'
import assert from 'node:assert/strict'
import {financeManagerSelection,financeManagerBasisLabel,incomingStatementQuery} from '../src/utils/financeManagerSelection.js'
import {useManagerFilterDraft} from '../src/composables/useManagerFilterDraft.js'

test('指定经理默认仅主负责人，两组均必选，空名单不得放宽为全部订单',()=>{
 const applied={only_mine:false,manager_ids:['甲'],manager_basis:'legacy'}
 const draft=useManagerFilterDraft(()=>applied)
 draft.managerPickerVisible.value=true
 assert.deepEqual(draft.getManagerSelection(),{scope:'name',ids:['甲'],basis:'customer'})
 draft.managerDraftIds.value=[]
 assert.equal(draft.getManagerSelection(),null)
 draft.managerDraftScope.value='all'
 assert.equal(draft.managerDraftValid.value,true)
 draft.managerDraftBasis.value=''
 assert.equal(draft.getManagerSelection(),null)
 draft.managerDraftBasis.value='either'
 draft.managerDraftScope.value=''
 assert.equal(draft.getManagerSelection(),null)
 draft.cancelManagerPicker()
 applied.manager_basis='project'
 draft.managerPickerVisible.value=true
 assert.deepEqual(draft.getManagerSelection(),{scope:'name',ids:['甲'],basis:'project'})
})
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
test('进账打开对账单默认不指定人，保留其他条件且不修改来源窗口',()=>{
 for(const manager of [{only_mine:true},{manager_ids:['甲']},{client_manager:'乙'}]){
  const source={...financeManagerSelection({...manager,manager_basis:'either'}),excluded_customers:'选定客户',month:'2026-12'}
  const before=structuredClone(source)
  const target=incomingStatementQuery(source)
  assert.deepEqual(target,{...source,only_mine:false,manager_ids:[],client_manager:''})
  const draft=useManagerFilterDraft(()=>target)
  draft.managerPickerVisible.value=true
  assert.deepEqual(draft.getManagerSelection(),{scope:'all',ids:[],basis:'either'})
  assert.deepEqual(source,before)
 }
})
