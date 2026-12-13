"""逐帧检查真实弹窗及表格的横向滚动条，只加载本机 Vite 静态资源。"""

import json
import re
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
URL = BASE + '/verify-dialog-scrollbar-timing'
STATIC = re.compile(r'^(?!' + re.escape(BASE) + r'/(?:src/|node_modules/|@|assets/))')
HTML = """<!doctype html><meta charset="UTF-8">
<link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
<link rel="stylesheet" href="/src/styles/common.css">
<link rel="stylesheet" href="/src/styles/tableScrollVisibility.css">
<style>
  .el-overlay.el-modal-dialog { --el-transition-duration: 800ms; }
  #content { overflow:auto; height:180px }
  #content table { width:1600px; table-layout:fixed }
</style>
<div id="app"></div>
<script type="module">
import {createApp,h,ref} from VUE
import Dialog from '/src/components/common/DraggableFormDialog.vue'
import {installTableScrollVisibility} from '/src/utils/tableScrollVisibility.js'

const open = ref(false)
const state = window.timing = { phase:'closed', enter:0, leave:0, closed:0, leaks:[] }
const table = () => h('div', {id:'content'}, [h('table', [
  h('thead', h('tr', ['订单号', '翻译方向', '工作量', '状态'].map(label => h('th', label)))),
  h('tbody', Array.from({length:12}, (_,i) =>
    h('tr', [i+1, '中文→英语', 100+i, '待确认'].map(value => h('td', String(value))))))
])])
createApp({render:()=>[
  h('button', {id:'launch', onClick:()=>{state.phase='opening'; open.value=true}}, '打开'),
  h(Dialog, {
    title:'表格测试', width:'660px', helpScope:'none', modelValue:open.value,
    'onUpdate:modelValue':value=>{open.value=value},
    onOpened:()=>{state.phase='opened'},
    onClosed:()=>{state.phase='closed'}
  }, {default:table})
]}).mount('#app')
installTableScrollVisibility()

function sample() {
  const layer = document.querySelector('.el-overlay.el-modal-dialog')
  const visible = [...document.querySelectorAll('.app-table-horizontal-scroll')].filter(
    el => el.checkVisibility({opacityProperty:true, visibilityProperty:true}))
  let phase
  if (layer?.classList.contains('dialog-fade-enter-active')) phase='enter'
  else if (layer?.classList.contains('dialog-fade-leave-active')) phase='leave'
  else if (state.phase==='closed' || !layer?.getClientRects().length) phase='closed'
  if (phase) {
    state[phase]++
    if (visible.length) state.leaks.push({phase, frame:state[phase]})
  }
  requestAnimationFrame(sample)
}
requestAnimationFrame(sample)
</script>"""


def fixture():
    with urlopen(BASE + '/src/components/common/DraggableFormDialog.vue', timeout=20) as response:
        source = response.read().decode()
    # 与真实组件共用 Vite 加载的 Vue 运行时。
    vue = re.search(r'''from ["']([^"']*/vue\.js[^"']*)''', source)
    assert vue, '找不到 Vite 的 Vue 依赖'
    return HTML.replace('from VUE', 'from ' + json.dumps(vue.group(1)))


def verify(browser):
    html = fixture()
    context = browser.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    context.route(STATIC, lambda route: route.fulfill(body=html, content_type='text/html')
                  if route.request.url == URL else route.abort())
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_default_timeout(12000)
    page.goto(URL, timeout=45000)
    track = page.locator('.app-table-horizontal-scroll:visible')
    for cycle in (1, 2):
        page.evaluate('Object.assign(timing,{enter:0, leave:0, closed:0, leaks:[]})')
        page.locator('#launch').click()
        page.wait_for_function("timing.phase === 'opened'")
        expect(track).to_have_count(1)
        expect(track).to_have_attribute('aria-controls', 'content')
        for key, condition in [('End', 'scrollLeft > 0'), ('Home', 'scrollLeft === 0')]:
            track.press(key)
            page.wait_for_function("document.getElementById('content')." + condition)
        page.get_by_role('button', name='关闭窗口').click()
        page.wait_for_function("timing.phase === 'closed'")
        page.evaluate('timing.closed = 0')
        page.wait_for_function('timing.closed >= 4')
        expect(track).to_have_count(0)
        result = page.evaluate('timing')
        assert min(result['enter'], result['leave']) >= 3, result
        assert not result['leaks'], result
        print('PASS', cycle, result)
    assert not errors, errors
    context.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        with playwright.chromium.launch(channel='msedge', headless=True) as browser:
            verify(browser)
