import {test} from 'node:test'
import assert from 'node:assert/strict'
import {setImmediate as tick} from 'node:timers/promises'
import {createFinanceTableEditing} from '../src/composables/financeTableQueue.js'

function setup(t,count=1,parentChargeChoice){
  t.mock.timers.enable({apis:['setTimeout']})
  const rows=Array.from({length:count},(_,id)=>({id,rootId:id,explanation:'',customerExplanation:'',prices:[]}))
  const calls={reads:0,writes:[],refresh:0,active:0,max:0}
  const editor=createFinanceTableEditing(()=>{},{
    debounce:true,parentChargeChoice,afterBatch:()=>calls.refresh++,
    getLocalizedErrorMessage:e=>e.message,
    async getCustomerFinanceProject(id){
      calls.reads++
      return {item:rows[id],version:'v1'}
    },
    async saveCustomerFinanceTable(id,patch){
      calls.writes.push(patch)
      calls.max=Math.max(calls.max,++calls.active)
      try{
        await calls.wait
        if(calls.snapshot)throw Object.assign(Error('timeout'),{financeSnapshot:calls.snapshot})
        if(calls.fail===id)throw Error('conflict')
        const row=rows[id]
        for(const [key,name] of Object.entries({explanation:'explanation',customer_explanation:'customerExplanation',prices:'prices',pricing_mode:'pricingMode'})){
          if(key in patch)row[name]=patch[key]
        }
        return {item:row}
      }finally{calls.active--}
    },
  })
  editor.syncRows(rows)
  const state=id=>editor.stateFor(rows[id])
  function edit(id,value,key='explanation'){
    state(id).draft[key]=value
    editor.commit(rows[id],key)
  }
  const advance=async ms=>{t.mock.timers.tick(ms);await tick()}
  return {editor,calls,edit,advance,state,rows}
}

test('母单金额选择随保存队列提交，取消时不写入，备注不触发确认',async t=>{
  const choices=[]
  const {edit,advance,calls}=setup(t,3,async (root,id)=>{
    choices.push(id)
    return id===0?['parent']:null
  })
  edit(0,'fixed','pricingMode')
  edit(1,'fixed','pricingMode')
  edit(2,'note')
  await advance(3000)
  assert.deepEqual(choices,[0,1])
  assert.deepEqual(calls.writes.map(p=>p.order_id),[0,2])
  assert.deepEqual(calls.writes[0].reset_parent_amounts,['parent'])
})

test('table debounce merges fields, restarts on input and refreshes once for 50 orders',async t=>{
  const {edit,advance,calls,editor}=setup(t,50)
  for(let i=0;i<50;i++){
    edit(i,'first')
    edit(i,'last')
    edit(i,'external','customerExplanation')
    await advance(100)
  }
  await advance(2500)
  editor.activity()
  await advance(2999)
  assert.equal(calls.reads,0)
  assert.equal(editor.status.value.pending,50)
  await advance(1)
  assert.equal(calls.reads,50)
  assert.equal(calls.writes.length,50)
  assert.equal(calls.refresh,1)
  assert.equal(calls.max,1)
  assert.ok(calls.writes.every(p=>p.explanation==='last'&&p.customer_explanation==='external'))
  assert.equal(editor.hasChanges(),false)
})

test('max wait triggers after 30 seconds of uninterrupted commits',async t=>{
  const {edit,advance,calls}=setup(t)
  for(let i=0;i<30;i++){edit(0,String(i));await advance(1000)}
  assert.deepEqual(calls.writes.map(p=>p.explanation),['29'])
})

test('the latest single direction fills a blank price, but cannot silently replace an edited direction',async t=>{
  const {rows,editor,edit,calls,state}=setup(t,2)
  rows[0].languagePair='zh-en'
  rows[1].languagePair='zh-en'
  const price=languagePair=>[{languagePair,amount:0.09,currency:'CNY',unitSize:1,metric:'customer_auto'}]
  edit(0,price(''),'prices')
  edit(1,price('zh-en'),'prices')
  rows[1].languagePair='zh-fr'
  assert.equal(await editor.flush(),false)
  assert.equal(calls.writes.length,1)
  assert.equal(calls.writes[0].prices[0].language_pair,'zh-en')
  assert.match(state(1).error,/翻译方向/)
  assert.equal(state(1).draft.prices[0].languagePair,'zh-en')
})

test('timeout recovery requires every edited field to match, without reposting',async t=>{
  const {editor,edit,calls,state}=setup(t)
  edit(0,'saved')
  edit(0,'external','customerExplanation')
  calls.snapshot={item:{id:0,explanation:'saved',customerExplanation:'other'}}
  assert.equal(await editor.flush(),false)
  assert.equal(state(0).draft.customerExplanation,'external')
  assert.equal(calls.writes.length,1)
})

