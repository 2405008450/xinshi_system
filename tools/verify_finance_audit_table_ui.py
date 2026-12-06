"""四类查账表：有效单去重、子客户对齐、项目展开、字段设置与筛选排序；接口全模拟。"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from finance_audit_presentation import filter_units,payment_counts
BASE='http://127.0.0.1:3000'


def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=20).read().decode()
    def dependency(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    def project(uid,child,method='individual',required=False):
        return dict(id=uid,client_id='client-a',client_short_name='客户甲',project_name='项目'+uid,order_no='TP-261205-'+uid,
                    sub_client_id=child,sub_client_short_name='子客户'+child if child else '',payment_method=method,pricing_mode='metric',
                    first_billing_period={'month':'2026-12','number':1},billing_month='2026-12',statement_required=required,word_count_filled=True,unit_price_filled=True)
    def unit(uid,projects,kind='project'):
        return dict(id=uid,client_id='client-a',client_short_name='客户甲',ledger_kind=kind,ledger_label='有效对账单' if kind=='statement' else '项目'+uid,
                    ledger_board_id='board-1' if kind=='statement' else None,ledger_root_ids=[row['id'] for row in projects],ledger_months=['2026-12'],
                    ledger_amounts={'CNY':'100'},ledger_received_totals={},ledger_payment_difference={'CNY':'-100'},audit_projects=projects,
                    ledger_notes=[dict(id=uid+'note'+str(index),order_no='DEMO-'+uid+'.'+str(index),explanation='演示说明'+str(index)) for index in range(3)],payment_status='unpaid',ledger_payment_label='未付款')
    units=[unit('statement:board-1',[project('doc-a','A'),project('doc-b','B')],'statement'),
           unit('sub',[project('sub-1','A','sub_client'),project('sub-2','A','sub_client')],'merged'),
           unit('monthly',[project('monthly-1','B','monthly'),project('monthly-2','B','monthly')],'merged'),
           unit('individual',[project('individual','A')]),
           *[unit('missing'+str(i),[project('missing'+str(i),'A',required=True)]) for i in range(1,4)],
           unit('special',[project('special','B','special')])]
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            component='ProjectPaymentDialog' if module=='translation' else 'BusinessFinanceLedgerDialog'
            props={'ledgerOnly':True} if module=='translation' else {'module':module}
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Component from COMPONENT;
createApp({setup(){const clicked=ref('');return()=>h('div',[h('output',{id:'clicked'},clicked.value),h(Component,{...PROPS,modelValue:true,onPrice:row=>clicked.value='price:'+row.id,onEdit:row=>clicked.value='price:'+row.id,onStatement:row=>clicked.value='statement:'+row.statementBoardId})])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/audit-table-test',component:{render:()=>null}}]})).mount('#app');
</script>'''.replace('from VUE','from '+dependency('vue')).replace('from ROUTER','from '+dependency('vue-router')).replace('from COMPONENT','from '+json.dumps('/src/components/common/'+component+'.vue')).replace('...PROPS','...'+json.dumps(props))
            requests=[]
            def api(route):
                path=urlsplit(route.request.url).path;params=parse_qs(urlsplit(route.request.url).query)
                if path.endswith('/page'):
                    requests.append(params)
                    selected=filter_units(units,params.get('audit_filters',['{}'])[0],params.get('audit_sort',[''])[0])
                    value={'items':selected,'total':1 if selected else 0,'audit_customer_groups_applied':True,
                           'ledger_summary':{'collection_counts':payment_counts(selected),'project_count':10,'client_count':1,'invoice_totals':{'CNY':'100'},'unissued_totals':{'CNY':'100'},
                                             'clients':[{'name':'客户乙','project_count':2,'invoice_totals':{'CNY':'20'}},{'name':'客户甲','project_count':10,'invoice_totals':{'CNY':'100'}}]}}
                elif path.endswith('/ledger'):value={'items':[],'units':[],'covered_project_ids':[],'audit_units':units}
                else:value={'items':[],'total':0,'allowed':False,'documents':[]}
                route.fulfill(json=value)
            page=browser.new_page(viewport={'width':1920,'height':1200});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','audit-user-a');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            page.route(BASE+'/api/**',api);page.route(BASE+'/audit-table-test',lambda route:route.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(BASE+'/audit-table-test');table=page.locator('.finance-audit-table');expect(table).to_be_visible()
            expect(table.get_by_role('button',name='有效对账单',exact=True)).to_have_count(1)
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            page.get_by_role('button',name='最大化窗口',exact=True).click();page.wait_for_timeout(250)
            page.screenshot(path=str(ROOT/f'frontend/public/help/20261205/audit-table-{module}.png'))
            page.get_by_role('button',name='还原窗口',exact=True).click();page.wait_for_timeout(250)
            headers=table.locator('thead th').all_text_contents()
            assert '客户简称' in headers[1] and '子客户' in headers[2] and '计价/结算' in headers[3],headers
            assert not any('订单号' in text for text in headers)
            assert not any('账单月份' in text or '填写情况' in text for text in headers)
            assert next(i for i,text in enumerate(headers) if '金额／项目计费金额' in text)<next(i for i,text in enumerate(headers) if text.strip()=='付款状态')
            stats=page.locator('.ledger-audit-summary');assert not stats.evaluate('el=>el.open')
            assert stats.bounding_box()['y']>table.bounding_box()['y']
            search=page.locator('.payment-overview-search input' if module=='translation' else '.business-ledger-search input')
            assert search.bounding_box()['x']<table.bounding_box()['x']+table.bounding_box()['width']/2
            toolbar=page.locator('.payment-overview-search' if module=='translation' else '.business-ledger-search')
            settingsButton=toolbar.get_by_role('button',name='字段设置',exact=True);expect(settingsButton).to_be_visible()
            assert settingsButton.bounding_box()['x']>search.bounding_box()['x']+search.bounding_box()['width']
            notes=table.locator('.finance-notes-list').first
            expect(notes.locator('section')).to_have_count(1)
            remaining=int(re.search(r'\d+',notes.get_by_role('button',name=re.compile('展开其余')).inner_text()).group())
            notes.scroll_into_view_if_needed();notes.screenshot(path=str(ROOT/f'frontend/public/help/20261205/notes-collapsed-{module}.png'),animations='disabled')
            notes.get_by_role('button',name=re.compile('展开其余')).click();expect(notes.locator('section')).to_have_count(remaining+1)
            notes.screenshot(path=str(ROOT/f'frontend/public/help/20261205/notes-expanded-{module}.png'),animations='disabled')
            notes.get_by_role('button',name='收起其他订单',exact=True).click();expect(notes.locator('section')).to_have_count(1)
            page.get_by_text('全部状态（可多选）',exact=True).click()
            expect(page.get_by_text('已付全款（仅有差额）',exact=True)).to_be_visible()
            page.keyboard.press('Escape')
            expect(table.get_by_role('button',name='有效对账单',exact=True)).to_have_count(1)
            table.get_by_role('button',name='有效对账单',exact=True).click()
            popup=page.locator('.customer-statement-dialog:visible' if module=='translation' else '.interpretation-statement-dialog:visible');expect(popup).to_be_visible()
            popup.get_by_role('button',name='关闭窗口',exact=True).click();expect(popup).to_have_count(0)
            expect(table).to_be_visible();assert page.url==BASE+'/audit-table-test'
            expect(table.get_by_text('未在任何有效对账单内',exact=True)).to_have_count(2)
            expect(table.get_by_role('button',name='项目missing3',exact=True)).to_have_count(0)
            table.get_by_role('button',name='展开其余 1 个项目',exact=True).click();expect(table.get_by_role('button',name='项目missing3',exact=True)).to_be_visible()
            table.get_by_role('button',name=re.compile('^子客户合并结算项目')).click();table.get_by_role('button',name='项目sub-2',exact=True).click();expect(page.locator('#clicked')).to_have_text('price:sub-2')
            table.get_by_role('button',name=re.compile('^多单合并结算项目')).click();table.get_by_role('button',name='项目monthly-1',exact=True).click();expect(page.locator('#clicked')).to_have_text('price:monthly-1')
            table.get_by_role('button',name='项目individual',exact=True).click();expect(page.locator('#clicked')).to_have_text('price:individual')
            assert table.locator('tbody td').first.evaluate("el=>getComputedStyle(el).borderBottomStyle")=='dashed'
            page.get_by_role('button',name='字段设置',exact=True).click();settings=page.locator('.table-column-settings-popover:visible')
            settings.locator('label').filter(has_text='账单月份／账期').click();settings.locator('label').filter(has_text='填写情况').click()
            settings.screenshot(path=str(ROOT/f'frontend/public/help/20261205/audit-fields-{module}.png'))
            handle=settings.get_by_role('button',name='拖动排序：金额／项目计费金额',exact=True);handle.focus();handle.press('ArrowUp')
            page.keyboard.press('Escape');page.locator('body').click(position={'x':5,'y':5})
            expect(table.get_by_role('columnheader',name=re.compile('账单月份／账期'))).to_be_visible()
            page.reload();expect(table.get_by_role('columnheader',name=re.compile('填写情况'))).to_be_visible()
            headers=table.locator('thead th').all_text_contents();assert next(i for i,text in enumerate(headers) if '金额／项目计费金额' in text)<next(i for i,text in enumerate(headers) if '对账单/合并/项目' in text)
            table.get_by_role('button',name='子客户筛选',exact=True).click();panel=page.locator('.el-popover:visible').last
            panel.get_by_role('textbox').fill('子客户B');panel.get_by_role('button',name='确定',exact=True).click()
            expect(table.get_by_role('button',name='项目individual',exact=True)).to_have_count(0)
            table.get_by_role('columnheader',name=re.compile('客户简称')).locator('.ascending').click()
            if module=='translation':
                page.wait_for_function("document.querySelector('.finance-audit-table')!==null")
                page.wait_for_timeout(450);assert requests[-1].get('audit_sort')==['customer:ascending'],requests[-1]
                stats=page.locator('.ledger-audit-summary');assert not stats.evaluate('el=>el.open')
                stats.locator(':scope > summary').click()
                expect(stats).to_contain_text('已付全款但有差额')
                assert stats.bounding_box()['y']>table.bounding_box()['y']
                page.get_by_text('按客户汇总查看',exact=True).click();summary=page.locator('.ledger-audit-summary .el-table')
                expect(summary.get_by_role('button',name='客户筛选',exact=True)).to_be_visible()
                summary.get_by_role('columnheader',name=re.compile('项目数')).locator('.ascending').click()
                expect(summary.locator('tbody tr').first).to_contain_text('客户乙')
            page.close();print('PASS',module)
        browser.close()
    assert not errors,errors
    print('PASS: 四类查账列顺序、整单去重、灰色虚线、展开链接、字段设置持久化及筛选排序。')


if __name__=='__main__':run()
