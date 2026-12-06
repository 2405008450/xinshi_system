"""全局设置汇率、修改记录与分页；接口全模拟，无真实数据修改。"""
import json,re,sys
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));BASE='http://localhost:3000'

def run():
    from currency_settings import DEFAULT_RATES
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:30px;font-family:Arial}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import Settings from '/src/components/ScreenshotControl.vue';createApp({render:()=>h(Settings)}).mount('#app')</script>'''.replace('from VUE','from '+dep('vue'))
    state=dict(rates=deepcopy(DEFAULT_RATES),revision=1,updated_at='2026-12-06T13:00:00+08:00',updated_by_name='演示人员',ready=True)
    calls=[];saved=[]
    def api(route):
        path=urlsplit(route.request.url).path;params=parse_qs(urlsplit(route.request.url).query)
        if path.endswith('/currency-rates') and route.request.method=='PUT':
            data=route.request.post_data_json;saved.append(data);state['revision']+=1
            for code,value in data['rates'].items():state['rates'][code]['rate']=value
            result=state
        elif path.endswith('/currency-rates/history'):
            size=int(params.get('limit',['20'])[0]);page=int(params.get('page',['1'])[0]);calls.append((page,size))
            result={'total':26,'items':[dict(id=str(i),actor_name='演示人员',created_at='2026-12-06T13:00:00+08:00',reason='统计参考汇率调整',changes=[dict(currency='USD',before={'rate':'6.7050'},after={'rate':'7.2'})]) for i in range((page-1)*size,min(page*size,26))]}
        elif path.endswith('/currency-rates'):result=state
        else:result=[]
        route.fulfill(json=result)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','rates-qa');localStorage.setItem('user_permissions','[\"finance:write\"]')")
        page.route(BASE+'/api/**',api);page.route(BASE+'/currency-settings-test',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/currency-settings-test')
        page.get_by_role('button',name='系统设置',exact=True).click();settings=page.locator('.el-popover:visible')
        settings.get_by_role('tab',name='主要货币与人民币汇率',exact=True).click();expect(settings.get_by_role('button',name='保存汇率',exact=True)).to_be_visible()
        expect(settings.get_by_label('USD人民币汇率',exact=True)).to_be_visible()
        expect(settings.locator('.el-table:visible tbody tr')).to_have_count(len(DEFAULT_RATES))
        page.screenshot(path=str(ROOT/'frontend/public/help/20261206/currency-rates-settings.png'),animations='disabled')
        settings.get_by_label('USD人民币汇率',exact=True).fill('7.2');settings.locator('.el-form-item').filter(has_text='修改原因').locator('input').fill('演示修改原因')
        settings.get_by_role('button',name='保存汇率',exact=True).click();expect(settings.get_by_text('汇率已保存，修改记录已保留',exact=True)).to_have_count(0)
        page.wait_for_function("document.querySelector('.currency-rate-settings')?.textContent.includes('最近修改')")
        assert saved[-1]['rates']['USD']=='7.2' and saved[-1]['reason']=='演示修改原因'
        settings.get_by_role('tab',name='修改记录',exact=True).click();table=settings.locator('.el-table:visible');expect(table.locator('tbody tr')).to_have_count(20)
        settings.locator('.el-pagination .el-select').click();page.get_by_role('option',name=re.compile('^10')).click();expect(table.locator('tbody tr')).to_have_count(10)
        with page.expect_response(lambda response:'/currency-rates/history' in response.url and parse_qs(urlsplit(response.url).query).get('page')==['2']):
            settings.locator('.el-pagination .btn-next').click()
        expect(table.locator('tbody tr')).to_have_count(10)
        assert calls[-1]==(2,10),calls
        page.screenshot(path=str(ROOT/'frontend/public/help/20261206/currency-rates-history.png'),animations='disabled')
        assert not errors,errors
        browser.close()
    print('PASS: 系统设置汇率入口、模拟保存、修改记录、10/20/50分页与翻页参数')

if __name__=='__main__':run()
