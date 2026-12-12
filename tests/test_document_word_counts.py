import io
import time
from types import SimpleNamespace
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from docx import Document
from openpyxl import Workbook
import pytest
import document_word_count_jobs as jobs
from document_word_count_worker import count_file
from routers.document_word_counts import router
from routers.auth import get_current_user


def test_docx_core_matches_validated_rules(tmp_path):
    doc=Document();doc.add_paragraph('中文，标点。');doc.add_paragraph('Visit https://example.com/a?x=1&y=2')
    path=tmp_path/'sample.docx';doc.save(path)
    result=count_file(path)
    assert result['words']==8


def test_excel_hidden_scope(tmp_path):
    book=Workbook();sheet=book.active
    sheet['A1']='正文';sheet['B1']='隐藏列';sheet['C1']='同组隐藏列'
    sheet.column_dimensions.group('B','C',hidden=True)
    path=tmp_path/'sample.xlsx';book.save(path)
    assert count_file(path)['words']==2
    result=count_file(path,True)
    assert result['words']==10 and result['hidden_words']==8


def test_image_only_docx_is_not_zero_word_pass(tmp_path):
    doc=Document();path=tmp_path/'empty.docx';doc.save(path)
    assert count_file(path)['status']=='needs_ocr'


def test_shared_path_security():
    with pytest.raises(ValueError):jobs.managed_root('C:/Windows')
    with pytest.raises(ValueError):jobs.managed_root('\\\\unknown\\share\\..\\secret')


def test_selection_traversal_rejected(tmp_path,monkeypatch):
    monkeypatch.setattr(jobs,'managed_root',lambda _:tmp_path)
    with pytest.raises(ValueError):jobs.selected_paths('share',['../secret.txt'])


def test_async_upload_and_owner_isolation(tmp_path):
    app=FastAPI();app.include_router(router)
    for dependency in router.dependencies:app.dependency_overrides[dependency.dependency]=lambda:None
    app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id='user-a')
    # 只挂载无数据库的统计路由，不导入主应用、不调用业务写入。
    with TestClient(app) as client:
        response=client.post('/document-word-count/upload',files=[('files',('test.txt','Привет мир'.encode()))])
        assert response.status_code==200,response.text
        identity=response.json()['job_id']
        for _ in range(100):
            result=client.get('/document-word-count/jobs/'+identity).json()
            if result['status']=='completed':break
            time.sleep(.1)
        assert result['words']==2 and result['counted_files']==1
        assert result['files'][0]['file_index'] == 0
        app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id='user-b')
        assert client.get('/document-word-count/jobs/'+identity).status_code==404
        assert client.post('/document-word-count/upload',files=[('files',('danger.exe',b'x'))]).status_code==400


def test_single_source_never_descends_or_chooses_between_files(tmp_path, monkeypatch):
    file = tmp_path / 'source.txt'
    file.write_text('hello', encoding='utf-8')
    (tmp_path / 'desktop.ini').touch()
    monkeypatch.setattr(jobs, 'managed_root', lambda value: tmp_path / value)
    assert jobs.single_source_file('.') == file
    assert jobs.single_source_file('source.txt') == file

    other = tmp_path / 'other.png'
    other.touch()
    with pytest.raises(ValueError, match='新增母子订单'):
        jobs.single_source_file('.')
    other.unlink()
    (tmp_path / 'empty').mkdir()
    with pytest.raises(ValueError, match='新增母子订单'):
        jobs.single_source_file('.')


@pytest.fixture
def count_client(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, 'managed_root', lambda value: tmp_path / value)
    app = FastAPI()
    app.include_router(router)
    endpoint = next(route for route in router.routes if route.path.endswith('/single-path'))
    for dependency in endpoint.dependant.dependencies:
        app.dependency_overrides[dependency.call] = lambda: SimpleNamespace(id='qa')

    with TestClient(app) as client:
        yield client


def completed_count(client, response):
    assert response.status_code == 200, response.text
    identity = response.json()['job_id']
    for _ in range(100):
        result = client.get('/document-word-count/jobs/' + identity).json()
        if result['status'] in ('completed', 'failed'):
            break
        time.sleep(.1)
    assert result['status'] == 'completed', result
    assert result['files'] and all(row['status'] == 'counted' for row in result['files'])
    return result


def single_source_result(client, payload, expected_name):
    response = client.post('/document-word-count/single-path', json=payload)
    result = completed_count(client, response)
    assert response.json()['name'] == expected_name
    return result['files'][0]


