import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { filterTranslationSubOrdersByStatus } from '../src/utils/projectStatus.js'
import { translationSubOrderPreview } from '../src/utils/translationSubOrderPreview.js'

const projectDetailsPath = fileURLToPath(
  new URL('../src/views/project/translation/ProjectDetails.vue', import.meta.url),
)
const projectDetailsSource = readFileSync(projectDetailsPath, 'utf8')

const subOrders = [
  { id: 'confirmed', status: 'confirmed' },
  { id: 'sent', status: 'sent_to_translator' },
  { id: 'returned', status: 'translator_returned' },
  { id: 'legacy-progress', status: 'in_progress' },
]

test('未选择状态时保留全部子订单', () => {
  assert.deepEqual(filterTranslationSubOrdersByStatus(subOrders, []), subOrders)
  assert.deepEqual(filterTranslationSubOrdersByStatus(subOrders, ''), subOrders)
})

test('单个状态仅保留状态命中的子订单', () => {
  assert.deepEqual(
    filterTranslationSubOrdersByStatus(subOrders, 'sent_to_translator').map((item) => item.id),
    ['sent'],
  )
})

test('多个状态按任一命中规则过滤子订单', () => {
  assert.deepEqual(
    filterTranslationSubOrdersByStatus(
      subOrders,
      ['sent_to_translator', 'translator_returned'],
    ).map((item) => item.id),
    ['sent', 'returned'],
  )
})

test('筛选值和子订单状态均兼容历史状态别名', () => {
  assert.deepEqual(
    filterTranslationSubOrdersByStatus(subOrders, ['confirmed']).map((item) => item.id),
    ['confirmed', 'legacy-progress'],
  )
  assert.deepEqual(
    filterTranslationSubOrdersByStatus(subOrders, ['in_progress']).map((item) => item.id),
    ['confirmed', 'legacy-progress'],
  )
})

test('没有命中项或子订单数据异常时返回空列表', () => {
  assert.deepEqual(filterTranslationSubOrdersByStatus(subOrders, ['paused']), [])
  assert.deepEqual(filterTranslationSubOrdersByStatus(null, ['confirmed']), [])
})

test('笔译项目列表以状态命中集合统一驱动展开、数量和预览数据', () => {
  assert.match(
    projectDetailsSource,
    /const getSubOrderCount = \(row\) => row\?\.listProjection && !row.subOrdersLoaded/,
  )
  assert.match(projectDetailsSource, /v-if="getSubOrderCount\(row\)"/)
  assert.match(
    projectDetailsSource,
    /匹配 \{\{ getSubOrderCount\(row\) \}\} \/ 共 \{\{ getTotalSubOrderCount\(row\) \}\} 条/,
  )
  const rows = subOrders.map((row, index) => ({...row, subOrderNo:`TP-261119-011.${String(index+1).padStart(3,'0')}`}))
  const preview = translationSubOrderPreview(filterTranslationSubOrdersByStatus(rows, ['confirmed']))
  assert.deepEqual(preview.map(row => row.id), ['confirmed', 'legacy-progress'])
})

test('状态筛选查询及翻页后自动展开存在命中子订单的母订单', () => {
  assert.match(
    projectDetailsSource,
    /const handleSearch = \(\) => \{[\s\S]*?fetchData\(\{ expandSubOrders: hasSubOrderListFilter\(\) \}\)[\s\S]*?\}/,
  )
  assert.match(
    projectDetailsSource,
    /const applyPagination = \(\) => \{[\s\S]*?fetchData\(\{ expandSubOrders: hasSubOrderListFilter\(\) \}\)[\s\S]*?\}/,
  )
  assert.match(
    projectDetailsSource,
    /if \(defaultExpandSubOrders\.value \|\| expandSubOrders\) \{\s*expandedProjectIds\.value = expandableProjectIds/,
  )
})

test('子订单状态列位于文件名称和翻译方向之间以对齐母订单状态列', () => {
  const subProjectNameColumn = projectDetailsSource.indexOf(
    `isSubOrderColumnVisible('subProjectName')`,
  )
  const statusColumn = projectDetailsSource.indexOf(
    `isSubOrderColumnVisible('status')`,
    subProjectNameColumn,
  )
  const languagePairColumn = projectDetailsSource.indexOf(
    `isSubOrderColumnVisible('languagePair')`,
    statusColumn,
  )

  assert.ok(subProjectNameColumn >= 0)
  assert.ok(statusColumn > subProjectNameColumn)
  assert.ok(languagePairColumn > statusColumn)
})

test('时间排序不再作为子订单筛选，不隐藏未填时间的记录',()=>{
  assert.match(projectDetailsSource,/const hasSubOrderListFilter = \(\) => hasSubOrderStatusFilter\(\)/)
  assert.doesNotMatch(projectDetailsSource,/statusMatched\.filter\(hasTranslationSubOrderReturnTime\)/)
  assert.doesNotMatch(projectDetailsSource,/const getSubOrderReturnSortRank/)
})
