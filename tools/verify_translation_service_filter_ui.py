"""真实笔译列表项目子类型筛选回归：全部业务 API 使用合成数据，不连接数据库。"""
import json
import re
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen
from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:3000'


def run():
    source = urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30).read().decode()
    def dependency(name):
        return json.dumps(re.search(r'from ["\']([^"\']*/' + name + r'\.js[^"\']*)', source).group(1))
    html = '''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:0;padding:16px}</style><div id="app"></div><script type="module">
import {createApp} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Projects from '/src/views/project/translation/ProjectDetails.vue';
import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
const app=createApp(Projects);app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);
app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE', 'from ' + dependency('vue')).replace('from ROUTER', 'from ' + dependency('vue-router'))
    records = [dict(id=f'project-{i}', order_no=f'TP-261208-{i+1:03}',
        project_name=f'筛选样例{i+1}.docx', source_file_name=f'筛选样例{i+1}.docx',
        project_status='confirmed', service_content='校对' if i < 3 else '翻译',
        list_projection=True, sub_order_count=0, sub_order_status_counts=[]) for i in range(12)]
    requests, errors = [], []
    def api(route):
        parsed = urlparse(route.request.url)
        if route.request.method != 'GET':
            # 页面公共草稿/批量读取同样全部拦截，不向业务后端发送请求。
            route.fulfill(json=dict(items=[], payload=None, revision=0))
            return
        result = []
        if parsed.path in ('/api/projects/translation/page', '/api/projects/translation/list-page'):
            params = parse_qs(parsed.query)
            filters = json.loads(params.get('field_filters', ['{}'])[0])
            requests.append((params, filters))
            selected = filters.get('service_content', {}).get('value')
            matches = [row for row in records if not selected or row['service_content'] in selected]
            skip = int(params.get('skip', ['0'])[0]); limit = int(params.get('limit', ['10'])[0])
            result = dict(items=matches[skip:skip+limit], total=len(matches))
        elif '/editor-drafts' in parsed.path:
            result = dict(payload=None, revision=0)
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport=dict(width=1500, height=1000))
        page.add_init_script("localStorage.setItem('user_id','service-filter-qa');localStorage.setItem('user_roles','[\"admin\"]')")
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route(BASE + '/api/**', api)
        page.route(BASE + '/translation-service-filter-check', lambda route: route.fulfill(content_type='text/html', body=html))
        page.goto(BASE + '/translation-service-filter-check')
        trigger = page.get_by_role('button', name=re.compile('^高级筛选'))
        popup = page.locator('.translation-advanced-filter-popover:visible')
        expect(trigger).to_be_visible(timeout=30000)
        pager = page.locator('.el-pagination[data-auto-draft="off"]').first
        pager.locator('.btn-next').click()
        page.wait_for_function("document.querySelector('.el-pagination .is-active')?.textContent.trim()==='2'")
        table_height = page.locator('.list-table-region').bounding_box()['height']
        trigger.click()
        expect(popup).to_be_visible()
        field = popup.locator('.compact-filter-cell').filter(has_text='项目子类型')
        field.get_by_role('combobox').click()
        page.get_by_role('option', name='校对', exact=True).click()
        page.get_by_role('option', name='翻译', exact=True).click()
        page.get_by_role('option', name='翻译', exact=True).click()
        page.wait_for_timeout(350)
        expect(popup).to_be_visible()
        assert len(requests) == 2, requests
        assert abs(page.locator('.list-table-region').bounding_box()['height'] - table_height) < 1
        dropdown = page.locator('.el-select__popper:visible')
        dropdown.get_by_role('button', name='确认', exact=True).click()
        expect(popup).to_be_visible()
        assert len(requests) == 2
        with page.expect_request(lambda request: '/projects/translation/list-page?' in request.url):
            popup.get_by_role('button', name='确定', exact=True).click()
        expect(popup).to_have_count(0)
        expect(trigger).to_contain_text('1')
        assert requests[-1][0]['skip'] == ['0']
        assert requests[-1][1]['service_content'] == dict(op='in', value=['校对'])
        expect(pager).to_contain_text('共 3 个母订单')
        trigger.click()
        field.get_by_role('combobox').click()
        expect(page.get_by_role('option', name='校对', exact=True)).to_have_attribute('aria-selected', 'true')
        page.keyboard.press('Escape')
        popup.get_by_role('button', name='关闭', exact=True).click()
        assert len(requests) == 3
        page.set_viewport_size(dict(width=420, height=820))
        trigger.click()
        expect(popup).to_be_visible()
        bounds = popup.bounding_box()
        assert bounds['x'] >= 0 and bounds['x'] + bounds['width'] <= 421, bounds
        popup.get_by_role('button', name='清空高级条件', exact=True).click()
        expect(pager).to_contain_text('共 12 个母订单')
        assert 'service_content' not in requests[-1][1]
        field.get_by_role('combobox').click()
        last_option = page.get_by_role('option', name='其他排版', exact=True)
        last_option.scroll_into_view_if_needed()
        last_option.click()
        expect(popup).to_be_visible()
        page.keyboard.press('Escape')
        page.get_by_text('笔译项目管理', exact=True).click()
        expect(popup).to_have_count(0)
        assert 'service_content' not in requests[-1][1]
        assert not errors, errors
        browser.close()
    print('PASS: 连续多选不关闭、不提前查询；确定后实际发送筛选参数、回第一页、更新列表与总数；回显、关闭保留、清空及小屏定位正常。')


if __name__ == '__main__':
    run()
