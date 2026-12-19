import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import { createRenderer, reactive } from 'vue'

const source = new URL('../src/', import.meta.url)
const hooks = registerHooks({
  resolve(name, context, next) {
    if (name === '@/api') return { url: 'mock:contracts-api', shortCircuit: true }
    if (name === '@/utils/filePreview') return { url: 'mock:contracts-preview', shortCircuit: true }
    if (name.startsWith('@/')) name = new URL(name.slice(2) + '.js', source).href
    return next(name, context)
  },
  load(url, context, next) {
    if (url === 'mock:contracts-api') return { format: 'module', shortCircuit: true, source: 'export default {}' }
    if (url === 'mock:contracts-preview') return { format: 'module', shortCircuit: true,
      source: 'export const seen=[], openFilePreview=(...args)=>seen.push(["view",...args]), downloadBlob=(...args)=>seen.push(["save",...args])' }
    if (!url.endsWith('/ContractFiles.vue')) return next(url, context)
    const { descriptor, errors } = parse(readFileSync(new URL(url), 'utf8'))
    assert.deepEqual(errors, [])
    const id = 'contracts-test'
    assert.deepEqual(compileTemplate({ source: descriptor.template.content, id, filename: url }).errors, [])
    return { format: 'module', shortCircuit: true, source: compileScript(descriptor, { id }).content }
  },
})
const { default: ContractFiles } = await import('../src/components/common/ContractFiles.vue')
const { default: api } = await import('mock:contracts-api')
const { seen } = await import('mock:contracts-preview')
hooks.deregister()

const renderer = createRenderer({ createComment: () => ({}), insert() {}, remove() {}, parentNode() {}, nextSibling() {} })
const choose = (...names) => ({ target: { files: names.map(name => new File(['content'], name)) } })
function mount(t) {
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: () => 'account' } })
  t.after(() => { delete globalThis.localStorage })
  const props = reactive({ modelValue: [] })
  const changes = []
  let files
  const app = renderer.createApp({ setup() {
    files = ContractFiles.setup(props, { expose() {}, emit(name, value) {
      if (name === 'update:modelValue') props.modelValue = value
      if (name === 'uploading-change') changes.push(value)
    } })
    return () => null
  } })
  app.mount({})
  return { files, props, changes, app }
}

test('合同文件支持多选、追加、按原名查看下载及移除，单个文件失败时保留其他上传结果', async t => {
  const { files, props, changes, app } = mount(t)
  t.after(() => app.unmount())
  let i = 0
  api.post = async (url, data) => {
    assert.equal(url, '/editor-screenshots/contract-file')
    const name = data.get('file').name
    return { reference: 'screenshot://00000000-1111-2222-3333-00000000000' + ++i + '#' + 'a'.repeat(64) + '&name=' + encodeURIComponent(name) }
  }
  await files.upload(choose('甲.pdf', '失败.exe', '合同#1&2.png'))
  assert.match(files.error.value, /失败.exe/)
  await files.upload(choose('补充.docx'))
  assert.deepEqual(changes, [true, false, true, false])
  assert.deepEqual(files.items.value.map(item => item.name), ['甲.pdf', '合同#1&2.png', '补充.docx'])
  const item = files.items.value[1]
  const original = new Blob(['scan'], { type: 'image/png' })
  api.get = async (url, options) => {
    assert.equal(url, '/editor-screenshots/' + item.id)
    assert.deepEqual(options.screenshotIds, [item.id])
    return original
  }
  await files.open(item, true)
  await files.open(item, false)
  assert.deepEqual(seen, [['view', original, item.name], ['save', original, item.name]])
  files.remove(1)
  assert.deepEqual(files.items.value.map(item => item.name), ['甲.pdf', '补充.docx'])
  props.readonly = true
  await files.upload(choose('只读.docx'))
  assert.equal(props.modelValue.length, 2)
})

test('切换客户销毁原控件时，不把迟到的上传结果写入新客户', async t => {
  const { files, props, changes, app } = mount(t)
  let resolve
  api.post = () => new Promise(done => { resolve = done })
  const running = files.upload(choose('旧合同.pdf'))
  app.unmount()
  resolve({ reference: 'screenshot://00000000-1111-2222-3333-000000000000' })
  await running
  assert.deepEqual(props.modelValue, [])
  assert.deepEqual(changes, [true, false])
})
