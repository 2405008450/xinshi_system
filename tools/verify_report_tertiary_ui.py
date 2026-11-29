"""三级分类新增、两次Enter、完整路径、二级兼容和项目关联；全部接口模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';shots=Path('frontend/public/help/20261129')
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
catalog={'财务工作':['客户对账'],'项目工作':['标注项目','笔译项目']};writes=[]
def html(project=False):
    row={'source_type':'manual','task_type':'项目工作' if project else '财务工作','task_name':'演示标注项目' if project else '', 'progress_content':'复核资料','duration_minutes':10,'display_metadata':{'report_types':['标注项目' if project else '财务工作::客户对账'],'quantity':1,'quantity_unit':'次',**({'order_no':'AP-DEMO-001','project_id':'demo','selected_project_type':'标注项目'} if project else {})}}
    return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h,ref} from VUE;import Editor from '/src/views/schedule/components/DailyReportEditor.vue';import AppForm from '/src/components/common/AppForm.vue';const app=createApp({setup(){const editor=ref();window.rows=()=>editor.value.getRows();return()=>h(Editor,{ref:editor,editable:true,rows:[ROW],categories:CATALOG})}});app.component('AppForm',AppForm);app.mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('ROW',json.dumps(row,ensure_ascii=False)).replace('CATALOG',json.dumps(catalog,ensure_ascii=False))
def api(route):
    if urlparse(route.request.url).path.endswith('/tertiary-categories'):
        data=route.request.post_data_json;writes.append(data);key=data['parent']+'::'+data['secondary'];catalog.setdefault(key,[])
        if data['name'] not in catalog[key]:catalog[key].append(data['name'])
        result={'work_categories':catalog,'tertiary_category_storage_ready':True}
    else:result={'items':[],'total':0}
    route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(15000);errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.route(BASE+'/tertiary-check',lambda r:r.fulfill(content_type='text/html',body=html()))
    page.route(BASE+'/tertiary-project-check',lambda r:r.fulfill(content_type='text/html',body=html(True)))
    def open_create():
        control=page.locator('.el-cascader').first;control.click();control.locator('.el-cascader__search-input').fill('＋ 新增三级分类')
        suggestion=page.locator('.el-cascader__suggestion-item').filter(has_text='＋ 新增三级分类');expect(suggestion).to_be_visible()
        page.screenshot(path=str(shots/'work-report-tertiary-entry.png'),clip={'x':16,'y':16,'width':1468,'height':400})
        suggestion.click();return page.get_by_role('dialog',name='新增三级分类',exact=True)
    page.goto(BASE+'/tertiary-check');dialog=open_create()
    expect(dialog).to_contain_text('财务工作');expect(dialog).to_contain_text('客户对账')
    field=dialog.get_by_role('textbox',name='三级分类名称',exact=True);field.fill('资料核对');field.press('Enter')
    expect(dialog.get_by_role('button',name='填入工作报告',exact=True)).to_be_visible()
    assert writes[-1]=={'parent':'财务工作','secondary':'客户对账','name':'资料核对'}
    assert page.evaluate('window.rows()')[0]['display_metadata']['report_types']==['财务工作::客户对账']
    dialog.locator('.el-dialog').screenshot(path=str(shots/'work-report-tertiary-create.png'))
    before=dialog.locator('.el-dialog').bounding_box();header=dialog.locator('.el-dialog__header').bounding_box()
    page.mouse.move(header['x']+40,header['y']+20);page.mouse.down();page.mouse.move(header['x']+180,header['y']+80,steps=8);page.mouse.up()
    after=dialog.locator('.el-dialog').bounding_box();assert abs(after['x']-before['x'])>30
    header=dialog.locator('.el-dialog__header').bounding_box();page.mouse.move(header['x']+40,header['y']+20);page.mouse.down();page.mouse.move(-1800,-1200,steps=8);page.mouse.up();bounded=dialog.locator('.el-dialog').bounding_box();assert bounded['x']>=0 and bounded['y']>=0
    field.press('Enter');expect(dialog).not_to_be_visible()
    assert page.evaluate('window.rows()')[0]['display_metadata']['report_types']==['财务工作::客户对账::资料核对']
    control=page.locator('.el-cascader').first;control.click();control.locator('.el-cascader__search-input').fill('直接使用二级：客户对账')
    expect(page.locator('.el-cascader__suggestion-item').filter(has_text='直接使用二级：客户对账')).to_be_visible()
    page.goto(BASE+'/tertiary-project-check');dialog=open_create();dialog.locator('.el-dialog').screenshot(path='tmp/tertiary-reopened.png');reopened=dialog.locator('.el-dialog').bounding_box();assert abs(reopened['x']-before['x'])<3 and abs(reopened['y']-before['y'])<3
    expect(dialog).to_contain_text('项目工作');expect(dialog).to_contain_text('标注项目')
    field=dialog.get_by_role('textbox',name='三级分类名称',exact=True);field.fill('资料复核');field.press('Enter');expect(dialog.get_by_role('button',name='填入工作报告')).to_be_visible();field.press('Enter');expect(dialog).not_to_be_visible()
    row=page.evaluate('window.rows()')[0]
    assert row['display_metadata']['report_types']==['项目工作::标注项目::资料复核']
    assert row['display_metadata']['project_id']=='demo' and row['display_metadata']['order_no']=='AP-DEMO-001'
    assert not errors,errors;browser.close()
print('PASS: tertiary creation, two Enter actions, tree path, direct second-level compatibility, draggable dialog and preserved project association')
