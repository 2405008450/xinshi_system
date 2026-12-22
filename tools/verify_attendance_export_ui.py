"""考勤管理导出筛选与个人入口回归；全部业务接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
OUT=Path('frontend/public/help/20261201');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Overview from '/src/views/schedule/components/AttendanceOverview.vue';import AppForm from '/src/components/common/AppForm.vue';createApp({render:()=>h(Overview,{admin:!location.pathname.endsWith('personal')})}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue))
requests=[]
def api(route):
 path=urlparse(route.request.url).path
 if path.endswith('/export'):
  requests.append(parse_qs(urlparse(route.request.url).query));route.fulfill(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',body=b'isolated-download');return
 if path.endswith('/export-directory'):
  data={'departments':[{'id':'dept-a','name':'客户部'},{'id':'dept-b','name':'行政与财务部'}],'people':[{'id':'person-a','name':'演示甲','username':'demo.a','departments':[{'id':'dept-a'}]},{'id':'person-b','name':'演示乙','username':'demo.b','departments':[{'id':'dept-b'}]}]}
 elif path.endswith('/report') or path.endswith('/mine'):data={'start':'2026-11-30','end':'2026-12-06','people':[],'records':[],'departments':[],'totals':{},'monthly_balances':[],'leaves':[]}
 else:data={}
 route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True)
 context=browser.new_context(viewport={'width':1500,'height':1000},accept_downloads=True)
 context.route(re.compile(r'^http://localhost:3000/api/'),api)
 context.route(re.compile(BASE+r'/attendance-export-check/(admin|personal)$'),lambda r:r.fulfill(content_type='text/html',body=html))
 page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(BASE+'/attendance-export-check/admin')
 entry=page.get_by_role('button',name='导出考勤（汇总＋明细）',exact=True)
 expect(entry).to_be_visible();entry.click()
 box=page.locator('.attendance-export-popover:visible')
 expect(box.get_by_role('button',name='导出 Excel',exact=True)).to_be_enabled()
 box.screenshot(path=str(OUT/'attendance-admin-export-filters.png'),animations='disabled')
 with page.expect_download():box.get_by_role('button',name='导出 Excel',exact=True).click()
 assert requests[-1]['date_start']==['2026-11-30'] and requests[-1]['date_end']==['2026-12-06']
 assert 'user_ids' not in requests[-1] and 'department' not in requests[-1]
 start=box.get_by_placeholder('开始日期');end=box.get_by_placeholder('结束日期')
 start.fill('2026-11-01');end.fill('2026-11-30');end.press('Enter');box.locator('h3').click()
 box.get_by_role('combobox',name='导出考勤部门',exact=True).click();page.get_by_role('option',name='客户部',exact=True).click()
 box.get_by_role('combobox',name='导出考勤人员',exact=True).click()
 box.get_by_role('combobox',name='导出考勤人员',exact=True).fill('甲 demo')
 expect(page.get_by_role('option',name='演示甲（demo.a）',exact=True)).to_be_visible()
 expect(page.get_by_role('option',name='演示乙（demo.b）',exact=True)).not_to_be_visible()
 page.get_by_role('option',name='演示甲（demo.a）',exact=True).click();box.locator('h3').click()
 with page.expect_download():box.get_by_role('button',name='导出 Excel',exact=True).click()
 assert requests[-1]['user_ids']==['person-a'] and requests[-1]['department']==['dept-a']
 assert requests[-1]['date_start']==['2026-11-01'] and requests[-1]['date_end']==['2026-11-30']
 page.locator('.el-message').last.wait_for(state='hidden')
 box.locator('.attendance-export-content').evaluate('el=>el.scrollTop=0')
 box.screenshot(path=str(OUT/'attendance-admin-export-selected.png'),animations='disabled')
 page.set_viewport_size({'width':600,'height':700})
 bounds=box.bounding_box();assert bounds['x']>=0 and bounds['x']+bounds['width']<=601
 box.get_by_role('button',name='关闭',exact=True).click()
 page.goto(BASE+'/attendance-export-check/personal')
 expect(entry).to_have_count(0)
 assert not errors,errors
 print('PASS: 管理端全体导出、日期范围、部门及人员交集、多词搜索、小屏定位、个人端无导出入口')
 browser.close()