def test_single_source_endpoint_counts_text_and_preserves_an_unsupported_filename(tmp_path, count_client):
    (tmp_path / 'archive.zip').touch()
    (tmp_path / 'source.txt').write_text('项目 hello world', encoding='utf-8')
    response = count_client.post('/document-word-count/single-path', json={'path':'archive.zip'})
    assert response.status_code == 200
    assert response.json() == {'name':'archive.zip', 'message':'该格式暂不支持自动统计'}

    row = single_source_result(count_client, {'path':'source.txt'}, 'source.txt')
    assert [row[key] for key in ['words', 'characters_no_spaces', 'cjk_chars_korean_words']] == [4, 12, 2]


def test_single_source_folder_modes_and_multiple_files(tmp_path, count_client):
    book = Workbook()
    book.active['A1'] = 'hello world'
    book.create_sheet('第二张')
    book.create_sheet('隐藏').sheet_state = 'hidden'
    book.save(tmp_path / 'sample.xlsx')
    endpoint = '/document-word-count/single-path'
    assert count_client.post(endpoint, json={'path': '.', 'extraction_mode': 'bad'}).status_code == 422

    full = single_source_result(count_client, {'path': '.', 'extraction_mode': 'full'}, 'sample.xlsx')
    assert full['pages'] == 2 and full['words'] == 2
    pages = single_source_result(count_client, {'path': '.', 'extraction_mode': 'pages_only'}, 'sample.xlsx')
    assert pages['pages'] == 2 and pages['page_unit'] == 'worksheets'
    assert pages['words'] is None and pages['ocr_used'] is False
    assert pages.get('characters_no_spaces') is None

    (tmp_path / 'second.txt').touch()
    response = count_client.post(endpoint, json={'path': '.', 'extraction_mode': 'pages_only'})
    assert response.status_code == 400 and '新增母子订单' in response.json()['detail']


@pytest.mark.parametrize('route', ['single-path', 'paths', 'upload'])
def test_count_options_across_sources(tmp_path, count_client, route):
    book = Workbook()
    sheet = book.active
    sheet['A1'], sheet['B1'], sheet['A2'] = 'visible', 'column', 'row'
    sheet.column_dimensions['B'].hidden = True
    sheet.row_dimensions[2].hidden = True
    hidden = book.create_sheet('隐藏')
    hidden.sheet_state = 'hidden'
    hidden['A1'] = 'sheet'
    book.save(tmp_path / 'sheet.xlsx')
    doc = Document()
    doc.add_paragraph('body')
    doc.sections[0].header.paragraphs[0].text = 'header'
    doc.sections[0].footer.paragraphs[0].text = 'footer'
    doc.save(tmp_path / 'doc.docx')

    def count(name, **options):
        url = '/document-word-count/' + route
        if route == 'upload':
            files = {'files': (name, (tmp_path / name).read_bytes())}
            response = count_client.post(url, files=files, data=options)
        elif route == 'paths':
            response = count_client.post(url, json={'path': '.', 'relative_paths': [name], **options})
        else:
            response = count_client.post(url, json={'path': name, **options})
        return completed_count(count_client, response)

    assert count('sheet.xlsx', include_extra=True)['words'] == 1
    assert count('doc.docx', include_hidden=True)['words'] == 1
    sheet_result = count('sheet.xlsx', include_hidden=True)['files'][0]
    assert sheet_result['words'] == 4 and sheet_result['pages'] == 1
    assert count('doc.docx', include_extra=True)['words'] == 3
    pages = count('sheet.xlsx', extraction_mode='pages_only', include_extra=True, include_hidden=True)
    assert not pages['include_hidden'] and not pages['include_extra']
    assert pages['files'][0]['pages'] == 1 and pages['words'] is None


def test_statistics_routes_require_authentication():
    app=FastAPI();app.include_router(router)
    with TestClient(app) as client:
        assert client.get('/document-word-count/jobs/unknown').status_code in {401,403}


def test_all_four_metrics_have_distinct_values(tmp_path):
    text='中文，한국어 hello Привет 123'
    path=tmp_path/'mixed.txt';path.write_text(text,encoding='utf-8')
    result=count_file(path)
    assert result['words']==9
    assert result['characters_no_spaces']==len('中文，한국어helloПривет123')
    assert result['cjk_chars_korean_words']==6
    assert result['foreign_words']==2
    assert result['characters_with_spaces']==len(text)


def test_extra_scope_applies_to_every_metric(tmp_path):
    doc=Document();doc.add_paragraph('正文');doc.sections[0].header.paragraphs[0].text='extra'
    path=tmp_path/'header.docx';doc.save(path)
    main=count_file(path);combined=count_file(path,include_extra=True)
    assert main['words']==2 and combined['words']==3
    assert main['foreign_words']==0 and combined['foreign_words']==1
    assert main['cjk_chars_korean_words']==combined['cjk_chars_korean_words']==2
    assert combined['characters_no_spaces']-main['characters_no_spaces']==5


