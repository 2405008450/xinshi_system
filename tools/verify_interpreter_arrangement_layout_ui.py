"""新增/编辑共用译员安排组件验收；全量拦截业务请求，无业务写入。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
 compiled=urlopen(BASE+'/src/views/project/interpretation/InterpreterArrangementFields.vue').read().decode()
 vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
 html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{font:14px Arial;margin:24px}main{max-width:1200px;margin:auto}</style><div id="app"></div><script type="module">import {createApp,h,ref,reactive} from VUE;import Fields from '/src/views/project/interpretation/InterpreterArrangementFields.vue';import Form from '/src/components/common/AppForm.vue';createApp({setup(){const mode=ref('new'),row=reactive({languageIds:['zh','en'],rates:[],hasOvertime:false});window.mode=m=>{mode.value=m;Object.assign(row,{languageIds:['zh','en'],rates:m==='edit'?[{direction:'中 ↔ 英',currency:'CNY',unit:'天',quantity:2,hours:8,taxPrices:{unitPriceExclTax:800,unitPriceInclTax:880}}]:[],hasOvertime:false})};return()=>h('main',[h('h2',mode.value==='new'?'新增口译项目 · 译员安排':'编辑口译项目 · 译员安排'),h(Form,{model:row,labelPosition:'top'},()=>h(Fields,{key:mode.value,modelValue:row,'onUpdate:modelValue':v=>Object.assign(row,v),directions:[{label:'中 ↔ 英',languageIds:['zh','en']}],prefix:'interpreterAssignments.0'}))])}}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
 errors=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1450,'height':1100});page.set_default_timeout(15000)
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route(BASE+'/api/**',lambda r:r.fulfill(json={'items':[],'total':0}))
  page.route(BASE+'/arrangement-layout-test',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/arrangement-layout-test')
  for mode in ['new','edit']:
   page.evaluate('window.mode',mode)
   region=page.locator('.arrangement-pricing-region');overtime=page.locator('.arrangement-overtime-region');add=region.get_by_role('button',name='添加组合单价',exact=True)
   expect(region).to_be_visible();assert region.evaluate('e=>getComputedStyle(e).borderTopStyle')=='solid'
   assert region.evaluate('e=>getComputedStyle(e).borderTopColor')==overtime.evaluate('e=>getComputedStyle(e).borderTopColor')
   assert add.bounding_box()['y']<region.locator('.arrangement-pricing-hint').bounding_box()['y']
   assert int(add.locator('strong').evaluate('e=>getComputedStyle(e).fontWeight'))>=600
   if mode=='new':add.click()
   expect(region.locator('.combination-rate-title')).to_have_text('组合单价')
   assert region.locator('.combination-rate-title').bounding_box()['y']<region.get_by_text('口译方向',exact=True).bounding_box()['y']
   if mode=='edit':
    inputs=region.locator('.combination-direction-prices .el-input-number input')
    inputs.nth(0).fill('800');inputs.nth(0).press('Tab')
    inputs.nth(1).fill('880');inputs.nth(1).press('Tab')
    region.locator('.combination-rate-line .el-input-number input').first.fill('2')
    region.locator('.combination-rate-line .el-input-number input').first.press('Tab')
    expect(region.locator('.combination-subtotals input').first).to_have_value('1600.00')
   page.screenshot(path=str(ROOT/f'frontend/public/help/20261205/interpretation-arrangement-{mode}.png'),animations='disabled')
   page.get_by_text('有加班费',exact=True).click();expect(overtime.get_by_role('checkbox',name='有加班费')).to_be_checked()
   page.set_viewport_size({'width':600,'height':1000});expect(add).to_be_visible();box=region.bounding_box();assert box['x']>=0 and box['x']+box['width']<=600
   page.set_viewport_size({'width':1450,'height':1100})
  assert not errors,errors;browser.close()
 print('PASS: 新增/编辑译员安排直接显示组合单价，加框、按钮加粗且位于说明上方、组标题、小计、加班费和窄屏正常')
if __name__=='__main__':run()
