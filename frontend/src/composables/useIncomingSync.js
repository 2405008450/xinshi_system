import {onMounted,onBeforeUnmount} from 'vue'
import {subscribe} from '@/utils/realtimeSocket'
import {createCoalescedRefresh} from '@/utils/coalescedRefresh'
import {createVisiblePolling} from '@/utils/visiblePolling'

export function useIncomingSync(refresh, visibleMs=30000){
  const queue=createCoalescedRefresh(refresh,{
    debounceMs:120,minIntervalMs:800,visible:()=>!document.hidden,
  })
  const update=()=>queue.schedule()
  const polling=createVisiblePolling({task:update,visibleMs,hiddenMs:null,minGapMs:1000})
  const cleanups=[]
  onMounted(()=>{
    cleanups.push(subscribe('incoming_assignments_changed',update),subscribe('connected',update))
    polling.start()
  })
  onBeforeUnmount(()=>{
    cleanups.forEach(stop=>stop())
    polling.stop()
    queue.stop()
  })
}
