import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {translationSubOrderPreview} from '../src/utils/translationSubOrderPreview.js'

const order = (suffix, extra={}) => ({id:suffix, subOrderNo:`TP-261119-011.${suffix}`, subProjectName:'文件.xlsx', ...extra})
const flatten = nodes => nodes.flatMap(row => [row, ...flatten(row.previewChildren)])
test('同名文件订单和方向子订单保留独立记录并按层级展示', () => {
  const rows=[order('002.001'), order('001.001'), order('002'), order('001')]
  const tree=translationSubOrderPreview(rows)
  assert.deepEqual(flatten(tree).map(row=>row.id),['001','001.001','002','002.001'])
  assert.equal(tree[0].previewKind,'文件订单')
  assert.equal(tree[0].previewChildren[0].previewKind,'方向子订单')
  assert.equal(tree[0].previewChildren[0].previewLevel,2)
  assert.equal(rows[0].previewChildren,undefined)
})
test('限制预览条数时父级优先，排序不会把子订单移到其他父级下面', () => {
  const tree=translationSubOrderPreview([order('001'),order('001.001'),order('002'),order('002.001')],{
    limit:3,compare:(a,b)=>b.subOrderNo.localeCompare(a.subOrderNo),
  })
  assert.deepEqual(flatten(tree).map(row=>row.id),['002','002.001','001'])
})
test('文件夹与其文件区分显示，筛选后的孤立子订单仍能查看', () => {
  const tree=translationSubOrderPreview([order('001',{folderInfo:{files:[]}}),order('001.001'),order('003.001')])
  assert.equal(tree[0].previewKind,'文件夹')
  assert.equal(tree[0].previewChildren[0].previewKind,'文件订单')
  assert.equal(tree[1].previewLevel,2)
  const filtered = translationSubOrderPreview([order('001.001')], {allRows:[order('001'), order('001.001')]})
  assert.equal(filtered[0].previewKind,'方向子订单')
})

const drafts=readFileSync(new URL('../src/utils/autoDrafts.js',import.meta.url),'utf8')
const excluded=runInNewContext(`${drafts.slice(drafts.indexOf('function draftDisabledComponent'),drafts.indexOf('function excluded'))};draftDisabledComponent`)
test('分页控件不恢复草稿，业务表单继续保留草稿能力', () => {
  const pagination={type:{name:'ElPagination'},vnode:{props:{}}}
  const input={type:{name:'ElInput'},parent:{type:{name:'ElPaginationJumper'},parent:pagination}}
  assert.equal(excluded(input),true)
  assert.equal(excluded({type:{name:'AppForm'},vnode:{props:{}}}),false)
})
