import test from 'node:test'
import assert from 'node:assert/strict'
import {ledgerOrderNumbers} from '../src/utils/ledgerOrderNumbers.js'
test('逐笔项目兼容四类项目的订单号字段',()=>{
 assert.deepEqual(ledgerOrderNumbers({orderNo:'TP-261205-001'}),['TP-261205-001'])
 for(const prefix of ['IP','AP','HP'])assert.deepEqual(ledgerOrderNumbers({order_no:prefix+'-261205-001'}),[prefix+'-261205-001'])
})
test('合并账单列出实际订单、去重且不显示账单编号',()=>{
 assert.deepEqual(ledgerOrderNumbers({orderNo:'TB-DEMO',ledgerOrders:[{orderNo:'TP-1'},{orderNo:' TP-1 '},{order_no:'TP-2'},{orderNo:''}]}),['TP-1','TP-2'])
 assert.deepEqual(ledgerOrderNumbers({items:[{order_no:'HP-2'},{order_no:'HP-1'},{order_no:'HP-2'}]}),['HP-2','HP-1'])
 assert.deepEqual(ledgerOrderNumbers({}),[])
})
