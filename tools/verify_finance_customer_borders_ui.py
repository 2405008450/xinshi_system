"""四类查账／追账／流程表客户边界验收；全部接口模拟。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    projects=[dict(id=key,client_id=cid,client_short_name=name,client_name=name,order_no='DEMO-'+key,project_name='演示项目'+key,client_manager_name='演示经理',children=[],billing_totals={'CNY':'100'},payload={'rates':[],'settlement':{}},ledger_word_count_filled=True,ledger_unit_price_filled=True) for key,cid,name in [('a1','a','演示客户甲'),('a2','a','演示客户甲'),('b1','b','演示客户乙'),('c1','c','演示客户丙'),('c2','c','演示客户丙')]]
    projects[2]['children']=[dict(id='b-child',order_no='DEMO-b1.001',project_name='演示下级订单')]
    audit=[]
    for i,p in enumerate(projects):
        audit.append(dict(id=p['id'],customerId=p['client_id'],customerName=p['client_short_name'],customerStart=i in (0,2,3),subClients=[],subClientSpan=2 if i in (0,3) else 1 if i==2 else 0,type='project',methods=['individual'],pricingModes=['metric'],projects=[dict(id=p['id'],orderNo=p['order_no'],projectName=p['project_name'],clientManager='演示经理')],amounts={'CNY':'100.00'},excl={'CNY':'100.00'},incl={'CNY':'106.00'},statusLabel='未付款',unit={},statusRow={}))
    html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{font-family:Arial;margin:20px}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import Audit from '/src/components/common/FinanceAuditTable.vue';import Process from '/src/components/common/FinanceProcessQuery.vue';import {financeAuditColumns} from '/src/utils/financeAuditRows.js';const params=new URLSearchParams(location.search),module=params.get('module'),mode=params.get('mode');createApp({render:()=>h('main',[h('h2',({translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}[module])+' · '+({audit:'查账',collection:'追账',process:'财务流程'}[mode])+' · 客户内部虚线／客户之间实线'),mode==='process'?h(Process,{module}):h(Audit,{module,collection:mode==='collection',settingsKey:'border-test:'+module+mode,rows:ROWS,columns:financeAuditColumns.filter(column=>['customer','manager','subClient','pricing','settlement','amount','paymentStatus'].includes(column.key))})])}).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('rows:ROWS','rows:'+json.dumps(audit,ensure_ascii=False))
    errors=[]
    def api(route):
        path=urlsplit(route.request.url).path
        if path.endswith('/page'):data={'items':projects,'total':len(projects)}
        elif path.endswith('/progress'):data={'documents':[]}
        else:data={'items':[],'total':0}
        route.fulfill(json=data)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1700,'height':1000});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','border-qa');localStorage.setItem('user_permissions','[\"projects:read\"]')")
        page.route(BASE+'/api/**',api);page.route(BASE+'/finance-border-test*',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)))
        for module in ('translation','interpretation','annotation','recruitment'):
            for mode in ('audit','collection','process'):
                page.goto(BASE+f'/finance-border-test?module={module}&mode={mode}')
                table=page.locator('.el-table').first;rows=table.locator('tbody tr:visible');expect(rows).to_have_count(5)
                def style(index):return rows.nth(index).locator('td').first.evaluate("el=>getComputedStyle(el).backgroundImage.includes('repeating-linear-gradient')?'sparse':'solid'")
                assert [style(i) for i in range(5)]==['sparse','solid','solid','sparse','solid'],(module,mode)
                if mode!='process':
                    expect(table.locator('thead th').nth(1)).to_contain_text('客户经理')
                    merged=rows.first.locator('td[rowspan="2"]');expect(merged.first).to_be_visible()
                    assert all(value=='solid' for value in merged.evaluate_all('cells=>cells.map(cell=>getComputedStyle(cell).borderBottomStyle)'))
                else:
                    rows.nth(2).locator('.el-table__expand-icon').click();expect(rows).to_have_count(6)
                    assert style(2)=='sparse' and style(3)=='solid'
                if mode=='audit' or mode=='process' or module=='translation':
                    page.screenshot(path=str(ROOT/f'tmp/customer-borders-{mode}-{module}.png'),animations='disabled')
        assert not errors,errors
        browser.close()
    print('PASS: 四类三选项卡客户内部虚线、客户边界实线、合并单元格组尾及流程子订单展开')

if __name__=='__main__':run()
