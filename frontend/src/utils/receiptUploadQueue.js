import {createUuid} from './uuid.js'

export function newUploadQueue() {
  return {pending:[], names:new Set(), current:'', done:0, failed:[], skipped:[], samples:[],
    initial:0, elapsed:0, running:true, paused:false, stopped:false, deleting:false,
    waiting:false, reading:false, controlling:false, removed:[], message:''}
}

export function enqueueScreenshots(queue, files) {
  for (const file of files) {
    const name = file.name || '粘贴截图-'+createUuid()+'.png'
    if (queue.names.has(name)) {
      queue.skipped.push(name+'（文件名重复）')
    } else if (!['image/png','image/jpeg','image/webp','image/gif'].includes(file.type) ||
               !file.size || file.size>10*1024*1024) {
      queue.skipped.push(name+'（仅支持 10 MB 以内的 PNG、JPEG、WebP 或 GIF 图片）')
    } else {
      queue.names.add(name)
      queue.pending.push({file,name})
    }
  }
}

export function applyUploadHistory(queue, info) {
  queue.samples=info.samples.slice(0,10)
  queue.initial=info.initial_seconds
  const saved=new Set(info.names)
  queue.pending=queue.pending.filter(({name})=>{
    if (!saved.has(name)) return true
    queue.skipped.push(name+'（该账户已有同名截图）')
    return false
  })
  for (const name of saved) queue.names.add(name)
}

export function queueTiming(queue) {
  const {samples,initial,pending,current,elapsed}=queue
  const mean=samples.length?samples.reduce((sum,n)=>sum+n,0)/samples.length:initial
  const remaining=current?Math.max(0,mean-elapsed):0
  const waiting=mean*pending.length
  return {mean,remaining,waiting,total:waiting+remaining}
}

export function durationText(seconds) {
  const n=Math.ceil(seconds)
  return n<60?n+' 秒':Math.floor(n/60)+' 分'+(n%60?' '+n%60+' 秒':'')
}


export function releaseUpload(queue, action) {
  queue.stopped = action === 'stop'
  queue.deleting = action === 'delete'
  queue.paused = false
  queue.wake?.()
}

export async function waitForUpload(queue) {
  if (!queue.paused) return
  queue.waiting = true
  try {
    await new Promise(resolve => { queue.wake = resolve })
  } finally {
    queue.waiting = false
    queue.wake = null
  }
}

export function dropPending(queue, name) {
  const index = queue.pending.findIndex(item => item.name === name)
  if (index < 0) return
  queue.pending.splice(index,1)
  queue.removed.push(name)
  queue.names.delete(name)
  if(!queue.current&&!queue.pending.length&&queue.paused)releaseUpload(queue,'resume')
}

// 只有服务端确认旧版本作废后才能重读。若原请求已完成，保留其结果。
export async function readQueuedImage(queue, read, remove) {
  while (true) {
    await waitForUpload(queue)
    if (queue.stopped) return
    if (queue.deleting) {
      await remove()
      queue.removed.push(queue.current)
      queue.names.delete(queue.current)
      return
    }
    queue.reading = true
    queue.interrupted = false
    try {
      return await read()
    } catch (error) {
      await queue.interrupting
      if (!queue.interrupted) throw error
    } finally {
      queue.reading = false
    }
  }
}
