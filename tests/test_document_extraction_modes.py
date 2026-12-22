"""页数模式不读取正文、不调用OCR；所有文件均为隔离样本。"""
from types import SimpleNamespace
import time
from zipfile import ZipFile

import pytest
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
import document_word_count_worker as worker


def test_failed_ocr_preserves_verified_counts_and_reason(tmp_path):
    import pymupdf
    import document_word_count_jobs as jobs
    scan, blank, broken = [tmp_path / name for name in ('scan.pdf', 'blank.pdf', 'broken.pdf')]
    with pymupdf.open() as doc:
        doc.new_page()
        doc.save(blank)
        image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 10, 10), False)
        image.clear_with(100)
        doc[0].insert_image(doc[0].rect, pixmap=image)
        for _ in range(30):
            doc.new_page()
        doc.save(scan)
    broken.write_bytes(b'not a pdf')
    identity = jobs.submit('partial-qa', [(p.name, p) for p in (scan, blank, broken)])
    for _ in range(200):
        result = jobs.status('partial-qa', identity)
        if result['status'] == 'completed':
            break
        time.sleep(.1)
    assert result['status'] == 'completed'
    files = {f['name']: f for f in result['files']}
    assert '30' in files[scan.name]['message']
    for path, pages in [(scan, 31), (blank, 1)]:
        row = files[path.name]
        assert row['metadata_only'] and row['words'] is None
        assert row['documents'] == 1 and row['pages'] == pages
    assert files[broken.name]['documents'] is None
    assert result['documents'] == 2 and result['counted_files'] == 0


def test_pages_only_pdf_never_runs_text_or_ocr(tmp_path, monkeypatch):
    from pypdf import PdfWriter
    path=tmp_path/'scan.pdf'
    doc=PdfWriter();doc.add_blank_page(300,300);doc.add_blank_page(300,300)
    with path.open('wb') as output:doc.write(output)
    def forbidden(*args,**kwargs): raise AssertionError('页数模式不能提取文字或OCR')
    monkeypatch.setattr(worker,'count_ocr_file',forbidden)
    monkeypatch.setattr(worker,'_count_pdf_file',forbidden)
    result=worker.count_file(path,extraction_mode='pages_only')
    assert result['pages']==2 and result['words'] is None and not result['ocr_used']
    assert result['documents']==1
    assert 'page_counts' not in result


def test_excel_pages_mean_visible_worksheets_and_skip_cell_extraction(tmp_path,monkeypatch):
    book=Workbook();book.active['A1']='不能读取正文';book.create_sheet('第二页');book.create_sheet('隐藏').sheet_state='hidden'
    path=tmp_path/'book.xlsx';book.save(path)
    monkeypatch.setattr(worker,'_extract_xlsx_content',lambda *a,**k:pytest.fail('不能读取单元格正文'))
    result=worker.count_file(path,extraction_mode='pages_only')
    assert result['pages']==2 and result['page_unit']=='worksheets'
    assert result['documents']==1
    assert '非打印页数' in result['page_note']


def test_docx_metadata_is_used_and_unknown_is_not_zero(tmp_path):
    path=tmp_path/'doc.docx';doc=Document();doc.add_paragraph('hello');doc.save(path)
    with ZipFile(path) as package: entries={name:package.read(name) for name in package.namelist()}
    import re
    entries['docProps/app.xml']=re.sub(rb'<Pages>.*?</Pages>',b'<Pages>7</Pages>',entries['docProps/app.xml'])
    with ZipFile(path,'w') as package:
        for name,data in entries.items():package.writestr(name,data)
    assert worker.count_file(path,extraction_mode='pages_only')['pages']==7
    text=tmp_path/'no-fixed-pages.txt';text.write_text('hello',encoding='utf-8')
    result=worker.count_file(text,extraction_mode='pages_only')
    assert result['pages'] is None and result['words'] is None
    assert result['documents']==1


@pytest.mark.parametrize('extension',['.wps','.et','.dps','.ppt'])
def test_wps_compatible_packages_count_without_conversion(extension,tmp_path,monkeypatch):
    target=tmp_path/('file'+extension)
    if extension=='.wps':
        doc=Document();doc.add_paragraph('hello world');doc.save(target)
    elif extension=='.et':
        book=Workbook();book.active['A1']='hello world';book.save(target)
    else:
        slides=Presentation();slide=slides.slides.add_slide(slides.slide_layouts[6]);slide.shapes.add_textbox(0,0,100,100).text='hello world';slides.save(target)
    monkeypatch.setattr(worker,'find_libreoffice',lambda:None)
    monkeypatch.setattr(worker,'convert_with_wps',lambda *a:pytest.fail('兼容包不应转换'))
    original=target.read_bytes()
    result=worker.count_file(target)
    assert result['words']==2 and result['documents']==1
    if extension in {'.dps', '.ppt'}:
        assert result['page_counts'][0]['words'] == 2
    else:
        assert 'page_counts' not in result
    assert target.read_bytes()==original
    metadata=worker.count_file(target,extraction_mode='pages_only')
    assert metadata['documents']==1 and metadata['words'] is None
    assert 'page_counts' not in metadata
    if extension!='.wps': assert metadata['pages']==1


