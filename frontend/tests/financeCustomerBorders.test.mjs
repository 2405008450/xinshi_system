import test from 'node:test'
import assert from 'node:assert/strict'
import {financeCustomerCellBorder} from '../src/utils/financeCustomerBorders.js'

test('客户内部虚线、客户边界实线；同名异ID和空客户不合并',()=>{
  const rows=[{customerId:'a',customerName:'同名'},{customerId:'a'},{customerId:'b',customerName:'同名'},{customerId:null},{customerId:null}]
  assert.match(financeCustomerCellBorder(rows,0).backgroundImage,/repeating-linear-gradient/)
  for(const index of [1,2,3,4])assert.match(financeCustomerCellBorder(rows,index).borderBottom,/solid/)
  assert.match(financeCustomerCellBorder(rows,0,2).borderBottom,/solid/)
  assert.match(financeCustomerCellBorder(rows.slice(1),0).borderBottom,/solid/)
})

test('财务流程父子订单按当前可见行分隔，支持蛇形与驼峰客户ID',()=>{
  const rows=[{id:'parent',client_id:'a'},{id:'child',clientId:'a'},{id:'next',client_id:'b'}]
  assert.match(financeCustomerCellBorder(rows,0).backgroundImage,/repeating-linear-gradient/)
  assert.match(financeCustomerCellBorder(rows,1).borderBottom,/solid/)
  assert.match(financeCustomerCellBorder([rows[0],rows[2]],0).borderBottom,/solid/)
})
