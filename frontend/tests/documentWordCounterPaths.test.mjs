import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { compileScript, parse } from '@vue/compiler-sfc'
import { createRenderer, nextTick, reactive } from 'vue'

// 编译真实组件并使用 documentWordCounts.js，只替换 HTTP 接口，不访问共享盘。
const root = new URL('../src/', import.meta.url)
const hooks = registerHooks({
  resolve(id, context, next) {
    if (id === '@/api' || (id === './index' && context.parentURL?.endsWith('/api/documentWordCounts.js'))) {
      return {url:'mock:counter-http',shortCircuit:true}
    }
    if (id.startsWith('@/')) id = new URL(id.slice(2) + '.js', root).href
    return next(id, context)
  },
  load(url, context, next) {
    if (!url.endsWith('.vue') && url !== 'mock:counter-http') return next(url, context)
    let source = 'export default {}'
    if (url.endsWith('/DocumentWordCounter.vue')) {
      const {descriptor,errors} = parse(readFileSync(new URL(url),'utf8'))
      assert.deepEqual(errors,[])
      source = compileScript(descriptor, {id:'counter-path-test'}).content
    }
    return {shortCircuit:true, format:'module', source}
  },
})
const {default:Counter} = await import('../src/components/common/DocumentWordCounter.vue')
const {default:api} = await import('mock:counter-http')
hooks.deregister()
const renderer = createRenderer({createComment:()=>({}),insert(){},remove(){},parentNode(){},nextSibling(){}})
const folder = '\\\\demo.invalid\\share\\材料'
const original = folder + '\\成绩单.pdf'
function mount(t, sourcePath, names, canSyncSourcePath=true) {
  const props = reactive({sourcePath,canSyncSourcePath,certificate:true,currentMatrix:{}})
  const events = [], requests = []
  let counter, selection
  api.post = async (url,data) => {
    requests.push([url,data])
    if(url.endsWith('/discover')) return {files:names.map(relative_path=>({relative_path,size:50}))}
    selection = url.endsWith('/upload') ? data.getAll('files').map(f=>f.name) : data.relative_paths
    return {job_id:'counter'}
  }
  api.get = async () => ({
    status:'completed', failed_files:0, counted_files:selection.length, completed:selection.length,
    files:selection.map((name,file_index)=>({name,file_index,status:'counted',words:30,pages:2,
      certificate:{category:'成绩单',documents:2}})),
  })
  const app = renderer.createApp({setup(){
    counter = Counter.setup(props, {expose(){}, emit(event,value){
      events.push([event,value])
      if(event==='update:sourcePath')props.sourcePath=value
    }})
    return ()=>null
  }})
  app.mount({})
  t.after(()=>app.unmount())
  return {counter, props, events, requests, emitted:()=>events.map(([event])=>event)}
}

test('默认原文共享文件可直接统计和重提，均能识别证件、覆盖我司工作量', async t => {
  const {counter,events,requests,emitted} = mount(t,original,['成绩单.pdf'])
  assert.equal(counter.path.value,original)
  assert.equal(counter.source.value,'unc')
  assert.ok(counter.canStart.value)
  for (const refresh of [false,true]) {
    await counter.start(refresh)
    assert.deepEqual(requests.at(-2)[1],{path:original,recursive:true})
    assert.equal(requests.at(-1)[1].certificate,true)
    assert.equal(events.at(-1)[1].category,'成绩单')
    counter.requestApply('replace')
    assert.deepEqual(emitted().slice(-2),['certificate','apply'])
    assert.deepEqual(events.at(-1)[1].values,{words:30,documents:2,pages:2})
  }
  assert.ok(!emitted().includes('update:sourcePath'))
})

test('工作量预览与回填保留核实原因，单文件核实后同步清除提示，多文件仍按各自结果展示', async t => {
  const names = ['成绩单.pdf']
  const {counter,props,events} = mount(t,original,names)
  const reasons = ['成绩单共 2 页，超过 1 页']
  api.get = async () => ({
    status:'completed', counted_files:1,
    files:[{name:names[0],status:'counted',pages:2,words:30,
      certificate:{category:'成绩单',review:true,reviewReasons:reasons,documents:2}}],
  })
  await counter.start()
  const [event,certificate] = events.at(-1)
  assert.equal(event,'certificate')
  assert.deepEqual(certificate.review_reasons,reasons)
  const file = counter.result.value.files[0]
  assert.deepEqual(counter.previewCertificate(file).review_reasons,reasons)
  props.currentCertificate = {...certificate, review:false,review_confirmed:true}
  assert.equal(counter.previewCertificate(file).review,false)
  const scan = {status:'needs_ocr',certificate:{category:'成绩单',review:false}}
  counter.result.value.files.push(scan)
  assert.deepEqual(counter.previewCertificate(file).review_reasons,reasons)
  assert.match(counter.previewCertificate(scan).review_reasons[0],/OCR/)
})

test('目录统计按全部文件合计，另选单个文件经确认后重提只读新文件', async t => {
  const names = ['子目录/成绩单.pdf','其他.pdf']
  const {counter,props,events,emitted,requests} = mount(t,folder,names)
  await counter.start()
  counter.requestApply('replace')
  assert.deepEqual(emitted(),['apply'])
  assert.deepEqual(events[0][1].values,{words:60,documents:4,pages:4})
  await counter.discover()
  counter.selected.value = [counter.available.value[0]]
  await nextTick()
  await counter.start()
  counter.apply()
  assert.equal(counter.pendingAction.value,'metric')
  assert.deepEqual(emitted(),['apply'])
  await counter.resolveSource(true)
  const chosen = folder + '\\子目录\\成绩单.pdf'
  assert.equal(props.sourcePath,chosen)
  assert.equal(counter.path.value,chosen)
  assert.deepEqual(emitted().slice(-2),['certificate','apply'])
  names.splice(0,2,'成绩单.pdf')
  await counter.start(true)
  assert.equal(requests.at(-1)[1].path,chosen)
  assert.deepEqual(requests.at(-1)[1].relative_paths,names)
})

