"""Four price editors: collapsed settings, nested settings, and reopen reset. Mock APIs only."""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000';OUT=ROOT/'frontend/public/help/20261211'


def run(pricing='fixed',pricing_layout=False):
    source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
    html='''<meta charset="UTF-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref,reactive} from VUE;import {createRouter,createWebHistory} from ROUTER;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Translation from '/src/views/project/translation/CustomerFinance.vue';import Oral from '/src/components/common/InterpretationFinanceEditor.vue';import Business from '/src/components/common/BusinessFinanceFields.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import {emptyInterpretationFinance} from '/src/utils/interpretationCustomerFinance.js';
const module=MODULE,editor=ref(),visible=ref(false),model=reactive(emptyInterpretationFinance());model.settlement.payment_method='individual';model.settlement.billing_month='2026-12';model.settlement.pricing_mode=PRICING;model.settlement.tax_basis='excl_tax';model.rates=[{direction:'演示职位',unit:'人',currency:'CNY',quantity:2,amount:10,taxPrices:{unitPriceExclTax:10,unitPriceInclTax:20,totalExclTax:PRICING==='fixed'?100:null,totalInclTax:PRICING==='fixed'?110:null}}];
createApp({render:()=>h('main',{},[h('button',{onClick:()=>{if(module==='translation')editor.value.openOrderPricing({id:'p1',rootId:'p1'});else if(module==='interpretation')editor.value.open();else visible.value=true}},'打开价格窗口'),module==='translation'?h(Translation,{ref:editor,editorOnly:true}):module==='interpretation'?h(Oral,{ref:editor,targetId:'p1',canWrite:true,hideTrigger:true}):h(Dialog,{modelValue:visible.value,'onUpdate:modelValue':value=>visible.value=value,title:'价格与付款',width:'1200px'},{default:()=>visible.value?h(AppForm,{model},()=>h(Business,{modelValue:model,module,project:{id:'p1',client_id:'c1',sub_client_id:'s1',order_no:'DEMO-001',billing_month:'2026-12',project_name:'演示项目'}})):null,footer:()=>h('button',{onClick:()=>visible.value=false},'关闭')})])}).use(ElementPlus).use(createRouter({history:createWebHistory(),routes:[{path:'/price-collapse-test',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    item=dict(id='p1',rootId='p1',orderNo='TP-DEMO',clientId='c1',subClientId='s1',clientShortName='演示客户',projectName='演示项目',paymentMethod='individual',pricingMode='fixed',prices=[],children=[],billingMonth='2026-12',billingTotals={},totals={},wordCountMatrix={'customer':{'pages':2}},statementRequired=True,quotationRequired=False)
    if pricing!='fixed':
        item.update(pricingMode='metric',languagePair='中→英',prices=[dict(currency='CNY',metric='customer_auto:pages',unitSize=1,taxPrices={'unitPriceExclTax':10,'unitPriceInclTax':20})])
    else:item.update(currency='CNY',adjustedTotal=100,adjustedTotalInclTax=110)
    if pricing=='aggregate':item.update(priceAggregate=True,billingTotals={'CNY':'20.00'},calculatedTotalsExclTax={'CNY':'20.00'},calculatedTotalsInclTax={'CNY':'40.00'},totalsExclTax={'CNY':'20.00'},totalsInclTax={'CNY':'40.00'})
    def api(route):
        assert route.request.method=='GET' or route.request.url.endswith('/entry-deadlines'),'Unexpected business write: '+route.request.method+' '+route.request.url
        path=urlsplit(route.request.url).path
        if path=='/api/translation-customer-finance/project/p1':data=dict(item=item,version='demo',payment={'payments':[],'version':'demo'})
        elif path=='/api/interpretation-customer-finance/project/p1':data=dict(id='p1',ready=True,revision=1,client_id='c1',sub_client_id='s1',client_short_name='演示客户',order_no='IP-DEMO',billing_month='2026-12',directions=[],payload={'rates':[] if pricing=='fixed' else [dict(direction='中 ↔ 英',unit='小时',currency='CNY',quantity=2,amount=10,tax_prices={'unit_price_excl_tax':10,'unit_price_incl_tax':20})],'settlement':{'payment_method':'individual','pricing_mode':'fixed' if pricing=='fixed' else 'time','tax_basis':'excl_tax','billing_month':'2026-12'},'fixed_totals':[dict(currency='CNY',amount=100,tax_prices={'total_excl_tax':100,'total_incl_tax':110})] if pricing=='fixed' else [],'adjusted_totals':[],'settlement_adjustments':[]})
        elif path.endswith('/page'):data={'items':[],'total':0,'client_subtotals':[]}
        elif path.endswith('/preferences') or '/sub-client/s1' in path:data={'revision':1,'sub_client_name':'演示子客户','sub_client_code':'DEMO-SUB','statement_required':True}
        elif path.endswith('/settlement-party'):data={'party':'sub_client','revision':1}
        elif '/manager-options' in path:data=[]
        else:data={'items':[],'total':0,'ready':True,'party':'sub_client','subject_key':'shenzhen','revision':1,'payments':[],'users':[],'documents':[]}
        route.fulfill(json=data)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in (('translation',) if pricing=='aggregate' else ('translation','interpretation','annotation','recruitment')):
            ctx=browser.new_context(viewport={'width':1500,'height':1000});ctx.add_init_script("localStorage.setItem('user_id','demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','clients:read','clients:write','finance:read','finance:write']))")
            ctx.route(BASE+'/api/**',api);ctx.route(BASE+'/price-collapse-test',lambda route:route.fulfill(content_type='text/html',body=html.replace('MODULE',json.dumps(module)).replace('PRICING',json.dumps('fixed' if pricing=='fixed' else 'time'))))
            page=ctx.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE+'/price-collapse-test')
            page.get_by_role('button',name='打开价格窗口',exact=True).click()
            dialog=page.locator('.el-dialog:visible').last
            settings=dialog.locator('details.finance-settings-disclosure[data-dialog-field-search-group-title$="客户结算设置"]').first
            mode=dialog.locator('details.finance-settings-disclosure[data-dialog-field-search-group-title$="结算模式"]')
            pricing_section=dialog.locator('details.finance-settings-disclosure[data-dialog-field-search-group-title$="计价方式"]')
            panel=dialog.locator('details.finance-price-total-panel')
            payment=dialog.locator('details.payment-registration-fields')
            plan=dialog.locator('details.settlement-payment-plan')
            blocks=[mode,pricing_section,settings,panel,plan,payment]
            if pricing=='aggregate':
                blocks.append(dialog.locator('details[data-dialog-field-search-group-title$="子订单收费明细"]'))
            for block in blocks:
                expect(block.locator(':scope > summary')).to_be_visible()
                expect(block).not_to_have_attribute('open','')
            expect(payment.locator('.payment-status-controls')).not_to_be_visible()
            OUT.mkdir(exist_ok=True);page.screenshot(path=str(OUT/f'price-{module}-settings-collapsed.png'))
            plan.locator(':scope > summary').click()
            plan.locator('.el-radio').filter(has_text='一次性付款').click()
            expected=100 if pricing=='fixed' else 20
            expect(plan.locator('.plan-total input')).to_have_value(f'CNY {expected}.00')
            plan.locator('.el-radio').filter(has_text='分期付款').click()
            stages=plan.locator('.plan-stages input')
            expect(stages).to_have_count(2)
            for _ in range(2):plan.get_by_role('button',name='新增中期款').click()
            expect(stages).to_have_count(4)
            for index,amount in enumerate([2,3,4,expected-10]):
                stages.nth(index).fill(str(amount))
                stages.nth(index).press('Tab')
            expect(plan.locator('.plan-balance')).to_contain_text('还差')
            stages.last.fill(str(expected-9));stages.last.press('Tab')
            expect(plan.locator('.plan-balance')).to_contain_text('与应收总额一致')
            expect(payment).not_to_have_attribute('open','')
            if module=='translation' and pricing=='fixed':
                plan.screenshot(path=str(OUT/'price-translation-payment-plan.png'),animations='disabled')
            plan.get_by_role('button',name='删除中期款1').click()
            expect(stages).to_have_count(3)
            plan.get_by_role('button',name='清除计划').click()
            expect(stages).to_have_count(0)
            plan.locator(':scope > summary').click()
            for block in blocks[3:]:
                block.locator(':scope > summary').click()
                expect(block).to_have_attribute('open','')
                expect(block.locator(':scope > .finance-settings-disclosure-content')).to_be_visible()
                block.locator(':scope > summary').click()
            expect(panel).not_to_have_attribute('open','')
            for block in (mode,pricing_section,settings):block.locator(':scope > summary').click();expect(block).to_have_attribute('open','')
            child=settings.locator('details.finance-settings-disclosure[data-dialog-field-search-group-title="子客户结算设置"]')
            expect(child).to_have_count(1);expect(child).not_to_have_attribute('open','')
            child.locator(':scope > summary').click();expect(child).to_have_attribute('open','')
            page.screenshot(path=str(OUT/f'price-{module}-settings-expanded.png'))
            for block in blocks[3:]:block.locator(':scope > summary').click()
            expect(payment.locator('.payment-status-controls')).to_be_visible()
            dialog.locator('.el-dialog__footer').get_by_role('button',name='取消' if module=='translation' else '关闭',exact=True).click()
            page.get_by_role('button',name='打开价格窗口',exact=True).click()
            for block in blocks:expect(block).not_to_have_attribute('open','')
            settings.locator(':scope > summary').click();expect(child).not_to_have_attribute('open','')
            if module in ('translation','interpretation'):
                search=dialog.locator('.dialog-field-search-header__search input').first
                search.fill('账单月份')
                page.get_by_role('option').filter(has_text='账单月份').first.click()
                expect(mode).to_have_attribute('open','')
                expect(mode.locator('.is-dialog-field-search-highlight')).to_be_visible()
                search.click()
                search.fill('付款状态')
                page.get_by_role('option').filter(has_text='付款状态').first.click()
                expect(payment).to_have_attribute('open','')
                expect(payment.locator('.is-dialog-field-search-highlight')).to_be_visible()
                payment.locator(':scope > summary').click()
            if pricing_layout:
                for block in (mode,pricing_section,settings):
                    if block.get_attribute('open') is not None:block.locator(':scope > summary').click()
                page.set_viewport_size({'width':1500,'height':1900})
                maximize=dialog.get_by_role('button',name='最大化窗口',exact=True)
                if maximize.count():maximize.click()
                dialog.evaluate("element=>{element.querySelector('.el-dialog__body').scrollTop=0}")
                panel.locator(':scope > summary').click()
                unit=panel.locator('.finance-unit-price-region');total=panel.locator('.finance-total-price-region')
                expect(unit).to_be_visible();expect(total).to_be_visible()
                expect(total.locator('.el-select[aria-label="总价展示口径"]')).to_have_count(0)
                fees=unit.locator('details.finance-additional-fees');expect(fees).not_to_have_attribute('open','')
                before=total.locator('.finance-project-amount').last
                expect(before).to_contain_text('100.00' if pricing=='fixed' else '20.00')
                total.get_by_role('tab',name=re.compile('^含税总价')).first.click()
                expect(before).to_contain_text('110.00' if pricing=='fixed' else '40.00')
                if pricing=='metric':
                    expect(unit.get_by_text('不含税客户单价' if module=='translation' else '不含税单价',exact=True).first).to_be_visible()
                    expect(unit.get_by_text('含税客户单价' if module=='translation' else '含税单价',exact=True).first).to_be_visible()
                panel.screenshot(path=str(OUT/f'price-{module}-{pricing}-panel.png'))
                fees.locator(':scope > summary').click();expect(fees.locator('.additional-service-prices')).to_be_visible()
                fees.screenshot(path=str(OUT/f'price-{module}-{pricing}-fees.png'))
                if pricing=='metric' and module in ('annotation','recruitment'):
                    overrides=total.locator('details[data-dialog-field-search-group-title="明细总价（选填）"]')
                    overrides.locator(':scope > summary').click()
                    field=overrides.locator('input').first;field.fill('60');field.press('Tab')
                    expect(before).to_contain_text('60.00')
                    total.get_by_role('tab',name=re.compile('^不含税总价')).first.click()
                    expect(before).to_contain_text('20.00')
                    total.get_by_role('tab',name=re.compile('^含税总价')).first.click()
                    expect(field).to_have_value('60.00')
                    field.fill('');field.press('Tab');expect(before).to_contain_text('40.00')

            assert not errors,errors
            ctx.close()
        browser.close()
    print('PASS settings collapse/reopen/field navigation; pricing layout, tax tabs and project amounts verified when enabled; no business writes; '+pricing)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--pricing',choices=['metric','fixed','aggregate'],default='fixed');parser.add_argument('--pricing-layout',action='store_true');args=parser.parse_args();run(args.pricing,args.pricing_layout)
