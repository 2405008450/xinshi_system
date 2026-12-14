import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {effectScope,ref,watch} from 'vue'
import {normalizeMineStatuses} from '../src/utils/chatMineStatuses.js'
import {normalizeFolderDays} from '../src/utils/chatFolderPreferences.js'

function harness(storage){
 const source=readFileSync(new URL('../src/composables/useChatFolderPreferences.js',import.meta.url),'utf8')
 return runInNewContext(source.replace(/^import .*\r?\n/gm,'').replace('export function','function')+'\n;useChatFolderPreferences',{
  effectScope,ref,watch,normalizeFolderDays,normalizeMineStatuses,localStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)},
 })
}
test('统一设置与目录共享状态，保留原有顺序、高度和展开状态，重开仍保留',()=>{
 const key='xinshi.chatFolderLayout.alice',storage=new Map([['user_id','alice'],[key,JSON.stringify({order:['a'],height:320,expanded:['a'],hiddenRootIds:['b'],dateFolderDays:{a:7}})]])
 const use=harness(storage),owner=effectScope(),tree=owner.run(()=>use())
 owner.stop() // 从消息切换到设置，原目录组件已卸载。
 const settings=use()
 assert.equal(tree.hiddenRootIds,settings.hiddenRootIds)
 assert.equal(settings.syncHiddenGroups.value,true)
 settings.syncHiddenGroups.value=false
 settings.mineStatuses.value.annotation=['trial_passed']
 settings.hiddenRootIds.value=[]
 settings.dateFolderDays.value={a:30}
 const saved=JSON.parse(storage.get(key))
 assert.deepEqual(saved,{order:['a'],height:320,expanded:['a'],hiddenRootIds:[],dateFolderDays:{a:30},syncHiddenGroups:false,mineStatuses:normalizeMineStatuses({annotation:['trial_passed']})})
 assert.equal(tree.dateFolderDays.value.a,30)
 assert.equal(harness(storage)().dateFolderDays.value.a,30)
 assert.deepEqual(harness(storage)().mineStatuses.value.annotation,['trial_passed'])
 assert.equal(harness(storage)().syncHiddenGroups.value,false)
 storage.set('user_id','bob')
 assert.equal(use().syncHiddenGroups.value,true)
 assert.deepEqual(use().mineStatuses.value.annotation,[])
 assert.equal(use().dateFolderDays.value.a,undefined)
 assert.equal(tree.dateFolderDays.value.a,30)
})
