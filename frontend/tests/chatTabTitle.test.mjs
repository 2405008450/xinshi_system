import test from 'node:test'
import assert from 'node:assert/strict'
import { chatTabTitle } from '../src/utils/chatTabTitle.js'

test('会话气泡与未读提及可独立显示，重复更新或关闭可还原标题', () => {
  const base = '工作台 - 企业一体化运营管理平台'
  const open = chatTabTitle(base, true, false)
  assert.equal(open, '💬 ' + base)
  const unread = chatTabTitle(open, true, true)
  assert.equal(unread, '💬 [有未读提及] ' + base)
  assert.equal(chatTabTitle(unread, true, true), unread)
  assert.equal(chatTabTitle(unread, true, false), open)
  assert.equal(chatTabTitle(unread, false, true), '[有未读提及] ' + base)
  assert.equal(chatTabTitle(unread, false, false), base)
})
