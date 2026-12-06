"""营收双税价及折叠饼图；模拟全部接口，不访问业务数据库。"""
import sys,json,re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
BASE='http://localhost:3000'

def run():
    from translation_revenue import report,project_type_totals
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import Revenue from '/src/components/common/RevenueStatisticsDialog.vue';createApp({render:()=>h(Revenue,{modelValue:true})}).mount('#app')</script>'''.replace('from VUE','from '+dep('vue'))
    entries=[]
    for module in ('translation','interpretation','annotation','recruitment'):
        for index,client,amount,incl,excl,partial in [(1,'a','100','106','100',False),(2,'a','50','50',None,True),(3,'b','200','212','200',False)]:
            entries.append(dict(id=f'{module}:{index}',key=client,client_id=client,client_name='演示客户'+client,client_short_name='演示客户'+client,module=module,day=date(2026,12,1),order_no=f'DEMO-{module}-{index}',project_name='演示项目'+str(index),billing_totals={'CNY':amount},totals_incl_tax={'CNY':incl},totals_excl_tax={'CNY':excl} if excl else {},incomplete_fields=['totals_incl_tax'] if partial else []))
    calls=[];errors=[];writes=[]
    def api(route):
        request=route.request
        if request.method!='GET':writes.append(request.url)
        if '/translation-revenue' not in urlsplit(request.url).path:return route.fulfill(json={'items':[]})
        params=parse_qs(urlsplit(request.url).query);kind=params.get('project_type',['all'])[0];calls.append(kind)
        selected=entries if kind=='all' else [row for row in entries if row['module']==kind]
        result=report(selected,params.get('period',['month'])[0],date.fromisoformat(params['anchor'][0]),currency='CNY',include_trend=False)
        result.update(currencies=['CNY'],generated_at='2026-12-06T13:00:00+08:00',missing_date=0,fallback_date=0,partial_period=True)
        for row in result['distribution_rows']:row.update(cohort='old',order_count=3,orders=[])
        if kind=='all':result['project_type_totals']=project_type_totals(selected,date(2026,12,1),date(2027,1,1),'CNY',{})
        route.fulfill(json={'currency':'ALL','currency_reports':[result],'currencies':['CNY']})
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1150});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','revenue-tax-qa');localStorage.setItem('user_permissions','[\"projects:read\"]')")
        page.route(BASE+'/api/**',api);page.route(BASE+'/revenue-tax-test',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/revenue-tax-test');dialog=page.locator('.revenue-statistics-dialog:visible')
        for kind,label in [('all','全部项目'),('translation','笔译'),('interpretation','口译'),('annotation','标注'),('recruitment','招聘')]:
            if kind!='all':
                dialog.locator('.revenue-query>.el-form-item').first.locator('.el-select').click()
                with page.expect_response(lambda response:'/translation-revenue' in response.url and parse_qs(urlsplit(response.url).query).get('project_type')==[kind]):page.get_by_role('option',name=label,exact=True).click()
            tax=dialog.locator('.revenue-tax-data');expect(tax).to_be_visible();tax.scroll_into_view_if_needed()
            expect(tax.locator('.statistics-pie:visible')).to_have_count(0)
            expect(dialog.locator('.revenue-distribution')).not_to_have_attribute('open','')
            if kind=='all':dialog.screenshot(path=str(ROOT/'frontend/public/help/20261206/revenue-dual-tax-collapsed.png'),animations='disabled')
            incl=tax.locator('[data-tax-basis="incl_tax"]');incl.locator('summary').click();expect(incl.locator('.statistics-pie')).to_be_visible()
            incl.locator('.statistics-pie-legend button').filter(has_text='部分待补').click()
            details=page.locator('.el-dialog:visible').filter(has=page.locator('.el-dialog__title',has_text='含税 · 部分待补'))
            expect(details.locator('tbody tr')).to_have_count(4 if kind=='all' else 1)
            if kind!='all':expect(details).to_contain_text(f'DEMO-{kind}-2')
            if kind=='all':details.screenshot(path=str(ROOT/'frontend/public/help/20261206/revenue-tax-order-details.png'),animations='disabled')
            details.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click()
            excl=tax.locator('[data-tax-basis="excl_tax"]');excl.locator('summary').click()
            if kind=='all':dialog.screenshot(path=str(ROOT/'frontend/public/help/20261206/revenue-dual-tax-pies.png'),animations='disabled')
            excl.locator('.statistics-pie-legend button').filter(has_text='金额未登记').click()
            details=page.locator('.el-dialog:visible').filter(has=page.locator('.el-dialog__title',has_text='不含税 · 金额未登记'))
            expect(details.locator('tbody tr')).to_have_count(4 if kind=='all' else 1)
            details.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click()
            dialog.locator('.revenue-distribution>summary').click();expect(dialog.locator('.statistics-customer-charts .statistics-pie:visible')).to_have_count(4)
            dialog.locator('.el-dialog__body').evaluate('el=>el.scrollTop=0')
        assert not errors,errors
        assert not writes,writes
        browser.close()
    print('PASS: 营收全部及四类项目双税价、默认折叠、点击部分/缺失订单、客户分布双税价图；无业务写入')

if __name__=='__main__':run()
