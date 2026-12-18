"""真实工作量网格、矩阵浮窗和逐页拆单弹窗。内存构建、合成订单、全量网络拦截。"""
import json
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'tmp' / 'translation-page-split-ui'
ORIGIN = 'http://page-split.invalid'
ORDER = 'TP-261201-001.001'
PARENT = ORDER.rsplit('.', 1)[0]
FILE = '产品介绍.pptx'
SOURCE = r'\\example\share\产品介绍.pptx'
DETAIL = '/api/sub-orders/page-split/suborder/'
COUNTS = '/api/document-word-count/'
PROJECT_SPLIT = '/api/sub-orders/page-split/project/parent'
PROJECT_MATRIX = '/api/word-count-matrices/project/parent'
TEXT_FIELDS = ('words', 'characters_no_spaces', 'cjk_chars_korean_words', 'foreign_words')
PAGES = [
    dict(page=i, words=w, characters_no_spaces=c, cjk_chars_korean_words=z, foreign_words=f)
    for i, (w, c, z, f) in enumerate([
        (128, 406, 30, 98), (0, 0, 0, 0), (212, 604, 76, 136), (105, 247, 33, 72),
    ], 1)
]
CERTIFICATES = [
    dict(category='身份证', documents=1, review=False),
    dict(category='银行流水', documents=1, review=False),
    dict(category='身份证', documents=1, review=False),
    dict(category='获奖证书', documents=1, review=True, review_reasons=['正文含“奖”']),
]


def mock_preview(body, pages):
    groups = list(body['groups'])
    assigned = {n for group in groups for n in group}
    remaining = [row['page'] for row in pages if not row.get('child_no') and row['page'] not in assigned]
    if remaining:
        groups.append(remaining)
    items = []
    for i, group in enumerate(groups):
        certificate = CERTIFICATES[group[0] - 1]
        if group == [2, 4]:
            certificate = dict(category='其余各类证明文件', documents=1, review=True, review_reasons=['本组含多种证件'])
        if body.get('certificates'):
            certificate = body['certificates'][i]
        category = certificate['category']
        unit, qty = '份', certificate['documents']
        price = {'身份证': 18, '获奖证书': 20, '毕业证/学位证': 11}.get(category)
        if category == '银行流水':
            price = {'下载版': 25, '柜台打印版': 35}.get(certificate.get('variant'))
            unit, qty = '页', len(group)
        prices = [] if not price else [
            dict(project_subtype='翻译', unit_price=f'{price:.4f}', amount=f'{price * qty:.2f}', unit=unit, quantity=str(qty)),
        ]
        item = dict(pages=group, certificate=certificate, prices=prices)
        if category == '银行流水' and not price:
            prices.append(dict(project_subtype='翻译', unit_price=None, amount=None, unit='页', quantity=str(qty)))
            item['price_note'] = '银行流水需选择版本'
        prices.append(dict(project_subtype='NAATI盖章', unit_price='25', unit='页',
                           quantity=str(len(group)), amount=str(25 * len(group))))
        items.append(item)
    return items

APP = """
import { createApp, h, ref } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import '@/styles/theme.css'
import '@/styles/common.css'
import '@/styles/controlSizing.css'
import Grid from '@/views/project/translation/components/SubOrderStatisticsGrid.vue'
import Matrix from '@/components/common/WordCountMatrixPopover.vue'
import FinanceCell from '@/components/common/CustomerFinanceTableCell.vue'
import Files from '@/views/project/translation/components/ProjectFilesTab.vue'
import AppForm from '@/components/common/AppForm.vue'
import WindowPopover from '@/components/common/WindowPopover.vue'
const rows = ref([])
const mode = ref('grid')
window.renderGrid = data => { rows.value = data }
window.renderMatrix = value => { mode.value = value }
window.renderFinance = row => { rows.value = [row]; mode.value = 'finance' }
window.saved = 0
createApp({ render: () => mode.value === 'grid' ? h(Grid, {
  rows: rows.value, certificateClient: !!rows.value[0]?.certificateClient, editable: true, onSaved: () => window.saved++
}) : mode.value === 'finance' ? h(FinanceCell, {
  field: 'unitPrice', row: rows.value[0], state: {draft: {prices: [], pricingMode:'metric'}},
  billingEditable: !rows.value[0].readonly, prepare: async () => true,
}) : mode.value === 'files' ? h(Files, {
  ref: node => {window.fileTab = node}, projectId: 'parent', contactFileTypeDefault: '证件类', splitSource: true,
  active: true, showSaveAction: false,
}) : h(Matrix, {
  key: mode.value, entityType: 'project', entityId: 'parent', readOnly: mode.value === 'readonly',
  'onUpdate:modelValue': value => { window.published = value.company },
  onSaved: value => { window.savedCompany = value.company }
}) }).use(ElementPlus).component('ElPopover', WindowPopover).component('AppForm', AppForm).mount('#app')
"""


