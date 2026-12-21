import test from 'node:test'
import assert from 'node:assert/strict'
import {newUploadQueue,enqueueScreenshots,applyUploadHistory,queueTiming,dropPending,readQueuedImage,releaseUpload} from '../src/utils/receiptUploadQueue.js'

const files=(...names)=>names.map(name=>({name,type:'image/png',size:1024}))

test('多选和后续追加共用队列，历史、当前、排队文件名逐字去重',()=>{
  const q=newUploadQueue()
  enqueueScreenshots(q,files('a.png','b.png','a.png','旧图.png'))
  applyUploadHistory(q,{names:['旧图.png'],samples:[5],initial_seconds:14})
  q.current=q.pending.shift().name
  enqueueScreenshots(q,files('a.png','b.png','A.png','a.jpg','旧图.png'))
  assert.deepEqual(q.pending.map(t=>t.name),['b.png','A.png','a.jpg'])
  assert.equal(q.skipped.length,5)
  assert.deepEqual(queueTiming(q),{mean:5,remaining:5,waiting:15,total:20})
})

test('只取最近十张，排队时间按张数累加，当前超时不抵扣后续时间',()=>{
  const q=newUploadQueue()
  applyUploadHistory(q,{names:[],samples:[1,2,3,4,5,6,7,8,9,10,1000],initial_seconds:14})
  enqueueScreenshots(q,files('1.png','2.png','3.png'))
  q.current=q.pending.shift().name
  q.elapsed=2
  assert.deepEqual(queueTiming(q),{mean:5.5,remaining:3.5,waiting:11,total:14.5})
  q.elapsed=10
  assert.equal(queueTiming(q).total,11)
})

test('无历史先用初始估时，拒绝无效文件不影响后续截图',()=>{
  const q=newUploadQueue()
  applyUploadHistory(q,{names:[],samples:[],initial_seconds:14})
  enqueueScreenshots(q,[{name:'test.pdf',type:'application/pdf'},...files('1.png','2.png')])
  assert.equal(q.skipped.length,1)
  assert.equal(queueTiming(q).total,28)
})


test('排队截图可单独移除并重新添加',()=>{
  const q=newUploadQueue()
  enqueueScreenshots(q,files('一.png','二.png'))
  dropPending(q,'一.png')
  enqueueScreenshots(q,files('一.png'))
  assert.deepEqual(q.pending.map(i=>i.name),['二.png','一.png'])
})

test('中止已确认才允许暂停后从头重读',async()=>{
  const q=newUploadQueue()
  let count=0
  const work=readQueuedImage(q,async()=>{
    if(++count===1){
      q.paused=true
      q.interrupting=Promise.resolve().then(()=>{q.interrupted=true})
      throw new Error('旧版本失效')
    }
    return '新的结果'
  })
  await new Promise(resolve=>setImmediate(resolve))
  assert.ok(q.waiting)
  assert.equal(count,1)
  releaseUpload(q,'resume')
  assert.equal(await work,'新的结果')
  assert.equal(count,2)
  await assert.rejects(readQueuedImage(q,async()=>{throw new Error('实际故障')}),/实际故障/)
})

test('停止保留草稿，删除只处理当前一张，均不启动识别',async()=>{
  for(const action of ['stop','delete']){
    const q=newUploadQueue()
    q.current='一.png'
    q.paused=true
    let removed=false
    const work=readQueuedImage(q,()=>assert.fail(),async()=>{removed=true})
    releaseUpload(q,action)
    await work
    assert.equal(removed,action==='delete')
    assert.equal(q.stopped,action==='stop')
  }
})
