"""真实笔译新增表单，全部接口模拟；验证模式镜像、回填和表单草稿，不写业务数据。"""
import json,re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from playwright.sync_api import expect,sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BASE='http://localhost:3000'
source=(ROOT/'tools/verify_translation_submission_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled='):source.index('    with sync_playwright() as p:')]
namespace={'urlopen':urlopen,'re':re,'json':json,'BASE':BASE,'urlparse':urlparse}
exec('def prepare():\n'+setup+'\n    return locals()\n',namespace)
state=namespace['prepare']()
modes=[];errors=[]

def mocks(route):
    path=urlparse(route.request.url).path
    if path.endswith('/business-numbers/reserve'):
        route.fulfill(json={'token':'00000000-0000-4000-8000-000000000099','number':'TP-261207-999'});return
    if '/editor-drafts' in path:
        route.fulfill(json={'payload':None,'revision':0});return
    if path.endswith('/sub-orders/shared-folder/tree'):
        route.fulfill(json={'storage_path':r'\\Win-server\共享\客户资料','folder_entries':[{'relative_path':'客户资料','files':['sample.et']}]});return
    if path.endswith('/document-word-count/discover'):
        route.fulfill(json={'files':[{'relative_path':'sample.et','size':3}]});return
    if path.endswith('/document-word-count/paths'):
        modes.append(route.request.post_data_json['extraction_mode'])
        route.fulfill(json={'job_id':str(len(modes))});return
    if path.endswith('/document-word-count/upload'):
        body=route.request.post_data_buffer
        mode='pages_only' if b'pages_only' in body else 'full'
        modes.append(mode)
        route.fulfill(json={'job_id':str(len(modes))});return
    if '/document-word-count/jobs/' in path:
        if path.endswith('/cancel'):
            route.fulfill(json={'status':'cancelled'});return
        mode=modes[int(path.rsplit('/',1)[1])-1]
        route.fulfill(json={'status':'completed','completed':1,'files':[{'file_index':0,'name':'sample.et','status':'counted',
            'pages':3,'words':12 if mode=='full' else None,'characters_no_spaces':15 if mode=='full' else None,
            'cjk_chars_korean_words':0 if mode=='full' else None,'page_note':'Excel 返回可见工作表数量，非打印页数'}]});return
    state['api'](route)

with sync_playwright() as playwright:
    browser=playwright.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1500,'height':1000});page.on('pageerror',lambda error:errors.append(str(error)))
    page.add_init_script("localStorage.setItem('user_id','extraction-qa');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"projects:read\",\"projects:write\",\"project_files:write\"]')")
    page.route(re.compile(r'^http://localhost:3000/api/'),mocks)
    page.route(BASE+'/five-level-test',lambda route:route.fulfill(content_type='text/html',body=state['html']))
    page.goto(BASE+'/five-level-test')
    page.get_by_role('button',name='新增项目',exact=True).click()
    editor=page.locator('.project-editor-dialog:visible')
    editor.get_by_role('tab',name='新增母子订单',exact=True).click()
    editor.locator('label.el-radio').filter(has_text='B：文件夹名、文件名和页数').click()
    expect(editor).to_contain_text('非打印页数')
    editor.get_by_role('button',name='读取路径',exact=True).click()
    batch=page.locator('.suborder-batch-create-dialog:visible')
    expect(batch.get_by_role('radio',name='B：文件夹名、文件名和页数，不提取字数')).to_be_checked()
    batch.get_by_role('tab',name='本地',exact=True).click()
    page.evaluate("""window.xinshiDesktop={chooseTranslationFolder:async()=>({rootPath:'D:\\\\客户资料',folderId:'qa',entries:[{relativePath:'客户资料',files:['sample.et']}]}),translationFolderFileSize:async()=>3,readTranslationFolderFile:async()=>new Uint8Array([1,2,3])}""")
    batch.get_by_role('button',name='选择本地文件夹',exact=True).click()
    counter=batch.locator('.pending-file-counts:visible')
    expect(counter).to_contain_text('已完成')
    expect(counter.locator('th').filter(has_text='字数')).to_have_count(0)
    assert modes==['pages_only'],modes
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
    expect(counter.locator('th').filter(has_text='字数')).to_be_visible()
    expect(counter).to_contain_text('12')
    assert modes[-1]=='full',modes
    batch.locator('label.el-radio').filter(has_text='B：文件夹名').click()
    expect(counter).to_contain_text('已完成')
    expect(counter.locator('th').filter(has_text='字数')).to_have_count(0)
    batch.get_by_role('button',name='应用到新增表单',exact=True).click()
    expect(batch).not_to_be_visible()
    detail=page.evaluate("""()=>{let c=document.querySelector('.project-editor-dialog').__vueParentComponent;while(c&&!c.setupState?.form)c=c.parent;return c.setupState.form.pendingSubOrderDetails;}""")
    matrix=next(iter(detail.values()))['wordCountMatrix']['company']
    assert matrix['pages']==3 and matrix.get('words') is None,matrix
    assert modes==['pages_only','full','pages_only'],modes
    editor.get_by_role('button',name='读取路径',exact=True).click()
    expect(batch).to_be_visible()
    page.wait_for_function("expected=>{const box=document.querySelector('.suborder-batch-create-dialog').getBoundingClientRect();return Math.abs(box.x-expected.x)<2&&Math.abs(box.y-expected.y)<2}",arg=initial)
    reopened=batch.bounding_box()
    assert abs(reopened['x']-initial['x'])<2 and abs(reopened['y']-initial['y'])<2,(initial,reopened)
    batch.get_by_role('tab',name='UNC',exact=True).click()
    batch.get_by_placeholder('请输入企业 UNC 共享文件夹路径',exact=True).fill(r'\\Win-server\共享\客户资料')
    batch.get_by_role('button',name='读取共享文件夹',exact=True).click()
    expect(counter).to_contain_text('已完成')
    assert modes[-1]=='pages_only',modes
    expect(counter.locator('th').filter(has_text='字数')).to_have_count(0)
    page.set_viewport_size({'width':900,'height':700})
    expect(batch.locator('.el-dialog__footer')).to_be_in_viewport()
    expect(batch.locator('label.el-radio').filter(has_text='B：文件夹名')).to_be_in_viewport()
    assert batch.bounding_box()['width']<=870
    batch.get_by_role('button',name='取消',exact=True).click()
    expect(batch).not_to_be_visible()
    assert not errors,errors
    page.screenshot(path=str(ROOT/'tmp/folder-extraction-modes.png'),animations='disabled')
    browser.close()
print('PASS: parent tab modes, local folder A/B requests, Excel notice, pages-only matrix; all APIs isolated')
