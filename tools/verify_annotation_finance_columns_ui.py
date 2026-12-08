"""标注和招聘财务字段顺序、订单号详情及跨页序号；仅模拟接口。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:3000'
def run():
 compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
 def dep(name):return json.dumps(re.search(r'from [\"\x27]([^\"\x27]*/'+name+r'\.js[^\"\x27]*)',compiled).group(1))
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');errors=[]
  for module in ['annotation','recruitment']:
   prefix='AP' if module=='annotation' else 'HP'
   rows=[dict(id=str(i),module=module,order_no=f'{prefix}-261208-{i:03}',project_name='财务字段演示项目',client_id='client-demo',client_name='演示客户全称',client_short_name='演示简称',client_manager_name='登记经理乙',client_primary_manager_names=['主负责甲'],project_status='in_progress',language_items_display='中文→英语；英语',billing_month='2026-12',settlement_mode='individual',revision=1,source_price={'prices':[{'amount':'0.5','currency':'CNY','unit':'条'}]},payload={'rates':[],'settlement':{'payment_method':'individual','pricing_mode':'fixed','tax_basis':'excl_tax','quotation_required':True,'statement_required':True,'invoice_required':False,'payment_status':'partial'},'explanation':'内部演示'},totals_excl_tax={'CNY':'100'},totals_incl_tax={'CNY':'106'},billing_totals={'CNY':'100'},received_totals={'CNY':'50'},payment_difference={'CNY':'-50'},children=[]) for i in range(1,22)]
   html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;import Component from '/src/views/project/BusinessFinance.vue';createApp({render:()=>h(Component,{moduleOverride:MODULE})}).use(createRouter({history:createWebHistory(),routes:[{path:'/annotation-finance-columns-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('MODULE',json.dumps(module))
   page=browser.new_page(viewport={'width':2200,'height':1000});page.set_default_timeout(20000)
   page.add_init_script("localStorage.clear();localStorage.setItem('user_id','annotation-finance-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read']));")
   page.on('pageerror',lambda e:errors.append(str(e)))
   def api(route):
    if '/business-finance/'+module+'/page' in route.request.url:route.fulfill(json={'items':rows,'total':len(rows)})
    else:route.fulfill(json={'items':[],'total':0,'clients':[],'sub_clients':[]})
   page.route(BASE+'/api/**',api)
   page.route(BASE+'/annotation-finance-columns-test',lambda r:r.fulfill(content_type='text/html',body=html))
   page.goto(BASE+'/annotation-finance-columns-test')
   expect(page.get_by_text('财务字段演示项目',exact=True).first).to_be_visible()
   table=page.locator('.el-table').first
   headers=[x.strip() for x in table.locator('.el-table__header th .cell').all_text_contents()]
   expected=['序号','订单号','客户简称','客户经理/项目登记经理','项目名称','项目状态','语言方向','计价方式','结算模式','单据需求','账单月份','客户单价（项目管理）','客户单价','工作量统计','总价／项目金额','内部/客户说明','付款状态','实际付款累计','实付－应付差异','操作'] if module=='annotation' else ['序号','订单号','客户简称','客户经理/项目登记经理','项目名称','项目状态','外语/翻译方向','计价方式','结算模式','单据需求','账单月份','客户单价','工作量统计（人数）','总价／项目金额','内部/客户说明','付款状态','实际付款累计','实付－应付差异','操作']
   assert headers==expected,(headers,expected)
   expect(table.get_by_text('中文→英语；英语').first).to_be_visible()
   assert '详情' not in headers
   expect(page.get_by_role('button',name='查看详情',exact=True)).to_have_count(0)
   link=page.get_by_role('button',name='查看财务详情 '+prefix+'-261208-001',exact=True)
   link.click()
   pop=page.locator('.el-popover:visible')
   expect(pop).to_contain_text('中文→英语；英语');expect(pop).to_contain_text('主负责甲');expect(pop).to_contain_text('登记经理乙')
   expect(pop).to_contain_text('报价单：需');assert pop.locator('.business-finance-detail-content').evaluate('e=>getComputedStyle(e).overflowY')=='auto'
   out=ROOT/'frontend/public/help/20261208';out.mkdir(parents=True,exist_ok=True)
   page.screenshot(path=str(out/f'{module}-finance-order-detail.png'),animations='disabled')
   page.locator('.business-finance-heading strong').click()
   expect(page.locator('.el-popover:visible')).to_have_count(0)
   page.screenshot(path=str(out/f'{module}-finance-columns.png'),animations='disabled')
   page.locator('.el-pagination .btn-next').click()
   expect(table.locator('.el-table__body tr').first.locator('td').first).to_have_text('21')
   page.close();print('PASS',module,flush=True)
  browser.close();assert not errors,errors
if __name__=='__main__':run()
