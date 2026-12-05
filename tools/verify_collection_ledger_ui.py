"""四类追账整合表与分页；所有业务接口模拟，不读取或写入业务库。"""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://127.0.0.1:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=20).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    units=[]
    for i in range(26):
        client='c1' if i<13 else 'c2'
        project=dict(id='p'+str(i),project_name='项目'+str(i),order_no='TP-261205-'+str(i),client_id=client,client_short_name='客户'+client,sub_client_id='child'+str(i%2),sub_client_short_name='子客户'+str(i%2),client_manager='经理'+client,payment_method='individual',pricing_mode='metric',first_billing_period={'month':'2026-12','number':1})
        units.append(dict(id='u'+str(i),client_id=client,ledger_root_ids=[project['id']],ledger_kind='project',ledger_amounts={'CNY':str(i+100)},ledger_received_totals={'CNY':'10'},ledger_payment_difference={'CNY':str(-i-90)},ledger_payment_label='部分已付款',payment_status='deposit',audit_projects=[project],ledger_notes=[dict(id='note'+str(i)+'-'+str(n),order_no='DEMO-'+str(i)+'.'+str(n),explanation='演示说明') for n in range(3)]))
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ['translation','interpretation','annotation','recruitment']:
            calls=[]
            def api(route):
                path=urlsplit(route.request.url).path;params=parse_qs(urlsplit(route.request.url).query);calls.append((path,params))
                if path.endswith('/page'):data={'items':units,'total':26,'settlement_units':True}
                elif path.endswith('/ledger'):data={'items':[],'audit_units':units,'units':[],'covered_project_ids':[]}
                elif path.endswith('/clients'):data={'items':[{'id':c,'short_name':'客户'+c,'code':c} for c in ['c1','c2']],'total':2}
                elif path.endswith('/summary'):data={'items':[{'client_id':c,'count':2 if c=='c1' else 12,'people':[{'person_id':'actor','person_name':'跟进人甲','count':2 if c=='c1' else 12}]} for c in ['c1','c2']],'people':[{'person_id':'actor','person_name':'跟进人甲','count':14}]}
                elif path.endswith('/c1') or path.endswith('/c2'):
                    skip=int(params.get('skip',[0])[0]);limit=int(params.get('limit',[20])[0])
                    data={'items':[dict(id=str(i),person_name='跟进人甲',content='跟进记录'+str(i),occurred_at='2026-12-05T12:00:00+08:00') for i in range(skip,min(51,skip+limit))],'total':51}
                else:data={'items':[],'total':0,'allowed':False}
                route.fulfill(json=data)
            component='ProjectPaymentDialog' if module=='translation' else 'BusinessFinanceLedgerDialog'
            props={'ledgerOnly':True} if module=='translation' else {'module':module}
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Component from COMPONENT;
createApp({setup(){const clicked=ref('');return()=>h('div',[h('output',{id:'clicked'},clicked.value),h(Component,{...PROPS,modelValue:true,onPrice:row=>clicked.value=row.id,onEdit:row=>clicked.value=row.id})])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/collection-table-test',component:{render:()=>null}}]})).mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')).replace('from COMPONENT','from '+json.dumps('/src/components/common/'+component+'.vue')).replace('...PROPS','...'+json.dumps(props))
            page=browser.new_page(viewport={'width':1920,'height':1200});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','collection-user');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            page.route(BASE+'/api/**',api);page.route(BASE+'/collection-table-test',lambda route:route.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(BASE+'/collection-table-test');page.get_by_role('tab',name='追账',exact=True).click()
            table=page.locator('.collection-followup-panel .finance-audit-table');expect(table).to_be_visible()
            expect(table.locator('tbody tr')).to_have_count(20)
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            page.get_by_role('button',name='最大化窗口',exact=True).click();page.wait_for_timeout(250)
            page.screenshot(path=str(ROOT/f'frontend/public/help/20261205/collection-table-{module}.png'))
            page.get_by_role('button',name='还原窗口',exact=True).click();page.wait_for_timeout(250)
            headers=table.locator('thead th').all_text_contents()
            expected=['客户经理','客户简称','子客户','对账单/合并/项目','金额／项目计费金额','付款状态','客户实际付款（各期累计）','付款差额（累计实付－应付）','说明','跟进次数','各跟进人次数','操作']
            assert len(headers)==13,headers
            for actual,label in zip(headers[1:],expected):assert label in actual,(actual,label)
            expect(page.locator('.payment-filter-bar')).to_have_count(0)
            notes=table.locator('.finance-notes-list').first;expect(notes.locator('section')).to_have_count(1)
            notes.get_by_role('button',name='展开其余 2 个订单',exact=True).click();expect(notes.locator('section')).to_have_count(3)
            notes.get_by_role('button',name='收起其他订单',exact=True).click();expect(notes.locator('section')).to_have_count(1)
            expect(table.locator('tbody tr')).to_have_count(20)
            pager=page.locator('.collection-followup-panel > .el-pagination')
            pager.locator('.el-select').click();page.get_by_role('option',name=re.compile(r'^10\D')).click();expect(table.locator('tbody tr')).to_have_count(10)
            pager.locator('button.btn-next').click();expect(table.locator('tbody tr')).to_have_count(10)
            pager.locator('.el-select').click();page.get_by_role('option',name=re.compile(r'^50\D')).click();expect(table.locator('tbody tr')).to_have_count(26)
            table.get_by_role('columnheader',name=re.compile('跟进次数')).first.locator('.descending').click();expect(table.locator('tbody tr').first).to_contain_text('客户c2')
            table.get_by_role('button',name='子客户筛选',exact=True).click();panel=page.locator('.el-popover:visible').last;panel.get_by_role('textbox').fill('子客户1');panel.get_by_role('button',name='确定',exact=True).click();expect(table.locator('tbody tr')).to_have_count(13)
            table.get_by_role('button',name='价格与付款',exact=True).first.click();expect(page.locator('#clicked')).not_to_have_text('')
            table.get_by_role('button',name='查看跟进过程',exact=True).first.click();dialog=page.get_by_role('dialog').last;expect(dialog).to_contain_text('跟进记录0')
            dialog.locator('.el-pagination .el-select').click();page.get_by_role('option',name=re.compile(r'^50\D')).click();expect(dialog.locator('tbody tr')).to_have_count(50)
            assert any(path.endswith('/c2') and params.get('limit')==['50'] and params.get('skip')==['0'] for path,params in calls),calls[-3:]
            dialog.get_by_role('button',name='关闭',exact=True).click()
            page.get_by_role('button',name='字段设置',exact=True).click();settings=page.locator('.table-column-settings-popover:visible');settings.locator('label').filter(has_text='客户经理').click();settings.get_by_role('button',name='拖动排序：金额／项目计费金额',exact=True).press('ArrowUp');page.keyboard.press('Escape');page.locator('body').click(position={'x':5,'y':5})
            expect(table.get_by_role('columnheader',name=re.compile('客户经理'))).to_have_count(0)
            page.reload();page.get_by_role('tab',name='追账',exact=True).click();expect(table.get_by_role('columnheader',name=re.compile('客户经理'))).to_have_count(0)
            page.close();print('PASS',module,flush=True)
        browser.close()
    assert not errors,errors
    print('PASS: 四类追账字段顺序、合并表、筛选排序、字段持久化、列表和历史10/20/50分页。')

if __name__=='__main__':run()
