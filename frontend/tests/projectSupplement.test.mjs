import test from 'node:test'
import assert from 'node:assert/strict'
import {withNewCustomerSupplement} from '../src/utils/projectSupplement.js'
test('咨询建项保留原说明并只增加一次新客户',()=>{
  assert.equal(withNewCustomerSupplement('原说明'),'新客户\n原说明')
  assert.equal(withNewCustomerSupplement(withNewCustomerSupplement('原说明')),'新客户\n原说明')
  assert.equal(withNewCustomerSupplement(''),'新客户')
})
