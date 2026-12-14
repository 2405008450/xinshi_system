"""工作报告开发任务及标注项目转写报告帮助截图，所有业务请求均隔离。"""
import json
import sys
import re
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
OUT = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261212'
TASKS = [
    ('DT-261212-001', '工作报告搜索', '验证任务明细中的多关键词搜索', 'demo', '演示本人'),
    ('DT-261212-002', '项目列表优化', '优化项目列表的加载速度', 'demo', '演示本人'),
    ('DT-261212-003', '工作报告导出', '核对导出的工作时间请假明细', 'other', '演示同事'),
    ('DT-261212-004', '帮助文档维护', '更新项目操作说明和截图', 'other', '演示同事'),
]


def demo_transcription():
    # 只使用 Vite 提供的本地静态报告模板，整份替换内嵌数据，明细请求也只返回示例。
    url = BASE + '/reports/minority-transcription-20261113/' + quote('综合分析报告.html')
    with urlopen(url, timeout=15) as response:
        template = response.read().decode()
    data = dict(
        stats=dict(public_languages=2, public_models=2, best_below_10pct=1,
                   human_independent_languages=2, human_below_10pct=1),
        models={'astra': 'GPT-6.3-Astra', 'original': '示例对照模型'},
        model_summary=[dict(model='astra', success=60, clips=60, best_languages=1)],
        public_results=[], languages=[], methods=[], generated_date='demo',
    )
    for code, language, focus in [('es_419', '西班牙语（拉美）', True), ('fil_ph', '菲律宾语', False)]:
        comparison = {}
        for source, n in [('human', 10), ('public', 30)]:
            comparison[source] = dict(
                model_key='original', model='示例对照模型', n=n, ok_a=n, ok_o=n,
                raw_a=[.91, .82], raw_o=[.90, .81], adj_a=[.97, .92] if focus else [.92, .83],
                adj_o=[.94, .85] if focus else [.91, .82], focus=focus,
                reason='演示数据。统一等值数字写法后，一致率提高。' if focus else '演示数据。存疑片段仍需复听。',
                example='dos / 2' if focus else '待复听',
            )
        data['languages'].append(dict(
            language_code=code, language=language, comparison=comparison, public_best='astra',
            public_best_cer=.09, public_best_all_cer=.09, public_best_coverage=1,
            human_independent={'cer': .10}, notes=[], human_by_model=[],
        ))
    prefix, tail = template.split('<script>const DATA=', 1)
    tail = tail.split('\n', 1)[1]
    prefix = re.sub(r'(<div id="sourcePathsContent" hidden>).*?</section>', r'\1</div></section>', prefix)
    return prefix + '<script>const DATA=' + json.dumps(data) + ';\n' + tail


