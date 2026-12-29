import test from 'node:test'
import assert from 'node:assert/strict'
import {interpretationDraftComparison as compare, restoreInterpreterAssignments as restore, restoreProjectStatus} from '../src/utils/interpretationDraft.js'
const automatic = new Set(['candidates_provided', 'candidates_added'])

test('简历和联系人版本回填不阻止云端恢复，真实输入仍阻止覆盖', () => {
  const initial = {contactName:'原联系人', interpreterAssignments:[{translatorId:'a', rates:[]}]}
  const live = structuredClone(initial)
  live.clientContactVersion = 'version'
  live.interpreterAssignments[0].resumePath = '自动回填'
  assert.deepEqual(compare(live), compare(initial))
  assert.notDeepEqual(compare({...live,contactName:'其他联系人'}), compare(initial))
  live.interpreterAssignments[0].rates.push({amount:120})
  assert.notDeepEqual(compare(live), compare(initial))
})

test('同版本草稿只改译员和报价时，不回退人选状态或丢失新增译员', () => {
  const rows = Array.from({length:6}, (_,i) => ({translatorId:String(i), rates:[{amount:100+i}]}))
  const initial = {projectStatus:'candidates_added', updatedAt:'v1', interpreterAssignments:rows.slice(0,2)}
  const draft = {projectStatus:'initial_follow_up', updatedAt:'v1', interpreterAssignments:rows}
  const record = {unsaved:{paths:['interpreterAssignments.5.translatorId','interpreterAssignments.5.rates.0.taxPrices.unitPriceExclTax']}}
  restoreProjectStatus(draft, initial, record, automatic)
  assert.equal(draft.projectStatus, initial.projectStatus)
  assert.equal(draft.statusChangeReason, '')
  assert.deepEqual(draft.interpreterAssignments, rows)
})

test('新草稿按打开时的状态判断变更，已撤销的修改和旧自动状态不会覆盖新状态', () => {
  const initial = {projectStatus:'candidates_added'}
  for (const status of ['initial_follow_up','candidates_provided']) {
    const draft = {projectStatus:status, statusChangeReason:'过期原因', cancellationDetails:{}}
    restoreProjectStatus(draft, initial, {context:{projectStatusBaseline:'initial_follow_up'},unsaved:{paths:['projectStatus']}}, automatic)
    assert.deepEqual(draft, {projectStatus:initial.projectStatus,statusChangeReason:'',cancellationDetails:null})
  }
})

test('主动变更状态仍需校验原因，已填写的取消详情可以恢复', () => {
  const initial = {projectStatus:'candidates_added'}
  for (const record of [{context:{projectStatusBaseline:initial.projectStatus}}, {unsaved:{paths:['projectStatus']}}]) {
    const draft = {projectStatus:'initial_follow_up',statusChangeReason:''}
    restoreProjectStatus(draft, initial, record, automatic)
    assert.equal(draft.projectStatus, 'initial_follow_up')
  }
  const cancellation = {projectStatus:'cancelled', statusChangeReason:'客户取消', cancellationDetails:{note:'留存'}}
  const draft = {...cancellation}
  restoreProjectStatus(draft, initial, {}, automatic)
  assert.deepEqual(draft, cancellation)
})
const saved=[{translatorId:'one',clientSelected:true,translatorLabel:'测试译员（RC1）',customerRating:'',evaluationNote:''}]
test('旧空白行不会覆盖已保存译员及客户选定',()=>{assert.deepEqual(restore([{translatorId:'',clientSelected:false}],saved),saved)})
test('旧版暂存补齐姓名和新保存勾选',()=>{assert.deepEqual(restore([{translatorId:'one',clientSelected:false}],saved,undefined,true),[{translatorId:'one',clientSelected:true,translatorLabel:'测试译员（RC1）'}])})
test('相同版本未保存的取消选定继续保留',()=>{const rows=restore([{translatorId:'one',clientSelected:false}],saved,undefined,false);assert.equal(rows[0].clientSelected,false);assert.equal(rows[0].translatorLabel,saved[0].translatorLabel)})
test('有基线时采用服务器新选定，保留本人评价备注',()=>{
 const baseline=[{...saved[0],clientSelected:false}]
 const rows=restore([{...baseline[0],evaluationNote:'未保存评价'}],saved,baseline,true)
 assert.equal(rows[0].clientSelected,true);assert.equal(rows[0].evaluationNote,'未保存评价')
})
test('真实未保存的更换、增加和删除不被恢复覆盖',()=>{
 assert.deepEqual(restore([],saved,saved,true),[])
 const local=[{translatorId:'two',clientSelected:false}];assert.equal(restore(local,saved,saved,true)[0].translatorId,'two')
 assert.equal(restore([...saved,...local],saved,saved,true).length,2)
})
test('新版未改人选时带出他处保存的新译员',()=>{assert.deepEqual(restore([],saved,[],true),saved)})


test('安排备注独立恢复，旧草稿补齐服务器备注，本人未保存修改优先保留',()=>{
 const baseline=[{...saved[0],assignmentNote:'原备注'}],fresh=[{...saved[0],assignmentNote:'新备注',evaluationNote:'客户意见'}]
 assert.equal(restore(baseline,fresh,baseline,true)[0].assignmentNote,'新备注')
 assert.equal(restore([{...baseline[0],assignmentNote:'未保存安排备注'}],fresh,baseline,true)[0].assignmentNote,'未保存安排备注')
 assert.equal(restore(saved,fresh,undefined,false)[0].assignmentNote,'新备注')
})
