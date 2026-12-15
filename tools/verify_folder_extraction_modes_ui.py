"""真实笔译新增表单，全部接口模拟；验证模式镜像、回填和表单草稿，不写业务数据。"""
import json,re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from playwright.sync_api import expect,sync_playwright

from verify_existing_project_batch_ui import count_request, expect_count_column, expect_count_options, set_count_options, verify_small_order

ROOT=Path(__file__).resolve().parents[1]
BASE='http://localhost:3000'
UNC_ROOT=r'\\batch-test.invalid\共享\客户资料'
source=(ROOT/'tools/verify_translation_submission_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled='):source.index('    with sync_playwright() as p:')]
namespace={'urlopen':urlopen,'re':re,'json':json,'BASE':BASE,'urlparse':urlparse}
exec('def prepare():\n'+setup+'\n    return locals()\n',namespace)
state=namespace['prepare']()
counts=[];errors=[];waiting_for_name=True;pages_available=True

def expect_pages_only(single):
    summary=single.locator('.single-source-counts')
    expect(summary).to_contain_text('份数 1')
    expect(summary).to_contain_text('页数／工作表数 3')
    expect(summary).not_to_contain_text('字数')

def mocks(route):
    request=route.request
    path=urlparse(request.url).path
    if not request.url.startswith(BASE+'/'):
        return route.abort()
    if not path.startswith('/api/'):
        if request.method=='GET' and path.startswith(('/src/','/node_modules/','/@','/assets/')):
            return route.continue_()
        return route.abort()
    if path.endswith('/business-numbers/reserve'):
        route.fulfill(json={'token':'00000000-0000-4000-8000-000000000099','number':'TP-261207-999'});return
    if '/editor-drafts' in path:
        route.fulfill(json={'payload':None,'revision':0});return
    if path.endswith('/sub-orders/shared-folder/tree'):
        route.fulfill(json={'storage_path':UNC_ROOT,'folder_entries':[{'relative_path':'客户资料','files':['sample.et']}]});return
    if path.endswith('/document-word-count/discover'):
        route.fulfill(json={'files':[{'relative_path':'sample.et','size':3}]});return
    if path.endswith(('/document-word-count/upload','/document-word-count/paths','/document-word-count/single-path')):
        counts.append(count_request(request))
        response={'job_id':str(len(counts))}
        if path.endswith('/single-path'):
            assert request.post_data_json['path']==r'\\demo\share\样稿'
            response['name']='sample.et'
        elif path.endswith('/paths'):
            assert request.post_data_json['path']==UNC_ROOT
        route.fulfill(json=response);return
    if '/document-word-count/jobs/' in path:
        if path.endswith('/cancel'):
            route.fulfill(json={'status':'cancelled'});return
        if waiting_for_name:
            route.fulfill(json={'status':'running','completed':0,'files':[]});return
        mode=counts[int(path.rsplit('/',1)[1])-1][1]
        route.fulfill(json={'status':'completed','completed':1,'total':1,'counted_files':1,'failed_files':0,
            'files':[{'file_index':0,'name':'sample.et','status':'counted',
            'embedded_images':{'items':[{'words':None,'status':'pending'}],'mode':'detect'} if mode=='full' else None,
            'pages':3 if pages_available else None,'words':12 if mode=='full' else None,'characters_no_spaces':15 if mode=='full' else None,
            'cjk_chars_korean_words':7 if mode=='full' else None,'foreign_words':5 if mode=='full' else None,
            'page_note':'Excel 返回可见工作表数量，非打印页数'}]});return
    state['api'](route)