def test_task_sums_metrics_without_using_words_for_other_fields(monkeypatch):
    records=[dict(status='counted',words=4,characters_no_spaces=20,cjk_chars_korean_words=2,foreign_words=1,characters_with_spaces=24),
             dict(status='counted',words=7,characters_no_spaces=30,cjk_chars_korean_words=5,foreign_words=2,characters_with_spaces=35)]
    monkeypatch.setitem(jobs._jobs,'four-metrics',dict(owner='qa',status='completed',files=records,touched=0))
    result=jobs.status('qa','four-metrics')
    assert [result[key] for key in ['words','characters_no_spaces','cjk_chars_korean_words','foreign_words']]==[11,50,7,3]
    records[0].pop('foreign_words')
    assert jobs.status('qa','four-metrics')['foreign_words'] is None


def test_image_worker_outputs_clean_json(tmp_path):
    import subprocess,sys,json
    from PIL import Image,ImageDraw,ImageFont
    image=Image.new('RGB',(900,150),'white')
    ImageDraw.Draw(image).text((20,30),'Word count test 123',font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',48),fill='black')
    path=tmp_path/'scan.png';image.save(path)
    process=subprocess.run([sys.executable,str(Path(__file__).parents[1]/'document_word_count_worker.py'),str(path),'0','0'],capture_output=True,timeout=120,env={**__import__('os').environ,'PYTHONIOENCODING':'utf-8'})
    result=json.loads(process.stdout.decode('utf-8'))
    assert result['status']=='counted',result
    assert result['ocr_used'] and result['review_required']
    assert 'Word' in result['ocr_text'] and '123' in result['ocr_text']
    from document_word_count_worker import text_statistics
    expected=text_statistics(result['ocr_text'])
    assert all(result[key]==value for key,value in expected.items())


def test_pdf_combines_native_and_scanned_pages_without_duplication(tmp_path,monkeypatch):
    import pymupdf
    from PIL import Image
    import document_local_ocr
    image=tmp_path/'scan.png';Image.new('RGB',(200,100),'white').save(image)
    path=tmp_path/'mixed.pdf';document=pymupdf.open();document.new_page().insert_text((50,50),'Native page text')
    page=document.new_page();page.insert_image(page.rect,filename=str(image));document.save(path);document.close()
    monkeypatch.setattr(document_local_ocr,'recognize_image',lambda _:('中文 OCR text',[.99]))
    result=count_file(path)
    assert result['words']==7 and result['ocr_pages']==[2]
    assert result['ocr_text'].count('Native page text')==1


def test_unc_discovery_and_selected_paths_include_images(tmp_path,monkeypatch):
    from PIL import Image
    Image.new('RGB',(100,50),'white').save(tmp_path/'scan.jpg')
    monkeypatch.setattr(jobs,'managed_root',lambda _:tmp_path)
    assert jobs.discover('share')[0]['relative_path']=='scan.jpg'
    assert jobs.selected_paths('share',['scan.jpg'])[0][1]==tmp_path/'scan.jpg'


def test_image_upload_reaches_ocr_and_returns_all_metrics():
    from PIL import Image,ImageDraw,ImageFont
    image=Image.new('RGB',(900,150),'white')
    ImageDraw.Draw(image).text((20,30),'Word count test 123',font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',48),fill='black')
    payload=io.BytesIO();image.save(payload,format='PNG')
    app=FastAPI();app.include_router(router)
    for dependency in router.dependencies:app.dependency_overrides[dependency.dependency]=lambda:None
    app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id='image-user')
    with TestClient(app) as client:
        response=client.post('/document-word-count/upload',files=[('files',('scan.png',payload.getvalue(),'image/png'))])
        assert response.status_code==200,response.text
        identity=response.json()['job_id']
        for _ in range(150):
            result=client.get('/document-word-count/jobs/'+identity).json()
            if result['status']=='completed':break
            time.sleep(.1)
        assert result['counted_files']==1 and result['failed_files']==0,result
        row=result['files'][0]
        assert row['ocr_used'] and row['ocr_text'] and row['review_required']
        for key in ['words','characters_no_spaces','cjk_chars_korean_words','foreign_words']:
            assert result[key]==row[key]


def test_parallel_batch_preserves_order_and_sums_all_files(tmp_path):
    files = []
    for index in range(10):
        doc = Document()
        doc.add_paragraph(f'文档{index} hello world ' * (index + 1))
        path = tmp_path / f'doc_{index:02d}.docx'
        doc.save(path)
        files.append((path.name, path))
    identity = jobs.submit('batch-user', files)
    for _ in range(100):
        result = jobs.status('batch-user', identity)
        if result['status'] == 'completed':
            break
        time.sleep(0.05)
    assert result['status'] == 'completed'
    assert result['counted_files'] == 10 and result['failed_files'] == 0
    assert [row['file_index'] for row in result['files']] == list(range(10))
    assert [row['name'] for row in result['files']] == [f'doc_{i:02d}.docx' for i in range(10)]
    # 校验缓存命中与修改后缓存失效
    first_path = files[0][1]
    original_words = result['files'][0]['words']
    doc = Document()
    doc.add_paragraph('新增更多中文测试内容一二三四五六七八九十')
    doc.save(first_path)
    identity2 = jobs.submit('batch-user', [(first_path.name, first_path)])
    for _ in range(100):
        result2 = jobs.status('batch-user', identity2)
        if result2['status'] == 'completed':
            break
        time.sleep(0.05)
    assert result2['files'][0]['words'] != original_words


def test_persistent_worker_recovers_after_timeout(tmp_path):
    pool = jobs._PersistentWorkerPool(max_workers=1)
    try:
        sample = tmp_path / 'ok.txt'
        sample.write_text('恢复测试 hello world', encoding='utf-8')
        # 先触发一次极端短超时强杀，再验证池子能自动拉起新 worker 正常完成后续统计
        first = pool.execute(dict(path=str(sample), include_hidden=False, include_extra=False), timeout=0.0001)
        assert first['status'] == 'failed'
        second = pool.execute(dict(path=str(sample), include_hidden=False, include_extra=False), timeout=30)
        assert second['status'] == 'counted' and second['words'] == 6
    finally:
        pool.shutdown()


def test_defer_ocr_routes_scanned_pdf_to_ocr_pool(tmp_path):
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new('RGB', (900, 150), 'white')
    ImageDraw.Draw(image).text((20, 30), 'Scan PDF 456', font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 48), fill='black')
    img_path = tmp_path / 'page.png'
    image.save(img_path)
    pdf_path = tmp_path / 'scan_only.pdf'
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, filename=str(img_path))
    doc.save(pdf_path)
    doc.close()
    # 轻量文档池（allow_ocr=False）应返回 __defer_ocr__，再由任务调度自动转入 OCR 池完成
    deferred = jobs._doc_pool.execute(dict(path=str(pdf_path), include_hidden=False, include_extra=False, allow_ocr=False))
    assert deferred['status'] == jobs.DEFER_OCR_STATUS
    identity = jobs.submit('pdf-ocr-user', [(pdf_path.name, pdf_path)])
    for _ in range(150):
        result = jobs.status('pdf-ocr-user', identity)
        if result['status'] == 'completed':
            break
        time.sleep(0.1)
    assert result['counted_files'] == 1 and result['files'][0]['ocr_used']
    assert '456' in result['files'][0]['ocr_text']


