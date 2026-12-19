"""报告晚餐必填、多段工作时间请假、休息时间文案；所有API模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
OUT=Path('frontend/public/help/20261212');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
task={'source_type':'manual','task_type':'非项目工作','task_name':'','progress_content':'核对日常工作资料','duration_minutes':30,'display_metadata':{'_feedback_key':'2a078361-427c-4780-8e98-36953a6f381a','report_types':['非项目工作'],'quantity':1,'quantity_unit':'次'}}
data={'report_date':'2026-12-12','status':'draft','items':[task],'unfinished_tasks':[],'idle_minutes':0,'idle_declaration_confirmed':True,'dinner':None,'work_time_leave':{'enabled':False,'entries':[]}}
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h} from VUE;import Settings from '/src/views/schedule/components/WorkReportSettings.vue';import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import AppForm from '/src/components/common/AppForm.vue';createApp({render:()=>h('div',[h(Panel,{reportDate:'2026-12-12'}),h(Settings)])}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue))
submitted=[];drafts=[]
def api(route):
 path=route.request.url.split('?')[0]
 if path.endswith('/daily-reports/preview'):result=data
 elif path.endswith('/editor-context'):result={'user_name':'演示人员','departments':[]}
 elif path.endswith('/editor-drafts'):result={'payload':None,'revision':0}
 elif path.endswith('/editor-drafts/batch'):
  drafts.extend(route.request.post_data_json['drafts']);result=[{**row,'revision':len(drafts)} for row in route.request.post_data_json['drafts']]
 elif path.endswith('/finalize'):
  payload=route.request.post_data_json;submitted.append(payload);result={**data,**payload,'id':'9b017bca-3c31-4c12-bb3e-a67275c401eb','status':'finalized','finalized_at':'2026-12-12T11:00:00+08:00','submission_count':1}
 else:result={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1800,'height':1200});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.add_init_script("localStorage.setItem('user_id','demo-meal-owner')")
 page.route(re.compile(BASE+r'/api/'),api)
 page.route(BASE+'/report-meal-leave-check',lambda r:r.fulfill(content_type='text/html',body=html))
 page.clock.install(time='2026-12-12T08:00:00Z')
 page.goto(BASE+'/report-meal-leave-check')
 confirm=page.get_by_role('button',name='提交报告',exact=True)
 expect(confirm).to_be_enabled()
 meals=page.locator('.report-meal-regions');regions=meals.locator(':scope>details')
 expect(regions).to_have_count(4)
 expect(meals.locator(':scope>details[open]')).to_have_count(0)
 assert len({region.bounding_box()['y'] for region in regions.all()})==1
 checks=page.locator('.work-report-settings .el-checkbox').first
 checks.click()
 expect(regions.first).to_have_attribute('open','')
 assert page.evaluate("JSON.parse(localStorage.getItem('work-report-settings:demo-meal-owner')).expandedRegions")==['idle']
 checks.click()
 expect(meals.locator(':scope>details[open]')).to_have_count(0)
 confirm.click()
 expect(page.get_by_text('请选择是否用晚餐',exact=True)).to_be_visible()
 assert not submitted
 dinner=page.locator('.report-dinner');dinner.get_by_role('radio',name='无',exact=True).locator('..').click()
 regions.nth(3).locator('summary').click()
 leave=page.locator('.report-work-time-leave')
 leave.get_by_role('radio',name='有',exact=True).locator('..').click()
 expect(leave.locator('.work-time-leave-row')).to_have_count(1)
 page.wait_for_timeout(450)
 leave.get_by_role('button',name='增加请假时段',exact=True).click()
 expect(leave.locator('.work-time-leave-row')).to_have_count(2)
 def set_time(n,kind,value):
  field=leave.locator('.work-time-leave-row').nth(n-1).locator('.work-time-leave-times input').nth(0 if kind=='开始' else 1)
  field.click();page.wait_for_timeout(350);field.fill(value);field.press('Enter');page.wait_for_timeout(350);leave.locator('h4').click()
 for n,start,end in [(1,'10:00','11:00'),(2,'10:30','11:30')]:
  set_time(n,'开始',start);set_time(n,'结束',end)
  leave.get_by_role('textbox',name=f'第{n}段请假理由').fill('办理个人事务' if n==1 else '处理临时事项')
 confirm.click();expect(leave.get_by_text('请假时段不能重叠',exact=True).first).to_be_visible();assert not submitted
 set_time(2,'开始','14:00');set_time(2,'结束','15:00')
 regions.first.locator('summary').click()
 assert regions.nth(2).bounding_box()['x']>regions.nth(1).bounding_box()['x']
 page.screenshot(path=str(OUT/'report-dinner-work-time-leave.png'),animations='disabled')
 page.get_by_role('button',name='填写休息时间',exact=True).click()
 idle=page.get_by_role('dialog',name='填写休息时间')
 expect(idle.locator('.idle-declaration')).to_contain_text('误差不超过 10 分钟')
 idle.locator('.el-checkbox').click()
 idle.get_by_role('button',name='确认',exact=True).click()
 expect(idle).not_to_be_visible()
 page.wait_for_timeout(500)
 assert any(len((row.get('payload') or {}).get('work_time_leave',{}).get('entries',[]))==2 for row in drafts) or 'daily-report-form-draft' in page.evaluate('Object.keys(localStorage).join()')
 confirm.click()
 prompt=page.get_by_role('dialog',name='提交报告',exact=True)
 expect(prompt).to_be_visible();prompt.get_by_role('button',name='提交报告',exact=True).click()
 expect(page.get_by_text(re.compile('工作报告已保存并发送')).first).to_be_visible()
 assert len(submitted)==1 and submitted[0]['dinner']['eaten'] is False
 assert len(submitted[0]['work_time_leave']['entries'])==2
 assert submitted[0]['work_time_leave']['entries'][1]['reason']=='处理临时事项'
 assert not errors,errors
 print('PASS: 晚餐必填、右侧多段请假、时段重叠拦截、草稿保留、正式提交携带两段、休息时间文案')
 browser.close()
