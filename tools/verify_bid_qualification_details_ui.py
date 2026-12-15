"""所需资质默认折叠、详情弹窗和多选实施人隔离验收。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createMemoryHistory}from VR;import Page from '/src/views/sales/BidQualifications.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','demo');localStorage.setItem('user_roles','["admin"]');createApp({render:()=>h(Page)}).use(createRouter({history:createMemoryHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
people=[dict(id='11111111-1111-4111-8111-111111111111',display_name='演示技术人员',username='demo-it'),dict(id='22222222-2222-4222-8222-222222222222',display_name='演示行政人员',username='demo-admin')]
row=dict(id='33333333-3333-4333-8333-333333333333',name='技术服务资质',scenario='通用技术',custom_scenario=None,arranger='演示安排人',arranger_id=None,implementer_id=people[0]['id'],implementer_ids=[people[0]['id']],implementers=[people[0]],implementer=people[0]['display_name'],details='申请材料、技术标准与办理流程。',version=1,creator='演示登记人',filled_on='2026-12-15',planned_on=None,completed_on=None)
writes=[];errors=[];queries=[]
def api(route):
    req=route.request;path=req.url.split('/api/',1)[1].split('?')[0]
    if path=='bid-qualifications' and req.method=='GET':queries.append(path);result=dict(items=[row],total=1)
    elif path=='users/options':result=people
    elif path=='bid-qualifications' and req.method=='POST':writes.append(req.post_data_json);result=dict(id=row['id'])
    elif path.startswith('bid-qualifications/') and req.method=='PUT':
        data=req.post_data_json;assert data['version']==row['version'];writes.append(data);row.update(data,version=row['version']+1);result=row
    else:result=dict(items=[])
    route.fulfill(json=result)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1440,height=1000));page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/qualification-details-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/qualification-details-check')
    toggle=page.get_by_role('button',name=re.compile('所需资质'));expect(toggle).to_have_attribute('aria-expanded','false');expect(page.get_by_role('button',name='新增资质',exact=True)).not_to_be_visible();assert not queries
    out=Path('frontend/public/help/20261215');out.mkdir(exist_ok=True);page.screenshot(path=str(out/'qualification-collapsed.png'))
    toggle.click();expect(page.get_by_text('技术服务资质',exact=True)).to_be_visible();expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
    page.screenshot(path=str(out/'qualification-details-list.png'))
    page.get_by_role('button',name='查看／编辑',exact=True).click();dialog=page.get_by_role('dialog',name='资质详情',exact=True);expect(dialog).to_be_visible()
    dialog.get_by_role('textbox').fill('补充：安排技术与行政共同准备材料。');dialog.screenshot(path=str(out/'qualification-details-editor.png'));dialog.get_by_role('button',name='保存',exact=True).click();expect(dialog).not_to_be_visible();assert writes[-1]['details'].startswith('补充')
    page.get_by_role('button',name='编辑',exact=True).click();field=page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^实施人$')))
    field.get_by_role('combobox').click();page.get_by_role('option',name=re.compile('演示行政人员')).click();page.locator('.multi-select-summary:visible').get_by_role('button',name='确认',exact=True).click()
    expect(field.locator('.el-select')).to_contain_text('+ 1');page.screenshot(path=str(out/'qualification-multiple-implementers.png'))
    page.locator('.actions').get_by_role('button',name='保存',exact=True).click();expect(page.get_by_role('button',name='新增资质',exact=True)).to_be_enabled()
    assert writes[-1]['implementer_ids']==[p['id'] for p in people],writes
    page.get_by_role('button',name='新增资质',exact=True).click()
    page.get_by_placeholder('请输入资质名称').fill('新增多选资质')
    page.locator('.fields .el-select').first.click();page.get_by_role('option',name='AI技术',exact=True).click()
    field.get_by_role('combobox').click()
    for person in people:page.get_by_role('option',name=re.compile(person['display_name'])).click()
    page.locator('.multi-select-summary:visible').get_by_role('button',name='确认',exact=True).click()
    page.locator('.actions').get_by_role('button',name='保存',exact=True).click();expect(page.get_by_role('button',name='新增资质',exact=True)).to_be_enabled()
    assert writes[-1]['name']=='新增多选资质' and writes[-1]['implementer_ids']==[p['id'] for p in people]
    toggle.click();expect(toggle).to_have_attribute('aria-expanded','false');assert not errors,errors
    print('default collapse, detail save, company people multi-select: passed');browser.close()
