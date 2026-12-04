"""营收统计页面交互验收：接口全部模拟，不读写业务数据库。"""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import urlparse, parse_qs
from urllib.request import urlopen
from uuid import UUID

from playwright.sync_api import sync_playwright, expect

BASE = 'http://localhost:3000'


def run():
    from translation_revenue import report, project_type_totals
    compiled = urlopen(BASE + '/src/components/common/RevenueStatisticsDialog.vue', timeout=20).read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1)
    html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,ref,h} from VUE;import Revenue from '/src/components/common/RevenueStatisticsDialog.vue';createApp({setup(){const open=ref(false);return ()=>h('div',[h('button',{onClick:()=>open.value=true},'Open'),h(Revenue,{modelValue:open.value,'onUpdate:modelValue':v=>open.value=v,query:{only_mine:true},scopeLabel:'本人'})])}}).mount('#app')</script>'''.replace('from VUE', 'from ' + json.dumps(vue))
    entries = []
    for index in range(1,31):
        uid = str(UUID(int=index))
        for day, factor in [('2026-11-01',1),('2026-10-01',.5),('2025-11-01',.25)]:
            amount = Decimal(str(index*100*factor))
            entries.append({'key':uid,'client_id':uid,'module':'translation','client_name':f'测试客户{index:02}','client_short_name':f'客户{index:02}',
                            'day':date.fromisoformat(day),'billing_totals':{'CNY':str(amount)},'totals_excl_tax':{'CNY':str(amount)},
                            'totals_incl_tax':{'CNY':str(amount*Decimal('1.1'))}})
    for item in entries:
        for field in ['billing_totals','totals_excl_tax','totals_incl_tax']:item[field]['USD']=str(Decimal(item[field]['CNY'])/10)
    queries = []
    held = []
    hold_next = True
    errors = []
    def respond(route):
        query = parse_qs(urlparse(route.request.url).query)
        queries.append(query)
        get = lambda key, default=None:query.get(key,[default])[0]
        if get('detail_client'):
            assert get('detail_client') == str(UUID(int=30))
            route.fulfill(json={'items': [{
                'id': 'one', 'order_no': 'TP-261101-001', 'project_name': '本期项目',
                'date': '2026-11-01', 'depth': 0, 'prices': [
                    {'currency': 'CNY', 'incl': '0.5', 'unit_size': '1', 'unit': 'words'},
                ],
                'totals_excl_tax': {}, 'totals_incl_tax': {'CNY': '3300'}, 'billing_totals': {'CNY': '3000'},
            }]})
            return
        integer = lambda key:int(get(key)) if get(key) else None
        decimal = lambda key:Decimal(get(key)) if get(key) else None
        data = report(entries,get('period','month'),date(2026,11,10),get('currency','CNY'),
                      json.loads(get('client_basis','{}')),get('keyword',''),integer('rank_min'),integer('rank_max'),
                      decimal('amount_min'),decimal('amount_max'),get('focus_client'),int(get('skip','0')),int(get('limit','20')))
        data.update(currencies=['CNY','USD'],missing_date=0,fallback_date=0,partial_period=True,generated_at='2026-11-10T12:00:00+08:00')
        if get('project_type') == 'all':
            data['project_type_totals'] = project_type_totals(
                entries, date(2026, 11, 1), date(2026, 12, 1), get('currency'), json.loads(get('client_basis', '{}')),
            )
        if get('currency')=='ALL':
            reports=[]
            for code in ['CNY','USD']:
                value=report(entries,get('period','month'),date(2026,11,10),code,json.loads(get('client_basis','{}')),get('keyword',''),integer('rank_min'),integer('rank_max'),decimal('amount_min'),decimal('amount_max'),get('focus_client'),int(get('skip','0')),int(get('limit','20')))
                value.update(currencies=['CNY','USD'],missing_date=0,fallback_date=0,partial_period=True,generated_at='2026-11-10T12:00:00+08:00')
                value['project_type_totals']=project_type_totals(entries,date(2026,11,1),date(2026,12,1),code,json.loads(get('client_basis','{}')))
                reports.append(value)
            data={'currency':'ALL','currencies':['CNY','USD'],'currency_reports':reports}
        route.fulfill(content_type='application/json',body=json.dumps(data))
    def api(route):
        nonlocal hold_next
        if hold_next:
            hold_next = False
            held.append(route)
        else:
            respond(route)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge')
        context = browser.new_context(viewport={'width':1600,'height':1000})
        context.route(BASE+'/revenue-ui-test',lambda route:route.fulfill(content_type='text/html',body=html))
        context.route(BASE+'/api/**', lambda route: route.fulfill(json={'items': []}))
        context.route(re.compile('^http://localhost:3000/api/translation-revenue'),api)
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/revenue-ui-test')
        page.get_by_role('button',name='Open',exact=True).click()
        dialog = page.locator('.revenue-statistics-dialog')
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role('status').filter(has_text='正在汇总营收数据')).to_be_visible()
        page.wait_for_function("!document.querySelector('.revenue-statistics-dialog').closest('.el-overlay').className.includes('enter-active')")
        loading_box = dialog.bounding_box()
        respond(held.pop())
        expect(dialog.locator('.revenue-cards')).to_contain_text('46,500.00')
        assert dialog.bounding_box() == loading_box
        assert queries[-1]['project_type'] == ['all']
        assert queries[0]['currency']==['ALL']
        anchor=dialog.get_by_role('combobox',name='所属日期',exact=True)
        anchor.fill('2026-11-10');anchor.press('Enter')
        dialog.locator('.revenue-query').click(position={'x':5,'y':5})
        currency=dialog.get_by_role('combobox',name='币种',exact=True)
        currency_wrapper=currency.locator('xpath=ancestor::div[contains(concat(" ",normalize-space(@class)," ")," el-select__wrapper ")][1]')
        currency_wrapper.click()
        page.get_by_role('option',name='CNY',exact=True).click()
        expect(dialog.locator('.revenue-currency-reports')).to_have_count(0)
        dialog.get_by_role('button',name='重置',exact=True).click()
        expect(dialog.locator('.revenue-currency-reports')).to_be_visible()
        assert queries[-1]['currency']==['ALL']
        anchor.fill('2026-11-10');anchor.press('Enter')
        dialog.locator('.revenue-query').click(position={'x':5,'y':5})
        expect(dialog.locator('.revenue-currency-reports')).to_contain_text('USD')
        expect(dialog.locator('.revenue-currency-reports')).to_contain_text('46,500.00')
        expect(dialog.locator('.revenue-currency-reports')).to_contain_text('4,650.00')
        before=len(queries)
        dialog.get_by_role('tab',name='USD',exact=True).click()
        expect(dialog.locator('.revenue-cards')).to_contain_text('4,650.00')
        assert len(queries)==before
        assert queries[-1]['currency']==['ALL']
        from pathlib import Path
        out=Path(__file__).resolve().parents[1]/'tmp/revenue-all-currencies';out.mkdir(parents=True,exist_ok=True)
        dialog.locator('.el-dialog__body').evaluate('el=>el.scrollTop=0')
        page.wait_for_timeout(250)
        dialog.screenshot(path=str(out/'all-currencies.png'))
        dialog.get_by_role('tab',name='CNY',exact=True).click()
        expect(dialog.locator('.revenue-cards')).to_contain_text('46,500.00')
        assert not errors,errors
        browser.close()
    print('PASS: all currencies remain separate and switching first-page currency reuses results')


if __name__=='__main__':
    run()
