"""说明默认折叠、键盘与条件切换、按钮可用及真实咨询／考勤截图；API全部拦截。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000';OUT=Path('frontend/public/help/20261202');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><style>body{margin:0;padding:20px;font-family:sans-serif}.sample{max-width:1180px;margin:auto;padding:20px;background:#fff;border:1px solid #dce4ef}h2{font-size:20px}.folder-intro>.collapsible-hint{flex:1}</style><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import Draft from '/src/components/consultation/ConsultationTranslationOrders.vue';import Clock from '/src/views/schedule/components/ClockCorrections.vue';import AppForm from '/src/components/common/AppForm.vue';import Hint from '/src/components/common/CollapsibleHint.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
const model=ref({version:1,mode:'folder',source_path:'',extracted:false}),mode=location.search.includes('clock')?'clock':location.search.includes('unit')?'unit':'consultation';const visible=ref(true),inputValue=ref('填写不丢失'),dialogVisible=ref(false);
createApp({render:()=>h('main',{class:'sample'},[h('h2',mode==='clock'?'考勤操作提示（演示）':mode==='unit'?'提示交互测试':'新咨询 · 临时母子订单（演示）'),mode==='clock'?h(Clock):mode==='unit'?h('div',[h('button',{onClick:()=>visible.value=!visible.value},'切换提示'),visible.value?h(Hint,{title:'测试操作提示'},()=>h('div',[h('p','完整操作说明'),h('input',{'aria-label':'说明内演示值',value:inputValue.value,onInput:event=>inputValue.value=event.target.value})])):null,h('div',{role:'alert'},'保存失败，请核对输入'),h('button',{onClick:()=>dialogVisible.value=true},'打开演示弹窗'),h(Dialog,{modelValue:dialogVisible.value,'onUpdate:modelValue':value=>dialogVisible.value=value,title:'提示复位测试'},()=>h(Hint,{title:'窗口操作提示'},()=>h('p','再次打开窗口默认收起')))]):h(Draft,{modelValue:model.value,'onUpdate:modelValue':value=>model.value=value,consultationCode:'EQ-261202-001',languagePair:'中文→英语',serviceContent:'翻译'})])}).component('AppForm',AppForm).mount('#app');</script>'''.replace('VUE',json.dumps(vue))

with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1400,'height':1000})
 errors=[];writes=[];failures=[]
 page.on('requestfailed',lambda request:failures.append(request.url))
 page.on('response',lambda response:failures.append(str(response.status)+' '+response.url) if response.status>=400 else None)
 page.on('pageerror',lambda error:errors.append(str(error)))
 def api(route):
  if route.request.method not in ('GET','HEAD'):writes.append(route.request.url)
  route.fulfill(json={'items':[],'clock_records':[],'adjustments':[]})
 page.route(BASE+'/api/**',api);page.route(BASE+'/collapsible-hints-check*',lambda route:route.fulfill(content_type='text/html',body=html))
 def load(url,selector):
  # 隔离页首次加载大量真实组件会触发Vite依赖预构建，重载后使用最新版本。
  for attempt in range(3):
   failures.clear();page.goto(url)
   try:expect(page.locator(selector).first).to_be_visible(timeout=15000);return
   except AssertionError:
    if attempt==2:raise
 load(BASE+'/collapsible-hints-check','.consultation-translation-orders')
 page.get_by_role('tab',name='新增（临时）母子订单',exact=True).click()
 hint=page.locator('.folder-intro .collapsible-hint');expect(hint).to_be_visible()
 expect(hint.locator('.collapsible-hint__body')).not_to_be_visible()
 expect(page.get_by_role('button',name='读取路径',exact=True)).to_be_visible()
 page.locator('.sample').screenshot(path=str(OUT/'consultation-hint-collapsed.png'),animations='disabled')
 summary=hint.locator('summary');summary.focus();summary.press('Enter')
 expect(hint.locator('.collapsible-hint__body')).to_be_visible();expect(hint).to_contain_text('读取根路径')
 page.locator('.sample').screenshot(path=str(OUT/'consultation-hint-expanded.png'),animations='disabled')
 summary.press('Space');expect(hint.locator('.collapsible-hint__body')).not_to_be_visible()
 page.get_by_role('button',name='读取路径',exact=True).click();expect(page.get_by_role('dialog')).to_be_visible()
 page.set_viewport_size({'width':480,'height':820});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'small viewport overflow'
 load(BASE+'/collapsible-hints-check?clock','.clock-corrections');page.set_viewport_size({'width':1400,'height':1000})
 hints=page.locator('.collapsible-hint');assert hints.count()>0
 expect(hints.first.locator('.collapsible-hint__body')).not_to_be_visible();hints.first.locator('summary').click()
 expect(hints.first.locator('.collapsible-hint__body')).to_be_visible();page.locator('.sample').screenshot(path=str(OUT/'attendance-hints.png'),animations='disabled')
 load(BASE+'/collapsible-hints-check?unit','.collapsible-hint');hint=page.locator('.collapsible-hint')
 hint.locator('summary').click();field=page.get_by_role('textbox',name='说明内演示值');field.fill('继续保留的值')
 hint.locator('summary').click();expect(field).not_to_be_visible();hint.locator('summary').click();expect(field).to_have_value('继续保留的值')
 expect(page.get_by_text('保存失败，请核对输入',exact=True)).to_be_visible()
 page.get_by_role('button',name='切换提示',exact=True).click();expect(hint).to_have_count(0)
 page.get_by_role('button',name='切换提示',exact=True).click();expect(hint.locator('.collapsible-hint__body')).not_to_be_visible()
 page.get_by_role('button',name='打开演示弹窗',exact=True).click();dialog=page.get_by_role('dialog',name='提示复位测试',exact=True)
 inside=dialog.locator('.collapsible-hint');inside.locator('summary').click();expect(inside.locator('.collapsible-hint__body')).to_be_visible()
 dialog.get_by_role('button',name='关闭窗口',exact=True).click();expect(dialog).not_to_be_visible()
 page.get_by_role('button',name='打开演示弹窗',exact=True).click();expect(inside.locator('.collapsible-hint__body')).not_to_be_visible()
 assert not writes,writes
 assert not errors,errors
 browser.close()
print('PASS: real consultation folder hint collapsed/expanded, keyboard Enter/Space, action button, mobile viewport, attendance hints, remount reset, hidden content preserved, errors visible; no business writes')
