"""进度三区域、模型测试项目、富文本快照和回退原因，全部业务接口隔离模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/views/technology/TechnicalDevelopment.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','u1');createApp({render:()=>h(Page,{dialogOnly:true,progressMode:true,initialRoomId:'room'})}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
task=dict(id='task',task_no='DT-261217-001',name='会议功能开发',parent_id=None,content='实现音视频会议功能',executor_id='u1',executor_name='本人',revision=1,progress=10,progress_history=[],feedback=[],file_count=0,conversation=dict(room_id='room'))
writes=[];reports=[];errors=[]
def api(route):
    req=route.request;path=req.url.split('/api/',1)[1].split('?')[0]
    if path=='technical-development/tasks':result=dict(enabled=True,items=[task])
    elif path=='technical-development/people':result=dict(arrangers=[dict(id='u1',name='本人')],executors=[dict(id='u1',name='本人')])
    elif path.endswith('/report') and req.method=='GET':result=dict(report_date='2026-12-17',order_no=task['task_no'],task_name=task['name'],progress_content=task['content'],report_types=['开发任务'],quantity='',quantity_unit='',quantity_unit_other='',duration_minutes=None)
    elif path.endswith('/report'):
        reports.append(req.post_data_json);result=dict(report_date='2026-12-17',report_id='report')
    elif path.endswith('/progress'):
        data=req.post_data_json;writes.append(data);task.update(progress=data['percentage'],revision=task['revision']+1,progress_notification=dict(sent=True));result=task
    elif path.endswith('/files'):result=[]
    elif path=='technical-development/tasks/task':result=task
    else:result=dict(items=[],can_enter=True)
    route.fulfill(json=result)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1500,height=1050));page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/progress-report-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/progress-report-check')
    activity=page.get_by_role('dialog',name='具体任务与进度',exact=True);activity.get_by_role('button',name='任务进度',exact=True).click()
    summary=activity.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^简要说明$'))).locator('textarea');summary.fill('完成音频接入与测试')
    activity.get_by_role('spinbutton').fill('35')
    out=Path('frontend/public/help/20261217');out.mkdir(parents=True,exist_ok=True)
    activity.screenshot(path=str(out/'development-progress-report-entry.png'))
    activity.get_by_role('button',name='工作报告',exact=True).click();report=page.get_by_role('dialog',name='加至工作报告',exact=True)
    def field(label):return report.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+label+'$')))
    expect(field('具体任务').locator('textarea')).to_have_value('实现音视频会议功能\n完成音频接入与测试')
    expect(field('订单号').get_by_role('textbox')).to_have_value(task['task_no']);expect(field('任务/项目类型')).to_contain_text('开发任务')
    field('工作量').get_by_role('textbox').fill('1');field('单位').get_by_role('combobox').click();page.get_by_role('option',name='项',exact=True).click()
    field('耗时').get_by_role('combobox').click();page.get_by_role('option',name='30分钟',exact=True).click()
    report.screenshot(path=str(out/'development-progress-report-prefill.png'))
    report.get_by_role('button',name='确认添加',exact=True).click();expect(report).not_to_be_visible();assert reports[-1]['progress_content']=='实现音视频会议功能\n完成音频接入与测试'
    activity.get_by_role('button',name='保存进度',exact=True).click();expect(summary).to_have_value('');assert writes[-1]['content']=='完成音频接入与测试'
    activity.get_by_role('button',name='工作报告',exact=True).click();expect(field('具体任务').locator('textarea')).to_have_value('实现音视频会议功能\n完成音频接入与测试')
    report.get_by_role('button',name='取消',exact=True).click()
    assert not errors,errors
    print('prefill before and after progress save, manual remaining fields, report submit: passed');browser.close()