@pytest.mark.parametrize('extension,standard',[('.wps','.docx'),('.et','.xlsx'),('.dps','.pptx'),('.ppt','.pptx')])
def test_native_wps_uses_converter_and_preserves_source(extension,standard,tmp_path,monkeypatch):
    source=tmp_path/('native'+extension);source.write_bytes(b'native-format-placeholder')
    def convert(path,target):
        assert path==source and target.suffix==standard
        if standard=='.docx':
            doc=Document();doc.add_paragraph('hello world');doc.save(target)
        elif standard=='.xlsx':
            book=Workbook();book.active['A1']='hello world';book.save(target)
        else:
            slides=Presentation();slide=slides.slides.add_slide(slides.slide_layouts[6]);slide.shapes.add_textbox(0,0,100,100).text='hello world';slides.save(target)
        return True
    monkeypatch.setattr(worker,'find_libreoffice',lambda:None)
    monkeypatch.setattr(worker,'convert_with_wps',convert)
    result=worker.count_file(source)
    assert result['words']==2 and result['documents']==1
    if standard == '.pptx':
        assert result['page_counts'][0]['foreign_words'] == 2
    assert source.read_bytes()==b'native-format-placeholder'


def test_full_and_page_only_cache_keys_are_different(tmp_path):
    import document_word_count_jobs as jobs
    path=tmp_path/'sample.txt';path.write_text('hello',encoding='utf-8')
    assert jobs._cache_key(path,False,False,'full')!=jobs._cache_key(path,False,False,'pages_only')


def test_upload_mode_is_validated_and_page_only_returns_no_words(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.document_word_counts import router
    from routers.auth import get_current_user
    book=Workbook();book.create_sheet('第二张');path=tmp_path/'test.xlsx';book.save(path)
    app=FastAPI();app.include_router(router)
    for dep in router.dependencies:app.dependency_overrides[dep.dependency]=lambda:None
    app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id='pages-only-qa')
    with TestClient(app) as client:
        data=client.post('/document-word-count/upload',data={'extraction_mode':'pages_only'},files={'files':('test.xlsx',path.read_bytes())})
        assert data.status_code==200,data.text
        for _ in range(100):
            result=client.get('/document-word-count/jobs/'+data.json()['job_id']).json()
            if result['status'] in ('completed','failed'):break
            time.sleep(.1)
        assert result['files'][0]['pages']==2 and result['files'][0]['words'] is None
        assert result['documents']==result['files'][0]['documents']==1
        assert client.post('/document-word-count/upload',data={'extraction_mode':'bad'},files={'files':('a.txt',b'hello')}).status_code==422


def test_shared_file_cache_does_not_cross_extraction_modes(tmp_path):
    import document_word_count_jobs as jobs
    book=Workbook();book.active['A1']='hello world';path=tmp_path/'same.xlsx';book.save(path)
    for mode in ('full','pages_only','full'):
        identity=jobs.submit('mode-cache-qa',[(path.name,path)],extraction_mode=mode)
        for _ in range(100):
            result=jobs.status('mode-cache-qa',identity)
            if result['status']=='completed':break
            time.sleep(.05)
        file=result['files'][0]
        assert file['pages']==1
        assert file['documents']==result['documents']==1
        assert file.get('words')==(None if mode=='pages_only' else 2)


def test_wps_cancellation_allows_com_cleanup_instead_of_killing_shared_instance(tmp_path,monkeypatch):
    import threading
    import document_word_count_jobs as jobs
    captured=[]
    monkeypatch.setattr(jobs,'find_libreoffice',lambda:None)
    def execute(payload,**options):
        captured.append(options)
        return {'status':'counted','pages':1,'words':None}
    monkeypatch.setattr(jobs._doc_pool,'execute',execute)
    path=tmp_path/'native.et'
    cancel=threading.Event()
    jobs._count_single_file(0,path.name,path,path,False,False,False,cancel,lambda _:None,lambda _:None,'pages_only')
    assert captured[0]['cancel_event'] is None and captured[0]['on_worker_start'] is None
