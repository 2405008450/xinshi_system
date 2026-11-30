"""模拟接口：未完成任务复制/编辑/自动保存/提交/刷新，类型清空确认及单元格校验。"""
import json,re,copy
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';shots=Path('frontend/public/help/20261129');shots.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import AppForm from '/src/components/common/AppForm.vue';const app=createApp({render:()=>h(Panel,{reportDate:'2026-11-29'})});app.component('AppForm',AppForm);app.mount('#app');</script>'''.replace('VUE',json.dumps(vue))
dev=dict(source_type='manual',task_type='开发工作',task_name='演示开发任务',progress_content='完善任务表单',duration_minutes=30,display_metadata={'report_types':['开发工作'],'technical_task_id':'22222222-2222-4222-8222-222222222222','technical_task_no':'DT-DEMO-001','order_no':'DT-DEMO-001','client_name':'演示客户','quantity':2,'quantity_unit':'次'})
other=dict(source_type='manual',task_type='非项目工作',task_name='',progress_content='整理资料',duration_minutes=10,display_metadata={'report_types':['非项目工作::行政工作'],'quantity':1,'quantity_unit':'次'})
report={'report_date':'2026-11-29','status':'draft','items':[dev,other],'unfinished_tasks':[],'user_name':'演示人员'};cloud={};submissions=[]
def api(route):
 global report,cloud
 u=urlparse(route.request.url);params=parse_qs(u.query)
 if u.path.endswith('/daily-reports/preview'):data=report
 elif u.path.endswith('/editor-context'):data={'user_name':'演示人员','departments':[]}
 elif u.path.endswith('/editor-drafts'):data=cloud.get(params.get('key',[''])[0],{'payload':None,'revision':0})
 elif u.path.endswith('/editor-drafts/batch'):
  data=[]
  for entry in route.request.post_data_json['drafts']:
   saved={**entry,'revision':cloud.get(entry['key'],{}).get('revision',0)+1};cloud[entry['key']]=saved;data.append(saved)
 elif u.path.endswith('/finalize'):
  payload=route.request.post_data_json;submissions.append(copy.deepcopy(payload));report={**payload,'id':'11111111-1111-4111-8111-111111111111','report_date':'2026-11-29','status':'finalized','user_name':'演示人员'};cloud={};data=report
 elif u.path.endswith('/technical-development/tasks'):data={'items':[]}
 else:data={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1800,'height':1100});page.set_default_timeout(15000);errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.add_init_script("localStorage.setItem('user_id','unfinished-qa')")
 page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/unfinished-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/unfinished-check')
 main=page.get_by_role('form',name='工作报告表单',exact=True);pending=page.locator('.unfinished-section')
 expect(pending.get_by_role('button',name=re.compile('未完成任务'))).to_have_attribute('aria-expanded','false')
 expect(main.get_by_role('button',name='选择或新增开发任务',exact=True)).to_have_count(0)
 expect(main.get_by_role('button',name='演示开发任务',exact=True)).to_have_count(0)
 main.get_by_role('button',name='复制第1行至未完成任务',exact=True).click()
 expect(pending.get_by_role('button',name=re.compile('未完成任务'))).to_have_attribute('aria-expanded','true')
 expect(pending.get_by_role('columnheader',name='工作量',exact=True)).to_have_count(0);expect(pending.get_by_role('columnheader',name='单位',exact=True)).to_have_count(0)
 expect(pending.get_by_role('textbox',name='第1行具体任务',exact=True)).to_have_value('完善任务表单')
 pending.get_by_role('textbox',name='第1行具体任务',exact=True).fill('继续完善任务表单')
 pending.locator('.el-select__wrapper').last.click()
 options=page.get_by_role('option').all_text_contents();assert options==['10分钟内','10-30分钟','30-60分钟','1-1.5小时','1.5-2小时','2-3小时','3-5小时','5-7小时','7-10小时','10-20小时','20小时以上'],options
 page.get_by_role('option',name='1-1.5小时',exact=True).click()
 expect(page.get_by_role('option',name='1-1.5小时',exact=True)).not_to_be_visible()
 pending.screenshot(path=str(shots/'work-report-unfinished.png'))
 main.locator('.row-actions').first.screenshot(path=str(shots/'work-report-copy-unfinished.png'))
 page.wait_for_function("JSON.parse(localStorage.getItem('daily-report-form-draft:unfinished-qa:2026-11-29')||'null')?.unfinished_tasks[0]?.display_metadata.estimated_duration==='1-1.5小时'")
 page.reload();expect(pending.get_by_role('button',name=re.compile('未完成任务'))).to_contain_text('1 项');pending.get_by_role('button',name=re.compile('未完成任务')).click()
 expect(pending.locator('.el-select').last).to_contain_text('1-1.5小时')
 main.locator('.el-cascader').first.locator('.el-tag__close').first.click()
 expect(page.get_by_role('button',name='保留后续字段',exact=True)).to_be_visible()
 page.locator('.el-message-box:visible').screenshot(path=str(shots/'work-report-clear-type.png'))
 page.get_by_role('button',name='保留后续字段',exact=True).click()
 expect(main.get_by_role('textbox',name='第1行具体任务',exact=True)).to_have_value('完善任务表单')
 expect(main.get_by_role('button',name='DT-DEMO-001',exact=True)).to_be_visible()
 # Re-select development after retaining its fields; the explicit type selection opens its picker.
 control=main.locator('.el-cascader').first;control.click();control.locator('.el-cascader__search-input').fill('开发工作')
 page.locator('.el-cascader__suggestion-item').filter(has_text=re.compile('^开发工作$')).click()
 picker=page.get_by_role('dialog',name='开发工作 · 搜索技术开发任务',exact=True);picker.get_by_role('button',name='关闭',exact=True).click()
 main.locator('.el-cascader').nth(1).locator('.el-tag__close').first.click();page.get_by_role('button',name='同时清空',exact=True).click()
 expect(main.get_by_role('textbox',name='第2行具体任务',exact=True)).to_have_value('')
 # An incomplete actual row is marked inline; there is no duplicated top error list/notice.
 main.get_by_role('textbox',name='第1行工作量',exact=True).fill('')
 page.get_by_role('button',name='确认报告',exact=True).click()
 expect(main.locator('.el-form-item__error').filter(has_text='工作量')).to_be_visible()
 expect(page.get_by_text('以下内容尚未填写完整，请补充后再次提交',exact=True)).to_have_count(0)
 expect(page.locator('.report-submit-notice')).to_have_count(0)
 expect(page.get_by_role('dialog',name='填写空闲时间',exact=True)).not_to_be_visible()
 page.locator('.daily-report-panel').screenshot(path=str(shots/'work-report-validation.png'))
 main.get_by_role('textbox',name='第1行工作量',exact=True).fill('2')
 page.get_by_role('button',name='确认报告',exact=True).click();idle=page.get_by_role('dialog',name='填写空闲时间',exact=True)
 idle.get_by_role('combobox',name='空闲时间耗时',exact=True).click();page.get_by_role('option',name='0分钟',exact=True).click();idle.get_by_text('本人已阅读并确认上述声明',exact=True).click();idle.get_by_role('button',name='确认',exact=True).click()
 page.get_by_role('button',name='确认报告',exact=True).click();page.get_by_role('button',name=re.compile('^(确定|确认|Confirm|OK)$')).click()
 expect(page.locator('.report-submit-notice')).to_contain_text('工作报告已保存并发送')
 payload=submissions[-1];assert len(payload['items'])==1 and payload['items'][0]['duration_minutes']==30
 assert len(payload['unfinished_tasks'])==1 and 'quantity' not in payload['unfinished_tasks'][0]['display_metadata']
 page.reload();pending.get_by_role('button',name=re.compile('未完成任务')).click();expect(pending).to_contain_text('1-1.5小时')
 assert not errors,errors;browser.close()
print('PASS: unfinished tasks copy five fields only, 11 estimates, draft/reload/submit, no actual totals; inline-only errors; clear-type keep/clear; development duplicate entries removed')
