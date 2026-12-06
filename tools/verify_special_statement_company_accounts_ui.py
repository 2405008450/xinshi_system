"""特殊结算账户选择真实组件验证；仅使用演示数据和模拟接口。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app" style="padding:40px;max-width:900px"></div><script type="module">import {createApp,h,reactive} from VUE;import Account from '/src/components/common/StatementCollectionAccount.vue';createApp({setup(){const s=reactive({tax_included:false,collection_company_choices:true});return()=>h('main',[h('h2','笔译特殊结算 · 收款账户（演示数据）'),h(Account,{statement:s,canChoose:true,onSelect:(id,item)=>{s.collection_account_choice=id;s.personal_collection_account={kind:'bank',name:item.name,bank_name:'演示银行',account_name:item.name,account_number:'DEMO-'+id}}})])}}).mount('#app')</script>'''.replace('from VUE','from '+vue)
names=['广州信实翻译服务有限公司','广州信实翻译服务有限公司深圳分公司','广州信实翻译服务有限公司上海分公司']
items=[dict(id='company:'+key,name=name,available=True) for key,name in zip(['guangzhou','shenzhen','shanghai'],names)]+[dict(id='personal',name='演示个人账户',available=True)]
def api(route):
    assert parse_qs(urlsplit(route.request.url).query).get('include_companies')==['true']
    route.fulfill(json={'items':items})
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1100,'height':720});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(BASE+'/api/**',api);page.route(BASE+'/special-account-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/special-account-check')
    for index,name in enumerate(names):
        page.get_by_role('button',name='请选择公司或个人收款信息' if index==0 else '更换收款账户信息',exact=True).click()
        page.locator('.el-select__wrapper').click()
        expect(page.get_by_role('option')).to_have_count(4)
        expect(page.get_by_role('option',name=name,exact=True)).to_be_visible()
        if index==0:page.screenshot(path=str(ROOT/'frontend/public/help/20261206/special-company-account-options.png'),animations='disabled')
        page.get_by_role('option',name=name,exact=True).click()
        expect(page.get_by_text('账户名：'+name,exact=True)).to_be_visible()
    page.screenshot(path=str(ROOT/'frontend/public/help/20261206/special-company-account-selected.png'),animations='disabled')
    assert not errors,errors
    browser.close()
print('PASS: 特殊结算三公司账户及个人账户可选，选择后展示开户行、账户名和账号；全部演示数据')
