import test from 'node:test'
import assert from 'node:assert/strict'
import {statementPendingRows} from '../src/utils/statementPendingReasons.js'

test('缺少计价口径工作量、单价、固定金额及旧快照分别说明，保留原数据',()=>{
 const statement={rows:[
  {order_no:'TP-001',subtotal:null,quantity:null,unit_price:'0.25'},
  {order_no:'TP-002',subtotal:null,quantity:'100',unit_price:null},
  {order_no:'TP-003',subtotal:null,pricing_mode:'fixed'},
  {order_no:'TP-004',subtotal:null,quantity:'100',unit_price:'0.25'},
  {order_no:'TP-005',subtotal:null,basis:'订单汇总（部分待补）'},
 ]}
 const before=structuredClone(statement)
 const reasons=statementPendingRows(statement)
 assert.equal(reasons.length,5)
 assert.match(reasons[0].reason,/所选计价口径/)
 assert.match(reasons[1].reason,/单价未登记/)
 assert.match(reasons[2].reason,/固定金额/)
 assert.match(reasons[3].reason,/可能.*快照/)
 assert.match(reasons[4].reason,/核对子订单/)
 assert.deepEqual(statement,before)
})

test('合法零金额、母订单参考行和多方向汇总参考行不报待补',()=>{
 assert.deepEqual(statementPendingRows({rows:[
  {subtotal:0},{subtotal:'0.00'},
  {subtotal:null,counted_in_total:false},
  {subtotal:null,ordinary_parent_reference:true},
  {subtotal:null,direction_parent_summary:true},
 ]}),[])
 assert.deepEqual(statementPendingRows(),[])
})

test('空字符串金额仍提示；零数量和零单价不会误报缺失',()=>{
 const [row]=statementPendingRows({rows:[{order_no:'TP-ZERO',subtotal:'',unit_price:0,quantity:0}]})
 assert.equal(row.orderNo,'TP-ZERO')
 assert.doesNotMatch(row.reason,/单价未登记|工作量未登记/)
})
