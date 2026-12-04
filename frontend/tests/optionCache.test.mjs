import test from 'node:test'
import assert from 'node:assert/strict'
import {getCachedOptions,invalidateOptionCache} from '../src/utils/optionCache.js'

test('option loads are shared; canceling one subscriber does not cancel other windows',async()=>{
  invalidateOptionCache()
  let finish,calls=0
  const loader=()=>{calls++;return new Promise(resolve=>{finish=resolve})}
  const controller=new AbortController()
  const first=getCachedOptions('managers',loader,{signal:controller.signal})
  const second=getCachedOptions('managers',loader)
  await Promise.resolve()
  controller.abort()
  await assert.rejects(first,{code:'ERR_CANCELED'})
  finish({items:['one']})
  assert.deepEqual(await second,{items:['one']})
  assert.deepEqual(await getCachedOptions('managers',loader),{items:['one']})
  assert.equal(calls,1)
  invalidateOptionCache()
})
