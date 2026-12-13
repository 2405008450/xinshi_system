"""已有子单的管理页按目录追加，使用本机 Vite 和模拟文件、共享路径与全部业务接口。"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from verify_existing_project_batch_ui import (
    BASE, ENTRIES, MOCK_REQUESTS, ORDER, RELATIVE, count_request, expect_count_column, expect_count_options, set_count_options,
)


ROUTE = '/suborder-management-folder-counts-test'
OUT = Path(__file__).resolve().parents[1] / 'tmp' / 'manager-documents-ui'


def manager_html():
    with urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30) as response:
        source = response.read().decode()

    def dependency(name):
        match = re.search(r'''from ["']([^"']*/''' + name + r'''\.js[^"']*)''', source)
        return json.dumps(match.group(1))

    return '''<!doctype html><meta charset="utf-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <div id="app"></div><script type="module">
    import {createApp,h} from VUE;
    import {createRouter,createMemoryHistory} from ROUTER;
    import Manager from '/src/views/project/translation/SubOrderManagement.vue';
    import Dialog from '/src/components/common/DraggableFormDialog.vue';
    import AppForm from '/src/components/common/AppForm.vue';
    const app=createApp({render:()=>h(Manager,{projectId:'p1'})});
    app.component('DraggableFormDialog',Dialog);
    app.component('AppForm',AppForm);
    app.use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]}));
    app.mount('#app');
    </script>'''.replace('from VUE', 'from ' + dependency('vue')).replace('from ROUTER', 'from ' + dependency('vue-router'))


def verify(browser, html, kind, mode, fail_first=False):
    root = r'D:\客户资料' if kind == 'local' else r'\\batch-test.invalid\share\客户资料'
    full = mode == 'full'
    values = {'pages': 7}
    if full:
        values.update(words=123, characters_no_spaces=180, cjk_chars_korean_words=78, foreign_words=45)
    counts, imports, errors = [], [], []

    def child(suffix, name, stats):
        return {
            'id': 'child' + suffix, 'parent_project_id': 'p1', 'sub_order_no': ORDER + suffix,
            'sub_project_name': name, 'status': 'confirmed', 'word_count_matrix': {'company': stats},
            'network_file_path': root + ('\\子目录' if suffix == '.002.001' else '') + '\\' + name,
        }

    old_counts = {'pages': 5, 'words': 80, 'foreign_words': 16}
    children = [child('.001', '原有译稿.docx', old_counts)]

    def respond(route):
        request = route.request
        path = urlparse(request.url).path
        if not request.url.startswith(BASE + '/'):
            errors.append('已阻止外部访问')
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if request.method == 'GET' and path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
            return route.continue_()
        if not path.startswith('/api/'):
            return route.abort()
        data = []
        if path == '/api/projects/translation/p1':
            assert request.method == 'GET'
            data = {'id': 'p1', 'project_name': '客户资料', 'order_no': ORDER, 'project_status': 'confirmed',
                    'network_file_path': root, 'sub_order_count': len(children), 'sub_orders': children}
        elif path == '/api/sub-orders/project/p1':
            data = children
        elif path.endswith('/business-numbers/reserve'):
            data = {'token': '00000000-0000-4000-8000-000000000099', 'number': ORDER + '.002'}
        elif path.endswith('/sub-orders/shared-folder/tree'):
            data = {'storage_path': root, 'folder_entries': ENTRIES}
        elif path.endswith('/document-word-count/discover'):
            data = {'files': [{'relative_path': RELATIVE, 'size': 4}]}
        elif path.endswith(('/document-word-count/upload', '/document-word-count/paths')):
            counts.append(count_request(request))
            if path.endswith('/paths'):
                args = request.post_data_json
                assert args['path'] == root and args['relative_paths'] == [RELATIVE], args
            data = {'job_id': str(len(counts))}
        elif '/document-word-count/jobs/' in path:
            item = {'file_index': 0, 'name': RELATIVE if kind == 'unc' else '合同.docx'}
            if fail_first and path.endswith('/1'):
                item.update(status='failed', message='文件读取失败，请重新检查')
            else:
                item.update(status='counted', **values)
            data = {'status': 'completed', 'completed': 1, 'files': [item]}
        elif path == '/api/sub-orders/folders/import':
            assert request.method == 'POST'
            payload = request.post_data_json
            imports.append(payload)
            submitted = {entry['relative_path']: entry['values'] for entry in payload.get('file_counts', [])}
            new = [child('.002', '子目录', {}), child('.002.001', '合同.docx', submitted.get(RELATIVE, {}))]
            new[0]['folder_info'] = {'source_kind': kind, 'root_path': root, **ENTRIES[1]}
            children.extend(new)
            data = {'project_id': 'p1', 'order_no': ORDER, 'project_name': '客户资料',
                    'network_file_path': root, 'created_root': False, 'created': new,
                    'created_count': 2, 'skipped_count': 0}
        elif path.startswith('/api/sub-orders/') and request.method != 'GET':
            errors.append((request.method, path))
        return route.fulfill(json=data)

    context = browser.new_context(viewport={'width': 1760, 'height': 1420}, service_workers='block')
    context.route(MOCK_REQUESTS, respond)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.add_init_script("""
        localStorage.setItem('user_id','manager-demo');
        localStorage.setItem('user_roles','["admin"]');
        localStorage.setItem('user_permissions','["projects:read","projects:write","project_files:read","project_files:write"]');
        const folder=(name,children)=>({name,kind:'directory',async *values(){yield* children}});
        window.showDirectoryPicker=async()=>folder('客户资料',[folder('子目录',[
            {name:'合同.docx',kind:'file',getFile:async()=>new File(['demo'],'合同.docx')}
        ])]);
    """)
    page.goto(BASE + ROUTE, timeout=45000)
    manager = page.locator('.suborder-management')
    table = manager.locator('.suborder-management-table')
    expect(table).to_contain_text('原有译稿.docx')
    manager.get_by_role('button', name='读取路径', exact=True).click()
    dialog = page.locator('.suborder-batch-create-dialog:visible')
    dialog.get_by_role('tab', name='本地' if kind == 'local' else 'UNC', exact=True).click()
    if kind == 'unc':
        toggle = dialog.locator('label.el-checkbox').filter(has_text='按文件夹层级导入')
        toggle.click()
        usage = dialog.locator('details.dialog-usage-instructions:visible')
        expect(usage).to_have_js_property('open', False)
        usage.locator('summary').click()
        expect(usage).to_contain_text('当前按文件名新增')
        usage.locator('summary').click()
        toggle.click()
    expect_count_options(dialog, 'full', (False, False))
    set_count_options(dialog)
    if not full:
        dialog.locator('label.el-radio').filter(has_text='B：文件夹名').click()
        expect_count_options(dialog, 'pages_only')
    if kind == 'local':
        read = dialog.get_by_role('button', name='选择本地文件夹', exact=True)
        read.click()
        dialog.get_by_placeholder('请粘贴所选根文件夹的完整路径').fill(root)
    else:
        dialog.locator('input[placeholder="请输入企业 UNC 共享文件夹路径"]:visible').fill(root)
        read = dialog.get_by_role('button', name='读取共享文件夹', exact=True)
        read.click()

    counter = dialog.locator('.pending-file-counts:visible')
    submit = dialog.get_by_role('button', name='按目录导入 2 单', exact=True)
    summary = dialog.locator('.import-count-summary')
    expect(counter).to_contain_text('按相对路径匹配，子订单编号以导入结果为准')
    if fail_first:
        expect(summary).to_contain_text('已取得统计 0 / 1 个文件')
        expect(counter).to_contain_text('文件读取失败')
        expect_count_column(counter, '份数', ['—'])
        expect_count_column(counter, '外文字数', ['—'])
        submit.click()
        warning = page.locator('.el-message-box:visible')
        expect(warning).to_contain_text('工作量未提取完整')
        expect(warning).to_contain_text('有 1 个文件未取得工作量统计')
        expect(warning.get_by_role('button', name='仍然导入', exact=True)).to_be_enabled()
        assert not imports
        warning.screenshot(path=OUT / 'manager-import-no-counts.png', animations='disabled')
        warning.get_by_role('button', name='返回检查', exact=True).click()
        expect(warning).not_to_be_visible()
        expect(dialog).to_be_visible()
        expect(counter).to_contain_text(RELATIVE)
        assert not imports
        read.click()
    expect(summary).to_contain_text('已取得统计 1 / 1 个文件')
    expect(counter).to_contain_text(RELATIVE)
    expect(counter).not_to_contain_text(ORDER + '.001.001')
    expect(counter.locator('th').filter(has_text='子订单号')).to_have_count(0)
    expect(counter.get_by_role('cell', name='7', exact=True)).to_be_visible()
    expect_count_column(counter, '份数', ['1'])
    expect_count_column(counter, '字数', ['123'] if full else None)
    expect_count_column(counter, '外文字数', ['45'] if full else None)
    assert counts == [(kind, mode, full, full)] * (2 if fail_first else 1), counts
    assert not imports
    page.mouse.move(0, 0)
    dialog.screenshot(path=OUT / f'manager-import-{kind}-{mode}.png', animations='disabled')
    submit.click()
    expect(dialog).not_to_be_visible()
    assert len(imports) == 1, imports
    payload = imports[0]
    assert payload['parent_project_id'] == 'p1' and payload['require_empty_project'] is False, payload
    assert payload['source_kind'] == kind and payload['root_path'] == root and payload['entries'] == ENTRIES, payload
    assert payload['file_counts'] == [{'relative_path': RELATIVE, 'values': {**values, 'documents': 1}}], payload
    expect(table).to_contain_text('原有译稿.docx')
    expect(table).to_contain_text('合同.docx')
    grid = manager.locator('.suborder-statistics-grid')
    metric = grid.get_by_label('我司统计统计口径', exact=True)
    old_metric = grid.get_by_label(ORDER + '.001 我司统计统计口径', exact=True)
    new_metric = grid.get_by_label(ORDER + '.002.001 我司统计统计口径', exact=True)
    old_value = grid.get_by_label(ORDER + '.001 我司统计', exact=True)
    new_value = grid.get_by_label(ORDER + '.002.001 我司统计', exact=True)
    expect(metric).to_have_value('words' if full else 'mixed')
    expect(old_metric).to_have_value('words')
    expect(new_metric).to_have_value('words' if full else 'pages')
    expect(new_value).to_have_value('123' if full else '7')
    metric.select_option('documents')
    expect(old_value).to_have_value('')
    expect(new_value).to_have_value('1')
    metric.select_option('auto')
    new_metric.select_option('pages')
    expect(metric).to_have_value('mixed')
    expect(old_metric).to_have_value('words')
    expect(old_value).to_have_value('80')
    expect(new_value).to_have_value('7')
    for key in ('pages', 'words', 'foreign_words'):
        metric.select_option(key)
        expect(old_metric).to_have_value(key)
        expect(new_metric).to_have_value(key)
        expect(new_value).to_have_value(str(values.get(key, '')))
        expect(old_value).to_have_value(str(old_counts[key]))
    metric.select_option('auto')
    expect(metric).to_have_value('words' if full else 'mixed')
    expect(new_value).to_have_value('123' if full else '7')
    expect(old_value).to_have_value('80')
    assert not errors, errors
    context.close()


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    page_html = manager_html()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        for source, extraction, retry in [('local', 'full', False), ('unc', 'pages_only', False), ('unc', 'full', True)]:
            verify(browser, page_html, source, extraction, retry)
            print(f'PASS: sub-order manager, {source} {extraction}, retry={retry}', flush=True)
        browser.close()
