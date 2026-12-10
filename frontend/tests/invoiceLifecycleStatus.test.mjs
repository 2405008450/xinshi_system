import assert from 'node:assert/strict'
import test from 'node:test'
import {invoiceStatusOptions,invoiceStatusLabel,invoiceStatusBase,invoiceWriteOptions} from '../src/utils/documentRequirements.js'

test('reissue counters display independently of filter categories',()=>{
 assert.equal(invoiceStatusLabel('voided'),'已作废')
 assert.equal(invoiceStatusLabel('red_credited'),'已红冲')
 assert.equal(invoiceStatusLabel('reissued_void'),'作废后再开')
 assert.equal(invoiceStatusLabel('reissued_red:2'),'红冲后再开（2）')
 assert.equal(invoiceStatusLabel('reissued_void:12'),'作废后再开（12）')
 assert.equal(invoiceStatusBase('reissued_void:12'),'reissued_void')
 assert(invoiceStatusOptions.some(item=>item.value==='reissued_red'))
 assert(!invoiceStatusOptions.some(item=>item.value.includes(':')))
})

test('special process states cannot be directly selected in ordinary invoice forms',()=>{
 const choices=invoiceWriteOptions('reissued_red:3')
 assert.deepEqual(choices.filter(item=>!item.disabled).map(item=>item.value),['unissued','partial','issued'])
 assert.equal(choices.find(item=>item.value==='reissued_red:3').label,'红冲后再开（3）')
 assert(choices.find(item=>item.value==='reissued_red:3').disabled)
})
