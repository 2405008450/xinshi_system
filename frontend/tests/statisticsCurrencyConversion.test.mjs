import test from 'node:test'
import assert from 'node:assert/strict'
import {convertedStatisticsMoney} from '../src/utils/statisticsCurrencyConversion.js'
test('全部货币默认折合人民币，切换货币后统一折算总额及单均',()=>{
 const row={converted_excl_tax:{total_amount:'140',average_amount:'70',missing_currencies:[]}}
 const rates={CNY:{rate:'1'},USD:{rate:'7'}}
 assert.equal(convertedStatisticsMoney(row,'excl_tax','ALL',rates).total_amount,140)
 assert.equal(convertedStatisticsMoney(row,'excl_tax','USD',rates).total_amount,20)
 assert.equal(convertedStatisticsMoney(row,'excl_tax','USD',rates).average_amount,10)
 assert.equal(convertedStatisticsMoney(row,'incl_tax','ALL',rates).total_amount,null)
})
test('缺少货币汇率明确提示，不静默丢掉金额或当作0',()=>{
 const row={converted_excl_tax:{total_amount:null,average_amount:null,missing_currencies:['XYZ']}}
 assert.deepEqual(convertedStatisticsMoney(row,'excl_tax','ALL',{CNY:{rate:'1'}}).missing,['XYZ'])
 assert.deepEqual(convertedStatisticsMoney({},'excl_tax','ZZZ',{}).missing,['ZZZ'])
})
