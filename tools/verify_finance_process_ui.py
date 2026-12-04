"""四项目财务流程查询、有效单据定位及筛选，接口全部模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ['translation','interpretation','annotation','recruitment']:
            rows=[{'id':'p'+str(i),'order_no':'DEMO-261204-00'+str(i),'project_name':'演示项目'+str(i),'client_id':'c1','client_name':'演示流程客户','client_manager_name':'演示经理','billing_month':'2026-12','ledger_word_count_filled':i==1,'ledger_unit_price_filled':i==1,'statement_required':True,'statement_status':[{'board_id':'valid','board_name':'演示有效对账单','client_id':'c1','months':['2026-12']}] if i==1 else [],'payload':{'settlement':{'statement_required':True},'rates':[{'quantity':0 if i==1 else None,'amount':2 if i==1 else None}]}} for i in [1,2]]
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Query from '/src/components/common/FinanceProcessQuery.vue';createApp({setup(){return ()=>h(Query,{module:MODULE,onPrice:row=>window.lastPrice=row,onStatement:row=>window.lastStatement=row})}}).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('MODULE',json.dumps(module))
            page=browser.new_page(viewport={'width':1450,'height':1000});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            def api(route):
                path=urlsplit(route.request.url).path
                if path.endswith('/page'):data={'items':rows,'total':2}
                elif path.endswith('/progress'):data={'documents':[{'id':'valid','name':'演示有效对账单','status':'active','project_ids':['p1']},{'id':'void','name':'演示废除账单','status':'void','project_ids':['p2']}]}
                else:data={'items':[]}
                route.fulfill(json=data)
            page.route(BASE+'/finance-process-test',lambda route:route.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api);page.on('pageerror',lambda e:errors.append(e.stack));page.goto(BASE+'/finance-process-test')
            expect(page.get_by_text('演示项目1',exact=True)).to_be_visible();expect(page.get_by_text('演示项目2',exact=True)).to_be_visible()
            page.get_by_role('button',name='演示有效对账单',exact=True).click();assert page.evaluate('window.lastStatement.statementBoardId')=='valid'
            page.get_by_role('button',name='价格与付款',exact=True).first.click();assert page.evaluate('window.lastPrice.id')=='p1'
            page.screenshot(path=str(ROOT/f'frontend/public/help/20261204/finance-process-{module}.png'))
            page.get_by_role('button',name='未填单价 1 项',exact=True).click();expect(page.get_by_text('演示项目1',exact=True)).to_have_count(0);expect(page.get_by_text('演示项目2',exact=True)).to_be_visible()
            page.close()
        browser.close()
    assert not errors,errors
    print('PASS: four-module financial completion filters and exact valid-statement/price result events')
if __name__=='__main__':run()