def verify():
    with urlopen(BASE + '/src/main.js', timeout=10) as response:
        source = response.read().decode()
    vue = re.search(r'from ["\x27]([^"\x27]*/vue\.js[^"\x27]*)', source).group(1)
    html = '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app"></div><script type="module">
    import {createApp,h,ref} from VUE;
    import Picker from '/src/views/schedule/components/ReportDevelopmentPicker.vue';
    import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
    localStorage.setItem('user_id','demo');
    const visible=ref(true);
    createApp({render:()=>h(Picker,{modelValue:visible.value,
      'onUpdate:modelValue':v=>visible.value=v,onSelected:task=>window.picked=task.task_no})}).mount('#app');
    </script>'''.replace('VUE', json.dumps(vue))
    editor = '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app" style="padding:16px"></div><script type="module">
    import {createApp,h,ref} from VUE;
    import Editor from '/src/views/schedule/components/DailyReportEditor.vue';
    import AppForm from '/src/components/common/AppForm.vue';
    import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
    localStorage.setItem('user_id','demo');
    const rows=[{source_type:'manual',task_type:'开发工作',task_name:'',progress_content:'核对搜索结果和排序',
      duration_minutes:35, display_metadata:{report_types:['开发工作'],quantity:2,quantity_unit:'次'}}];
    createApp({render:()=>h(Editor,{rows,editable:true})}).component('AppForm',AppForm).mount('#app');
    </script>'''.replace('VUE', json.dumps(vue))
    report = demo_transcription()
    tasks = [dict(id=no, task_no=no, name=name, content=content, arranger_id='arranger-' + owner, arranger_name='演示安排人', executor_id=owner, executor_name=label)
             for no, name, content, owner, label in TASKS]

    def intercept(route):
        req = route.request
        path = urlsplit(req.url).path
        if not req.url.startswith(BASE + '/') or req.method != 'GET':
            route.abort()
        elif path == '/report-development-help':
            route.fulfill(content_type='text/html', body=html)
        elif path == '/report-editor-help':
            route.fulfill(content_type='text/html', body=editor)
        elif path == '/transcription-help':
            route.fulfill(content_type='text/html', body=report)
        elif path.startswith('/details/'):
            code = json.dumps(Path(path).stem)
            route.fulfill(content_type='text/javascript', body=f'window.ASR_DETAILS=[];window.detailsReady({code});')
        elif path == '/api/technical-development/tasks':
            route.fulfill(json={'items': tasks, 'enabled': True})
        elif path.startswith(('/src/', '/node_modules/', '/@')):
            route.continue_()
        else:
            route.abort()

    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1380, 'height': 920}, service_workers='block')
        page.set_default_timeout(8000)
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.route('**/*', intercept)
        page.goto(BASE + '/report-development-help')
        picker = page.locator('.report-development-picker:visible')
        rows = picker.locator('.el-table__row')
        expect(rows).to_have_count(2)
        expect(picker).to_contain_text('已隐藏其他执行人 2 条')
        expect(rows.filter(has_text='演示同事')).to_have_count(0)
        picker.screenshot(path=str(OUT / 'report-development-mine.png'), animations='disabled')
        picker.get_by_role('button', name=re.compile('展开全部显示')).click()
        expect(rows).to_have_count(4)
        expect(picker).to_contain_text('当前已显示全部开发任务')
        page.mouse.move(0, 0)
        picker.screenshot(path=str(OUT / 'report-development-all.png'), animations='disabled')
        search = picker.get_by_role('textbox', name='搜索报告开发任务')
        search.fill('导出 同事')
        expect(rows).to_have_count(1)
        expect(rows).to_contain_text('工作报告导出')
        picker.get_by_role('button', name='仅看执行人为本人的任务').click()
        expect(rows).to_have_count(0)
        expect(picker).to_contain_text('已隐藏其他执行人 1 条')
        picker.get_by_role('button', name='重置', exact=True).click()
        expect(search).to_have_value('')
        expect(rows).to_have_count(2)
        rows.first.get_by_role('button', name='选定').click()
        expect(picker).not_to_be_visible()
        assert page.evaluate('window.picked') == TASKS[0][0]
        if '--development-only' in sys.argv:
            assert not errors, errors
            browser.close()
            print('PASS: default executor scope, expand all, search and reset; updated two help screenshots')
            return
        page.set_viewport_size({'width': 1960, 'height': 940})
        for choice, expected in [('保留现有内容', '核对搜索结果和排序'), ('替换为开发任务内容', TASKS[0][2])]:
            page.goto(BASE + '/report-editor-help')
            page.get_by_role('button', name='选择或新增开发任务').click()
            rows.first.get_by_role('button', name='选定').click()
            prompt = page.locator('.el-message-box:visible')
            expect(prompt).to_contain_text('保留具体任务内容')
            if choice == '保留现有内容':
                prompt.screenshot(path=str(OUT / 'report-development-keep-content.png'), animations='disabled')
            prompt.get_by_role('button', name=choice, exact=True).click()
            expect(prompt).not_to_be_visible()
            text = page.get_by_role('textbox', name='第1行具体任务', exact=True)
            expect(text).to_have_value(expected)
            page.get_by_role('button', name='移除类型：开发工作').click()
            expect(page.get_by_text('已移除任务类型，已填写的具体任务等内容已保留')).to_be_visible()
            expect(text).to_have_value(expected)
            if choice == '保留现有内容':
                page.screenshot(path=str(OUT / 'report-type-keep-content.png'),
                                clip={'x': 0, 'y': 0, 'width': 1960, 'height': 380}, animations='disabled')
        page.set_viewport_size({'width': 1360, 'height': 1000})
        page.goto(BASE + '/transcription-help')
        page.locator('#compareToggle').click()
        expect(page.locator('#compareRows button')).to_have_count(2)
        page.locator('#compareSource').select_option('public')
        page.locator('#compareFocus').check()
        expect(page.locator('#compareRows button')).to_have_count(1)
        end = page.locator('#comparisonPanel').bounding_box()
        page.screenshot(path=str(OUT / 'annotation-transcription-comparison.png'), animations='disabled',
                        clip={'x': 0, 'y': 0, 'width': 1360, 'height': end['y'] + end['height'] + 8})
        page.locator('#compareToggle').click()
        page.locator('#reportHeaderSearch').fill('西班牙 es_419')
        expect(page.locator('#chartSearch')).to_have_value('西班牙 es_419')
        page.locator('#mode').select_option('adj')
        page.locator('#metric').select_option('1')
        expect(page.locator('[data-chart-code]')).to_have_count(1)
        expect(page.locator('#bestChart')).to_contain_text('92.00%')
        page.locator('#basis').evaluate("el=>el.scrollIntoView({behavior:'instant'})")
        page.mouse.move(0, 0)
        top = page.locator('#basis').bounding_box()['y']
        end = page.locator('#bestChartSection').bounding_box()
        assert top >= 0 and end['y'] + end['height'] < 995
        page.screenshot(path=str(OUT / 'annotation-transcription-chart.png'), animations='disabled',
                        clip={'x': 0, 'y': top, 'width': 1360, 'height': end['y'] + end['height'] + 5 - top})
        assert not errors, errors
        browser.close()
    print('PASS: development task filters, content choices, transcription comparison and chart; demo only')


if __name__ == '__main__':
    verify()
