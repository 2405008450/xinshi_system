"""任务表校验先于空闲确认、一次修改取消与帮助截图；接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
shots=Path('frontend/public/help/20261129');shots.mkdir(parents=True,exist_ok=True)
compiled=urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import AppForm from '/src/components/common/AppForm.vue';const app=createApp({render:()=>h(Panel,{reportDate:'2026-11-28'})});app.component('AppForm',AppForm);app.mount('#app');</script>'''.replace('VUE',json.dumps(vue))
finalized=False;cloud={};writes=[];submissions=[]
report_id='11111111-1111-4111-8111-111111111111'
def api(route):
 global cloud
 url=urlparse(route.request.url);params=parse_qs(url.query)
 if url.path.endswith('/daily-reports/preview'):
  row=dict(source_type='manual',task_type='项目工作',task_name='',progress_content='',duration_minutes=0,display_metadata={'report_types':['笔译项目']})
  if finalized:row.update(task_name='演示翻译任务',progress_content='已提交工作内容',duration_minutes=30,display_metadata={'report_types':['笔译项目'],'order_no':'TP-DEMO-001','quantity':500,'quantity_unit':'字'})
  data={'report_date':'2026-11-28','user_name':'演示人员','status':'finalized' if finalized else 'draft','items':[row],'can_amend':finalized,'id':report_id if finalized else None}
 elif url.path.endswith('/finalize'):
  payload=route.request.post_data_json;submissions.append(payload);data={**payload,'id':report_id,'report_date':'2026-11-28','status':'finalized','can_amend':True}
 elif url.path.endswith('/editor-context'):data={'user_name':'演示人员','departments':[]}
 elif url.path.endswith('/editor-drafts'):data=cloud.get(params.get('key',[''])[0],{'payload':None,'revision':0})
 elif url.path.endswith('/editor-drafts/batch'):
  data=[]
  for entry in route.request.post_data_json['drafts']:
   record={**entry,'revision':len(writes)+1,'updated_at':'2026-11-29T19:00:00+08:00'};cloud[entry['key']]=record;writes.append(record);data.append(record)
 else:data={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))

with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1700,'height':1000});errors=[]
 page.set_default_timeout(15000)
 page.on('pageerror',lambda error:errors.append(str(error)))
 page.add_init_script("localStorage.setItem('user_id','report-validation-demo')")
 page.route(re.compile(r'^http://localhost:3000/api/'),api)
 page.route(BASE+'/report-validation-check',lambda route:route.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/report-validation-check')
 page.get_by_role('button',name='确认报告',exact=True).click()
 errors_inline=page.get_by_role('form',name='工作报告表单',exact=True).locator('.el-form-item__error')
 for text in ['订单号','项目名称','具体任务','工作量','单位','耗时']:expect(errors_inline.filter(has_text=text)).to_be_visible()
 expect(page.get_by_text('以下内容尚未填写完整，请补充后再次提交',exact=True)).to_have_count(0)
 idle=page.get_by_role('dialog',name='填写空闲时间',exact=True)
 expect(idle).not_to_be_visible()
 page.get_by_role('button',name='填写空闲时间',exact=True).click();expect(idle).not_to_be_visible()
 page.locator('.daily-report-panel').screenshot(path='tmp/report-inline-validation.png')
 for label,value in [('订单号','TP-DEMO-001'),('项目名称','演示翻译任务'),('具体任务','校对译文'),('工作量','500')]:page.get_by_role('textbox',name='第1行'+label,exact=True).fill(value)
 for label,value in [('单位','字'),('耗时','30分钟')]:
  page.get_by_role('combobox',name='第1行'+label,exact=True).click()
  page.get_by_role('option',name=value,exact=True).click()
 page.get_by_role('button',name='确认报告',exact=True).click()
 expect(idle).to_be_visible()
 idle.get_by_role('combobox',name='空闲时间耗时',exact=True).click()
 page.get_by_role('option',name='0分钟',exact=True).click()
 idle.get_by_text('本人已阅读并确认上述声明',exact=True).click()
 idle.get_by_role('button',name='确认',exact=True).click()
 page.get_by_role('button',name='确认报告',exact=True).click()
 page.get_by_role('button',name=re.compile('^(确定|确认|Confirm|OK)$')).click()
 expect(page.locator('.report-submit-notice')).to_contain_text('工作报告已保存并发送')
 assert submissions and submissions[-1]['items'][0]['duration_minutes']==30
 # Reload a confirmed report, enter its one permitted amendment, then cancel.
 finalized=True;cloud={}
 page.evaluate('localStorage.clear()');page.reload()
 page.get_by_role('button',name='修改一次',exact=True).click()
 expect(page.get_by_role('button',name='保存修改',exact=True)).to_be_visible()
 expect(page.get_by_role('button',name='取消本次修改',exact=True)).to_be_visible()
 expect(page.get_by_role('alert').filter(has_text='工作报告第一次保存后')).to_be_visible()
 page.locator('.daily-report-panel').screenshot(path=str(shots/'work-report-amendment.png'))
 page.get_by_role('textbox',name='第1行具体任务',exact=True).fill('本次不保留的修改')
 page.get_by_role('button',name='保存修改',exact=True).click()
 expect(idle).to_be_visible();idle.get_by_role('button',name='取消',exact=True).click()
 page.get_by_role('button',name='取消本次修改',exact=True).click()
 page.get_by_role('button',name=re.compile('^(确定|确认|Confirm|OK)$')).click()
 expect(page.get_by_role('button',name='修改一次',exact=True)).to_be_visible()
 expect(page.get_by_role('button',name='保存修改',exact=True)).to_have_count(0)
 expect(page.get_by_role('form',name='工作报告表单',exact=True).locator('.report-grid')).to_contain_text('已提交工作内容')
 page.reload();expect(page.get_by_role('button',name='修改一次',exact=True)).to_be_visible()
 assert not errors,errors
 browser.close()
print('PASS: all missing task fields listed before idle confirmation; valid rows enter idle; amendment cancel restores committed report and does not consume amendment')
