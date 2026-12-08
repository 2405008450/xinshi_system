import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]
source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
people=[dict(id='a',name='候选甲',monthly_salary='2000',annual_salary='24000',currency='CNY',onboarded=True),dict(id='b',name='候选乙',monthly_salary='2000',annual_salary=None,currency='CNY',onboarded=True),dict(id='c',name='候选丙',monthly_salary='3000',annual_salary='36000',currency='USD',onboarded=True),dict(id='d',name='未入职候选',monthly_salary='999999',annual_salary=None,currency='CNY',onboarded=False)]
payload=dict(revision=1,salary_pricing=True,salary_period='monthly',salary_basis=2000,salary_multiplier=.5,rates=[dict(direction='工程师',amount=1000,currency='CNY',unit='人',quantity=3)],settlement=dict(payment_method='individual',tax_basis='incl_tax',billing_month='2026-12',payments=[],invoice_required=True,statement_required=True),settlement_adjustments=[],explanation='')
row=dict(id='p1',module='recruitment',order_no='HP-DEMO-001',project_name='招聘薪资引用演示',position_title='工程师',client_id='c1',client_short_name='演示客户',headcount_min=3,revision=1,service_fee_type='monthly_salary_multiple',service_fee_multiplier=.5,payload=payload,candidate_salaries=people)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Finance from '/src/views/project/BusinessFinance.vue';let initial=ROW;createApp({setup(){const current=ref(initial);window.reopen=data=>current.value=data;return()=>h(Finance,{editorOnly:true,moduleOverride:'recruitment',editorRow:current.value})}}).use(createRouter({history:createWebHistory(),routes:[{path:'/salary-linked-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('ROW',json.dumps(row,ensure_ascii=False))
writes=[];errors=[]
def api(route):
    path=urlsplit(route.request.url).path
    if path.endswith('/business-finance/recruitment/project/p1'):
        if route.request.method=='PUT':
            data=route.request.post_data_json;writes.append(data);row['payload']={**data,'revision':2};row['revision']=2
        result=row
    elif path.endswith('/p1/candidates'):
        result=[dict(id=x['id'],candidate_name=x['name'],contact_info='演示联系',resume_path='D:/demo',interviews=[],communications=[]) for x in people]
    elif path.endswith('/salary'):
        person=next(x for x in people if '/'+x['id']+'/' in path)
        if route.request.method=='PUT':person.update({k:v for k,v in route.request.post_data_json.items() if k in ('monthly_salary','annual_salary','currency')})
        result={**person,'revision':1,'updated_at':None}
    elif path.endswith('/resume-sources'):result=[]
    elif path.endswith('/page'):result={'items':[row],'total':1}
    else:result={'items':[],'users':[],'total':0,'revision':1}
    route.fulfill(json=result)
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1050});page.set_default_timeout(15000)
    page.add_init_script("localStorage.setItem('user_id','salary-demo');localStorage.setItem('user_permissions',JSON.stringify(['*']));")
    page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api);page.route(BASE+'/salary-linked-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/salary-linked-check')
    dialog=page.locator('.business-finance-editor:visible');expect(dialog).to_be_visible();groups=dialog.locator('.salary-combination')
    expect(groups).to_have_count(2);expect(groups.first.locator('h4')).to_have_text('薪资类型1')
    expect(groups.first.get_by_role('button',name='候选甲',exact=True)).to_be_visible();expect(groups.first.get_by_role('button',name='候选乙',exact=True)).to_be_visible()
    groups.first.locator('.salary-person').filter(has=page.get_by_role('button',name='候选甲',exact=True)).locator('.el-select').click();page.get_by_role('option',name='年薪',exact=True).click();expect(groups).to_have_count(3)
    annual=groups.filter(has=page.get_by_role('button',name='候选甲',exact=True));expect(annual.get_by_role('textbox',name='年薪金额')).to_have_value('24000.00')
    annual.get_by_role('button',name='候选甲',exact=True).click();popup=page.locator('.finance-candidate-dialog:visible');expect(popup).to_be_visible()
    amount=popup.locator('.el-form-item').filter(has=page.locator('label',has_text='年薪')).get_by_role('spinbutton');expect(amount).to_have_value('24000.00');amount.fill('30000');popup.get_by_role('button',name='保存薪资',exact=True).click()
    expect(annual.get_by_role('textbox',name='年薪金额')).to_have_value('30000.00');popup.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click()
    expect(groups).to_have_count(3);expect(dialog.get_by_text('结算总价：16000.00',exact=True)).to_be_visible()
    dialog.locator('.el-dialog__footer').get_by_role('button',name='保存并记录',exact=True).click();expect(dialog).not_to_be_visible()
    assert len(writes)==1 and sum(item['quantity'] for item in writes[0]['rates'])==3
    assert len([item for item in writes[0]['rates'] if 'a' in item['salary_candidate_ids']])==1
    page.evaluate('(data)=>window.reopen(data)',row);expect(dialog).to_be_visible();expect(groups).to_have_count(3);expect(groups.filter(has=page.get_by_role('button',name='候选甲',exact=True)).get_by_role('textbox',name='年薪金额')).to_have_value('30000.00')
    page.set_viewport_size({'width':650,'height':850});bounds=dialog.bounding_box();assert bounds['x']>=0 and bounds['x']+bounds['width']<=651
    assert not errors,errors
    page.screenshot(path=str(ROOT/'tmp/candidate-linked-salary.png'),animations='disabled')
    row['payload']['rates']=[dict(direction='工程师',salary_group=True,salary_period='monthly',salary_basis=2000,salary_multiplier=.5,amount=1000,currency='CNY',unit='人',quantity=2,salary_candidate_ids=['a','b']),dict(direction='工程师',salary_group=True,salary_period='monthly',salary_basis=3000,salary_multiplier=.5,amount=1500,currency='USD',unit='人',quantity=1,salary_candidate_ids=['c'])]
    main_html=html.replace("editorOnly:true,moduleOverride:'recruitment',editorRow:current.value","moduleOverride:'recruitment'")
    page.route(BASE+'/salary-main-check',lambda r:r.fulfill(content_type='text/html',body=main_html.replace('/salary-linked-check','/salary-main-check')))
    page.set_viewport_size({'width':1700,'height':1050});page.goto(BASE+'/salary-main-check')
    count=page.get_by_role('button',name=re.compile(r'薪资类型1.*2 人'));expect(count).to_be_visible();count.click()
    popup=page.locator('.finance-candidate-dialog:visible');expect(popup).to_be_visible();expect(popup.locator('.candidate-card')).to_have_count(2)
    expect(popup.locator('.candidate-card__identity').filter(has_text='候选甲')).to_be_visible();expect(popup.locator('.candidate-card__identity').filter(has_text='候选乙')).to_be_visible();expect(popup.locator('.candidate-card__identity').filter(has_text='候选丙')).to_have_count(0)
    before=popup.bounding_box();header=popup.locator('.el-dialog__header');box=header.bounding_box();page.mouse.move(box['x']+box['width']/2,box['y']+12);page.mouse.down();page.mouse.move(box['x']+box['width']/2+100,box['y']+55,steps=8);page.mouse.up();after=popup.bounding_box();assert abs(after['x']-before['x'])>30
    popup.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click();count.click();popup=page.locator('.finance-candidate-dialog:visible');expect(popup).to_be_visible();page.wait_for_timeout(250);assert abs(popup.bounding_box()['x']-before['x'])<3
    assert not errors,errors
    statement=dict(module='recruitment',company='演示公司',title='招聘对账单',client_name='演示客户',month='2026-12',issue_date='2026-12-08',rows=[dict(order_no='HP-DEMO',project_name='工程师',language_pair='薪资类型1（月薪）',quantity=2,basis='月薪 × 0.5倍',unit_price='1000',currency='CNY',subtotal='2000'),dict(order_no='HP-DEMO',project_name='工程师',language_pair='薪资类型2（年薪）',quantity=1,basis='年薪 × 0.5倍',unit_price='15000',currency='CNY',subtotal='15000')],totals={'CNY':'17000'},pending=[],settings={})
    paper_html='<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from '+dep('vue')+';import Paper from "/src/components/common/CustomerStatementPaper.vue";createApp({render:()=>h(Paper,{statement:'+json.dumps(statement,ensure_ascii=False)+'})}).mount("#app")</script>'
    page.route(BASE+'/salary-paper-check',lambda r:r.fulfill(content_type='text/html',body=paper_html));page.goto(BASE+'/salary-paper-check')
    page.wait_for_timeout(700)
    assert not errors,errors
    expect(page.get_by_role('columnheader',name='需求日期',exact=True)).to_be_visible();expect(page.get_by_role('columnheader',name='职位名称',exact=True)).to_be_visible();expect(page.get_by_role('columnheader',name='入职人数／计价方式',exact=True)).to_be_visible()
    expect(page.get_by_role('cell',name='月薪 × 0.5倍',exact=False)).to_be_visible();expect(page.get_by_role('cell',name='年薪 × 0.5倍',exact=False)).to_be_visible()
    assert not errors,errors
    browser.close()
print('PASS salary grouping, per-person choice, candidate popup, salary refresh, one charge per person, save/reopen and small viewport; mocked APIs')
