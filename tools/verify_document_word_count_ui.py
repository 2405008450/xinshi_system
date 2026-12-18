"""挂载实际字数矩阵组件，隔离所有 API，不写业务数据库。"""
import json,re,tempfile,os
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/components/common/AppForm.vue',timeout=30).read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html="""<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,reactive} from VUE;import Matrix from '/src/components/common/WordCountMatrixPopover.vue';
const s=window.testState=reactive({matrix:{company:{words:200,documents:0},customer:{words:120}}});createApp({render:()=>h(Matrix,{local:true,pendingDraft:null,modelValue:s.matrix,'onUpdate:modelValue':v=>s.matrix=v})}).mount('#app');</script>""".replace('from VUE','from '+json.dumps(vue))
requests=[]
scenario='single'
saved_matrix = {'company':{'words':8, 'documents':1}, 'source_path':r'\\demo.invalid\共享目录\旧稿.docx',
                'can_sync_source_path':True}
patches = []


def batch(statuses, status='completed'):
    rows = [{'name': f'文件{i}.txt', 'status': item, 'documents': 1 if item == 'counted' else None}
            for i, item in enumerate(statuses)]
    good = statuses.count('counted')
    return {'status': status, 'files': rows, 'total': len(rows), 'completed': len(rows),
            'counted_files': good, 'failed_files': len(rows)-good, 'documents': good}


def api(route):
    path=urlparse(route.request.url).path;requests.append((path,route.request.method))
    if path=='/api/word-count-matrices/suborder/demo':
        if route.request.method == 'PATCH':
            payload=route.request.post_data_json
            patches.append(payload)
            if 'source_path' in payload:
                saved_matrix['source_path']=payload['source_path']
            for cell in payload['changes']:
                saved_matrix[cell['dimension']][cell['metric_type']]=cell['value']
        data=saved_matrix
    elif path=='/api/document-word-count/discover':data={'files':[{'relative_path':'样本.docx','size':100}]}
    elif path in ['/api/document-word-count/upload','/api/document-word-count/paths']:data={'job_id':'test-job'}
    elif path=='/api/document-word-count/jobs/test-job/cancel':
        data=batch(['counted','cancelled'], 'cancelled')
    elif path=='/api/document-word-count/jobs/test-job':
        if scenario in ('saved', 'changed'):
            data=batch(['counted'])
            data['files'][0].update(name='样本.docx', words=8 if scenario=='saved' else 12)
        elif scenario=='single':
            data=batch(['counted'])
            data['files'][0].update(words=8,characters_no_spaces=20,cjk_chars_korean_words=6,foreign_words=2)
        elif scenario=='multiple':
            data=batch(['counted','counted'])
        elif scenario=='partial':
            data=batch(['counted','failed'])
        else:
            data=batch(['counted'],'running')
            data['total']=2
    elif path=='/api/editor-drafts':data={'payload':None,'revision':0}
    else:data=[]
    if os.getenv('WORDCOUNT_TEST_OCR') and path=='/api/document-word-count/jobs/test-job' and scenario=='single':
        data['files'][0].update(ocr_used=True,review_required=True,ocr_engine='RapidOCR/ONNX',ocr_text='OCR sample text')
    route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge');context=browser.new_context(viewport={'width':1500,'height':1150},service_workers='block')
    context.add_init_script("localStorage.setItem('user_id','word-count-qa');localStorage.setItem('token','qa')")
    context.route(re.compile(r'^(?!http://localhost:3000/(?:src/|node_modules/|@|assets/))'),
                  lambda route: api(route) if route.request.url.startswith(BASE+'/api/') else route.abort())
    context.route(BASE+'/document-count-test',lambda route:route.fulfill(content_type='text/html',body=html))
    page=context.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto(BASE+'/document-count-test');page.get_by_role('button',name='工作量统计',exact=True).click()
    page.get_by_text('选择文件／UNC 共享路径自动统计',exact=True).click()
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'sample.txt';path.write_text('sample',encoding='utf-8')
        page.get_by_label('选择待统计文件').set_input_files(str(path))
        page.get_by_role('button',name='开始统计',exact=True).click()
        expect(page.get_by_text('成功 1 份',exact=False)).to_be_visible()
        if os.getenv('WORDCOUNT_TEST_OCR'):
            page.locator('.document-counter .el-table__expand-icon').first.click()
            expect(page.get_by_role('textbox',name='OCR识别文本')).to_have_value('OCR sample text')
            expect(page.get_by_role('button',name='回填统计结果',exact=True)).to_be_disabled()
            page.get_by_text('已核对 OCR 识别文本，允许回填统计结果',exact=True).click()
        page.get_by_role('button',name='回填统计结果',exact=True).click()
        expect(page.get_by_role('spinbutton',name='预统计-字数',exact=True)).to_have_value('8')
        copies=page.get_by_role('spinbutton',name='预统计-份数',exact=True)
        expect(copies).to_have_value('1')
        for label,field,expected in [('字符数（不计空格）','characters_no_spaces','20'),('中文字符和朝鲜语单词','cjk_chars_korean_words','6'),('外文字数','foreign_words','2')]:
            page.get_by_role('combobox',name='统计结果回填口径').select_option(field)
            page.get_by_role('button',name='回填统计结果',exact=True).click()
            expect(page.get_by_role('spinbutton',name='预统计-'+label,exact=True)).to_have_value(expected)
            expect(page.get_by_role('spinbutton',name='预统计-字数',exact=True)).to_have_value('8')

    # B 模式下无可用页数时也可以主动选择份数。只有明确确认后才允许替换已有数量。
    counter=page.locator('.document-counter')
    metric=counter.get_by_label('统计结果回填口径')
    apply=counter.get_by_role('button',name='回填统计结果',exact=True)
    start=counter.get_by_role('button',name='开始统计',exact=True)
    documents=counter.locator('.counter-metric').filter(has_text='份数').locator('strong')
    counter.locator('label.el-radio').filter(has_text='B：').click()
    counter.get_by_label('选择待统计文件').set_input_files([
        {'name':f'文件{i}.txt','mimeType':'text/plain','buffer':b'sample'} for i in range(2)])
    scenario='multiple'
    start.click()
    expect(documents).to_have_text('2')
    expect(apply).to_be_disabled()
    metric.select_option('documents')
    apply.click()
    expect(copies).to_have_value('1')
    counter.get_by_role('button',name='取消替换',exact=True).click()
    expect(copies).to_have_value('1')
    apply.click()
    counter.get_by_role('button',name='确认替换统计',exact=True).click()
    expect(copies).to_have_value('2')

    scenario='partial'
    start.click()
    expect(documents).to_have_text('1')
    expect(counter.locator('.el-table__body tr td:nth-child(2) .cell')).to_have_text(['1','—'])
    expect(apply).to_be_disabled()
    scenario='cancelling'
    start.click()
    expect(counter.locator('.el-progress')).to_be_visible()
    counter.get_by_role('button',name='取消统计',exact=True).click()
    expect(counter).to_contain_text('已取消本次工作量统计')
    expect(apply).not_to_be_visible()
    expect(counter.locator('.el-table__body tr td:nth-child(2) .cell')).to_have_text(['1','—'])
    expect(copies).to_have_value('2')

    scenario='single'
    counter.locator('label.el-radio').filter(has_text='A：').click()
    page.get_by_text('UNC 共享路径',exact=True).click()
    page.get_by_role('textbox',name='统计共享路径').fill(r'\\demo.invalid\共享目录')
    page.get_by_role('button',name='读取文件列表',exact=True).click()
    page.locator('.document-counter .el-table__body .el-checkbox').first.click()
    page.get_by_role('button',name='开始统计',exact=True).click()
    expect(page.get_by_text('成功 1 份',exact=False)).to_be_visible()
    if os.getenv('WORDCOUNT_TEST_OCR'):
        page.get_by_text('已核对 OCR 识别文本，允许回填统计结果',exact=True).click()
    page.get_by_role('combobox',name='统计结果回填口径').select_option('words')
    page.locator('.counter-apply .el-select').first.click()
    page.get_by_role('option',name='我司统计',exact=True).click()
    page.get_by_role('button',name='回填统计结果',exact=True).click()
    page.get_by_role('button',name='确认替换统计',exact=True).click()
    expect(page.get_by_role('spinbutton',name='我司统计-字数',exact=True)).to_have_value('8')
    expect(page.get_by_role('spinbutton',name='我司统计-份数',exact=True)).to_have_value('0')
    output=Path('tmp/document-word-count');output.mkdir(exist_ok=True,parents=True)
    page.locator('.file-counter-collapse .el-collapse-item__header').click()
    expect(counter).not_to_be_visible()
    expect(page.locator('.el-message:visible')).to_have_count(0, timeout=8000)
    page.screenshot(path=str(output/'ui.png'),full_page=True)
    page.locator('.word-count-matrix__footer').get_by_role('button',name='保存',exact=True).click()
    expect(page.locator('.word-count-matrix')).not_to_be_visible()
    assert page.evaluate('window.testState.matrix.preliminary.words')==8
    assert page.evaluate('window.testState.matrix.preliminary.characters_no_spaces')==20
    assert page.evaluate('window.testState.matrix.preliminary.cjk_chars_korean_words')==6
    assert page.evaluate('window.testState.matrix.preliminary.foreign_words')==2
    assert page.evaluate('window.testState.matrix.company.words')==8
    assert page.evaluate('window.testState.matrix.preliminary.documents')==2
    assert page.evaluate('window.testState.matrix.company.documents')==0
    assert page.evaluate('window.testState.matrix.customer.words')==120
    assert not errors,errors
    assert all(method!='PATCH' for _,method in requests)
    # 已登记的子订单应带出原文路径。更换同字数文件也要保存，取消或仅回填不得改路径。
    scenario='saved'
    remote=html.replace('local:true,pendingDraft:null', "entityType:'suborder',entityId:'demo',pendingDraft:null")
    context.route(BASE+'/saved-count-test',lambda route:route.fulfill(content_type='text/html',body=remote))
    page.goto(BASE+'/saved-count-test')
    old = saved_matrix['source_path']
    new = r'\\demo.invalid\改稿\样本.docx'
    def open_counter(expected, selected):
        page.get_by_role('button',name='工作量统计',exact=True).click()
        page.get_by_text('选择文件／UNC 共享路径自动统计',exact=True).click()
        path_input=page.get_by_role('textbox',name='统计共享路径')
        expect(path_input).to_have_value(expected)
        path_input.fill(selected)
        page.get_by_role('button',name='开始统计',exact=True).click()
        page.get_by_role('button',name='确认覆盖我司工作量',exact=True).click()
    def save_counter():
        page.locator('.word-count-matrix__footer').get_by_role('button',name='保存',exact=True).click()
        expect(page.locator('.word-count-matrix')).not_to_be_visible()
    open_counter(old, new)
    page.get_by_role('button',name='取消',exact=True).click()
    assert not patches
    page.get_by_role('button',name='确认覆盖我司工作量',exact=True).click()
    page.get_by_role('button',name='同步路径并回填',exact=True).click()
    expect(page.locator('.counter-path')).to_contain_text(new)
    save_counter()
    assert patches == [{'changes':[], 'source_path':new, 'expected_path':old}], patches
    scenario='changed'
    open_counter(new, old)
    page.get_by_role('button',name='仅回填统计',exact=True).click()
    expect(page.get_by_role('spinbutton',name='我司统计-字数',exact=True)).to_have_value('12')
    save_counter()
    assert len(patches)==2 and 'source_path' not in patches[-1] and patches[-1]['expected_path']==new
    assert saved_matrix['source_path']==new and saved_matrix['company']['words']==12
    assert not errors,errors
    (output/'ui.json').write_text(json.dumps({'passed':True,'requests':requests,'errors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
    browser.close()
print('PASS: upload, UNC selection, single/multiple/failed/cancelled document counts, safe replacement and matrix save; APIs mocked')
