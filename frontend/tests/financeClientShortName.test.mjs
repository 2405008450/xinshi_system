import test from 'node:test'
import assert from 'node:assert/strict'
import {financeClientShortName} from '../src/utils/financeClientShortName.js'
test('四类项目、客户跟进及结算汇总统一显示简称',()=>{
 for(const row of [{clientShortName:'简称',clientName:'全称'},{client_short_name:'简称',client_name:'全称'},{short_name:'简称',name:'全称'},{items:[{client_short_name:'简称'}],client_name:'全称'}])assert.equal(financeClientShortName(row),'简称')
 assert.equal(financeClientShortName({client_name:'只有全称'}),'—')
})
