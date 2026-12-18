import test from 'node:test'
import assert from 'node:assert/strict'
import { captureChatHistoryAnchor } from '../src/utils/chatHistoryAnchor.js'

function timeline() {
  const viewport = {
    top: 45, scrollTop: 120, clientHeight: 250, scrollHeight: 900,
    getBoundingClientRect() { return { top: this.top } },
    querySelectorAll() { return this.rows },
    contains(row) { return this.rows.includes(row) },
  }
  const message = (id, y) => ({
    dataset: { messageId: id }, y,
    getBoundingClientRect() {
      const top = viewport.top + this.y - viewport.scrollTop
      return { top, bottom: top + 80, height: 80 }
    },
  })
  viewport.rows = [message('1', 0), message('2', 100), message('3', 200)]
  return viewport
}

test('历史返回时按首条部分可见消息定位，忽略底部增长、窗口移动及上方消息高度变化', () => {
  const viewport = timeline()
  const restore = captureChatHistoryAnchor(viewport)
  viewport.rows[0].y += 300
  viewport.rows[1].y += 340
  viewport.rows[2].y += 340
  viewport.scrollHeight += 340 + 95
  viewport.top += 70
  restore()
  assert.equal(viewport.scrollTop, 120 + 340)
})

test('浏览器已经补偿的部分不重复滚动', () => {
  for (const compensated of [120, 300]) {
    const viewport = timeline()
    const restore = captureChatHistoryAnchor(viewport)
    viewport.rows.forEach(row => { row.y += 300 })
    viewport.scrollTop += compensated
    restore()
    assert.equal(viewport.scrollTop, 420)
  }
})

test('重绘后按消息编号找回原位置，锚点被删除时不误滚到相邻消息', () => {
  const viewport = timeline()
  const restore = captureChatHistoryAnchor(viewport)
  viewport.rows[1] = { ...viewport.rows[1], y: 400 }
  restore()
  assert.equal(viewport.scrollTop, 420)
  const afterRedraw = captureChatHistoryAnchor(viewport)
  viewport.rows.splice(1, 1)
  viewport.scrollHeight += 180
  afterRedraw()
  assert.equal(viewport.scrollTop, 420)
})

test('无消息、视口隐藏或会话已卸载时不回写旧位置', () => {
  captureChatHistoryAnchor(null)()
  for (const state of [{ rows: [] }, { clientHeight: 0 }, { isConnected: false }]) {
    const viewport = timeline()
    const restore = captureChatHistoryAnchor(viewport)
    Object.assign(viewport, state)
    viewport.scrollTop = 55
    restore()
    captureChatHistoryAnchor(viewport)()
    assert.equal(viewport.scrollTop, 55)
  }
})
