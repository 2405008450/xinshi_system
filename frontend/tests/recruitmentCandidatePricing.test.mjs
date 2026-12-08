import test from 'node:test'
import assert from 'node:assert/strict'
import {candidateSalaryGroups} from '../src/utils/recruitmentSalaryPricing.js'
const people=[{id:'a',name:'甲',monthly_salary:'2000',annual_salary:'24000',currency:'CNY'},{id:'b',name:'乙',monthly_salary:'2000',annual_salary:null,currency:'CNY'},{id:'c',name:'丙',monthly_salary:'3000',annual_salary:'36000',currency:'USD'}]
test('按类型金额货币分组，同薪候选人合计人数，按人选择只计一次',()=>{
  const model={salary_pricing:true,salary_period:'monthly',salary_multiplier:.5,rates:[]}
  model.rates=candidateSalaryGroups(model,people)
  assert.equal(model.rates.length,2);assert.deepEqual(model.rates[0].salary_candidate_ids,['a','b']);assert.equal(model.rates[0].quantity,2)
  model.rates[0].salary_candidate_ids=['b'];model.rates.push({...model.rates[0],salary_candidate_ids:['a'],salary_period:'annual'})
  model.rates=candidateSalaryGroups(model,people)
  assert.equal(model.rates.length,3);assert.equal(model.rates.reduce((sum,row)=>sum+row.quantity,0),3)
  assert.equal(model.rates.find(row=>row.salary_candidate_ids.includes('a')).salary_basis,24000)
  const changed=people.map(person=>person.id==='a'?{...person,annual_salary:'30000'}:person)
  model.rates=candidateSalaryGroups(model,changed)
  assert.equal(model.rates.find(row=>row.salary_candidate_ids.includes('a')).salary_basis,30000)
})
test('缺失薪资不采用旧金额，零有效；无候选人时保留兼容记录',()=>{
  const model={salary_pricing:true,salary_basis:99999,salary_multiplier:1,rates:[]}
  let rows=candidateSalaryGroups(model,[{id:'a',monthly_salary:null,annual_salary:null,currency:'CNY'}])
  assert.equal(rows[0].salary_basis,undefined)
  rows=candidateSalaryGroups(model,[{id:'a',monthly_salary:'0',annual_salary:null,currency:'CNY'}])
  assert.equal(rows[0].salary_basis,0);assert.equal(candidateSalaryGroups(model,[]),model.rates)
})

test('未入职候选人排除，全部未入职时没有计费组',()=>{
  const model={salary_pricing:true,salary_multiplier:1,rates:[]}
  assert.deepEqual(candidateSalaryGroups(model,people.map(person=>({...person,onboarded:false}))),[])
  assert.equal(candidateSalaryGroups(model,people.map((person,index)=>({...person,onboarded:index===0})))[0].quantity,1)
})
