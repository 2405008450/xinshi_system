import test from 'node:test'
import assert from 'node:assert/strict'
import { translationChatTitle } from '../src/utils/translationChatIdentity.js'

test('笔译标题按客户简称、子客户简称、项目名称排列', () => {
  assert.equal(translationChatTitle({ clientShortName: '母客户', clientName: '客户全称', subClientShortName: ' 子客户 ', projectName: '项目名称' }), '母客户 · 子客户 · 项目名称')
})

test('有子客户全称时优先使用全称，否则回退简称', () => {
  assert.equal(translationChatTitle({ clientShortName: '北京中翻译', subClientName: '子客户全称', subClientShortName: '子简称', projectName: '项目' }), '北京中翻译 · 子客户全称 · 项目')
})

test('没有子客户简称时不增加空分隔符；客户无简称时沿用全称', () => {
  assert.equal(translationChatTitle({ clientName: '客户全称', projectName: '项目名称' }), '客户全称 · 项目名称')
  assert.equal(translationChatTitle({ subClientShortName: '子客户', sourceFileName: '文件名' }), '子客户 · 文件名')
  assert.equal(translationChatTitle({}), '')
})
