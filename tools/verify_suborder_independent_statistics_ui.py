"""子订单统计区异步加载及独立填写回归；所有业务接口使用模拟数据。"""
import json
import re
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE = 'http://127.0.0.1:3000'


def run():
    compiled = urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=20).read().decode()
    def dependency(name):
        return json.dumps(re.search(r'from ["\']([^"\']*/' + name + r'\.js[^"\']*)', compiled).group(1))
    number = 'TP-261119-011'
    source = [
        dict(id='parent', parent_project_id='test-project', sub_order_no=number+'.001', sub_project_name='父级文件.pdf', language_pair='英语→中文', word_count_matrix={'company': {'words': 115}}),
        dict(id='child', parent_project_id='test-project', sub_order_no=number+'.001.001', sub_project_name='方向子订单.pdf', language_pair='英语→中文', word_count_matrix={'company': {'words': 115}}),
        dict(id='gap', parent_project_id='test-project', sub_order_no=number+'.006.002', sub_project_name='保留编号.pdf', language_pair='英语→中文', word_count_matrix={'company': {'words': 57}}),
    ]
    root = dict(id='test-project', order_no=number, project_name='统计区回归', network_file_path='D:\\模拟资料', project_status='confirmed')
    html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">
import {createApp,h} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Page from '/src/views/project/translation/SubOrderManagement.vue';
createApp({render:()=>h(Page,{projectId:'test-project',embedded:true})}).use(createRouter({history:createWebHistory(),routes:[{path:'/suborder-independent-test',component:{render:()=>null}}]})).mount('#app');
</script>'''.replace('from VUE', 'from '+dependency('vue')).replace('from ROUTER', 'from '+dependency('vue-router'))
    errors, writes = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        page = browser.new_page(viewport={'width':1600,'height':1100})
        page.set_default_timeout(10000)
        page.add_init_script("localStorage.setItem('user_id','statistics-test');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
        page.on('pageerror', lambda error: errors.append(str(error)))
        def api(route):
            path = urlsplit(route.request.url).path
            if route.request.method == 'PATCH':
                writes.append(route.request.post_data_json)
                key = path.rsplit('/',1)[-1]
                row = next(row for row in source if row['id']==key)
                for cell in writes[-1]['changes']:
                    row['word_count_matrix'].setdefault(cell['dimension'],{})[cell['metric_type']] = cell['value']
                data = {}
            elif path.endswith('/sub-orders/project/test-project'):
                data = source
            elif path.endswith('/projects/test-project'):
                data = root
            else:
                data = {'items':[],'total':0}
            route.fulfill(json=data)
        page.route(BASE+'/api/**',api)
        page.route(BASE+'/suborder-independent-test',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/suborder-independent-test')
        grid=page.locator('.suborder-statistics-grid')
        try:
            expect(grid).to_be_visible()
            expect(grid.locator('tbody tr')).to_have_count(3)
        except AssertionError:
            print('PAGE ERRORS:',errors)
            raise
        first=grid.get_by_role('textbox',name=number+'.001 我司统计',exact=True)
        child=grid.get_by_role('textbox',name=number+'.001.001 我司统计',exact=True)
        expect(first).to_have_value('115');expect(child).to_have_value('115')
        first.fill('120');expect(child).to_have_value('115')
        grid.get_by_role('button',name='保存工作量（1 单）',exact=True).click()
        expect(grid.get_by_role('button',name='保存工作量（0 单）',exact=True)).to_be_disabled()
        expect(first).to_have_value('120');expect(child).to_have_value('115')
        assert len(writes)==1 and writes[0]['changes'][0]['value']==120
        page.get_by_role('button',name='▴ 工作量统计区',exact=True).click()
        expect(grid).not_to_be_visible()
        page.get_by_role('button',name='▾ 工作量统计区',exact=True).click()
        expect(grid).to_be_visible();expect(first).to_have_value('120')
        page.set_viewport_size({'width':1000,'height':800});expect(grid).to_be_visible()
        assert not errors,errors
        browser.close()
    print('PASS: 统计区异步显示、编号断号、父子独立填写、模拟保存、折叠展开及小屏。')


if __name__ == '__main__':
    run()
