import {onMounted,onBeforeUnmount,watch} from 'vue'
import {subscribe} from '@/utils/realtimeSocket'
import {createCoalescedRefresh} from '@/utils/coalescedRefresh'
import {createVisiblePolling} from '@/utils/visiblePolling'

export function useIncomingSync(refresh, active=()=>true, visibleMs=30000){
  const queue=createCoalescedRefresh(refresh,{
    debounceMs:120,minIntervalMs:800,visible:()=>active()&&!document.hidden,
  })
  const update=()=>queue.schedule()
  const polling=createVisiblePolling({task:update,visibleMs,hiddenMs:null,minGapMs:1000})
  function start(){
    polling.start()
    void queue.schedule({immediate:true})
  }
  const cleanups=[]
  onMounted(()=>{
    cleanups.push(subscribe('incoming_assignments_changed',update),subscribe('connected',update))
    if(active())start()
  })
  watch(active,enabled=>{
    if(enabled)start()
    else polling.stop()
  })
  onBeforeUnmount(()=>{
    cleanups.forEach(stop=>stop())
    polling.stop()
    queue.stop()
  })
  return ()=>queue.schedule({immediate:true})
}
