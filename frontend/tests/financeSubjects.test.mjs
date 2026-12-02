import test from 'node:test'
import assert from 'node:assert/strict'
import {financeSubjectKey,financeSubjectCompanies} from '../src/utils/financeSubjects.js'
test('信实主体简称、全称和稳定键关联一致',()=>{
  for(const name of ['广州公司','广州总公司','广州信实翻译服务有限公司',' 广州 总公司 ','信实翻译公司','GUANGZHOU'])assert.equal(financeSubjectKey(name),'guangzhou')
  for(const key of ['guangzhou','shenzhen','shanghai'])assert.equal(financeSubjectKey(financeSubjectCompanies[key]),key)
  assert.equal(financeSubjectKey('客户自定义公司','guangzhou'),null)
  assert.equal(financeSubjectKey('广州公司采购部'),null)
  assert.equal(financeSubjectKey('', '上海公司'),'shanghai')
})
