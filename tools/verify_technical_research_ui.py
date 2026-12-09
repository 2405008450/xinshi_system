"""模型与Agent及合并任务进度弹窗验收，业务请求全部模拟拦截。"""
import json,re,sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
SHOTS=Path('scratch/technical-research-ui');SHOTS.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/components/chat/ChatTechnologyManagementDialog.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','u1');createApp({render:()=>h(Page)}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
def task(uid,number,name,content,**extra):
    return dict(id=uid,task_no=number,name=name,content=content,parent_id=None,arranger_id='u1',arranger_name='本人',executor_id='u1',executor_name='本人',progress=50,progress_updated_at=None,due_at=None,completed_on=None,on_time=None,completion_enabled=True,revision=1,progress_history=[],feedback=[],adjustment='',notes='',**extra)
dt=task('dt','DT-261206-001','开发任务','技术开发的具体任务')
saved=None;other=None;writes=[];errors=[];files=[];number_reservations=[];children={}
def api(route):
    global saved,other
    request=route.request;parsed=urlparse(request.url);path=parsed.path
    if path=='/api/business-numbers/reserve':
        number_reservations.append(request.post_data_json)
        route.fulfill(status=422,json=dict(detail=[dict(type='missing',loc=['body','kind'],msg='此字段为必填项')]))
        return
    if path=='/api/technical-development/tasks':
        if request.method=='POST':
            data=request.post_data_json;writes.append(data)
            if data.get('parent_id'):
                uid=data['parent_id']+'-child';result={**task(uid,('TT-261206-002' if data['research']['category']=='other' else 'TT-261206-001')+'.001',data['name'],data['content']),**data};children[uid]=result
            elif data.get('research',{}).get('category')=='other':other={**task('other','TT-261206-002',data['name'],data['content']),**data};result=other
            else:saved={**task('tt','TT-261206-001',data['name'],data['content']),**data};result=saved
        else:
            scope=parse_qs(parsed.query).get('scope',['all'])[0]
            result=dict(enabled=True,items=([dt] if scope in ('all','development') else [])+([saved] if saved and scope in ('all','research') else [])+([other] if other and scope in ('all','other') else [])+[item for item in children.values() if scope=='all' or item['research']['category']==scope])
    elif path=='/api/technical-development/people':result=dict(arrangers=[dict(id='u1',name='本人')],executors=[dict(id='u1',name='本人')])
    elif path=='/api/technical-development/access':result=dict(can_enter=True)
    elif path=='/api/technical-development/tasks/tt':
        if request.method=='PUT': saved.update(request.post_data_json);saved['revision']+=1
        result=saved
    elif path.rsplit('/',1)[-1] in children:
        result=children[path.rsplit('/',1)[-1]]
        if request.method=='PUT':result.update(request.post_data_json);result['revision']+=1
    elif path=='/api/technical-development/tasks/dt':result=dt
    elif path=='/api/technical-development/tasks/other':result=other
    elif path=='/api/technical-development/tasks/tt/files':
        if request.method=='POST':files.append(dict(id='file1',file_name='测试.txt'));saved['file_count']=len(files)
        result=files
    else:result=dict(items=[],ready=False)
    route.fulfill(json=result)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1700,height=1100));page.set_default_timeout(15000);page.on('pageerror',lambda error:errors.append(str(error)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/research-ui-check',lambda route:route.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/research-ui-check')
    page.get_by_role('tab',name='模型与Agent',exact=True).click()
    panel=page.locator('#pane-research')
    panel.get_by_role('button',name='新增任务',exact=True).click()
    editor=page.get_by_role('dialog',name='新增模型与Agent任务',exact=True)
    def field(label):return editor.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+re.escape(label)+'$')))
    expect(field('任务编号').locator('input')).to_have_value('保存后自动生成 TT 编号')
    def select_research_path(parts):
        editor.get_by_role('button',name='选择任务名称',exact=True).click()
        cascade=page.locator('.research-task-cascade:visible');cascade.get_by_role('button',name=parts[0],exact=True).click()
        for level,value in enumerate(parts[1:],2):
            title='二级任务' if level==2 else '三级任务'
            cascade.get_by_role('textbox',name='自定义'+title,exact=True).fill(value);cascade.get_by_role('button',name='添加'+title,exact=True).click()
        page.locator('.task-cascade-footer:visible').get_by_role('button',name='确定',exact=True).click()
    select_research_path(['模型研究与测试'])
    expect(field('模型厂商')).to_have_count(0)
    field('具体任务').locator('textarea').fill('研究推理效果')
    field('反馈后调整').locator('textarea').fill('按测试结果调整')
    field('备注').locator('textarea').fill('研究任务备注')
    field('安排人').locator('.el-select').click();page.get_by_role('option',name='本人',exact=True).last.click();page.keyboard.press('Escape')
    field('预定完成时间').locator('input').fill('2026-12-31 10:00:00');field('预定完成时间').locator('input').press('Tab')
    field('执行人').locator('.el-select').click();page.get_by_role('option',name='本人',exact=True).last.click();page.keyboard.press('Escape')
    dirty=page.evaluate("""async()=>{const {windowUnsavedItems}=await import(performance.getEntriesByType('resource').map(x=>x.name).find(x=>x.includes('/src/utils/windowUnsavedState.js?t='))||'/src/utils/windowUnsavedState.js');return windowUnsavedItems(document.querySelector('.technical-task-dialog')).map(item=>item.label)}""")
    for label in ['具体任务','安排人','执行人','预定完成时间','反馈后调整','备注']:assert label in dirty,(label,dirty)
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible()
    expect(panel.locator('.el-table__body')).to_contain_text('TT-261206-001')
    panel.locator('.task-name-edit').first.click();editor=page.get_by_role('dialog',name='编辑模型与Agent任务',exact=True)
    editor.get_by_role('button',name='新增模型',exact=True).click()
    field('模型厂商').locator('input').fill('模型厂商一');field('模型名称').locator('input').fill('模型A');field('模型参数').locator('textarea').fill('32B');field('模型简要说明').locator('textarea').fill('研究说明')
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible()
    assert saved['research']['models'][0]['subject_name']=='模型A'
    expect(panel.locator('.el-table__body')).not_to_contain_text('DT-261206-001')
    panel.get_by_role('button',name='更多操作',exact=True).first.click();page.get_by_role('menuitem',name='添加子任务',exact=True).click()
    editor=page.get_by_role('dialog',name='新增模型与Agent子任务',exact=True)
    select_research_path(['模型研究与测试','二级自定义','自定义任务'])
    field('测试环境').locator('textarea').fill('Windows GPU');field('测试说明').locator('textarea').fill('对比测试结果')
    field('执行人').locator('.el-select').click();page.get_by_role('option',name='本人',exact=True).last.click();page.keyboard.press('Escape')
    if '--screenshots' in sys.argv:editor.screenshot(path='frontend/public/help/20261207/research-add-child.png')
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible()
    assert children['tt-child']['research']['subtask']=='二级自定义' and children['tt-child']['research']['test_environment']=='Windows GPU'
    panel.get_by_role('button',name='更多操作',exact=True).nth(1).click();page.get_by_role('menuitem',name='编辑',exact=True).click()
    editor=page.get_by_role('dialog',name='编辑模型与Agent子任务',exact=True)
    expect(field('测试环境').locator('textarea')).to_have_value('Windows GPU');expect(field('测试说明').locator('textarea')).to_have_value('对比测试结果')
    editor.get_by_role('button',name='取消',exact=True).click();expect(editor).not_to_be_visible()

    panel.screenshot(path=str(SHOTS/'technical-research-list.png'))
    panel.get_by_role('button',name='点击查看具体任务与进度',exact=True).first.click()
    activity=page.get_by_role('dialog',name='具体任务与进度',exact=True);expect(activity).to_contain_text('研究推理效果')
    expect(activity.locator('.task-progress-heading')).to_contain_text('模型研究与测试')
    expect(activity.locator('.task-progress-heading')).to_contain_text('模型A · 32B')
    expect(activity.get_by_role('button',name='具体任务',exact=True)).to_have_attribute('aria-expanded','true')
    expect(activity.get_by_role('button',name='任务进度',exact=True)).to_have_attribute('aria-expanded','false')
    for label in ['子任务','测试环境','测试说明']:expect(activity.locator('.el-form-item__label').filter(has_text=re.compile('^'+label+'$'))).to_have_count(0)
    activity.screenshot(path=str(SHOTS/'technical-research-task.png'))
    activity.get_by_role('button',name='任务进度',exact=True).click()
    activity.screenshot(path=str(SHOTS/'technical-progress-update.png'))
    for label in ['具体任务','任务进度']:
        assert activity.get_by_role('button',name=label,exact=True).evaluate('(element)=>getComputedStyle(element).fontWeight')=='700'
    for label in ['进度更新','更新情况（0）']:assert activity.get_by_role('button',name=label,exact=True).evaluate('(element)=>getComputedStyle(element).fontWeight')=='400'
    activity.get_by_role('button',name='上传文件 / 查看',exact=True).click()
    page.locator('input[type=file][hidden]').set_input_files(dict(name='测试.txt',mimeType='text/plain',buffer=b'test'))
    expect(panel.locator('.task-file-count').first).to_have_text('文件：1 个')
    page.locator('.el-popover:visible').screenshot(path=str(SHOTS/'technical-task-files.png'))
    activity.get_by_role('button',name=re.compile('上传文件')).click()
    saved['progress_history']=[dict(id='history1',previous_percentage=0,percentage=50,author_name='演示人员',created_at='2026-12-06T14:00:00+08:00',content='已完成首轮测试',reason=''),dict(id='history2',previous_percentage=50,percentage=40,author_name='演示人员',created_at='2026-12-06T15:00:00+08:00',content='复查边界场景',reason='发现遗漏用例')]
    activity.get_by_role('button',name='关闭',exact=True).last.click()
    panel.get_by_role('button',name='更多操作',exact=True).first.click();page.get_by_role('menuitem',name='编辑',exact=True).click()
    editor=page.get_by_role('dialog',name='编辑模型与Agent任务',exact=True);expect(field('模型厂商').locator('input')).to_have_value('模型厂商一');expect(field('模型名称').locator('input')).to_have_value('模型A');expect(field('模型参数').locator('textarea')).to_have_value('32B')
    select_research_path(['Agent测试'])
    expect(editor.get_by_text('模型参数',exact=True)).to_have_count(0)
    field('Agent厂商').locator('input').fill('Agent厂商');field('Agent名称').locator('input').fill('AgentA');field('Agent简要说明').locator('textarea').fill('Agent说明')
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible();assert saved['research']['parameters']==''
    panel.get_by_role('button',name='点击查看具体任务与进度',exact=True).first.click()
    activity.get_by_role('button',name='任务进度',exact=True).click();activity.get_by_role('button',name='更新情况（2）',exact=True).click()
    expect(activity.locator('.task-progress-heading')).to_contain_text('AgentA')
    activity.screenshot(path=str(SHOTS/'technical-progress-history.png'))
    activity.get_by_role('button',name='关闭',exact=True).last.click()
    page.get_by_role('tab',name='其他研究与测试',exact=True).click();other_panel=page.locator('#pane-other')
    other_panel.get_by_role('button',name='新增任务',exact=True).click();editor=page.get_by_role('dialog',name='新增其他研究与测试任务',exact=True)
    expect(field('任务名称').locator('.el-select')).to_have_count(0)
    for label in ['模型信息（厂商、名称、参数）','模型厂商','模型名称','模型参数','模型简要说明']:expect(field(label)).to_have_count(0)
    field('任务名称').locator('input').fill('任意研究任务');field('具体任务').locator('textarea').fill('其他研究具体内容')
    field('执行人').locator('.el-select').click();page.get_by_role('option',name='本人',exact=True).last.click();page.keyboard.press('Escape')
    editor.screenshot(path=str(SHOTS/'other-research-create.png'))
    if '--screenshots' in sys.argv:editor.screenshot(path='frontend/public/help/20261207/other-research-simple.png')
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible()
    expect(other_panel.locator('.el-table__body')).to_contain_text('任意研究任务');expect(other_panel.locator('.el-table__body')).not_to_contain_text('TT-261206-001')
    other_panel.screenshot(path=str(SHOTS/'other-research-list.png'))
    other_panel.get_by_role('button',name='更多操作',exact=True).first.click();page.get_by_role('menuitem',name='添加子任务',exact=True).click()
    editor=page.get_by_role('dialog',name='新增其他研究与测试子任务',exact=True)
    field('任务名称').locator('input').fill('其他研究子任务');field('子任务类型').locator('.el-select').click();page.get_by_role('option',name='笔译',exact=True).click()
    field('测试环境').locator('textarea').fill('浏览器环境');field('测试说明').locator('textarea').fill('其他研究测试说明')
    field('执行人').locator('.el-select').click();page.get_by_role('option',name='本人',exact=True).last.click();page.keyboard.press('Escape')
    if '--screenshots' in sys.argv:editor.screenshot(path='frontend/public/help/20261207/other-research-add-child.png')
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible();assert children['other-child']['research']['test_notes']=='其他研究测试说明'

    page.get_by_role('tab',name='技术开发',exact=True).click();development=page.locator('#pane-development')
    expect(development.locator('.el-table__body')).to_contain_text('DT-261206-001');expect(development.locator('.el-table__body')).not_to_contain_text('TT-261206-001')
    development.get_by_role('button',name='点击查看具体任务与进度',exact=True).click();activity=page.get_by_role('dialog',name='具体任务与进度',exact=True);expect(activity).to_contain_text('技术开发的具体任务')
    expect(activity.locator('.el-form-item__label').filter(has_text=re.compile('^(子任务|测试环境|测试说明)$'))).to_have_count(0)
    assert not errors,errors
    assert not number_reservations,number_reservations
    print(json.dumps(dict(research_tab=True,six_categories=True,model_fields=True,agent_fields=True,tt_number=True,separate_lists=True,edit_retains_fields=True,merged_task_and_progress_both_tabs=True,page_errors=errors)))
    browser.close()
