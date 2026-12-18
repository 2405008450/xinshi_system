"""笔译帮助：真实页面组件，独立浏览器，不访问业务库。"""
import json,re
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
 dep=lambda name:re.search(r'from [\"\']([^\"\']*/'+name+r'\.js[^\"\']*)',compiled).group(1)
 html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><style>html,body,#app{margin:0;height:100%;overflow:hidden}#app{padding:12px;box-sizing:border-box}</style><div id="app"></div><script type="module">
import AppStyles from '/src/App.vue';import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Workspace from '/src/views/project/ProjectWorkspace.vue';
const app=createApp({render:()=>h(Workspace,{module:'translation'})});const router=createRouter({history:createWebHistory(),routes:[{path:'/translation-help-test',component:{render:()=>null}}]});app.use(router);await router.isReady();app.mount('#app');</script>'''.replace('from VUE','from '+json.dumps(dep('vue'))).replace('from ROUTER','from '+json.dumps(dep('vue-router')))
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1440,'height':1000})
  requests=[];errors=[];image_errors=[]
  page.add_init_script("localStorage.setItem('user_id','help-reader');localStorage.setItem('user_permissions','[\"projects:read\"]')")
  page.route(re.compile(r'^http://localhost:3000/api/'),lambda r:(requests.append(r.request.url),r.fulfill(content_type='application/json',body='[]')))
  page.route(BASE+'/translation-help-test*',lambda r:r.fulfill(content_type='text/html',body=html))
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.on('response',lambda r:image_errors.append((r.url,r.status)) if '/help/translation/' in r.url and r.status!=200 else None)
  page.goto(BASE+'/translation-help-test?section=help')
  expect(page.get_by_role('heading',name='笔译操作帮助',exact=True)).to_be_visible()
  tabs=page.locator('.workspace-navigation [role=tab]');labels=tabs.all_text_contents()
  assert labels.index('帮助')==labels.index('笔译须知')+1,labels
  expect(page.get_by_role('tab',name='帮助',exact=True)).to_have_attribute('aria-selected','true')
  sections=page.locator('.help-section')
  total=sections.count()
  assert total>=15
  expect(page.locator('.help-directory button')).to_have_count(total)
  rules=page.locator('#translation-help-kaichen-certificate-rules')
  expect(sections.first).to_have_id('translation-help-kaichen-certificate-rules')
  expect(rules.locator('tbody tr')).to_have_count(11)
  expect(rules.locator('tbody tr').first).to_contain_text('公民身份号码')
  expect(rules.locator('tbody tr').last).to_contain_text('其余各类证明文件')
  body=page.locator('.help-content');expect(body).to_be_visible()
  page.locator('.translation-help').screenshot(path='scratch/translation-certificate-help.png')
  page.get_by_role('button',name=re.compile('凯琛单页成绩单为何标红')).click()
  expect(page.locator('#translation-help-dec17-certificate-recheck h3')).to_be_in_viewport()
  search=page.get_by_role('textbox',name='搜索笔译帮助',exact=True)
  search.fill('凯琛 全角 半角');search.press('Enter')
  expect(rules).to_contain_text('成　绩·单')
  search.fill('聘书 成绩表 毕业证书');search.press('Enter')
  expect(rules).to_contain_text('1 页 3 份需核实')
  expect(rules).to_contain_text('拆分无需核实')
  search.fill('逐页识别 原单剩余页');search.press('Enter')
  expect(page.locator('#translation-help-translation-page-split')).to_contain_text('银行流水')
  search.fill('凯琛 成绩单 需人工核实');search.press('Enter')
  expect(rules).to_be_visible()
  expect(page.locator('#translation-help-order-basics')).to_have_count(0)
  search.fill('凯琛 核实记录 流水号')
  expect(sections).to_have_count(1)
  expect(sections).to_contain_text('再次提取不会删除以前的记录')
  search.fill('遇到这些情况');search.press('Enter')
  page.get_by_role('button',name=re.compile('遇到这些情况，先这样检查')).click()
  expect(page.locator('#translation-help-faq h3')).to_be_in_viewport()
  search.fill('新增项目时，应该选哪个入口');search.press('Enter')
  page.get_by_role('button',name=re.compile('新增项目时，应该选哪个入口')).click()
  image=page.locator('#translation-help-choose-entry .el-image').first;image.scroll_into_view_if_needed();image.click()
  expect(page.locator('.el-image-viewer__wrapper')).to_be_visible();page.locator('.el-image-viewer__close').click()
  search.fill('母订单 .002');search.press('Enter')
  expect(rules).to_have_count(0)
  expect(page.locator('#translation-help-supplement')).to_be_visible()
  search.fill('不存在%_格式');expect(page.get_by_text('没有匹配的帮助内容',exact=True)).to_be_visible()
  search.fill('');expect(sections).to_have_count(total)
  page.set_viewport_size({'width':540,'height':800})
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'mobile page overflows horizontally'
  expect(rules.locator('tbody tr')).to_have_count(11)
  assert rules.locator('tbody tr').first.evaluate('e=>e.cells[1].offsetWidth>300 && e.cells[1].offsetTop>e.cells[0].offsetTop')
  assert page.locator('.help-directory button').evaluate_all('buttons=>buttons.every(b=>b.scrollWidth<=b.clientWidth+1)')
  page.locator('.translation-help').screenshot(path='scratch/translation-certificate-mobile.png')
  search.fill('先分清母订单与子订单');search.press('Enter')
  page.get_by_role('button',name=re.compile('先分清母订单与子订单')).click();expect(page.locator('#translation-help-order-basics h3')).to_be_in_viewport()
  assert body.evaluate('e=>e.clientHeight>120&&e.scrollHeight>e.clientHeight')
  page.set_viewport_size({'width':1440,'height':1000});page.locator('.translation-help').screenshot(path='scratch/translation-help-page.png')
  for name in ['create-entry.png','folder-preview.png','statistics.png','send-actions.png','customer-directions.png','statistics-report.png']:
   assert urlopen(BASE+'/help/translation/'+name).status==200
  assert not errors,errors
  assert not image_errors,image_errors
  assert not requests,requests
  browser.close()
 print('translation help / 11 certificate types and review history / search AND+literal / navigation / zoom / mobile / assets / no business requests PASS')
if __name__=='__main__':run()