test('共享目录两份文件只勾选一份，开始统计和重提均仅提交该文件，回填使用其完整路径', async t => {
  for (const refresh of [false,true]) {
    const names = ['01 活动证明.jpg','子目录/02 荣誉证书.jpg']
    const {counter,requests,props,events} = mount(t,folder,names)
    await counter.discover()
    await counter.start(refresh)
    assert.equal(requests.length,1)
    counter.selected.value = [counter.available.value[1]]
    await nextTick()
    await counter.start(refresh)
    assert.equal(requests.length,2)
    assert.equal(requests[1][0],'/document-word-count/paths')
    assert.deepEqual(requests[1][1].relative_paths,[names[1]])
    assert.equal(!!requests[1][1].refresh,refresh)
    assert.equal(counter.result.value.files.length,1)
    assert.equal(counter.result.value.words,30)
    counter.requestApply(refresh ? 'replace' : 'metric')
    assert.equal(events.length,0)
    await counter.resolveSource(true)
    assert.equal(props.sourcePath,folder+'\\子目录\\02 荣誉证书.jpg')
    assert.equal(events.at(-1)[0],'apply')
  }
})

test('勾选单个共享文件后返回多份结果时禁止回填', async t => {
  const names = ['a.jpg','b.jpg']
  const {counter,events} = mount(t,folder,names)
  await counter.discover()
  counter.selected.value = [counter.available.value[0]]
  await nextTick()
  api.get = async () => ({status:'completed',total:2,files:names.map(name=>({name,status:'counted',words:30}))})
  for (const refresh of [false,true]) {
    await counter.start(refresh)
    assert.match(counter.error.value,/勾选文件不一致/)
    assert.equal(counter.result.value,null)
    assert.equal(counter.busy.value,false)
    assert.deepEqual(events,[])
  }
})

test('切换共享来源后取消无副作用，仅回填不改路径及原证件类型', async t => {
  const {counter,props,emitted} = mount(t,original,['其他.pdf'])
  counter.path.value=folder+'\\其他.pdf'
  await nextTick()
  await counter.start(true)
  counter.requestApply('replace')
  assert.equal(counter.pendingAction.value,'replace')
  counter.pendingAction.value=''
  assert.deepEqual(emitted(),[])
  counter.requestApply('replace')
  await counter.resolveSource(false)
  assert.deepEqual(emitted(),['apply'])
  assert.equal(props.sourcePath,original)
})

test('已有混合证件待保存时，另选文件后取消不会清除分组，仅在确认回填其他文件统计时清除', async t => {
  const {counter,props,emitted} = mount(t,original,['其他.pdf'])
  props.currentCertificate = {
    category:'成绩单', identity_split:{job_id:'previous',file_index:0,file_name:'成绩单.pdf',groups:[{category:'获奖证书',pages:[2]}]},
  }
  counter.path.value=folder+'\\其他.pdf'
  await nextTick()
  await counter.start(true)
  counter.requestApply('replace')
  counter.pendingAction.value=''
  assert.deepEqual(emitted(),[])
  counter.requestApply('replace')
  await counter.resolveSource(false)
  assert.deepEqual(emitted(),['clear-split','apply'])
})

test('浏览器手选文件核对绝对路径后回填，外部改路径清除旧预览', async t => {
  const {counter,props,emitted} = mount(t,'D:\\原稿\\其他.pdf')
  counter.files.value=[new File(['mock'],'成绩单.pdf')]
  await nextTick()
  await counter.start()
  counter.apply()
  counter.manualPath.value='C:\\fakepath\\成绩单.pdf'
  await counter.resolveSource(true)
  assert.deepEqual(emitted(),[])
  counter.manualPath.value='D:\\改稿\\成绩单.pdf'
  await counter.resolveSource(true)
  assert.equal(props.sourcePath,'D:\\改稿\\成绩单.pdf')
  assert.deepEqual(emitted(),['update:sourcePath','file-name','certificate','apply'])
  props.sourcePath=original
  await nextTick()
  assert.equal(counter.result.value,null)
  assert.equal(counter.path.value,original)
})

test('同名本机文件仍需核对目录，确认保留原路径后照常带入证件', async t => {
  const {counter,props,emitted} = mount(t,'D:\\原稿\\成绩单.pdf')
  counter.files.value=[new File(['mock'],'成绩单.pdf')]
  await nextTick()
  await counter.start()
  counter.apply()
  assert.equal(counter.pendingAction.value,'metric')
  assert.deepEqual(emitted(),[])
  await counter.resolveSource(false)
  assert.deepEqual(emitted(),['certificate','apply'])
  assert.equal(props.sourcePath,'D:\\原稿\\成绩单.pdf')
  counter.source.value='unc'
  await nextTick()
  counter.source.value='upload'
  await nextTick()
  assert.equal(counter.files.value.length,0)
  assert.ok(!counter.canStart.value)
})

test('没有路径写权限时阻止替换，保留仅回填统计的入口', async t => {
  const {counter,props,emitted} = mount(t,original,['其他.pdf'],false)
  counter.path.value=folder+'\\其他.pdf'
  await nextTick()
  await counter.start(true)
  counter.requestApply('replace')
  assert.ok(counter.syncBlocked.value)
  await counter.resolveSource(true)
  assert.deepEqual(emitted(),[])
  await counter.resolveSource(false)
  assert.deepEqual(emitted(),['apply'])
  assert.equal(props.sourcePath,original)
})
