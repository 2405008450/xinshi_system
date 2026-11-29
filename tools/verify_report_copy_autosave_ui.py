"""工作报告复制叠加、400ms 本机草稿及云端同步回归；全部 API 模拟。"""
import json,re
from pathlib import Path
shots=Path("frontend/public/help/20261129");shots.mkdir(parents=True,exist_ok=True)
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import AppForm from '/src/components/common/AppForm.vue';const app=createApp({setup(){const day=ref('2026-11-29');return()=>h(Panel,{reportDate:day.value,'onUpdate:reportDate':value=>day.value=value})}});app.component('AppForm',AppForm);app.mount('#app');</script>'''.replace('VUE',json.dumps(vue))
def task(content):return dict(source_type='manual',task_type='非项目工作',task_name='',progress_content=content,duration_minutes=5,display_metadata={'report_types':['非项目工作::行政工作'],'quantity':1,'quantity_unit':'次'})
cloud={};batches=[]
def api(route):
 url=urlparse(route.request.url);params=parse_qs(url.query)
 if url.path.endswith('/daily-reports/preview'):
  day=params['report_date'][0];data={'report_date':day,'status':'draft','items':[task('今日已有任务' if day=='2026-11-29' else '历史任务'+day)]}
 elif url.path.endswith('/editor-context'):data={'user_name':'测试','departments':[]}
 elif url.path.endswith('/editor-drafts'):
  key=params.get('key',[''])[0];data=cloud.get(key,{'payload':None,'revision':0})
 elif url.path.endswith('/editor-drafts/batch'):
  data=[]
  for entry in route.request.post_data_json['drafts']:
   batches.append(entry);record={**entry,'revision':len(batches),'updated_at':'2026-11-29T14:00:00+08:00'};cloud[entry['key']]=record;data.append(record)
 else:data={}
 route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1800,'height':1100});errors=[]
 page.set_default_timeout(15000)
 page.on('pageerror',lambda err:errors.append(str(err)))
 page.add_init_script("const OriginalDate=Date,offset=Date.parse('2026-11-29T14:00:00+08:00')-Date.now();window.Date=class extends OriginalDate{constructor(...args){super(...(args.length?args:[OriginalDate.now()+offset]))}static now(){return OriginalDate.now()+offset}}")
 page.add_init_script("localStorage.setItem('user_id','copy-qa')")
 page.route(re.compile(r'^http://localhost:3000/api/'),api)
 page.route(BASE+'/copy-report-check',lambda route:route.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/copy-report-check')
 expect(page.locator('[data-report-row]')).to_have_count(1)
 expect(page.get_by_role('button',name='保存草稿',exact=True)).to_have_count(0)
 page.get_by_role('button',name='帮助',exact=True).click()
 help=page.get_by_role('dialog',name='工作报告帮助',exact=True)
 expect(help).to_contain_text('必须按今日实际情况逐项修改')
 body=help.locator('.help-content')
 assert body.evaluate('el=>el.scrollHeight>el.clientHeight'), 'Help content must scroll independently'
 help.get_by_role('button',name='多关键词模糊搜索',exact=True).click()
 page.wait_for_function("document.querySelector('.work-report-help .help-content').scrollTop>100")
 expect(help.get_by_role('button',name='多关键词模糊搜索',exact=True)).to_have_attribute('aria-current','location')
 page.set_viewport_size({'width':800,'height':600})
 help.get_by_role('button',name='任务类型、项目搜索与必填字段',exact=True).click()
 page.wait_for_function("Math.abs(document.getElementById('work-report-help-report-types').getBoundingClientRect().top-document.querySelector('.work-report-help .help-content').getBoundingClientRect().top)<40")
 footer=help.get_by_role('button',name='关闭',exact=True)
 assert footer.bounding_box()['y']+footer.bounding_box()['height']<=600
 help.locator('.help-content').screenshot(path='tmp/work-report-help-navigation.png')
 footer.click()
 page.set_viewport_size({'width':1800,'height':1100})
 expect(page.locator('.toolbar-actions').get_by_role('button',name='新增一行',exact=True)).to_have_count(0)
 page.locator('.report-identity').screenshot(path=str(shots/'work-report-date.png'))
 page.locator('.report-toolbar').screenshot(path=str(shots/'work-report-toolbar.png'))
 content=page.get_by_role('textbox',name='第1行具体任务',exact=True)
 content.fill('今日手工内容')
 content.press('Tab')
 try:page.wait_for_function("JSON.parse(localStorage.getItem('daily-report-form-draft:copy-qa:2026-11-29')||'null')?.items[0].progress_content==='今日手工内容'",timeout=5000)
 except Exception:
  print('ERRORS',errors,'STORE',page.evaluate('({...localStorage})'),'STATE',page.locator('.report-autosave-state').inner_text(),'SETUP',page.locator('.daily-report-panel').evaluate('el=>{const s=el.__vueParentComponent.setupState;return {dirty:s.dirtyCount,editable:s.editable,loaded:s.loadedDate,date:s.reportDate,loading:s.loading,report:s.report,sheet:s.sheetRef?.getRows()}}'),flush=True)
  raise
 page.get_by_role('button',name='复制工作报告至今日',exact=True).click()
 dialog=page.get_by_role('dialog',name='复制工作报告至今日',exact=True)
 expect(dialog.get_by_role('combobox',name='复制来源日期')).to_have_value('2026-11-28')
 expect(dialog).to_contain_text('不会覆盖今日内容')
 dialog.locator('.el-dialog').screenshot(path=str(shots/'work-report-copy.png'))
 dialog.get_by_role('button',name='复制至今日',exact=True).click()
 expect(page.locator('[data-report-row]')).to_have_count(2)
 expect(content).to_have_value('今日手工内容')
 expect(page.get_by_role('textbox',name='第2行具体任务',exact=True)).to_have_value('历史任务2026-11-28')
 page.get_by_role('button',name='上一日',exact=True).click()
 expect(page.get_by_role('button',name='复制本日报告至今日',exact=True)).to_have_count(0)
 page.get_by_role('button',name='复制工作报告至今日',exact=True).click()
 dialog.get_by_text('当前界面的工作报告',exact=True).click()
 expect(dialog).to_contain_text('当前报告日期：2026-11-28')
 dialog.get_by_role('button',name='复制至今日',exact=True).click()
 expect(page.locator('[data-report-row]')).to_have_count(3)
 expect(content).to_have_value('今日手工内容')
 page.wait_for_function("document.querySelector('.report-autosave-state')?.textContent.trim()==='草稿已同步云端'")
 assert any(len(entry['payload'].get('items',[]))==3 for entry in batches),batches
 page.reload();expect(page.locator('[data-report-row]')).to_have_count(3)
 expect(content).to_have_value('今日手工内容')
 assert not errors,errors
 browser.close()
print('PASS: copy yesterday/date/report to today appends, existing work retained, local draft, cloud sync, refresh and no manual save button')