def test_cancel_endpoint_stops_job_and_enforces_owner_isolation(tmp_path, monkeypatch):
    import threading
    started = threading.Event()
    killed = threading.Event()

    class SlowWorker:
        def kill(self):
            killed.set()

    def fake_execute(payload, timeout=300, cancel_event=None, on_worker_start=None, on_worker_end=None):
        worker = SlowWorker()
        if on_worker_start:
            on_worker_start(worker)
        started.set()
        try:
            killed.wait(5)
            return dict(status='cancelled', words=None, message='已取消统计')
        finally:
            if on_worker_end:
                on_worker_end(worker)

    monkeypatch.setattr(jobs._doc_pool, 'execute', fake_execute)
    app = FastAPI()
    app.include_router(router)
    for dependency in router.dependencies:
        app.dependency_overrides[dependency.dependency] = lambda: None
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id='cancel-owner')

    with TestClient(app) as client:
        response = client.post('/document-word-count/upload', files=[('files', ('slow.txt', b'hello world'))])
        assert response.status_code == 200
        identity = response.json()['job_id']
        assert started.wait(5)

        # 非任务发起人无权取消
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id='other-user')
        assert client.post(f'/document-word-count/jobs/{identity}/cancel').status_code == 404

        # 发起人取消后立即变为 cancelled 且强杀 worker
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id='cancel-owner')
        cancel_resp = client.post(f'/document-word-count/jobs/{identity}/cancel')
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()['status'] == 'cancelled'
        assert killed.is_set()
        assert client.get(f'/document-word-count/jobs/{identity}').json()['status'] == 'cancelled'
