"""笔译列表分页、预览树及行高回归；所有API模拟，截图仅保存到忽略目录。"""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:3000'
compiled = urlopen(BASE + '/src/views/project/translation/ProjectDetails.vue', timeout=30).read().decode()
def dependency(name):
    return json.dumps(re.search(r'from ["\']([^"\']*/' + name + r'\.js[^"\']*)', compiled).group(1))
html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><style>html,body{margin:0;height:100%;}#app{height:100vh;display:flex;padding:12px;box-sizing:border-box}</style><div id="app" class="main-content"></div><script type="module">
import{createApp}from VUE;import{createRouter,createWebHistory}from ROUTER;import Projects from '/src/views/project/translation/ProjectDetails.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import{installAutoDrafts}from '/src/utils/autoDrafts.js';import{installMainTableTools}from '/src/utils/mainTableTools.js';const app=createApp(Projects);installMainTableTools(app);installAutoDrafts(app);app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE', 'from ' + dependency('vue')).replace('from ROUTER', 'from ' + dependency('vue-router'))
number = 'TP-261119-011'
children = []
matrix = {'company': {'words': 1691, 'characters_no_spaces': 1800, 'documents': 1}}
for index in range(1, 8):
    suffix = f'{index:03}'
    filename = f'{index:02} 真实文件名称.xlsx'
    parent = dict(id='s'+suffix, parent_project_id='p1', sub_order_no=number+'.'+suffix,
                  sub_project_name=filename, status='confirmed', language_pair='土耳其语→中文（简体）',
                  word_count_matrix=matrix, word_count_matrix_source='suborder_aggregate',
                  word_count_by_direction=[{'language_pair': '土耳其语→中文（简体）', 'word_count_matrix': matrix}])
    children.extend([parent, {**parent, 'id':'s'+suffix+'-direction', 'sub_order_no':number+'.'+suffix+'.001',
                    'word_count_matrix_source':'suborder', 'word_count_by_direction':[],
                    'word_count_parent_order_no':number+'.'+suffix, 'word_count_matches_parent':True}])
root = dict(id='p1', order_no=number, source_file_name='文件夹项目', project_name='文件夹项目',
            client_short_name='演示客户', project_status='confirmed', sub_orders=children)
calls, errors, draft_reads, field_calls, child_calls = [], [], [], [], []
state = {'drop_total': False}