with sync_playwright() as playwright:
    browser=playwright.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1500,'height':1000},service_workers='block');page.on('pageerror',lambda error:errors.append(str(error)))
    page.add_init_script("localStorage.setItem('user_id','extraction-qa');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"projects:read\",\"projects:write\",\"project_files:read\",\"project_files:write\"]')")
    page.route('**/*',mocks)
    page.route(BASE+'/five-level-test',lambda route:route.fulfill(content_type='text/html',body=state['html']))
    page.goto(BASE+'/five-level-test')
    page.get_by_role('button',name='新增项目',exact=True).click()
    editor=page.locator('.project-editor-dialog:visible')
    page.evaluate("""()=>{
      let c=document.querySelector('.project-editor-dialog').__vueParentComponent
      while(c&&!c.setupState?.form)c=c.parent
      window.projectForm=c.setupState.form
      Object.assign(window.projectForm,{clientId:'demo',clientShortName:'演示客户'})
      window.dirCalls=0; window.fileCalls=0; window.fileReads=0; window.multiple=false
      window.filePermission='granted'
      const source={name:'sample.et',kind:'file',queryPermission:async()=>window.filePermission,
        getFile:async()=>{window.fileReads++; return new File(['demo'],'sample.et')}}
      window.showDirectoryPicker=async()=>{
        window.dirCalls++
        return {name:'样稿',kind:'directory',queryPermission:async()=>'granted',
          async *values(){yield {kind:'file',name:'~$demo.docx'}; yield source; if(window.multiple)yield {kind:'file',name:'other.pdf'}}}
      }
      window.showOpenFilePicker=async()=>{window.fileCalls++;return [source]}
    }""")
    path_input=editor.locator('[data-field-key=originalStoragePath] input:visible')
    extract=editor.get_by_role('button',name='提取文件名与工作量',exact=True)
    single=editor.locator('.single-source-extraction')
    name_input=editor.locator('[data-field-key=sourceFileName] input:visible')
    expect(editor.get_by_role('radio',name='A：文件名、份数、页数和字数',exact=True)).to_be_checked()
    expect_count_options(editor,'full',(False,False))
    set_count_options(editor)
    path_input.fill(r'D:\演示\样稿')
    name_input.focus()
    path_input.focus()
    expect(editor.locator('[data-field-key=sourceFileName] .el-form-item__error')).to_be_visible()
    extract.click()
    expect(name_input).to_have_value('sample.et')
    expect(editor.locator('[data-field-key=sourceFileName].is-required')).to_be_visible()
    expect(editor.locator('[data-field-key=sourceFileName] .el-form-item__error')).to_have_count(0)
    expect(single.locator('.single-source-counts')).to_have_count(0)
    name_input.fill('已复核.et')
    waiting_for_name=False
    expect(single.locator('.single-source-counts')).to_contain_text('字数 12')
    expect(single.locator('.single-source-counts')).to_contain_text('外文字数 5')
    expect(single.locator('.image-report')).to_contain_text('内嵌图片 1 张')
    expect(editor.locator('[data-field-key=wordCountSummary] .image-report:visible')).to_contain_text('内嵌图片 1 张')
    expect(single.locator('.single-source-counts')).to_contain_text('份数 1')
    expect(name_input).to_have_value('已复核.et')
    expect(single.locator('.single-source-counts')).to_contain_text('页数／工作表数 3')
    expect(single.get_by_text('选择本地文件夹')).to_have_count(0)
    assert page.evaluate('projectForm.wordCountMatrix.company.pages')==3
    assert page.evaluate('projectForm.wordCountMatrix.company.documents')==1
    assert page.evaluate('projectForm.wordCountMatrix.company.foreign_words')==5
    page.evaluate('projectForm.wordCountMatrix.company.characters_no_spaces=123')
    editor.locator('label.el-radio').filter(has_text='B：文件名、份数和页数，不提取字数').click()
    expect_count_options(editor,'pages_only')
    extract.click()
    expect_pages_only(single)
    assert page.evaluate('[dirCalls,fileCalls,fileReads]')==[1,0,2]
    expect(editor.locator('[data-field-key=sourceFileName].is-required')).to_be_visible()
    matrix=page.evaluate('projectForm.wordCountMatrix.company')
    assert matrix.get('foreign_words') is None,matrix
    assert matrix['words'] is None and matrix['characters_no_spaces']==123 and matrix['pages']==3 and matrix['documents']==1
    page.evaluate('window.multiple=true')
    extract.click()
    expect(single).to_contain_text('「新增母子订单」')
    assert page.evaluate('[dirCalls,fileReads]')==[1,2]
    local_pages=('local','pages_only',False,False)
    unc_pages=('unc','pages_only',False,False)
    assert counts==[('local','full',True,True),local_pages],counts
    path_input.fill(r'D:\演示\sample.et')
    extract.click()
    expect_pages_only(single)
    assert page.evaluate('fileCalls')==1
    page.evaluate("window.filePermission='denied'")
    extract.click()
    expect_pages_only(single)
    assert page.evaluate('fileCalls')==2
    path_input.fill(r'D:\演示\不同文件.pdf')
    extract.click()
    expect(single).to_contain_text('与原文路径不一致')
    page.evaluate("()=>{window.showOpenFilePicker=async()=>{throw new DOMException('cancel','AbortError')}}")
    extract.click()
    expect(extract).to_be_enabled()
    assert page.evaluate('projectForm.sourceFileName')=='sample.et'
    path_input.fill(r'\\demo\share\样稿')
    extract.click()
    expect_pages_only(single)
    assert page.evaluate('[dirCalls,fileCalls,fileReads]')==[1,3,4]
    assert counts==[('local','full',True,True),local_pages,local_pages,local_pages,unc_pages],counts
    editor.locator('label.el-radio').filter(has_text='A：文件名').click()
    for hidden,extra in [(True,False),(False,True),(True,True)]:
        set_count_options(editor,hidden,extra)
        extract.click()
        expect(single.locator('.single-source-counts')).to_contain_text('字数 12')
        expect(single.locator('.single-source-counts')).to_contain_text('外文字数 5')
        assert counts[-1]==('unc','full',hidden,extra),counts
    page.evaluate('projectForm.wordCountMatrix.company.foreign_words=9')
    editor.locator('label.el-radio').filter(has_text='B：文件名、份数和页数').click()
    expect_count_options(editor,'pages_only')
    pages_available=False
    page.evaluate('projectForm.wordCountMatrix.company.documents=null')
    extract.click()
    expect(single.locator('.single-source-counts')).to_contain_text('页数／工作表数 —')
    expect(single.locator('.single-source-counts')).to_contain_text('份数 1')
    assert page.evaluate('projectForm.wordCountMatrix.company.documents')==1
    assert page.evaluate('projectForm.wordCountMatrix.company.foreign_words')==9
    pages_available=True
    page.evaluate('projectForm.wordCountMatrix.company.documents=8')
    name_input.clear()
    path_input.focus()
    expect(editor.locator('[data-field-key=sourceFileName] .el-form-item__error')).to_be_visible()
    page.evaluate("()=>{window.showOpenFilePicker=undefined}")
    path_input.fill(r'D:\演示\sample.et')
    with page.expect_file_chooser() as picker:
        extract.click()
    picker.value.set_files({'name':'sample.et','mimeType':'application/octet-stream','buffer':b'demo'})
    expect(name_input).to_have_value('sample.et')
    expect_pages_only(single)
    assert page.evaluate('projectForm.wordCountMatrix.company.documents')==8
    assert counts[-1]==local_pages,counts
    counts.clear()
    print('PASS: single-source options, permission reuse, multi-file guard, cancellation, path checks, UNC',flush=True)
    editor.get_by_role('tab',name='补充子订单',exact=True).click()
    verify_small_order(page,editor,editor_tabs=True,uploads=counts)
    assert counts==[('local','full',True,True),local_pages],counts
    counts.clear()
    print('PASS: small-order A/B uploads, filename autofill and preservation of manual input',flush=True)
    editor.get_by_role('tab',name='新增母子订单',exact=True).click()
    editor.locator('label.el-radio').filter(has_text='B：文件夹名、文件名、份数和页数').click()
    expect_count_options(editor,'pages_only')
    expect(editor).to_contain_text('按可见工作表计页')
    editor.get_by_role('button',name='读取路径',exact=True).click()
    batch=page.locator('.suborder-batch-create-dialog:visible')
    expect(batch.get_by_role('radio',name='B：文件夹名、文件名、份数和页数，不提取字数')).to_be_checked()
    expect_count_options(batch,'pages_only')
    batch.get_by_role('tab',name='本地',exact=True).click()
    page.evaluate("""window.xinshiDesktop={chooseTranslationFolder:async()=>({rootPath:'D:\\\\客户资料',folderId:'qa',entries:[{relativePath:'客户资料',files:['sample.et']}]}),translationFolderFileSize:async()=>3,readTranslationFolderFile:async()=>new Uint8Array([1,2,3])}""")
    batch.get_by_role('button',name='选择本地文件夹',exact=True).click()
    counter=batch.locator('.pending-file-counts:visible')
    expect(counter).to_contain_text('已完成')
    expect(counter.locator('th').filter(has_text='字数')).to_have_count(0)
    expect_count_column(counter,'份数',['1'])
    assert counts==[local_pages],counts
    initial=batch.bounding_box()
    footer=batch.locator('.el-dialog__footer')
    expect(footer).to_be_in_viewport()
    footer_y=footer.bounding_box()['y']
    batch.locator('.el-dialog__body').evaluate('(element)=>{element.scrollTop=element.scrollHeight}')
    assert abs(footer.bounding_box()['y']-footer_y)<2
    header=batch.locator('.el-dialog__header').bounding_box()
    page.mouse.move(header['x']+15,header['y']+18);page.mouse.down()
    page.mouse.move(header['x']+65,header['y']+38,steps=8);page.mouse.up()
    moved=batch.bounding_box()
    assert moved['x']>=0 and moved['y']>=0 and moved['x']+moved['width']<=1502
    expect(footer).to_be_in_viewport()
    batch.locator('label.el-radio').filter(has_text='A：文件夹名').click()
    expect_count_column(counter,'字数',['12'])
    expect(counter.locator('.image-report')).to_contain_text('内嵌图片 1 张')
    expect_count_column(counter,'外文字数',['5'])
    expect_count_options(batch,'full')
    assert counts[-1][:2]==('local','full'),counts
    batch.locator('label.el-radio').filter(has_text='B：文件夹名').click()
    expect_count_options(batch,'pages_only')
    expect(counter).to_contain_text('已完成')
    expect(counter.locator('th').filter(has_text='字数')).to_have_count(0)
    batch.get_by_role('button',name='应用到新增表单',exact=True).click()
    expect(batch).not_to_be_visible()
    detail=page.evaluate("""()=>{let c=document.querySelector('.project-editor-dialog').__vueParentComponent;while(c&&!c.setupState?.form)c=c.parent;return c.setupState.form.pendingSubOrderDetails;}""")
    matrix=next(iter(detail.values()))['wordCountMatrix']['company']
    assert matrix.get('foreign_words') is None,matrix
    assert matrix['pages']==3 and matrix['documents']==1 and matrix.get('words') is None,matrix
    assert len(counts)==3 and counts[-1]==local_pages,counts
    editor.get_by_role('button',name='读取路径',exact=True).click()
    expect(batch).to_be_visible()
    page.wait_for_function("expected=>{const box=document.querySelector('.suborder-batch-create-dialog').getBoundingClientRect();return Math.abs(box.x-expected.x)<2&&Math.abs(box.y-expected.y)<2}",arg=initial)
    reopened=batch.bounding_box()
    assert abs(reopened['x']-initial['x'])<2 and abs(reopened['y']-initial['y'])<2,(initial,reopened)
    batch.get_by_role('tab',name='UNC',exact=True).click()
    batch.get_by_placeholder('请输入企业 UNC 共享文件夹路径',exact=True).fill(UNC_ROOT)
    batch.get_by_role('button',name='读取共享文件夹',exact=True).click()
    expect(counter).to_contain_text('已完成')
    assert counts[-1]==unc_pages,counts
    expect(counter.locator('th').filter(has_text='字数')).to_have_count(0)
    page.set_viewport_size({'width':900,'height':700})
    expect(batch.locator('.el-dialog__footer')).to_be_in_viewport()
    expect(batch.locator('label.el-radio').filter(has_text='B：文件夹名')).to_be_in_viewport()
    assert batch.bounding_box()['width']<=870
    batch.get_by_role('button',name='取消',exact=True).click()
    expect(batch).not_to_be_visible()
    assert not errors,errors
    browser.close()
print('PASS: parent tab modes, local and UNC folder requests, Excel notice, pages-only matrix; all APIs isolated')
