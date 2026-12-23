"""晚餐填写／本机云端草稿／确认和行政周月统计，全部接口模拟。"""
import copy,json,re
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
shots=Path('frontend/public/help/20261129')
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
def html(component,props='{}'):
    return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Component from COMPONENT;import AppForm from '/src/components/common/AppForm.vue';import {ElConfigProvider} from '/node_modules/.vite/deps/element-plus.js';import zhCn from '/node_modules/element-plus/es/locale/lang/zh-cn.mjs';const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:Component}]});const app=createApp({render:()=>h(ElConfigProvider,{locale:zhCn},()=>h(Component,PROPS))});app.use(router);app.component('AppForm',AppForm);await router.isReady();app.mount('#app');</script>'''.replace('VUE',json.dumps(vue)).replace('COMPONENT',json.dumps('/src/views/schedule/components/'+component+'.vue')).replace('PROPS',props)
report={'report_date':'2026-11-29','status':'draft','idle_minutes':15,'idle_declaration_confirmed':True,'items':[dict(source_type='manual',task_type='非项目工作',task_name='',progress_content='整理行政资料',duration_minutes=30,display_metadata={'report_types':['非项目工作::行政工作'],'quantity':1,'quantity_unit':'次'})],'unfinished_tasks':[],'user_name':'演示人员','dinner':None}
cloud={};submissions=[];statistics_requests=[]
def api(route):
    global report,cloud
    u=urlparse(route.request.url);params=parse_qs(u.query)
    if u.path.endswith('/preview'):data=report
    elif u.path.endswith('/editor-context'):data={'user_name':'演示人员','departments':[]}
    elif u.path.endswith('/editor-drafts'):data=cloud.get(params.get('key',[''])[0],{'payload':None,'revision':0})
    elif u.path.endswith('/editor-drafts/batch'):
        data=[]
        for entry in route.request.post_data_json['drafts']:
            saved={**entry,'revision':cloud.get(entry['key'],{}).get('revision',0)+1};cloud[entry['key']]=saved;data.append(saved)
    elif u.path.endswith('/finalize'):
        payload=route.request.post_data_json;submissions.append(copy.deepcopy(payload));report={**payload,'id':'11111111-1111-4111-8111-111111111111','report_date':'2026-11-29','status':'finalized','user_name':'演示人员','dinner':{**payload['dinner'],'minutes':35}};cloud={};data=report
    elif u.path.endswith('/dinner-statistics'):
        statistics_requests.append(params);data={'date_from':'2026-11-23','date_to':'2026-11-29','total':1,'items':[{'id':'demo','name':'演示人员','department_name':'行政与财务部','eaten_days':2,'dinner_minutes':65,'missing_count':1,'days':[{'date':'2026-11-28','eaten':True,'start':'18:30','end':'19:00','minutes':30},{'date':'2026-11-29','eaten':True,'start':'18:30','end':'19:05','minutes':35},{'date':'2026-11-27','eaten':None}]}],'basis':'按已确认报告的归属日期统计，历史未记录单独列示。'}
    elif u.path.endswith('/review-directory'):data={'can_manage_dinner':True,'can_statistics':True,'people':[],'departments':[]}
    elif u.path.endswith('/received'):data={'items':[],'total':0}
    else:data={'items':[],'total':0}
    route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1500,'height':1000});errors=[]
    page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("localStorage.setItem('user_id','dinner-demo')")
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.route(BASE+'/dinner-check',lambda r:r.fulfill(content_type='text/html',body=html('DailyReportPanel',"{reportDate:'2026-11-29'}")))
    page.route(BASE+'/dinner-statistics-check',lambda r:r.fulfill(content_type='text/html',body=html('ReportDinnerStatistics','{standalone:true}')))
    page.route(BASE+'/dinner-received-check',lambda r:r.fulfill(content_type='text/html',body=html('ReceivedWorkReports')))
    page.route(BASE+'/dinner-attendance-check',lambda r:r.fulfill(content_type='text/html',body=html('AttendanceOverview','{admin:true}')))
    page.goto(BASE+'/dinner-check');form=page.get_by_role('form',name='晚餐时间表单',exact=True)
    form.locator('.el-radio').filter(has_text='有').click()
    page.get_by_role('button',name='确认报告',exact=True).click()
    expect(form).to_contain_text('请选择晚餐开始时间');assert not submissions
    start=form.get_by_placeholder('请选择开始时间',exact=True);end=form.get_by_placeholder('请选择结束时间',exact=True)
    start.fill('18:30');start.press('Tab');end.fill('18:20');end.press('Tab')
    page.get_by_role('button',name='确认报告',exact=True).click();expect(form).to_contain_text('晚餐结束时间须晚于开始时间')
    end.fill('19:05');end.press('Tab');expect(form).to_contain_text('35分钟')
    page.wait_for_function("JSON.parse(localStorage.getItem('daily-report-form-draft:dinner-demo:2026-11-29')||'null')?.dinner?.end==='19:05'")
    page.reload();expect(page.get_by_role('form',name='晚餐时间表单')).to_contain_text('35分钟')
    page.wait_for_timeout(3400)
    assert any(entry.get('payload',{}).get('dinner',{}).get('end')=='19:05' for entry in cloud.values()),cloud
    page.get_by_role('form',name='晚餐时间表单').screenshot(path=str(shots/'work-report-dinner.png'))
    page.get_by_role('button',name='确认报告',exact=True).click();page.get_by_role('button',name=re.compile(r'^(确定|OK)$')).click()
    expect(page.get_by_role('form',name='晚餐时间表单')).to_contain_text('有用晚餐')
    assert submissions[-1]['dinner']['end']=='19:05'
    page.goto(BASE+'/dinner-statistics-check');expect(page.get_by_role('cell',name='2 次',exact=True)).to_be_visible();expect(page.get_by_role('cell',name='1小时5分钟',exact=True)).to_be_visible()
    page.screenshot(path=str(shots/'work-report-dinner-statistics.png'),clip={'x':16,'y':16,'width':1468,'height':460})
    page.get_by_text('每月',exact=True).click();page.wait_for_timeout(200);assert statistics_requests[-1]['period']==['month']
    page.get_by_role('textbox',name='晚餐统计人员搜索',exact=True).fill('演示 人员');page.wait_for_timeout(650);assert statistics_requests[-1]['keyword']==['演示 人员']
    page.goto(BASE+'/dinner-received-check');page.get_by_role('tab',name='晚餐时间统计',exact=True).click();page.locator('.el-tabs__header').first.screenshot(path=str(shots/'work-report-dinner-report-entry.png'));expect(page.get_by_role('cell',name='2 次',exact=True)).to_be_visible()
    page.goto(BASE+'/dinner-attendance-check');page.get_by_role('button',name='晚餐时间统计',exact=True).click();page.get_by_role('button',name='晚餐时间统计',exact=True).screenshot(path=str(shots/'work-report-dinner-attendance-entry.png'));expect(page.get_by_role('cell',name='2 次',exact=True)).to_be_visible()
    assert not errors,errors;browser.close()
print('PASS: dinner required times/order, local and cloud drafts, reload/finalize, week/month counts and totals, report and attendance entries')
