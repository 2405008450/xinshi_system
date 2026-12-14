"""工作报告设置、跨日未完成任务和分类入口；所有业务API使用隔离模拟。"""
import json,re
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
OUT=Path('frontend/public/help/20261214');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h,ref} from VUE;import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import AppForm from '/src/components/common/AppForm.vue';createApp({setup(){const day=ref('2026-12-14');return()=>h(Panel,{reportDate:day.value,'onUpdate:reportDate':value=>day.value=value})}}).component('AppForm',AppForm).mount('#app')</script>'''.replace('VUE',json.dumps(vue))
def task(key,text):
 return {'key':key,'source_type':'manual','task_type':'非项目工作','task_name':'','progress_content':text,'display_metadata':{'report_types':['非项目工作'],'unfinished_identity':key,'estimated_duration':'10-30分钟'}}
drafts={};calls=[];common=[]
def api(route):
 request=route.request;url=urlsplit(request.url);path=url.path;params=parse_qs(url.query)
 if path.endswith('/daily-reports/preview'):
  day=params['report_date'][0]
  result={'report_date':day,'status':'draft','items':[],'unfinished_tasks':[task('own','今日已有任务')] if day=='2026-12-14' else [task('previous','昨日未完成资料核对')],'idle_minutes':0,'idle_declaration_confirmed':True,'dinner':None}
 elif path.endswith('/unfinished-carryover'):
  calls.append(params['report_date'][0]);result={'source_date':'2026-12-13','tasks':[task('previous','昨日未完成资料核对')]}
 elif path.endswith('/editor-context'):
  result={'user_name':'演示人员','departments':[],'work_categories':{'财务工作':['新咨询受理与跟进'],'非项目工作':['日常整理']},'common_types':common,'category_storage_ready':True}
 elif path.endswith('/common-types'):
  common[:]=request.post_data_json['paths'];result={'paths':common}
 elif path.endswith('/editor-drafts/batch'):
  result=[]
  for row in request.post_data_json['drafts']:
   key=(row['namespace'],row['key']);previous=drafts.get(key,{});revision=previous.get('revision',0)+1
   drafts[key]={'payload':row['payload'],'revision':revision,'updated_at':'2026-12-14T16:00:00+08:00'};result.append({**row,'revision':revision})
 elif path.endswith('/editor-drafts'):
  result=drafts.get((params.get('namespace',[''])[0],params.get('key',[''])[0]),{'payload':None,'revision':0})
 else:result={'items':[],'total':0}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))

with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.clock.install(time=datetime(2026,12,14,16,0,tzinfo=timezone(timedelta(hours=8))))
 page.add_init_script("localStorage.setItem('user_id','demo-settings');localStorage.setItem('work-report-settings:demo-settings',JSON.stringify({unfinishedMode:'automatic'}))")
 page.route(re.compile(BASE+r'/api/'),api);page.route(BASE+'/report-settings-check',lambda r:r.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/report-settings-check')
 pending=page.locator('.unfinished-section');expect(pending.get_by_role('button',name=re.compile('未完成任务.*2 项'))).to_be_visible()
 pending.get_by_role('button',name=re.compile('未完成任务')).click()
 expect(pending.get_by_role('textbox',name='第2行具体任务',exact=True)).to_have_value('昨日未完成资料核对')
 pending.get_by_role('button',name='删除第2行',exact=True).click()
 page.get_by_role('button',name='确认删除',exact=True).click();page.wait_for_timeout(600)
 page.reload();expect(pending.get_by_role('button',name=re.compile('未完成任务.*1 项'))).to_be_visible()
 assert len(calls)==1,'刷新不得重新拉回删除任务'
 page.get_by_role('button',name='帮助',exact=True).click()
 help=page.get_by_role('dialog',name='工作报告帮助',exact=True);expect(help).to_be_visible()
 help.get_by_role('button',name='设置',exact=True).click()
 settings=help.locator('.work-report-settings');expect(settings.get_by_text('未完成任务延续方式',exact=True)).to_be_visible()
 settings.get_by_role('radio',name='方式一：随复制工作报告带入',exact=True).locator('..').click()
 assert page.evaluate("JSON.parse(localStorage.getItem('work-report-settings:demo-settings')).unfinishedMode")=='copy'
 expect(settings.get_by_role('button',name='整理选项',exact=True)).to_be_visible()
 settings.get_by_role('tab',name='全部常用任务/项目类型').click()
 settings.get_by_placeholder('跨级搜索，空格分隔多个词').fill('财务 新咨询')
 settings.get_by_role('checkbox',name='财务工作 / 新咨询受理与跟进',exact=True).locator('..').click()
 settings.get_by_role('button',name='将所选加入我的常用',exact=True).click()
 expect(settings.get_by_role('tab',name='我的常用任务/项目类型')).to_have_attribute('aria-selected','true')
 settings.get_by_placeholder('跨级搜索，空格分隔多个词').clear()
 settings.get_by_role('checkbox',name='下次打开保持本次关闭状态',exact=True).locator('..').click()
 settings.get_by_role('checkbox',name='显示隐藏选项',exact=True).locator('..').click()
 page.screenshot(path=str(OUT/'report-settings.png'),animations='disabled')
 # 新增自定义分类仍可打开，嵌套窗口可拖动、关闭并恢复初始位置。
 settings.get_by_role('button',name='新增自定义分类',exact=True).click()
 custom=page.get_by_role('dialog',name='新增自定义分类',exact=True);expect(custom).to_be_visible()
 page.wait_for_timeout(400)
 box=custom.locator('.el-dialog').bounding_box();header=custom.locator('.app-window-drag-strip');point=header.bounding_box()
 page.mouse.move(point['x']+120,point['y']+point['height']/2);page.mouse.down();page.mouse.move(point['x']+160,point['y']+point['height']/2+35,steps=8);page.mouse.up()
 moved=custom.locator('.el-dialog').bounding_box();assert abs(moved['x']-box['x'])>10
 custom.get_by_role('button',name='取消',exact=True).click()
 settings.get_by_role('button',name='新增自定义分类',exact=True).click();expect(custom).to_be_visible();assert abs(custom.locator('.el-dialog').bounding_box()['x']-box['x'])<4
 custom.get_by_role('button',name='取消',exact=True).click()
 help.get_by_role('button',name='关闭',exact=True).last.click()
 page.get_by_role('form',name='工作报告表单',exact=True).get_by_role('button',name='第1行任务类型',exact=True).click()
 picker=page.locator('.report-type-selector-popover[aria-hidden=false]');expect(picker).to_be_visible()
 expect(picker.get_by_role('tab',name='我的常用任务/项目类型')).to_be_visible()
 expect(picker.get_by_role('tab',name='全部常用任务/项目类型')).to_be_visible()
 expect(picker.get_by_role('button',name='新增自定义分类',exact=True)).to_be_visible()
 expect(picker.get_by_role('button',name='整理选项',exact=True)).to_have_count(0)
 expect(picker.get_by_role('checkbox',name='下次打开保持本次关闭状态',exact=True)).to_have_count(0)
 page.screenshot(path=str(OUT/'report-type-picker.png'),animations='disabled')
 picker.get_by_role('button',name='取消',exact=True).click()
 # 手动复制仅含未完成任务的昨日记录，今日原有任务保留。
 page.get_by_role('button',name='复制工作报告至今日',exact=True).click()
 copy=page.get_by_role('dialog',name='复制工作报告至今日',exact=True)
 copy.get_by_role('button',name='复制至今日',exact=True).click()
 expect(pending.get_by_role('button',name=re.compile('未完成任务.*2 项'))).to_be_visible()
 # 小屏下帮助设置内部滚动，关闭始终可见。
 page.set_viewport_size({'width':800,'height':650})
 page.get_by_role('button',name='帮助',exact=True).click()
 help.get_by_role('button',name='设置',exact=True).click()
 expect(help.get_by_role('button',name='关闭',exact=True).last).to_be_in_viewport()
 help.locator('.work-report-settings').evaluate('e=>e.scrollTop=e.scrollHeight')
 expect(help.get_by_role('button',name='关闭',exact=True).last).to_be_in_viewport()
 assert not errors,errors
 print('PASS: 自动延续保留今日任务、刷新不复活、模式设置、四项设置迁移、加入常用、保留页签和自定义、嵌套弹窗拖动与复位')
 browser.close()
