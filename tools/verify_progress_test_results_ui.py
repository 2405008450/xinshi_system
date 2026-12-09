"""进度三区域、模型测试项目、富文本快照和回退原因，全部业务接口隔离模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/views/technology/TechnicalDevelopment.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','u1');createApp({render:()=>h(Page,{dialogOnly:true,progressMode:true,initialRoomId:'room'})}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
models=[dict(vendor='演示厂商',subject_name='模型A',parameters='32B',description='模型说明A'),dict(vendor='另一厂商',subject_name='模型B',parameters='7B',description='模型说明B')]
task=dict(id='task',task_no='TT-261209-001.001',name='文档测试',parent_id=None,content='测试表格与文档',executor_id='u1',executor_name='本人',revision=1,progress=50,progress_history=[],feedback=[],file_count=0,research=dict(category='research',task_type='模型测试',models=models),conversation=dict(room_id='room'))
files=[];writes=[];errors=[]
def api(route):
    req=route.request;path=req.url.split('/api/',1)[1].split('?',1)[0]
    if path=='technical-development/tasks':result=dict(enabled=True,items=[task])
    elif path=='technical-development/people':result=dict(arrangers=[dict(id='u1',name='本人')],executors=[dict(id='u1',name='本人')])
    elif path.endswith('/progress'):
        data=req.post_data_json;writes.append(data);task['progress_history'].insert(0,dict(id=str(len(writes)),previous_percentage=task['progress'],percentage=data['percentage'],content=data['content'],reason=data['reason'],test_details=data['test_details'],author_name='本人',created_at='2026-12-09T18:00:00+08:00'));task.update(progress=data['percentage'],revision=task['revision']+1);result=task
    elif path.endswith('/files'):
        if req.method=='POST':files.append(dict(id='file1',file_name='测试数据.csv',size=20));task['file_count']=len(files)
        result=files
    elif path=='technical-development/tasks/task':result=task
    else:result=dict(items=[],can_enter=True)
    route.fulfill(json=result)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1680,height=1080));page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/progress-results-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/progress-results-check')
    activity=page.get_by_role('dialog',name='具体任务与进度',exact=True);activity.get_by_role('button',name='任务进度',exact=True).click()
    expect(activity.get_by_text('修改原因',exact=True)).to_have_count(0)
    summary=activity.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^简要说明$'))).locator('textarea');expect(summary).to_have_attribute('rows','2');summary.fill('初步测试结果')
    activity.get_by_role('button',name=re.compile('编辑测试情况')).click();details=page.get_by_role('dialog',name='具体情况',exact=True)
    details.locator('.el-dialog__header').hover(position=dict(x=60,y=8));box=details.locator('.el-dialog');start=box.bounding_box();header=details.locator('.el-dialog__header').bounding_box();x=header['x']+60;y=header['y']+8
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+40,y+30,steps=8);page.mouse.up();assert box.bounding_box()['y']>start['y']+20
    header=details.locator('.el-dialog__header').bounding_box();page.mouse.move(header['x']+60,header['y']+8);page.mouse.down();page.mouse.move(-500,-500,steps=8);page.mouse.up();assert box.bounding_box()['x']>=0 and box.bounding_box()['y']>=0
    details.get_by_role('button',name='完成并返回',exact=True).click();activity.get_by_role('button',name=re.compile('编辑测试情况')).click();details.locator('.el-dialog__header').hover(position=dict(x=60,y=8));reset=box.bounding_box();assert abs(reset['x']-start['x'])<3 and abs(reset['y']-start['y'])<3
    expect(details.locator('.el-table__body-wrapper tbody tr')).to_have_count(2)
    details.get_by_role('button',name='模型A',exact=True).click();expect(page.get_by_text('模型说明A',exact=True)).to_be_visible();details.locator('.el-dialog__header').click(position=dict(x=80,y=40))
    details.get_by_role('textbox',name='测试项目',exact=True).first.fill('文档解析')
    details.get_by_role('button',name='编辑测试表现',exact=True).first.click();editor=details.locator('[contenteditable=true]');editor.fill('表现良好，表格完整');editor.press('Control+A');details.get_by_role('button',name='加粗',exact=True).click();details.get_by_role('button',name='红字',exact=True).click();details.get_by_role('button',name='黄色高亮',exact=True).click()
    details.get_by_role('button',name='增加项目',exact=True).first.click();expect(details.get_by_role('textbox',name='测试项目',exact=True)).to_have_count(3);details.get_by_role('textbox',name='测试项目',exact=True).last.fill('图片识别')
    out=Path('frontend/public/help/20261209');out.mkdir(parents=True,exist_ok=True);details.screenshot(path=str(out/'technical-test-results-table.png'))
    details.get_by_role('button',name='完成并返回',exact=True).click();expect(details).not_to_be_visible()
    activity.get_by_role('button',name='上传文件 / 查看',exact=False).click();page.locator('input[type=file][hidden]').set_input_files(dict(name='测试数据.csv',mimeType='text/csv',buffer=b'a,b\n1,2'));expect(page.get_by_role('button',name='测试数据.csv',exact=True)).to_be_visible();activity.locator('.el-dialog__header').click(position=dict(x=80,y=40))
    activity.get_by_role('spinbutton').fill('60');activity.get_by_role('button',name='保存进度',exact=True).click();expect(activity.get_by_role('button',name='保存进度',exact=True)).to_be_enabled();assert len(writes[0]['test_details'])==3
    marks=writes[0]['test_details'][0]['performance']['content'][0]['content'][0]['marks'];assert {'bold','textColor','highlight'}<={mark['type'] for mark in marks}
    activity.get_by_role('button',name='更新情况（1）',exact=True).click();activity.get_by_role('button',name='查看具体情况（3 个项目）',exact=True).click();history=page.get_by_role('dialog',name='历史测试情况',exact=True);expect(history).to_contain_text('表现良好');history.get_by_role('button',name='关闭',exact=True).click()
    activity.get_by_role('spinbutton').fill('40');activity.get_by_role('button',name='保存进度',exact=True).click();reason=page.get_by_role('dialog',name='进度回退原因',exact=True);reason.get_by_role('textbox').fill('复测发现缺陷');reason.get_by_role('button',name='确认保存',exact=True).click();expect(activity.get_by_role('button',name='保存进度',exact=True)).to_be_enabled();assert writes[-1]['reason']=='复测发现缺陷'
    activity.screenshot(path=str(out/'technical-progress-three-regions.png'));assert not errors,errors
    print(json.dumps(dict(three_regions=True,models_auto=True,model_popover=True,multiple_projects=True,rich_marks=True,files=True,history_snapshot=True,rollback_prompt=True,page_errors=errors)));browser.close()