def api(route):
    request = route.request
    parsed = urlparse(request.url)
    result = []
    if parsed.path in ('/api/projects/translation/page', '/api/projects/translation/list-page'):
        params = parse_qs(parsed.query)
        skip = int(params.get('skip', ['0'])[0])
        limit = int(params.get('limit', ['10'])[0])
        keyword = params.get('keyword', [''])[0]
        calls.append((skip, keyword))
        total = 1 if keyword or state['drop_total'] else 1000
        items = [root] if skip == 0 else []
        if total == 1000:
            items = [root] + [{**root, 'id':f'p{skip+i+2}', 'order_no':f'TP-261119-{skip+i+12:03}', 'sub_orders':[]} for i in range(limit-1)]
        fields = params.get('fields', [''])[0].split(',')
        field_calls.append(fields)
        selected = {re.sub(r'([A-Z])', lambda m: '_'+m[1].lower(), key) for key in fields}
        items = [{**{key:value for key,value in item.items() if key in selected or key in {'id','order_no','project_status','updated_at'}},
                  'list_projection':True, 'sub_order_count':len(children) if item['id']=='p1' else 0,
                  'sub_order_status_counts':[{'status':'confirmed','count':len(children)}] if item['id']=='p1' else []} for item in items]
        assert all('sub_orders' not in item and 'customer_charge_items' not in item for item in items)
        result = {'items':items, 'total':total}
    elif parsed.path.startswith('/api/projects/translation/list-children/'):
        child_calls.append(parsed.path)
        result = children
    elif '/editor-drafts' in parsed.path:
        draft_reads.append(parsed.query)
        result = {'payload': None, 'revision': 0}
    elif parsed.path == '/api/users/':
        result = []
    elif parsed.path.endswith('/editor-options'):
        result = {'project_managers':[], 'role_candidates':{}}
    route.fulfill(json=result)


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width':1600,'height':1000})
    page.set_default_timeout(12000)
    page.add_init_script("localStorage.setItem('user_id','list-qa');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('translation-details:default-expand-sub-orders:list-qa','true')")
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route(BASE+'/api/**', api)
    page.route(BASE+'/translation-list-check', lambda route: route.fulfill(content_type='text/html', body=html))
    page.goto(BASE+'/translation-list-check')
    pager = page.locator('.el-pagination[data-auto-draft="off"]').first
    expect(pager).to_contain_text('共 1000 个母订单')
    jump = pager.get_by_role('spinbutton')
    jump.fill('50')
    keyword = page.get_by_placeholder('母/子订单号、派稿单号、项目名称、文件名称、客户名称或客户单号', exact=True)
    keyword.fill('1119-011')
    expect(pager).to_contain_text('共 1 个母订单')
    expect(pager.get_by_role('spinbutton')).to_have_count(0)
    assert calls[-1] == (0, '1119-011'), calls
    assert not child_calls, child_calls
    assert 'clientFeedback' not in field_calls[-1]
    page.get_by_role('button', name='字段设置', exact=True).click()
    feedback = page.locator('.table-column-settings-popover:visible label.el-checkbox').filter(has_text='客户反馈')
    feedback.click()
    expect(page.locator('.project-table th').filter(has_text='客户反馈')).to_be_visible()
    page.wait_for_function("!document.querySelector('.el-loading-mask') || document.querySelector('.el-loading-mask').style.display === 'none'")
    assert 'clientFeedback' in field_calls[-1], field_calls
    feedback.click()
    page.get_by_role('button', name='字段设置', exact=True).click()
    assert not child_calls, child_calls
    page.get_by_role('button', name='子订单：收起', exact=True).click()
    nested = page.locator('.sub-order-table').first
    expect(nested).to_contain_text('1级 · 文件订单')
    expect(nested).to_contain_text('2级 · 方向子订单')
    expect(nested).to_contain_text(number+'.001.001')
    assert len(child_calls) == 1, child_calls
    assert nested.bounding_box()['height'] <= 405
    rows = nested.locator('.el-table__body-wrapper tr.el-table__row:visible')
    assert rows.count() == 10, rows.count()
    expect(page.locator('.sub-order-panel .app-table-tools-host')).to_have_count(0)
    heights = rows.evaluate_all('(rows)=>rows.map(row=>row.getBoundingClientRect().height)')
    assert max(heights) <= 80, heights
    details = nested.locator('.order-word-count-source.is-compact').first
    expect(details).to_have_attribute('title', re.compile('土耳其语'))
    nested.locator('.el-table__expand-icon').first.click()
    expect(nested.locator('.el-table__body-wrapper tr.el-table__row:visible')).to_have_count(9)
    page.screenshot(path=str(Path('tmp/translation-list-corrected.png')), animations='disabled')
    page.get_by_role('button', name='子订单：展开', exact=True).click()
    page.get_by_role('button', name='子订单：收起', exact=True).click()
    expect(nested).to_be_visible()
    assert len(child_calls) == 1, child_calls
    keyword.clear()
    expect(pager).to_contain_text('共 1000 个母订单')
    state['drop_total'] = True
    pager.get_by_role('spinbutton').fill('50')
    pager.get_by_role('spinbutton').press('Enter')
    expect(pager).to_contain_text('共 1 个母订单')
    assert calls[-2:] == [(490, ''), (0, '')], calls
    expect(page.get_by_role('button', name=number, exact=True).first).to_be_visible()
    page.set_viewport_size({'width':960,'height':720})
    expect(pager).to_be_visible()
    assert pager.bounding_box()['y'] + pager.bounding_box()['height'] <= 722
    assert not any('Pagination' in key for key in draft_reads), draft_reads
    assert not errors, errors
    browser.close()
    print('PASS: 第50页过滤回首屏、分页不保存草稿、总数变化回退、母子层级、紧凑行高、局部滚动及小屏分页；全部接口隔离')
