"""当前报告全内容检索回归；模拟业务API，使用演示数据截图。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
def row(key,content):return {'id':key,'source_type':'manual','task_type':'非项目工作','task_name':'演示任务','progress_content':content,'duration_minutes':30,'display_metadata':{'_feedback_key':key,'report_types':['非项目工作'],'client_name':'演示客户','quantity':3,'quantity_unit':'份'}}
report={'user_name':'演示人员','report_date':'2026-12-11','supplemental_note':'待确认补充附件','items':[row('a','核对交付资料'),row('b','整理归档记录')],'unfinished_tasks':[row('todo','下周计划联络')],'idle_minutes':20}
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h} from VUE;import Snapshot from '/src/views/schedule/components/ReportSnapshot.vue';import AppForm from '/src/components/common/AppForm.vue';createApp({render:()=>h(Snapshot,{report:REPORT})}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('REPORT',json.dumps(report,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1500,'height':1100});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.route(re.compile(BASE+r'/api/'),lambda r:r.fulfill(content_type='application/json',body='{"items":[],"total":0}'))
 page.route(BASE+'/report-content-search-check',lambda r:r.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/report-content-search-check')
 items=page.locator('article[data-search-item-index]:visible');expect(items).to_have_count(2)
 search=page.get_by_role('textbox',name='搜索本报告全部内容',exact=True)
 search.fill('客户 交付 3 份');expect(items).to_have_count(1)
 expect(items.first).to_contain_text('核对交付资料')
 out=Path('frontend/public/help/20261212');out.mkdir(parents=True,exist_ok=True)
 page.screenshot(path=str(out/'report-full-content-search.png'),animations='disabled')
 search.fill('不存在');search.press('Enter');expect(items).to_have_count(0)
 search.fill('附件');page.get_by_role('button',name='查询',exact=True).click();expect(items).to_have_count(2)
 search.fill('下周 联络');search.press('Enter')
 expect(page.locator('.snapshot-unfinished')).to_be_visible()
 expect(page.locator('.snapshot-unfinished').get_by_role('button',name='查看任务：下周计划联络',exact=True)).to_be_visible()
 expect(items).to_have_count(0)
 page.get_by_role('button',name='重置',exact=True).click();expect(items).to_have_count(2);expect(search).to_have_value('')
 search.fill('归档');expect(items).to_have_count(1)
 search.fill('');expect(items).to_have_count(2)
 assert not errors,errors
 print('PASS: 跨字段多词检索、具体任务、报告补充说明、未完成任务展开、回车/查询/400ms自动查询、重置及清空')
 browser.close()
