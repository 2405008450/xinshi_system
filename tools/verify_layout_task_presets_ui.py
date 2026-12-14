"""固定任务选项修改删除及多行同步；所有业务API模拟，不访问业务数据。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
OUT=Path('frontend/public/help/20261214');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h} from VUE;import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import AppForm from '/src/components/common/AppForm.vue';createApp({render:()=>h(Panel,{reportDate:'2026-12-14'})}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue))
custom=['稽查专检','旧固定任务'];drafts={};operations=[]
def context():return {'user_name':'排版部演示人员','departments':['排版部'],'is_layout_department':True,'layout_task_presets':['专检','排版','稽查',*custom],'layout_custom_task_presets':custom,'work_categories':{'非项目工作':['日常整理']}}
def api(route):
 request=route.request;url=urlsplit(request.url);path=url.path;params=parse_qs(url.query)
 if path.endswith('/daily-reports/preview'):
  items=[{'key':str(index),'source_type':'manual','task_type':'非项目工作','task_name':'','progress_content':'旧固定任务；已填写的说明' if index==1 else '任务说明','duration_minutes':30,'display_metadata':{'report_types':['非项目工作'],'layout_task_choices':['旧固定任务'] if index==1 else [],'quantity':1,'quantity_unit':'次'}} for index in [1,2]]
  result={'report_date':'2026-12-14','status':'draft','items':items,'unfinished_tasks':[],'dinner':None}
 elif path.endswith('/editor-context'):result=context()
 elif path.endswith('/layout-task-presets'):
  operations.append(request.method)
  if request.method=='POST':custom.append(request.post_data_json['name'])
  elif request.method=='PUT':custom[custom.index(request.post_data_json['old_name'])]=request.post_data_json['name']
  elif request.method=='DELETE':custom.remove(params['name'][0])
  result=context()
 elif path.endswith('/editor-drafts/batch'):
  result=[]
  for row in request.post_data_json['drafts']:
   key=(row['namespace'],row['key']);drafts[key]={'payload':row['payload'],'revision':drafts.get(key,{}).get('revision',0)+1};result.append({**row,'revision':drafts[key]['revision']})
 elif path.endswith('/editor-drafts'):result=drafts.get((params.get('namespace',[''])[0],params.get('key',[''])[0]),{'payload':None,'revision':0})
 else:result={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1900,'height':1200});errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
 page.add_init_script("localStorage.setItem('user_id','demo-layout-owner')")
 page.route(re.compile(BASE+r'/api/'),api);page.route(BASE+'/layout-presets-check',lambda route:route.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/layout-presets-check')
 inputs=page.locator('.layout-task-input');expect(inputs).to_have_count(2)
 first,second=inputs.nth(0),inputs.nth(1)
 first.get_by_role('textbox',name='第1行具体任务新增固定选项').fill('新增待修改任务')
 first.get_by_role('button',name='添加固定选项',exact=True).click()
 expect(second.get_by_role('checkbox',name='新增待修改任务',exact=True)).to_have_count(1)
 first.screenshot(path=str(OUT/'layout-presets-entry.png'),animations='disabled')
 first.get_by_role('button',name='管理固定选项',exact=True).click()
 manager=page.locator('.layout-preset-manager[aria-hidden=false]');expect(manager).to_be_visible()
 manager.get_by_role('button',name='修改固定选项：新增待修改任务').click()
 name=manager.get_by_role('textbox',name='修改固定任务名称');name.clear()
 manager.get_by_role('button',name='保存',exact=True).click()
 expect(manager.get_by_text('请填写固定任务名称',exact=True)).to_be_visible()
 name.fill('修改后的固定任务');name.press('Enter')
 expect(manager.get_by_role('button',name='修改固定选项：修改后的固定任务')).to_be_visible()
 expect(second.get_by_role('checkbox',name='新增待修改任务',exact=True)).to_have_count(0)
 expect(second.get_by_role('checkbox',name='修改后的固定任务',exact=True)).to_have_count(1)
 manager.screenshot(path=str(OUT/'layout-presets-manage.png'),animations='disabled')
 manager.get_by_role('button',name='删除固定选项：旧固定任务').click()
 page.get_by_role('button',name='取消',exact=True).last.click()
 assert '旧固定任务' in custom
 if not manager.is_visible():first.get_by_role('button',name='管理固定选项',exact=True).click()
 manager.get_by_role('button',name='删除固定选项：旧固定任务').click()
 page.get_by_role('button',name='确认删除',exact=True).click()
 expect(second.get_by_role('checkbox',name='旧固定任务',exact=True)).to_have_count(0)
 # 已填写的第一行保留旧勾选及说明，不擅自改历史内容；取消旧勾选后可移除。
 expect(first.get_by_role('checkbox',name='旧固定任务',exact=True)).to_have_count(1)
 expect(first.get_by_role('textbox',name='第1行具体任务补充内容')).to_have_value('已填写的说明')
 page.reload();expect(inputs).to_have_count(2)
 expect(second.get_by_role('checkbox',name='旧固定任务',exact=True)).to_have_count(0)
 expect(second.get_by_role('checkbox',name='修改后的固定任务',exact=True)).to_have_count(1)
 assert operations==['POST','PUT','DELETE'],operations
 assert not errors,errors
 print('PASS: 新增、空名称校验、回车修改、取消删除、确认删除、多行同步、刷新持久化及已填内容保留')
 browser.close()
