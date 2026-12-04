"""真实财务公共组件、四类项目模拟接口验收；不写业务库。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]
UID='11111111-1111-4111-8111-111111111111';CID='22222222-2222-4222-8222-222222222222'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
    suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/finance-records-test',component:{render:()=>null}}]})).mount('#app')</script>"
    out=ROOT/'frontend/public/help/20261204';out.mkdir(parents=True,exist_ok=True)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ['translation','interpretation','annotation','recruitment']:
            records=[];invoices=[]
            def api(route):
                req=route.request;path=urlsplit(req.url).path;params=parse_qs(urlsplit(req.url).query)
                if path.endswith('/capability'):data={'allowed':True}
                elif path.endswith('/manager-options'):data={'items':[{'id':UID,'name':'演示客户经理'}]}
                elif path.endswith('/finance-collection-followups/clients'):data={'items':[{'id':CID,'name':'演示客户甲','short_name':'演示甲','code':'DEMO-A'},{'id':'33333333-3333-4333-8333-333333333333','name':'演示已付款客户','short_name':'演示乙','code':'DEMO-B'}],'total':2}
                elif path.endswith('/finance-collection-followups/summary'):
                    data={'items':[{'client_id':cid,'count':len(records) if cid==CID else 0,'people':[{'person_id':UID,'person_name':'演示客户经理','count':len(records)}] if cid==CID and records else []} for cid in params.get('client_ids',[])],'people':[{'person_id':UID,'person_name':'演示客户经理','count':len(records)}] if records else []}
                elif '/finance-collection-followups/' in path:
                    if req.method=='POST':
                        body=req.post_data_json;assert body['occurred_at'].endswith('+08:00');data={**body,'id':str(len(records)+1),'person_name':'演示客户经理','actor_name':'演示录入人','created_at':'2026-12-04T13:00:00+08:00'};records.append(data)
                    else:data={'items':records,'total':len(records)}
                elif path.endswith('/finance-delegated-invoices'):
                    if req.method=='POST':
                        body=req.post_data_json;assert body['module']==module;data={**body,'revision':1,'amount':'200.50','actor_name':'演示客户经理','created_at':'2026-12-04T13:00:00+08:00','updated_at':'2026-12-04T13:00:00+08:00','history':[]};invoices.append(data)
                    else:data={'items':invoices,'total':len(invoices)}
                else:data={'items':[],'total':0,'documents':[],'invoice_filter_applied':True}
                route.fulfill(json=data)
            def page_for(component,props):
                page=browser.new_page(viewport={'width':1450,'height':1050});page.set_default_timeout(15000)
                page.add_init_script("localStorage.setItem('user_id',"+json.dumps(UID)+");localStorage.setItem('user_full_name','演示客户经理');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']))")
                html=prefix+f"import Component from '/src/components/common/{component}.vue';createApp({{setup(){{return ()=>h(Component,{json.dumps(props)})}}}})"+suffix
                page.route(BASE+'/finance-records-test',lambda route:route.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api);page.on('pageerror',lambda e:(errors.append(e.stack),print(e.stack,flush=True)));page.goto(BASE+'/finance-records-test');return page
            page=page_for('CollectionFollowupPanel',{'module':module,'query':{'only_mine':True}})
            expect(page.get_by_text('演示已付款客户',exact=True)).to_be_visible()
            for index in range(2):
                page.get_by_role('button',name='新增跟进点',exact=True).first.click()
                dialog=page.get_by_role('dialog',name='新增客户跟进点');page.wait_for_timeout(400)
                page.screenshot(path=str(ROOT/'tmp/followup-editor-debug.png'));dialog.locator('textarea').fill('第'+str(index+1)+'次跟进：已确认付款计划')
                if index==0:
                    page.screenshot(path=str(out/f'collection-followup-{module}-editor.png'))
                    box=dialog.locator(".el-dialog").bounding_box();header=dialog.locator('.app-window-drag-strip');point=header.bounding_box();page.mouse.move(point['x']+20,point['y']+point['height']/2);page.mouse.down();page.mouse.move(point['x']+100,point['y']+point['height']/2+30,steps=10);page.mouse.up();page.wait_for_timeout(150);assert abs(dialog.locator('.el-dialog').bounding_box()['x']-box['x'])>30,(box,dialog.locator('.el-dialog').bounding_box())
                dialog.get_by_role('button',name='保存跟进点',exact=True).click();expect(dialog).not_to_be_visible()
            expect(page.get_by_role('button',name='2 次',exact=True)).to_be_visible()
            page.get_by_role('button',name='2 次',exact=True).click();expect(page.get_by_role('dialog',name='演示客户甲 · 跟进过程')).to_contain_text('第2次跟进')
            page.screenshot(path=str(out/f'collection-followup-{module}-history.png'));page.get_by_role('button',name='关闭',exact=True).last.click()
            page.locator('.collection-followup-panel .el-select').first.click();page.get_by_role('option',name='无跟进',exact=True).click();expect(page.get_by_text('演示客户甲',exact=True)).to_have_count(0);expect(page.get_by_text('演示已付款客户',exact=True)).to_be_visible();page.screenshot(path=str(out/f'collection-followup-{module}-filters.png'));page.close()
            page=page_for('DelegatedInvoiceWorkspace',{'module':module})
            page.get_by_role('button',name='新增代开发票项目').click();dialog=page.get_by_role('dialog');page.wait_for_timeout(400)
            dialog.locator('.el-form-item').filter(has_text='对方发票抬头／公司名称').locator('input,textarea').first.fill('演示代开客户有限公司');dialog.locator('.el-form-item').filter(has_text='开票金额').locator('input').first.fill('200.50');dialog.locator('.el-form-item').filter(has_text='服务项目').locator('input,textarea').first.fill('翻译服务');dialog.locator('.el-form-item').filter(has_text='开票说明').locator('input,textarea').first.fill('按确认后的抬头开票');dialog.locator('.el-form-item').filter(has_text='代开说明').locator('input,textarea').first.fill('受托代开发票')
            page.screenshot(path=str(out/f'delegated-invoice-{module}-editor.png'));dialog.get_by_role('button',name='保存',exact=True).click();expect(dialog).not_to_be_visible();expect(page.locator('#app').get_by_text('演示代开客户有限公司',exact=True)).to_be_visible();page.screenshot(path=str(out/f'delegated-invoice-{module}-list.png'));page.close()
            component='ProjectPaymentDialog' if module=='translation' else 'BusinessInvoiceWorkspace'
            page=page_for(component,{'modelValue':True,'module':module});expect(page.get_by_role('tab',name='代开发票',exact=True)).to_be_visible();page.get_by_role('tab',name='代开发票',exact=True).click();expect(page.get_by_role('button',name='新增代开发票项目')).to_be_visible();page.screenshot(path=str(out/f'delegated-invoice-{module}-entry.png'));page.close()
        browser.close()
    assert not errors,errors
    print('PASS: four-module followup append/history/filter and draggable editor; delegated invoices create/list and top-window tabs')
if __name__=='__main__':run()
