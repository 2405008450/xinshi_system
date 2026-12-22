import test from 'node:test'
import assert from 'node:assert/strict'
import {clientNameOrder} from '../src/utils/incomingClientSort.js'

const rank = (payer, names) => names.map(clientName=>({clientName})).sort(clientNameOrder(payer)).map(r=>r.clientName)

test('星号按字符占位，优先长度和位置均一致的客户',()=>{
  assert.deepEqual(rank('＊春',['春风','李小春','青春','无关']),['青春','春风','李小春','无关'])
  assert.equal(rank('李**明',['李明','李甲乙明','李明甲乙'])[0],'李甲乙明')
})
test('客户全称忽略空格大小写，按字符顺序比较，缺失名称最后',()=>{
  assert.deepEqual(rank('ABC 公司',[null,'ACB公司','abC公司','AB公司']),['abC公司','ACB公司','AB公司',null])
})
test('无可见字符时保留原顺序，英文别名命中的星号候选优先',()=>{
  assert.deepEqual(rank('***',['乙','甲']),['乙','甲'])
  assert.ok(clientNameOrder('A*')({clientName:'甲',mask_priority:true},{clientName:'BA'})<0)
})
