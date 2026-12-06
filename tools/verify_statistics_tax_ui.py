"""四类统计双税价、折叠饼图及点击订单；全部接口模拟，不写业务数据。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Statistics from '/src/components/common/ProjectStatisticsDialog.vue';createApp({render:()=>h(Statistics,{modelValue:true,module:new URLSearchParams(location.search).get('module')})}).mount('#app')</script>'''.replace('from VUE','from '+dep('vue'))
    orders=[dict(id=str(i),client_id='demo',client_name='演示客户',client_short_name='演示客户',order_no=f'DEMO-00{i}',project_name=f'演示项目{i}',order_date='2026-11-10',status='in_progress',amounts_incl_tax=incl,amounts_excl_tax=excl,amount_complete_incl_tax=ci,amount_complete_excl_tax=ce) for i,incl,excl,ci,ce in [(1,{'CNY':'106'},{'CNY':'100'},True,True),(2,{'CNY':'50'},{},False,False),(3,{}, {'CNY':'0'},False,True)]]
    amount=lambda total,average,n:[dict(currency='CNY',total_amount=total,average_amount=average,complete_order_count=n)]
    customer=dict(client_id='demo',client_name='演示客户',client_short_name='演示客户',cohort='old',first_order_date='2026-10-01',period_start='2026-11-01',period_end='2026-11-30',order_count=3,order_share=100,orders=orders,amounts_incl_tax=amount('156','106',1),amounts_excl_tax=amount('100','50',2),missing_amount_orders_incl_tax=1,missing_amount_orders_excl_tax=1,partial_amount_orders_incl_tax=1,partial_amount_orders_excl_tax=0)
    period={**customer,'customer_count':1,'new_customer_count':0,'old_customer_count':1,'new_order_count':0,'old_order_count':3,'unknown_order_count':0,'new_customer_share':0,'old_customer_share':100,'new_order_share':0,'old_order_share':100,'unknown_order_share':0,'status_counts':{'in_progress':{'count':3,'share':100}}}
    payload=dict(periods=[period],customers=[customer],order_count=3,generated_at='2026-12-06T13:00:00+08:00',tax_basis='both',status_columns=[{'key':'in_progress','label':'进行中'}],tax_summaries={basis:{'amounts':customer['amounts_'+basis]} for basis in ('incl_tax','excl_tax')},unconverted_projects=[])
    payload['exchange_rates']={'rates':{'CNY':{'rate':'1'},'USD':{'rate':'7'}}}
    for basis,total,average,count in [('incl_tax','156','106',1),('excl_tax','100','50',2)]:
        converted=dict(currency='CNY',total_amount=total,average_amount=average,complete_order_count=count,missing_currencies=[])
        customer['converted_'+basis]=converted;period['converted_'+basis]=converted
        payload['tax_summaries'][basis]['converted_'+basis]=converted
    calls=[];errors=[];writes=[]
    def api(route):
        request=route.request;path=urlsplit(request.url).path
        if request.method!='GET':writes.append(path)
        if '/project-statistics/' in path:
            calls.append(parse_qs(urlsplit(request.url).query));result=payload
        else:result=[]
        route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
    output=ROOT/'frontend/public/help/20261206';output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','statistics-qa');localStorage.setItem('user_permissions','[\"projects:read\"]')")
        page.route(BASE+'/api/**',api);page.route(BASE+'/statistics-tax-test*',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)))
        for module in ('translation','interpretation','annotation','recruitment'):
            page.goto(BASE+'/statistics-tax-test?module='+module);dialog=page.locator('.translation-statistics-dialog:visible')
            expect(dialog.get_by_role('tab',name='含税/不含税',exact=True)).to_be_visible()
            assert calls[-1]['tax_basis']==['both']
            expect(dialog.locator('.statistics-pie:visible')).to_have_count(1)
            dialog.get_by_role('tab',name='周期概览',exact=True).click();expect(dialog.locator('.statistics-pie:visible')).to_have_count(4)
            dialog.get_by_role('tab',name='客户明细（1）',exact=True).click();expect(dialog.locator('.statistics-pie:visible')).to_have_count(0)
            expect(dialog.locator('.statistics-chart-collapse:visible')).not_to_have_attribute('open','')
            if module in ('interpretation','recruitment'):
                dialog.get_by_role('tab',name='查看未成交原因（0）',exact=True).click();expect(dialog.locator('.statistics-chart-collapse:visible')).not_to_have_attribute('open','')
            dialog.get_by_role('tab',name='含税/不含税',exact=True).click()
            expect(dialog.locator('.statistics-pie:visible')).to_have_count(0)
            expect(dialog.locator('[data-tax-basis="incl_tax"]')).to_contain_text('156.00')
            expect(dialog.locator('[data-tax-basis="excl_tax"]')).to_contain_text('100.00')
            dialog.screenshot(path=str(output/f'statistics-dual-{module}.png'),animations='disabled')
            dialog.locator('.statistics-amount-currency .el-select').click();page.get_by_role('option',name='USD',exact=True).click()
            expect(dialog.locator('[data-tax-basis="incl_tax"]')).to_contain_text('22.29')
            dialog.locator('.statistics-amount-currency .el-select').click();page.get_by_role('option',name='全部货币（折合人民币）',exact=True).click()
            incl=dialog.locator('[data-tax-basis="incl_tax"]');incl.locator('summary').click()
            expect(incl.locator('.statistics-pie')).to_be_visible()
            incl.locator('.statistics-pie-legend button').filter(has_text='金额完整').click()
            details=page.locator('.el-dialog:visible').filter(has=page.locator('.el-dialog__title',has_text='含税 · 金额完整'))
            expect(details).to_contain_text('DEMO-001');expect(details).not_to_contain_text('DEMO-002')
            if module=='translation':details.screenshot(path=str(output/'statistics-tax-orders.png'),animations='disabled')
            details.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click()
            excl=dialog.locator('[data-tax-basis="excl_tax"]');excl.locator('summary').click()
            if module=='translation':dialog.screenshot(path=str(output/'statistics-tax-pies.png'),animations='disabled')
            excl.locator('.statistics-pie-legend button').filter(has_text='金额未登记').click()
            details=page.locator('.el-dialog:visible').filter(has=page.locator('.el-dialog__title',has_text='不含税 · 金额未登记'))
            expect(details).to_contain_text('DEMO-002');expect(details).not_to_contain_text('DEMO-001')
            details.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click()
            dialog.get_by_role('button',name=re.compile('^高级筛选')).click();popover=page.locator('.el-popover:visible');expect(popover).to_contain_text('金额口径')
            popover.locator('.el-select').last.click()
            page.get_by_role('option',name='含税金额',exact=True).click()
            assert calls[-1]['tax_basis']==['both']
            with page.expect_response(lambda response:'/project-statistics/' in response.url and parse_qs(urlsplit(response.url).query).get('tax_basis')==['incl_tax']):
                popover.get_by_role('button',name='确定',exact=True).click()
            assert calls[-1]['tax_basis']==['incl_tax']
            dialog.get_by_role('button',name=re.compile('^高级筛选')).click();popover=page.locator('.el-popover:visible')
            with page.expect_response(lambda response:'/project-statistics/' in response.url and parse_qs(urlsplit(response.url).query).get('tax_basis')==['both']):
                popover.get_by_role('button',name='清空高级条件',exact=True).click()
            assert calls[-1]['tax_basis']==['both']
            popover.get_by_role('button',name='关闭',exact=True).click()
            dialog.get_by_role('button',name='重置',exact=True).click();expect(dialog.locator('.statistics-pie:visible')).to_have_count(0)
        assert not errors,errors
        assert not writes,writes
        browser.close()
    print('PASS: 四类默认双税价、税价页签、状态和概览饼图直接显示、其他页签折叠、展开点击订单、单税价确认生效及重置；无业务写入')

if __name__=='__main__':run()