test('a verified server snapshot clears the pending change after lost acknowledgement',async t=>{
  const {editor,edit,calls}=setup(t)
  edit(0,'saved')
  calls.snapshot={item:{id:0,explanation:'saved'}}
  assert.equal(await editor.flush(),true)
  assert.equal(editor.hasChanges(),false)
  assert.equal(calls.writes.length,1)
})

test('revert, discard and teardown cancel timers',async t=>{
  const {edit,advance,calls,editor}=setup(t)
  edit(0,'x');edit(0,'');await advance(3100)
  edit(0,'y');editor.discard();await advance(3100)
  edit(0,'z');editor.dispose();await advance(31000)
  assert.equal(calls.reads,0)
})

test('flush during write preserves a newer edit, including a return to original value',async t=>{
  const {edit,advance,calls,editor,state}=setup(t)
  let release
  calls.wait=new Promise(resolve=>{release=resolve})
  edit(0,'x')
  await advance(3000)
  edit(0,'')
  const done=editor.flush()
  release()
  assert.equal(await done,true)
  assert.equal(state(0).draft.explanation,'')
  assert.deepEqual(calls.writes.map(p=>p.explanation),['x',''])
  await advance(30000)
  assert.equal(calls.reads,2)
})

test('failed row keeps its draft while other rows save, retry only sends unsaved changes',async t=>{
  const {edit,calls,editor,state}=setup(t,2)
  calls.fail=0
  edit(0,'x');edit(1,'y')
  assert.equal(await editor.flush(),false)
  assert.equal(state(0).draft.explanation,'x')
  assert.equal(editor.status.value.failed,1)
  calls.fail=null
  assert.equal(await editor.flush(),true)
  assert.deepEqual(calls.writes.map(p=>p.order_id),[0,1,0])
})

test('skip stale snapshot during active edit and reject external conflicts',async t=>{
  const {edit,calls,editor,state,rows,advance}=setup(t)
  edit(0,'first')
  state(0).draft.explanation='still typing'
  await advance(3000)
  assert.equal(calls.reads,0)
  rows[0].explanation='other window'
  assert.equal(await editor.flush(),false)
  assert.equal(calls.writes.length,0)
  assert.equal(state(0).draft.explanation,'still typing')
})

test('aggregate mode goes in its own request before other fields',async t=>{
  const {edit,calls,editor}=setup(t)
  edit(0,'note')
  edit(0,'aggregate','pricingMode')
  assert.equal(await editor.flush(),true)
  assert.deepEqual(calls.writes,[
    {order_id:0,version:'v1',pricing_mode:'aggregate'},
    {order_id:0,version:'v1',explanation:'note'},
  ])
})

test('a corrected unit price replaces the intermediate amount before the deadline',async t=>{
  const {edit,calls,advance}=setup(t)
  const price=amount=>[{languagePair:'zh-en',metric:'customer_auto',currency:'CNY',unitSize:1,amount,taxPrices:{unitPriceInclTax:amount}}]
  edit(0,price(9),'prices')
  await advance(1900)
  edit(0,price(0.09),'prices')
  await advance(2999)
  assert.equal(calls.reads,0)
  await advance(1)
  assert.deepEqual(calls.writes.map(p=>p.prices[0].amount),[0.09])
})

test('已刷新的订单也不能把金额保存到旧语种方向',async t=>{
  const {rows,editor,edit,calls,state}=setup(t,1)
  rows[0].languagePair='英语→简中'
  edit(0,[{languagePair:'简中→英语',amount:0.08,metric:'customer_auto',currency:'CNY',unitSize:1}],'prices')
  assert.equal(await editor.flush(),false)
  assert.equal(calls.writes.length,0)
  assert.match(state(0).error,/英语→简中/)
  edit(0,[{languagePair:'英语→简中',amount:0.07,metric:'customer_auto',currency:'CNY',unitSize:1}],'prices')
  assert.equal(await editor.flush(),true)
  assert.equal(calls.writes[0].prices[0].language_pair,'英语→简中')
})

test('唯一方向无报价时可直接编辑且首次失焦不产生空白保存',async t=>{
  const {rows,editor,calls,state}=setup(t,1)
  rows[0]={...rows[0],pricingMode:'metric',languagePair:'英语→简中'}
  editor.syncRows(rows)
  assert.equal(state(0).draft.prices[0].languagePair,'英语→简中')
  assert.equal(state(0).draft.prices[0].amount,null)
  editor.commit(rows[0],'prices')
  assert.equal(await editor.flush(),true)
  assert.equal(calls.writes.length,0)
})
