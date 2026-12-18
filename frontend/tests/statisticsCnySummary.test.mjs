import {test} from 'node:test'
import assert from 'node:assert/strict'
import {summedCnyMoney} from '../src/utils/statisticsCurrencyConversion.js'

test('sum CNY and FX at registered precision, round after accumulation',()=>{
 assert.deepEqual(summedCnyMoney({CNY:'100',USD:'2',JPY:'100'},{USD:{rate:'7.12345678'},JPY:{rate:'.0416'}}),{amount:'118.41',missing:[]})
 assert.equal(summedCnyMoney({USD:'0.01',JPY:'0.01'},{USD:{rate:'0.4'},JPY:{rate:'0.4'}}).amount,'0.01')
 assert.equal(summedCnyMoney({USD:'-2'},{USD:{rate:'7.12345678'}}).amount,'-14.25')
})
test('CNY stays one, missing FX never produces partial total',()=>{
 assert.equal(summedCnyMoney({CNY:'100.01'},{}).amount,'100.01')
 assert.deepEqual(summedCnyMoney({CNY:'100',ABC:'1'},{}),{amount:null,missing:['ABC']})
})
test('折合汇总按客户位数一次舍入，不先舍入到分',()=>{
 assert.equal(summedCnyMoney({USD:'1'},{USD:{rate:'7.4999999'}},0).amount,'7')
 assert.equal(summedCnyMoney({USD:'1'},{USD:{rate:'7.12345678'}},6).amount,'7.123457')
 assert.equal(summedCnyMoney({CNY:'-0.0004'},{},3).amount,'0.000')
})
