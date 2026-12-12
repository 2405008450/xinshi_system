"""子订单工作量逐格选口径及表头批量切换。只读本机 Vite 资源，业务接口全部模拟。"""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ROUTE = '/suborder-cell-metrics-test'
SHOTS = Path(__file__).resolve().parents[1] / 'tmp' / 'suborder-cell-metrics'
DIMENSIONS = ('company', 'customer', 'preliminary', 'translator_estimate')
LABELS = ('我司统计', '客户统计', '预统计（不用以计算费用）', '译员预定')
METRICS = [
    ('words', 'documents', 'pages', 'foreign_words'),
    ('pages', 'words', 'documents', 'characters_no_spaces'),
    ('documents', 'pages', 'words', 'cjk_chars_korean_words'),
]
ORIGINAL = (2000, 5, 3)
PASTE = [(2100, 3, 6, 180), (7, 110, 4, 200), (4, 8, 0, 160)]


def verify(browser, vue, local):
    mode = 'draft' if local else 'saved'
    rows = [
        dict(id=f'demo-{i}', subOrderNo=f'TP-261212-999.00{i+1}', subProjectName=name,
             languagePair='中文→日语', wordCountMatrix={'company': {METRICS[i][0]: ORIGINAL[i]}})
        for i, name in enumerate(['说明书.docx', '图纸.pdf', '证书.zip'])
    ]
    html = '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <div id="app"></div><script type="module">
    import {createApp,h,ref} from VUE;
    import Grid from '/src/views/project/translation/components/SubOrderStatisticsGrid.vue';
    const rows=ref(ROWS), local=LOCAL, reverse=ref(false), filtered=ref(false);
    window.reverseRows=()=>reverse.value=!reverse.value;
    window.filterRows=()=>filtered.value=!filtered.value;
    window.loadRows=value=>rows.value=value;
    async function onSaved(){
      if(!local) rows.value=await (await fetch('/demo-rows')).json();
      window.saved=rows.value;
    }
    createApp({render:()=>h(Grid,{rows:rows.value,local,editable:true,onSaved,
      visibleRows:filtered.value?rows.value.slice(1):reverse.value?[...rows.value].reverse():rows.value})}).mount('#app');
    </script>'''.replace('VUE', json.dumps(vue)).replace('ROWS', json.dumps(rows)).replace('LOCAL', json.dumps(local))
    writes, errors = [], []

    def respond(route):
        request = route.request
        path = urlsplit(request.url).path
        if not request.url.startswith(BASE + '/'):
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if path == '/demo-rows':
            return route.fulfill(json=rows)
        if request.method == 'GET' and path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
            return route.continue_()
        if request.method == 'PATCH' and path.startswith('/api/word-count-matrices/suborder/'):
            row = next(item for item in rows if item['id'] == path.rsplit('/', 1)[-1])
            writes.append(row['id'])
            for cell in request.post_data_json['changes']:
                assert cell['scope'] == 'entity', cell
                row['wordCountMatrix'].setdefault(cell['dimension'], {})[cell['metric_type']] = cell['value']
            return route.fulfill(json={})
        if path.startswith('/api/'):
            errors.append(path)
        route.abort()

    context = browser.new_context(viewport={'width': 1800, 'height': 900}, service_workers='block')
    context.route('**/*', respond)
    context.add_init_script('window.WebSocket=class extends EventTarget{send(){} close(){}}')
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(BASE + ROUTE, timeout=60000)
    grid = page.locator('.suborder-statistics-grid')
    header = grid.get_by_role('combobox', name=LABELS[0] + '统计口径', exact=True)

    def control(i, j=0, *, select=False):
        name = rows[i]['subOrderNo'] + ' ' + LABELS[j]
        if select:
            return grid.get_by_role('combobox', name=name + '统计口径', exact=True)
        return grid.get_by_role('textbox', name=name, exact=True)

    def check_cells(values):
        expect(header).to_have_value('mixed')
        for i, items in enumerate(values):
            for j, number in enumerate(items):
                expect(control(i, j, select=True)).to_have_value(METRICS[i][j])
                expect(control(i, j)).to_have_value(str(number))

    def check_layout():
        assert grid.locator('tbody td:has(select)').count() == 12
        assert grid.evaluate('''grid=>[...grid.querySelectorAll('tbody td:has(select)')].every(td=>{
          const cell=td.getBoundingClientRect();
          const header=grid.querySelectorAll('thead th')[td.cellIndex].getBoundingClientRect();
          const rects=['select','input'].map(tag=>td.querySelector(tag).getBoundingClientRect());
          return Math.abs(cell.left-header.left)<1 && Math.abs(cell.right-header.right)<1 &&
            rects.every(r=>r.width>0 && r.height>0 && r.left>=cell.left-1 && r.right<=cell.right+1
              && r.top>=cell.top-1 && r.bottom<=cell.bottom+1) &&
            (rects[0].bottom<=rects[1].top || rects[0].right<=rects[1].left ||
             rects[1].bottom<=rects[0].top || rects[1].right<=rects[0].left);
        })'''), '下拉或输入框超出单元格、重叠或与表头错位'

    initial = [[v] for v in ORIGINAL]
    check_cells(initial)
    check_layout()
    grid.screenshot(path=SHOTS / f'{mode}-initial.png', animations='disabled')
    control(0, select=True).select_option('pages')
    expect(control(0)).to_have_value('')
    expect(grid.locator('tbody tr').first.locator('.metric-extra').first).to_contain_text('字数 2,000')
    expect(control(1)).to_have_value('5')
    expect(control(2)).to_have_value('3')
    header.select_option('documents')
    for i in range(3):
        expect(control(i, select=True)).to_have_value('documents')
        expect(control(i)).to_have_value('3' if i == 2 else '')
    header.select_option('auto')
    check_cells(initial)
    page.evaluate('window.filterRows()')
    expect(grid.locator('tbody tr')).to_have_count(2)
    header.select_option('pages')
    page.evaluate('window.filterRows()')
    expect(control(0, select=True)).to_have_value('words')
    expect(control(2, select=True)).to_have_value('pages')
    header.select_option('auto')
    check_cells(initial)
    save = '暂存工作量' if local else '保存工作量'
    expect(grid.get_by_role('button', name=save + '（0 单）')).to_be_disabled()
    for i in range(3):
        for j in (1, 2, 3):
            control(i, j, select=True).select_option(METRICS[i][j])
    page.evaluate('window.reverseRows()')
    expect(grid.locator('tbody tr').first).to_contain_text(rows[2]['subOrderNo'])
    check_cells(initial)
    page.evaluate('window.reverseRows()')
    expect(grid.locator('tbody tr').first).to_contain_text(rows[0]['subOrderNo'])
    control(1).fill('')
    expect(control(1, select=True)).to_have_value('pages')
    expect(control(0)).to_have_value('2000')
    expect(control(2)).to_have_value('3')
    def paste(text):
        control(0).evaluate('''(el,text)=>{const data=new DataTransfer();data.setData('text/plain',text);
          el.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:data}))}''', text)

    paste('invalid\t3\r\n')
    expect(grid.get_by_role('alert')).to_contain_text(rows[0]['subOrderNo'])
    expect(control(0)).to_have_value('2000')
    expect(control(0, 1)).to_have_value('3')
    paste('\r\n'.join('\t'.join(map(str, numbers)) for numbers in PASTE) + '\r\n')
    expect(grid.get_by_role('alert')).to_have_count(0)
    check_cells(PASTE)
    header.select_option('pages')
    header.select_option('auto')
    check_cells(PASTE)
    grid.get_by_role('button', name=save + '（3 单）').click()
    page.wait_for_function('window.saved?.length===3')
    expect(grid.get_by_role('button', name=save + '（0 单）')).to_be_disabled()
    check_cells(PASTE)
    assert sorted(writes) == ([] if local else sorted(row['id'] for row in rows)), writes
    for i, row in enumerate(page.evaluate('window.saved')):
        for j, dimension in enumerate(DIMENSIONS):
            key = 'translatorEstimate' if local and j == 3 else dimension
            filled = {k: v for k, v in row['wordCountMatrix'][key].items() if v is not None}
            assert filled == {METRICS[i][j]: PASTE[i][j]}, (i, dimension, filled)
    expect(page.locator('.el-message:visible')).to_have_count(0, timeout=10000)
    grid.screenshot(path=SHOTS / f'{mode}-saved.png', animations='disabled')
    page.set_viewport_size({'width': 980, 'height': 760})
    grid.locator('.statistics-scroll').evaluate('el=>el.scrollLeft=el.scrollWidth')
    check_layout()
    # 只有一个文件带统计的目录，空文件夹行沿用该列口径，零值也算已填写。
    page.evaluate('window.loadRows', [
        {**row, 'id': f'folder-{i}', 'wordCountMatrix': {'company': {'pages': 0}} if i == 1 else {}}
        for i, row in enumerate(rows)
    ])
    expect(header).to_have_value('pages')
    expect(control(0, select=True)).to_have_value('pages')
    expect(control(0)).to_have_value('')
    expect(control(1)).to_have_value('0')
    assert not errors, errors
    context.close()
    print('PASS', mode, '逐格回显、单格及整列切换、按已有值、筛选重排、四列粘贴、保存回显、窄屏对齐及空行口径')


if __name__ == '__main__':
    SHOTS.mkdir(parents=True, exist_ok=True)
    with urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30) as response:
        vue_url = re.search(r'''from ["']([^"']*/vue\.js[^"']*)''', response.read().decode()).group(1)
    with sync_playwright() as playwright:
        edge = playwright.chromium.launch(channel='msedge', headless=True, args=['--disable-background-networking'])
        for draft in (False, True):
            verify(edge, vue_url, draft)
        edge.close()
