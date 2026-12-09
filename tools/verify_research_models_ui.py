"""两级任务类型、多模型卡片及更多模型窗口验收；所有业务接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/views/technology/TechnicalDevelopment.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','u1');createApp({render:()=>h(Page,{researchMode:true})}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
rows={};writes=[];errors=[]
def api(route):
    request=route.request;path=request.url.split('/api/',1)[1].split('?',1)[0]
    if path=='technical-development/tasks' and request.method=='GET':result=dict(enabled=True,items=list(rows.values()))
    elif path=='technical-development/people':result=dict(arrangers=[dict(id='u1',name='本人')],executors=[dict(id='u1',name='本人')])
    elif path=='technical-development/tasks' or path.startswith('technical-development/tasks/'):
        uid=path.split('/')[-1] if path.count('/')>1 else ('task' if not rows else f'task{len(rows)+1}')
        if request.method in ['POST','PUT']:
            data=request.post_data_json;writes.append(data)
            row=rows.setdefault(uid,dict(id=uid,task_no='TT-261209-001',level=1,parent_id=None,revision=0,progress=0,progress_history=[],feedback=[],executor_name='本人',arranger_name='本人',research=None))
            row.update(data,revision=row['revision']+1)
            if data.get('parent_id'):
                parent=rows[data['parent_id']];row.update(level=parent['level']+1,task_no=parent['task_no']+'.001')
        result=rows[uid]
    elif path=='business-numbers/reserve':raise AssertionError('研究任务不应预占编号')
    else:result=dict(items=[],can_enter=True)
    route.fulfill(json=result)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport=dict(width=1720,height=1080));page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/research-models-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/research-models-check')
    page.get_by_role('button',name='新增任务',exact=True).click();new=page.get_by_role('dialog',name='新增模型与Agent任务',exact=True)
    expect(new.get_by_text('上级任务',exact=True)).to_have_count(0);expect(new.get_by_role('button',name='新增模型',exact=True)).to_have_count(0)
    fields=new.locator('.el-form-item__label').all_text_contents()
    assert fields.index('具体任务')<fields.index('测试环境')<fields.index('测试说明')
    for label in ['具体任务','测试环境','测试说明']:
        new.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+label+'$'))).get_by_role('textbox').fill(label+'验收')
    subtype=new.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text='子任务类型（二级）'))
    subtype.locator('input').fill('自定义文档测试');page.get_by_role('option',name='自定义文档测试',exact=True).click()
    executor=new.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^执行人$')))
    executor.get_by_role('combobox').click();page.get_by_role('option',name='本人',exact=True).last.click();new.locator('.el-dialog__header').click(position=dict(x=250,y=40))
    new.get_by_role('button',name='保存',exact=True).click();expect(new).not_to_be_visible();assert writes[-1]['research']['subtask']=='自定义文档测试' and writes[-1]['research']['models']==[]
    page.locator('.task-name-edit').first.click();edit=page.get_by_role('dialog',name='编辑模型与Agent任务',exact=True)
    expect(edit.locator('.research-model-card')).to_have_count(0)
    expect(edit.get_by_text('子任务',exact=True)).to_have_count(0)
    for label in ['具体任务','测试环境','测试说明']:
        expect(edit.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+label+'$'))).get_by_role('textbox')).to_have_value(label+'验收')
    for i in range(5):
        edit.get_by_role('button',name='新增模型',exact=True).click();card=edit.locator('.research-model-card').nth(i)
        for label,value in [('模型厂商',f'厂商{i+1}'),('模型名称',f'模型{i+1}'),('模型参数',f'{i+1}B'),('模型简要说明',f'说明{i+1}')]:
            card.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+label+'$'))).get_by_role('textbox').fill(value)
    cards=edit.locator('.research-model-card');positions=[cards.nth(i).bounding_box() for i in range(5)]
    assert max(p['y'] for p in positions)-min(p['y'] for p in positions)<2
    edit.get_by_role('button',name='新增模型',exact=True).click();more=page.get_by_role('dialog',name='更多模型',exact=True);expect(more).to_be_visible();expect(more.locator('.research-model-card')).to_have_count(1)
    more.locator('.el-dialog__header').hover(position=dict(x=60,y=8))
    box=more.locator('.el-dialog');start=box.bounding_box();header=more.locator('.el-dialog__header').bounding_box();x=header['x']+60;y=header['y']+8
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+25,y+30,steps=8);page.mouse.up();assert box.bounding_box()['y']>start['y']+20
    header=more.locator('.el-dialog__header').bounding_box();page.mouse.move(header['x']+60,header['y']+8);page.mouse.down();page.mouse.move(-500,-500,steps=8);page.mouse.up();assert box.bounding_box()['x']>=0 and box.bounding_box()['y']>=0
    more.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^模型名称$'))).locator('input').fill('第六个模型')
    more.get_by_role('button',name='完成并返回',exact=True).click();expect(more).not_to_be_visible()
    edit.get_by_role('button',name='更多模型（1）',exact=True).click();more.locator('.el-dialog__header').hover(position=dict(x=60,y=8));reset=box.bounding_box();assert abs(reset['x']-start['x'])<3 and abs(reset['y']-start['y'])<3
    more.locator('.el-dialog__body').evaluate('(el)=>el.scrollTop=el.scrollHeight');expect(more.get_by_role('button',name='完成并返回',exact=True)).to_be_in_viewport();more.get_by_role('button',name='完成并返回',exact=True).click();expect(more).not_to_be_visible()
    out=Path('frontend/public/help/20261209');out.mkdir(parents=True,exist_ok=True);edit.screenshot(path=str(out/'research-model-five-cards.png'))
    edit.get_by_role('button',name='保存',exact=True).click();expect(edit).not_to_be_visible();assert len(writes[-1]['research']['models'])==6 and writes[-1]['research']['subject_name']=='模型1'
    page.locator('.task-name-edit').first.click();expect(edit.locator('.research-model-card')).to_have_count(5)
    edit.get_by_role('button',name='更多模型（1）',exact=True).click()
    expect(more.locator('.research-model-card input').nth(1)).to_have_value('第六个模型');more.screenshot(path=str(out/'research-model-more-window.png'))
    more.get_by_role('button',name='完成并返回',exact=True).click();edit.get_by_role('button',name='取消',exact=True).click()
    page.locator('.task-name-edit').first.click();expect(edit.locator('.research-model-card')).to_have_count(5)
    page.set_viewport_size(dict(width=620,height=850));expect(edit.get_by_role('button',name='保存',exact=True)).to_be_in_viewport()
    edit.get_by_role('button',name='取消',exact=True).click();page.set_viewport_size(dict(width=1720,height=1080))
    def add_child(index,name,third=None):
        page.get_by_role('button',name='更多操作',exact=True).nth(index).click();page.get_by_role('menuitem',name='添加子任务',exact=True).click()
        child=page.get_by_role('dialog',name='新增模型与Agent子任务',exact=True)
        name_field=child.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^任务名称$')))
        name_field.locator('input').fill(name);page.get_by_role('option',name=name,exact=True).click()
        if third:
            third_field=child.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text='三级任务名称'))
            third_field.locator('input').fill(third);page.get_by_role('option',name=third,exact=True).click()
        else:expect(child.get_by_text('三级任务名称',exact=True)).to_have_count(0)
        expect(child.get_by_role('button',name='新增模型',exact=True)).to_have_count(0)
        executor=child.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^执行人$')))
        executor.get_by_role('combobox').click();page.get_by_role('option',name='本人',exact=True).last.click();child.locator('.el-dialog__header').click(position=dict(x=250,y=40))
        confirm=page.locator('.el-select-dropdown:visible').get_by_role('button',name='确认',exact=True)
        if confirm.count():confirm.click()
        if third:child.screenshot(path=str(out/'research-custom-child.png'))
        child.get_by_role('button',name='保存',exact=True).click();expect(child).not_to_be_visible()
    add_child(0,'二级自定义名称','三级自定义名称');assert writes[-1]['parent_id']=='task' and writes[-1]['research']['subtask']=='三级自定义名称'
    add_child(1,'三级自定义名称');assert writes[-1]['parent_id']=='task2' and rows['task3']['task_no'].endswith('.001.001')
    assert not errors,errors
    print(json.dumps(dict(create_without_models=True,custom_second_level=True,five_columns=True,sixth_window=True,saved_and_reopened=True,test_fields_order_and_roundtrip=True,mobile_footer_visible=True,page_errors=errors)))
    browser.close()