def bundle():
    """复用本机前端依赖，组件与样式直接注入隔离的浏览器页面。"""
    script = """
import { build } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'node:path'
const entry = 'virtual:grid'
const result = await build({
  configFile: false, logLevel: 'silent', resolve: { alias: { '@': resolve('src') } },
  plugins: [vue(), {
    name: 'grid', resolveId(id) { if (id === entry) return id },
    load(id) { if (id === entry) return ENTRY_SOURCE },
  }],
  build: {write: false, minify: false, cssCodeSplit: false,
    rolldownOptions: {input: entry, output: {codeSplitting: false}}}
})
const files = result.output || result[0].output
console.log(JSON.stringify({js: files.find(f=>f.type==='chunk').code, css: files.find(f=>f.fileName.endsWith('.css')).source}))
"""
    compiled = subprocess.run(
        [shutil.which('node') or 'node', '--input-type=module'], cwd=ROOT / 'frontend',
        input=script.replace('ENTRY_SOURCE', json.dumps(APP)), stdout=subprocess.PIPE,
        check=True, encoding='utf-8', timeout=120,
    )
    return json.loads(compiled.stdout)


def run():
    app = bundle()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    original = dict(file_name=FILE, source_no=ORDER, source_path=SOURCE, role='source',
                    owner_words=400, owner_pages=4, pages=[], history=[], revision='r0', allow_split=True)
    data = dict(original)
    posted, jobs, errors, previews, patches = [], [], [], [], []
    saved_files = []
    file_source = dict(id='project-file', file_name=FILE, storage_path=SOURCE, file_type='证件类',
                       file_type_secondary='身份证', certificate=CERTIFICATES[0])

    def operate(body):
        posted.append(body)
        data['revision'] = 'r' + str(len(posted))
        if 'undo_id' in body:
            removed = data['history'].pop()
            for row in data['pages']:
                if row['page'] in removed['pages']:
                    row['child_no'] = None
            if not data['history']:
                data['pages'] = []
            return
        if not data['pages']:
            data['pages'] = [dict(row, child_no=None) for row in PAGES]
        if 'certificates' in body:
            for item in mock_preview(body, data['pages']):
                for n in item['pages']:
                    data['pages'][n - 1].update(certificate=CERTIFICATES[n - 1], order_certificate=item['certificate'])
        groups = body['groups']
        offset = sum(len(batch['order_nos']) for batch in data['history'])
        numbers = [f"{data['source_no']}.{i:03d}" for i in range(offset + 1, offset + len(groups) + 1)]
        for number, group in zip(numbers, groups):
            for n in group:
                data['pages'][n - 1]['child_no'] = number
        data['history'].append(dict(id='batch' + str(len(posted)), order_nos=numbers,
                                    pages=sorted(n for group in groups for n in group)))

    def handle(route):
        req = route.request
        path = urlparse(req.url).path
        if req.url == ORIGIN + '/':
            return route.fulfill(content_type='text/html', body=(
                '<!doctype html><meta charset="utf-8"><style>body{padding:18px;font:14px "Microsoft YaHei",sans-serif;'
                'color:#334155}</style><div id="app"></div>'))
        if path == PROJECT_MATRIX and req.method == 'GET':
            remaining = [row for row in data['pages'] if not row['child_no']] if data['pages'] else PAGES
            values = {field: sum(row[field] for row in remaining) for field in TEXT_FIELDS}
            if not data['pages']:
                values['words'] = original['owner_words']
            values.update(pages=len(remaining), documents=int(bool(remaining)))
            return route.fulfill(json=dict(
                entity_type='project', entity_id='parent', page_order_no=PARENT, page_file_name=FILE,
                company=values, page_split={'role': 'source'} if data['pages'] else None,
            ))
        if req.method == 'PATCH' and path in (PROJECT_MATRIX, '/api/word-count-matrices/suborder/child'):
            patches.append((path, req.post_data_json))
            return route.fulfill(json={})
        if path == '/api/project-files/project/parent' and req.method == 'GET':
            return route.fulfill(json=[file_source])
        if path == '/api/project-files/project-file' and req.method == 'PUT':
            saved_files.append(req.post_data_json)
            return route.fulfill(json=file_source)
        if path == DETAIL + 'source/preview' and req.method == 'POST':
            previews.append(req.post_data_json)
            return route.fulfill(json=dict(items=mock_preview(previews[-1], data['pages'] or PAGES)))
        if path in (DETAIL + 'source', PROJECT_SPLIT) and req.method in ('GET', 'POST'):
            if req.method == 'POST':
                operate(req.post_data_json)
            return route.fulfill(json=data)
        if path == DETAIL + 'child' and req.method == 'GET':
            return route.fulfill(json=dict(data, role='child', allow_split=False))
        if path in (COUNTS + 'upload', COUNTS + 'single-path') and req.method == 'POST':
            if path.endswith('/upload') and data.get('certificate_client'):
                if b'name="certificate"\r\n\r\ntrue' not in req.post_data_buffer:
                    errors.append('upload missing certificate')
            jobs.append('upload' if path.endswith('/upload') else req.post_data_json)
            return route.fulfill(json=dict(job_id='sample-job'))
        if path == COUNTS + 'jobs/sample-job' and req.method == 'GET':
            totals = {key: sum(row[key] for row in PAGES) for key in TEXT_FIELDS}
            result = dict(status='counted', name=FILE, pages=len(PAGES), page_counts=PAGES,
                          ocr_used=True, review_required=True, ocr_pages=[3], ocr_text='样例文字', **totals)
            if data.get('certificate_client'):
                result['page_counts'] = [dict(row, certificate=cert) for row, cert in zip(PAGES, CERTIFICATES)]
                result['certificate'] = CERTIFICATES[0]
                result['identity_groups'] = [[2], [4]]
            return route.fulfill(json=dict(status='completed', completed=1, total=1, counted_files=1,
                                           failed_files=0, files=[result]))
        errors.append((req.method, req.url))
        return route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1640, 'height': 980}, service_workers='block')
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route('**/*', handle)
        page.goto(ORIGIN + '/')
        page.add_style_tag(content=app['css'])
        page.add_script_tag(content=app['js'], type='module')
        page.wait_for_function("typeof renderGrid==='function'")
        source = dict(id='source', subOrderNo=ORDER, subProjectName=FILE, networkFilePath=SOURCE,
                      languagePair='英语→中文', wordCountMatrix={'company': {'words': 400, 'pages': 4, 'documents': 1}})
        other = dict(source, id='other', subOrderNo='TP-261201-001.002', subProjectName='附件.docx',
                     networkFilePath='附件.docx', wordCountMatrix={'company': {'words': 362}})
        page.evaluate('renderGrid', [source, other])
        grid = page.locator('.suborder-statistics-grid')
        entry = grid.get_by_role('button', name=ORDER + ' 逐页字数')
        expect(grid.get_by_role('button', name='逐页字数')).to_have_count(1)
        grid.screenshot(path=OUTPUT / '01-grid.png')
        entry.click()
        dialog = page.locator('.page-split-dialog')
        content = dialog.locator('.page-split')

        def button(name):
            return dialog.get_by_role('button', name=name)

        def capture(name):
            expect(page.locator('.el-message')).to_have_count(0)
            dialog.screenshot(path=OUTPUT / name, animations='disabled')

        def confirm(name, image=None):
            box = page.locator('.el-message-box')
            expect(box).to_be_visible()
            if not posted:
                expect(box).to_contain_text('400 字')
                expect(box).to_contain_text('445 字')
            if image:
                box.screenshot(path=OUTPUT / image)
            box.get_by_role('button', name=name).click()
            expect(box).not_to_be_visible()

        expect(button('读取共享原文')).to_be_visible()
        assert dialog.locator('.dialog-usage-instructions').get_attribute('open') is None
        capture('02-source.png')
        start = dialog.bounding_box()
        strip = dialog.locator('.app-window-drag-strip').bounding_box()
        page.mouse.move(strip['x'] + strip['width'] / 2, strip['y'] + 10)
        page.mouse.down()
        page.mouse.move(2100, 1320, steps=5)
        page.mouse.up()
        moved = dialog.bounding_box()
        assert moved['x'] > start['x'] and moved['x'] + moved['width'] <= 1641
        assert moved['y'] + moved['height'] <= 981
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()
        entry.click()
        expect(button('读取共享原文')).to_be_visible()
        dialog.screenshot(animations='disabled')
        assert abs(dialog.bounding_box()['x'] - start['x']) < 2
        chooser = dialog.locator('input[type=file]')
        file = dict(name=FILE, mimeType='application/octet-stream', buffer=b'synthetic')
        chooser.set_input_files(dict(file, name='其他.pptx'))
        expect(content).to_contain_text('文件名与订单不符')
        assert not jobs
        chooser.set_input_files(file)
        expect(content).to_contain_text('空白页')
        assert jobs == ['upload']
        content.get_by_text('计入备注、图表和 SmartArt').click()
        expect(content.locator('table')).to_have_count(0)
        button('读取共享原文').click()
        expect(content).to_contain_text('逐页合计为 4 页、445 字')
        assert jobs[-1]['path'] == SOURCE and jobs[-1]['include_extra'] and jobs[-1]['extraction_mode'] == 'full'
        for n in (1, 3):
            content.get_by_label(f'选择第 {n} 页').check()
        expect(button('选中页合为一单')).to_be_disabled()
        content.get_by_text('已核对 OCR 识别结果').click()
        expect(button('选中页合为一单')).to_be_enabled()
        capture('03-selection.png')
        button('选中页合为一单').click()
        confirm('取消', '04-confirm.png')
        assert not posted
        button('选中页合为一单').click()
        confirm('确认拆分')
        expect(content).to_contain_text('原单剩余 2 页')
        assert posted == [dict(groups=[[1, 3]], job_id='sample-job', ocr_confirmed=True, accept_recount=True, revision='r0')]
        expect(content.get_by_label('选择第 1 页')).to_be_disabled()
        capture('05-partial.png')
        button('剩余页一页一单').click()
        confirm('确认拆分')
        expect(content).to_contain_text('原单剩余 0 页')
        assert posted[1]['groups'] == [[2], [4]] and 'job_id' not in posted[1]
        capture('06-all.png')
        button('撤销最近一批').click()
        confirm('确认撤销', '07-undo.png')
        expect(content).to_contain_text('原单剩余 2 页')
        assert posted[2] == dict(revision='r2', undo_id='batch2')
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()
        child = dict(source, id='child', subOrderNo=ORDER + '.001', subProjectName='产品介绍（第1、3页）.pptx',
                     pageSplit=dict(role='child', fileName=FILE, label='拆页子单 · 单独计价'))
        page.evaluate('renderGrid', [source, child])
        grid.get_by_role('button', name=child['subOrderNo'] + ' 逐页字数').click()
        expect(content).to_contain_text('只可查看')
        expect(content.locator('tbody tr')).to_have_count(4)
        expect(content.locator('input')).to_have_count(0)
        expect(button('撤销最近一批')).to_have_count(0)
        capture('08-child.png')
        page.set_viewport_size({'width': 420, 'height': 690})
        assert dialog.bounding_box()['width'] <= 389
        footer = dialog.locator('.el-dialog__footer').bounding_box()
        assert footer['y'] + footer['height'] <= 691
        page.set_viewport_size({'width': 1640, 'height': 980})
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()
        entry.click()
        button('撤销最近一批').click()
        confirm('确认撤销')
        expect(button('读取共享原文')).to_be_visible()
        assert posted[3] == dict(revision='r3', undo_id='batch1')
        assert len(jobs) == 2 and page.evaluate('window.saved') == 4
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()

        # 母订单走真实矩阵浮窗，关闭浮窗后逐页弹窗仍可独立操作。
        data['source_no'] = PARENT
        matrix = page.locator('.word-count-matrix-popper:visible')
        open_matrix = page.get_by_role('button', name='工作量统计', exact=True)

        def open_from_matrix():
            open_matrix.click()
            matrix.get_by_role('button', name='逐页字数').click()
            expect(matrix).not_to_be_visible()
            expect(content).to_contain_text(PARENT)
            button('读取共享原文').click()
            expect(content.locator('tbody tr')).to_have_count(4)

        page.evaluate("renderMatrix('readonly')")
        open_from_matrix()
        expect(content).to_contain_text('只读查看')
        expect(content.locator('tbody input')).to_have_count(0)
        expect(button('选中页合为一单')).to_have_count(0)
        expect(button('剩余页一页一单')).to_have_count(0)
        capture('09-readonly.png')
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()
        assert len(posted) == 4

        page.evaluate("renderMatrix('editable')")
        open_from_matrix()
        content.get_by_text('已核对 OCR 识别结果').click()
        for n in (1, 3):
            content.get_by_label(f'选择第 {n} 页').check()
        button('选中页合为一单').click()
        confirm('确认拆分')
        expect(content).to_contain_text('原单剩余 2 页')
        page.wait_for_function('window.savedCompany?.words === 105')
        for key in ('savedCompany', 'published'):
            values = page.evaluate('window.' + key)
            assert [values[k] for k in TEXT_FIELDS] == [105, 247, 33, 72]
        button('撤销最近一批').click()
        confirm('确认撤销')
        page.wait_for_function('window.savedCompany?.words === 400')
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()

        # 逐页统计不改变原有文件统计的四种回填口径，依次回填也不覆盖其他单元格。
        open_matrix.click()
        expect(matrix.get_by_role('button', name='逐页字数')).to_be_visible()
        expect(page.locator('.el-message')).to_have_count(0)
        matrix.screenshot(path=OUTPUT / '10-matrix.png', animations='disabled')
        matrix.get_by_text('选择文件／UNC 共享路径自动统计').click()
        counter = matrix.locator('.document-counter')
        counter.get_by_label('选择待统计文件').set_input_files(file)
        counter.get_by_role('button', name='开始统计').click()
        counter.get_by_text('已核对 OCR 识别文本，允许回填统计结果').click()
        for key in TEXT_FIELDS:
            counter.get_by_label('统计结果回填口径').select_option(key)
            counter.get_by_role('button', name='回填统计结果').click()
        for key in TEXT_FIELDS:
            cell = matrix.locator(f'[data-word-count-cell="entity-preliminary-{key}"] input')
            expect(cell).to_have_value(str(sum(row[key] for row in PAGES)))
        assert len(posted) == 6 and not previews

        # 凯琛按页展示识别依据。非连续页合并为一份，剩余页独立预览，返回选页不提交。
        data.update(original, certificate_client=True)
        page.evaluate("renderMatrix('grid')")
        entry.click()
        expect(button('读取共享原文')).to_be_visible()
        chooser.set_input_files(file)
        expect(content).to_contain_text('正文含“奖”')
        button('读取共享原文').click()
        expect(content).to_contain_text('正文含“奖”')
        assert jobs[-1]['certificate']
        by_type = button('按证件类型拆分')
        expect(content).to_contain_text('可保留身份证页')
        expect(by_type).to_be_disabled()
        content.get_by_text('已核对 OCR 识别结果').click()
        by_type.click()
        grouped = content.locator('.certificate-review tbody tr')
        expect(grouped).to_have_count(3)
        expect(grouped.nth(0)).to_contain_text('银行流水')
        expect(grouped.nth(1)).to_contain_text('获奖证书')
        expect(grouped.nth(2)).to_contain_text('原单剩余')
        expect(grouped.nth(2)).to_contain_text('身份证')
        assert previews[-1]['groups'] == [[2], [4]] and len(posted) == 6
        button('返回选页').click()
        for n in (1, 3):
            content.get_by_label(f'选择第 {n} 页').check()
        capture('11-certificate-pages.png')
        button('选中页合为一单').click()
        panel = content.locator('.certificate-review')
        rows = panel.locator('tbody tr')
        expect(rows).to_have_count(2)
        expect(rows.nth(0)).to_contain_text('18 元/份 × 1 = 18.00 元')
        expect(rows.nth(0)).to_contain_text('25 元/页 × 2 = 50.00 元')
        expect(rows.nth(1)).to_contain_text('原单剩余')
        expect(rows.nth(1)).to_contain_text('本组含多种证件')
        assert 'certificates' not in previews[-1] and previews[-1]['groups'] == [[1, 3]]
        qty = rows.nth(0).get_by_label('第 1、3 页份数')
        qty.fill('0')
        expect(button('确认拆分')).to_be_disabled()
        qty.fill('2')
        expect(rows.nth(0)).to_contain_text('36.00 元')
        button('返回选页').click()
        expect(content.get_by_label('选择第 3 页')).to_be_checked()
        assert len(posted) == 6
        button('选中页合为一单').click()
        expect(rows.nth(0)).to_contain_text('18.00 元')
        capture('12-certificate-group.png')
        button('确认拆分').click()
        confirm('确认拆分')
        expect(content).to_contain_text('原单剩余 2 页')
        expect(content).to_contain_text('子单 · 身份证')
        assert posted[-1]['certificates'][0]['documents'] == 1 and len(posted[-1]['certificates']) == 2

        # 再次拆分只处理剩余页，切换分类后可恢复已选流水版本，核实动作保留原因。
        button('剩余页一页一单').click()
        expect(rows).to_have_count(2)
        bank = rows.nth(0)
        expect(bank).to_contain_text('未选暂不匹配单价')
        expect(bank).to_contain_text('NAATI盖章')
        expect(bank).not_to_contain_text('— 元')
        bank.locator('.bank-variant').click()
        page.get_by_role('option', name='柜台打印版', exact=True).click()
        expect(bank).to_contain_text('35 元/页 × 1 = 35.00 元')
        for category, price in [('毕业证/学位证', '11.00 元'), ('银行流水', '35.00 元')]:
            bank.locator('.el-select').first.click()
            page.get_by_role('option', name=category, exact=True).click()
            expect(bank).to_contain_text(price)
        rows.nth(1).get_by_role('button', name='已核实').click()
        expect(rows.nth(1)).to_contain_text('已标记核实')
        expect(button('确认拆分')).to_be_enabled()
        capture('13-certificate-all.png')
        page.set_viewport_size({'width': 420, 'height': 690})
        body = dialog.locator('.el-dialog__body')
        assert body.evaluate('e => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight > e.clientHeight')
        before = dialog.locator('.el-dialog__footer').bounding_box()
        assert before['y'] + before['height'] <= 691
        body.evaluate('e => {e.scrollTop=e.scrollHeight}')
        assert abs(dialog.locator('.el-dialog__footer').bounding_box()['y'] - before['y']) < 2
        capture('14-certificate-mobile.png')
        page.set_viewport_size({'width': 1640, 'height': 980})
        button('确认拆分').click()
        confirm('确认拆分')
        expect(content).to_contain_text('原单剩余 0 页')
        assert posted[-1]['groups'] == [[2], [4]] and 'job_id' not in posted[-1]
        first, second = posted[-1]['certificates']
        assert first['variant'] == '柜台打印版' and second['review_confirmed'] and second['review_reasons'] == ['正文含“奖”']
        expect(content).to_contain_text('柜台打印版')
        data.update(certificate_client=False, allow_split=False, allow_undo=True, certificate_note='历史记录需撤销后重新识别')
        button('重新加载').click()
        expect(content).to_contain_text('历史记录需撤销后重新识别')
        expect(button('撤销最近一批')).to_be_enabled()
        expect(button('剩余页一页一单')).to_have_count(0)
        button('关闭窗口').click()
        expect(dialog).not_to_be_visible()

        # 已拆页子单和原单仍可通过网格、财务单价补选版和核实，分类与工作量保持锁定。
        bank_certificate = dict(category='银行流水', review=True, reviewReasons=['共 2 页'])
        page.evaluate('renderGrid', [dict(child, certificateClient=True,
                                          pageSplit=dict(child['pageSplit'], certificate=bank_certificate))])
        field = grid.locator('.certificate-field')
        expect(field.get_by_label('文件类型二级')).to_be_disabled()
        expect(grid.locator('.statistics-cell input').first).to_have_attribute('readonly', '')
        field.locator('.bank-variant').click()
        page.get_by_role('option', name='下载版', exact=True).click()
        expect(field).to_contain_text('下载版')
        field.get_by_role('button', name='已核实').click()
        expect(field.get_by_role('button', name='已核实')).to_have_count(0)
        assert patches[0][0] == '/api/word-count-matrices/suborder/child'
        assert patches[0][1]['certificate']['variant'] == '下载版'
        assert patches[1][1]['expected_variant'] == '下载版' and patches[1][1]['expected_review_reasons'] == ['共 2 页']
        assert patches[1][1]['certificate']['review_confirmed']

        page.evaluate("localStorage.setItem('user_permissions', JSON.stringify(['project_files:write']))")
        parent = dict(id='parent', rootId='parent', clientShortName='凯琛留学教育', projectName=FILE, hasChildren=True,
                      certificate=dict(category='成绩单'), pageSplit=dict(role='source', certificate=bank_certificate))
        page.evaluate('renderFinance', parent)
        field = page.locator('.price-certificate .certificate-field')
        expect(field.get_by_label('文件类型二级')).to_be_disabled()
        expect(field).to_contain_text('银行流水')
        field.locator('.bank-variant').click()
        page.get_by_role('option', name='柜台打印版', exact=True).click()
        expect(field).to_contain_text('柜台打印版')
        assert patches[-1][0] == PROJECT_MATRIX and patches[-1][1]['expected_category'] == '银行流水'
        assert all(not body['changes'] for _, body in patches)
        page.evaluate('renderFinance', dict(parent, readonly=True))
        expect(field.get_by_label('银行流水版本')).to_be_disabled()
        page.evaluate('renderFinance', dict(parent, pageSplit=None))
        expect(field.get_by_label('文件类型二级')).to_be_enabled()
        page.evaluate('renderFinance', dict(parent, pageSplit=dict(role='source', certificate=None),
                                            certificateApplicable=False))
        expect(field).to_have_count(0)
        page.evaluate("renderMatrix('files')")
        page.wait_for_function('window.fileTab?.fileTypes?.second === "身份证"')
        page.evaluate('fileTab.savePathGroup({silent:true})')
        assert len(saved_files) == 1 and saved_files[0]['storage_path'] == SOURCE
        assert not {'file_type', 'file_type_secondary', 'certificate', 'bank_variant'}.intersection(saved_files[0])
        assert not errors, errors
        browser.close()
    print('PASS 网格及母单矩阵、分组、逐页生成、只读、撤销、回填、凯琛分类定价与核实，截图位于', OUTPUT)


if __name__ == '__main__':
    run()
