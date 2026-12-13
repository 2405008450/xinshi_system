"""用真实工作量表单和浮窗验证小量新增提取。仅访问本地 Vite 静态资源，所有业务接口由测试模拟。"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ROUTE = '/test-small-order-counts'
FILE = '产品说明.xlsx'
SHARE = r'\\small-order.invalid\share\示例'
FULL = 'A：文件名、份数、页数和字数'
PAGES = 'B：文件名、份数和页数，不提取字数'
HIDDEN = '计入 Excel 隐藏内容'
EXTRA = '计入备注、页眉页脚等额外内容'
METRICS = {'words': 286, 'characters_no_spaces': 493, 'cjk_chars_korean_words': 202, 'foreign_words': 84}


def component_page():
    with urlopen(BASE + '/src/components/common/WordCountMatrixForm.vue', timeout=30) as response:
        vue = re.search(r'''from ["']([^"']*/vue\.js[^"']*)''', response.read().decode()).group(1)
    return """<!doctype html><html lang="zh-CN"><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/theme.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <style>
    body{font:14px Inter,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;color:var(--color-text-primary);background:#fff}
    #app{max-width:1160px;margin:auto;padding:4px 20px}
    </style>
    <div id="app"></div><script type="module">
    import {createApp, h, ref} from VUE;
    import Form from '/src/components/common/WordCountMatrixForm.vue';
    import Popover from '/src/components/common/WordCountMatrixPopover.vue';
    const popup=location.search==='?popover';
    const matrix=ref({company:{words:314,characters_no_spaces:480},customer:{words:990}});
    createApp({render:()=>[
      h(popup ? Popover : Form, {
        ...(popup ? {entityType:'suborder',local:true,pendingDraft:null} : {}),
        modelValue:matrix.value,'onUpdate:modelValue':value=>matrix.value=value
      }),
      h('output',{hidden:true},JSON.stringify(matrix.value))
    ]}).mount('#app');
    </script></html>""".replace('from VUE', 'from ' + json.dumps(vue))


def job(mode):
    # 模拟旧服务，份数由成功文件数补全，页数从明细读取，B 模式没有正文统计值。
    values = {key: value if mode == 'full' else None for key, value in METRICS.items()}
    return {
        'status': 'completed', 'extraction_mode': mode, 'total': 1, 'completed': 1,
        'counted_files': 1, 'failed_files': 0, **values,
        'files': [{'file_index': 0, 'name': FILE, 'status': 'counted', 'pages': 7,
                   'page_note': 'Excel 返回可见工作表数量，非打印页数', **values}],
    }


def verify(browser, html, component, source, screenshot=None):
    requests, errors, image_modes = [], [], []

    def respond(route):
        req = route.request
        path = urlparse(req.url).path
        if not req.url.startswith(BASE + '/'):
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if not path.startswith('/api/'):
            if req.method == 'GET' and path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
                return route.continue_()
            return route.abort()
        if path == '/api/document-word-count/discover':
            if req.post_data_json.get('path') != SHARE:
                errors.append('模拟 UNC 目录不匹配')
            return route.fulfill(json={'files': [{'relative_path': FILE, 'size': 8192}]})
        if path in ('/api/document-word-count/upload', '/api/document-word-count/paths'):
            if path.endswith('/upload'):
                body = req.post_data_buffer.decode()
                fields = dict(re.findall(r'name="(\w+)"\r\n\r\n(\w+)', body))
                if f'filename="{FILE}"' not in body:
                    errors.append('上传文件名错误')
                flags = (fields.get('include_hidden'), fields.get('include_extra'))
            else:
                fields = req.post_data_json
                if fields.get('path') != SHARE or fields.get('relative_paths') != [FILE]:
                    errors.append('UNC 所选文件错误')
                flags = (fields.get('include_hidden'), fields.get('include_extra'))
            image_modes.append(fields.get("image_mode"))
            requests.append((path.rsplit('/', 1)[1], fields.get('extraction_mode'), *flags))
            return route.fulfill(json={'job_id': str(len(requests))})
        if path.startswith('/api/document-word-count/jobs/'):
            index = int(path.rsplit('/', 1)[1]) - 1
            payload = job(requests[index][1])
            if image_modes[index] == 'include':
                payload['files'][0].update(embedded_images={
                    'mode':'include', 'base_words':278, 'added_words':8,
                    'items':[{'words':3, 'status':'ok'}, {'words':5, 'status':'ok'}]
                }, ocr_used=True, ocr_text='模拟识别文字')
            return route.fulfill(json=payload)
        errors.append(f'未预期接口 {req.method} {path}')
        return route.fulfill(status=400, json={'detail': '测试禁止访问真实业务接口'})

    context = browser.new_context(viewport={'width': 1420, 'height': 1300}, service_workers='block')
    context.route('**/*', respond)
    context.add_init_script("localStorage.setItem('user_id','small-order-qa')")
    page = context.new_page()
    page.set_default_timeout(10000)
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.goto(f'{BASE}{ROUTE}?{component}')
    popup = component == 'popover'
    if popup:
        page.get_by_role('button', name='工作量统计', exact=True).click()
        page.get_by_text('选择文件／UNC 共享路径自动统计', exact=True).click()
    counter = page.locator('.document-counter')
    expect(counter.get_by_role('radio', name=FULL, exact=True)).to_be_checked()
    if source == 'upload':
        counter.get_by_label('选择待统计文件').set_input_files({
            'name': FILE, 'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'buffer': b'mock',
        })
    else:
        counter.get_by_text('UNC 共享路径', exact=True).click()
        counter.get_by_role('textbox', name='统计共享路径').fill(SHARE)
        counter.get_by_role('button', name='读取文件列表').click()
        counter.locator('.el-table__body .el-checkbox').first.click()
    options = [counter.get_by_role('checkbox', name=label, exact=True) for label in (HIDDEN, EXTRA)]
    for option in options:
        expect(option).not_to_be_checked()
        expect(option).to_be_enabled()
    counter.get_by_text(HIDDEN if source == 'upload' else EXTRA, exact=True).click()
    start = counter.get_by_role('button', name='开始统计', exact=True)
    apply = counter.get_by_role('button', name='回填统计结果', exact=True)
    metric = counter.get_by_label('统计结果回填口径')
    detect = counter.get_by_role('checkbox', name='检测文档内嵌图片')
    recognize = counter.get_by_role('checkbox', name='OCR 识别内嵌图片文字')
    include = counter.get_by_role('checkbox', name='图片文字计入工作量')
    expect(detect).to_be_checked()
    expect(recognize).not_to_be_checked()
    expect(include).to_be_disabled()
    counter.get_by_text('OCR 识别内嵌图片文字', exact=True).click()
    counter.get_by_text('图片文字计入工作量', exact=True).click()
    start.click()
    report = counter.locator('.image-report')
    expect(report).to_contain_text('内嵌图片 2 张')
    expect(report).to_contain_text('计入 8 字')
    expect(report.locator('.image-items span')).to_have_text(['图 1： 3 字', '图 2： 5 字'])
    expect(apply).to_be_disabled()
    counter.get_by_text('已核对 OCR 识别文本，允许回填统计结果', exact=True).click()
    expect(apply).to_be_enabled()
    assert requests == [(source, 'full', 'true', 'false') if source == 'upload' else (source, 'full', False, True)], requests
    assert set(metric.locator('option').evaluate_all('opts=>opts.map(o=>o.value)')) == {*METRICS, 'pages', 'documents'}
    for value in [*METRICS.values(), 7, 1]:
        expect(counter.locator('.counter-metrics').get_by_text(str(value), exact=True)).to_be_visible()
    foreign = counter.locator('.counter-metric').filter(has_text='外文字数')
    expect(foreign.locator('strong')).to_have_text(str(METRICS['foreign_words']))
    expect(counter.locator('.el-table__header').filter(has_text='状态／说明')).to_contain_text('外文字数')
    for key, name, value in [('words', '字数', 286), ('foreign_words', '外文字数', METRICS['foreign_words']),
                             ('pages', '页数', 7)]:
        metric.select_option(key)
        apply.click()
        label = ('预统计-' if popup else '预统计 ') + name
        expect(page.get_by_role('spinbutton', name=label, exact=True)).to_have_value(str(value))
        copies = ('预统计-' if popup else '预统计 ') + '份数'
        expect(page.get_by_role('spinbutton', name=copies, exact=True)).to_have_value('1')

    counter.get_by_text(PAGES, exact=True).click()
    expect(apply).not_to_be_visible()
    for option in options:
        expect(option).to_be_disabled()
    start.click()
    expect(apply).to_be_enabled()
    expected_flags = ('false', 'false') if source == 'upload' else (False, False)
    assert image_modes == ['include', 'off'], image_modes
    assert len(requests) == 2 and requests[-1] == (source, 'pages_only', *expected_flags), requests
    expect(metric.locator('option')).to_have_text(['份数', '页数'])
    expect(metric).to_have_value('pages')
    expect(counter.locator('.counter-metric strong')).to_have_text(['1', '7'])
    expect(counter.locator('.counter-summary')).not_to_contain_text('字')
    results_header = counter.locator('.el-table__header').filter(has_text='状态／说明')
    expect(results_header).to_contain_text('份数')
    expect(results_header).to_contain_text('页数')
    expect(results_header).not_to_contain_text('字数')
    counter.locator('.counter-apply .el-select').click()
    page.get_by_role('option', name='我司统计', exact=True).click()
    apply.click()
    prefix = '我司统计-' if popup else '我司统计 '
    expect(page.get_by_role('spinbutton', name=prefix + '页数', exact=True)).to_have_value('7')
    expect(page.get_by_role('spinbutton', name=prefix + '份数', exact=True)).to_have_value('1')
    expect(page.get_by_role('spinbutton', name=prefix + '字数', exact=True)).to_have_value('314')
    if screenshot:
        page.mouse.move(0, 0)
        expect(page.locator('.el-message:visible')).to_have_count(0, timeout=8000)
        page.locator('#app').screenshot(path=screenshot, animations='disabled')
    if popup:
        page.locator('.file-counter-collapse .el-collapse-item__header').click()
        page.locator('.word-count-matrix__footer').get_by_role('button', name='保存').click()
        expect(page.locator('.word-count-matrix')).not_to_be_visible()
    matrix = json.loads(page.locator('#app output').text_content())
    assert matrix['preliminary']['words'] == 286 and matrix['preliminary']['pages'] == 7, matrix
    assert matrix['preliminary']['foreign_words'] == METRICS['foreign_words'], matrix
    assert matrix['company']['foreign_words'] is None, matrix
    assert matrix['company']['pages'] == 7 and matrix['company']['words'] == 314, matrix
    assert matrix['company']['documents'] == matrix['preliminary']['documents'] == 1, matrix
    assert matrix['company']['characters_no_spaces'] == 480 and matrix['customer']['words'] == 990, matrix
    assert not errors, errors
    context.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--help-shots', action='store_true', help='用模拟数据生成小量新增 B 模式帮助截图')
    shot = None
    if parser.parse_args().help_shots:
        shot = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261212/translation-small-pages.png'
        shot.parent.mkdir(parents=True, exist_ok=True)
    markup = component_page()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        for view in ['form', 'popover']:
            for kind in ['upload', 'paths']:
                verify(browser, markup, view, kind, shot if (view, kind) == ('form', 'upload') else None)
                print(f'PASS: {view} {kind} full/pages_only, request options and matrix writeback (mocked)')
        browser.close()
