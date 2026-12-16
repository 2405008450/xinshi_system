import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'

const page = fs.readFileSync(
  new URL('../src/views/project/translation/SubOrderManagement.vue', import.meta.url),
  'utf8',
)
const read = (name) => fs.readFileSync(new URL(`../src/views/project/translation/${name}.vue`, import.meta.url), 'utf8')
const projects = read('ProjectDetails')

test('展开列表和子订单管理将译员姓名与回稿时间分列并同步展开', () => {
  for (const source of [projects, page]) {
    assert.match(source, /label="已分配译员"[^>]*>\s*<template #default[^>]*>\s*<AssignedTranslatorCell/)
    const columns = source.slice(source.indexOf('<AssignedTranslatorCell'), source.indexOf('<el-table-column label="情况分析"'))
    const models = [...columns.matchAll(/v-model:expanded="([^"]+)"/g)].map(match => match[1])
    assert.equal(models.length, 2)
    assert.equal(models[0], models[1])
    assert.match(columns, /<TranslatorCompletionPopover\s+v-model:expanded="[^"]+"\s+paired\s+:translators=/)
  }
  assert.match(projects, /key: 'assignedTranslators', label: '已分配译员'/)
  assert.match(projects, /const subOrderDefaultColumnKeys = subOrderTableColumns\.map/)
  assert.match(projects, /legacyDefaultKeys: \[legacySubOrderDefaultColumnKeys\], defaultsVersion:/)
})

test('列表时间只显示时间和状态，编辑弹层保留姓名与派稿单号', () => {
  const popover = read('components/TranslatorCompletionPopover')
  assert.match(popover, /v-if="showNames"[^>]*>{{ item.translatorName }}/)
  assert.match(popover, /<DeadlineHintCell v-if="item.returnTime"/)
  assert.match(popover, /<strong>{{ item.translatorName }}<\/strong>/)
  assert.match(popover, /派稿单号 {{ item.dispatchOrderNo }}/)
  assert.doesNotMatch(read('components/TranslationProjectFieldCell'), /show-names/)
})

test('子订单管理页展示并可维护译员回稿时间', () => {
  assert.match(page, /<el-table-column label="译员回稿时间"/)
  assert.match(page, /:translators="row\.assignedTranslators"/)
  assert.match(page, /label: '译员回稿时间'.*formatTranslatorReturnTimes\(row\.assignedTranslators\)/)
  assert.match(page, /updateSubOrder\(row\.id, \{ assignedTranslatorCompletions: completions \}\)/)
})
