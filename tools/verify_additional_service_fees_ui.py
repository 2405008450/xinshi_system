"""四类主表整理/排版单价小窗：实际组件、模拟接口，兼作帮助截图生成。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://127.0.0.1:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    out=ROOT/'frontend/public/help/20261206';out.mkdir(parents=True,exist_ok=True);errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module,label in [('translation','笔译'),('interpretation','口译'),('annotation','标注'),('recruitment','招聘')]:
            requests=[];stored={}
            context=dict(id='fee-order',root_id='fee-order',rootId='fee-order',order_no='DEMO-261205-001',project_name='演示费用项目',revision=1,ready=True,aggregate_version='demo',billing_tax_mode='excl_tax',
                         word_count_matrix={'customer':{'pages':3,'documents':2}},
                         payload={'rates':[],'settlement':{'tax_basis':'excl_tax','pricing_mode':'time','payment_method':'individual'},'settlement_adjustments':[],'fixed_totals':[],'adjusted_totals':[],'workload_counts':{'pages':3,'documents':2}})
            def api(route):
                path=urlsplit(route.request.url).path
                if route.request.method in ['PATCH','PUT']:
                    requests.append(route.request.post_data_json);stored.update(route.request.post_data_json['additional_fees'])
                if '/translation-customer-finance/project/' in path:data={'item':{**context,'additional_fees':stored},'version':'demo-version'}
                else:data={**context,'payload':{**context['payload'],'additional_fees':stored}}
                route.fulfill(json=data)
            html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{padding:60px;font-family:Arial}#app{display:flex;justify-content:center}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import Component from '/src/components/common/AdditionalFeesPopover.vue';createApp({render:()=>h('div',[h('h3',TITLE),h(Component,{row:ROW,module:MODULE})])}).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('TITLE',json.dumps(label+' · 财务主表单价')).replace('ROW',json.dumps(context)).replace('MODULE',json.dumps(module))
            page=browser.new_page(viewport={'width':1400,'height':1150});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','fee-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
            page.route(BASE+'/api/**',api);page.route(BASE+'/fee-ui-test',lambda route:route.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/fee-ui-test')
            page.get_by_role('button',name='整理单价／排版单价',exact=True).click();panel=page.locator('.additional-fees-popper:visible');expect(panel.get_by_text('整理与排版单价',exact=True).last).to_be_visible()
            expect(panel.get_by_role('button',name='保存整理／排版单价',exact=True)).to_be_enabled()
            expect(panel.locator('.service-fee-row')).to_have_count(2)
            for row in panel.locator('.service-fee-row').all():expect(row).to_contain_text('CNY');expect(row).to_contain_text('页')

            panel.get_by_role('spinbutton',name='整理单价不含税金额',exact=True).fill('5');panel.get_by_role('spinbutton',name='整理单价含税金额',exact=True).fill('6');panel.get_by_role('spinbutton',name='排版单价不含税金额',exact=True).fill('3')
            field=panel.locator('.el-select').filter(has=page.get_by_label('排版单价单位',exact=True));field.locator('.el-select__wrapper').click();popup=field.get_by_role('combobox').get_attribute('aria-controls');page.locator('[id="'+popup+'"]').get_by_role('option',name='份',exact=True).click()
            expect(panel.locator('.service-fee-row').first).to_contain_text('CNY 15.00');expect(panel.locator('.service-fee-row').last).to_contain_text('CNY 6.00')
            mode=page.get_by_role('combobox',name='整理单价取量方式',exact=True)
            panel.locator('.el-select').filter(has=mode).locator('.el-select__wrapper').click();panel.get_by_role('option',name='人工调整',exact=True).click()
            expect(panel.get_by_role('spinbutton',name='整理单价人工数量',exact=True)).to_have_value('3.0000')
            panel.get_by_role('spinbutton',name='整理单价人工数量',exact=True).fill('7')
            expect(panel.locator('.service-fee-row').first).to_contain_text('CNY 35.00')
            expect(panel.locator('.service-fee-row').last).to_contain_text('CNY 6.00')
            panel.screenshot(path=str(out/f'additional-fees-manual-{module}.png'))
            panel.get_by_role('button',name='保存整理／排版单价',exact=True).click();expect(panel).not_to_be_visible()
            assert requests[-1]['additional_fees']['sorting']['amount']==5,requests[-1]
            assert requests[-1]['additional_fees']['layout']['unit']=='documents',requests[-1]
            assert requests[-1]['additional_fees']['sorting']['quantity_override']==7
            assert requests[-1]['additional_fees']['sorting']['quantity_mode']=='manual'
            if module=='translation':assert requests[-1]['order_id']=='fee-order'
            else:assert requests[-1]['workload_counts']=={'pages':3,'documents':2}
            page.get_by_role('button',name='整理单价／排版单价',exact=True).click();expect(panel.get_by_role('spinbutton',name='整理单价不含税金额',exact=True)).to_have_value('5.000000')
            expect(panel.get_by_role('spinbutton',name='整理单价人工数量',exact=True)).to_have_value('7.0000')
            mode=page.get_by_role('combobox',name='整理单价取量方式',exact=True)
            panel.locator('.el-select').filter(has=mode).locator('.el-select__wrapper').click();panel.get_by_role('option',name='自动取量',exact=True).click()
            expect(panel.get_by_role('spinbutton',name='整理单价人工数量',exact=True)).to_have_count(0)
            expect(panel.locator('.service-fee-row').first).to_contain_text('CNY 15.00')
            panel.get_by_role('button',name='保存整理／排版单价',exact=True).click();expect(panel).not_to_be_visible()
            assert requests[-1]['additional_fees']['sorting']['quantity_mode']=='auto'
            assert requests[-1]['additional_fees']['sorting']['quantity_override'] is None
            page.close();print('PASS',module,flush=True)
        browser.close()
    assert not errors,errors
    print('PASS: four-module default unit/currency, automatic quantities, tax prices, save and reopen; help screenshots generated.')
if __name__=='__main__':run()
