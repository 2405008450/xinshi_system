"""新增咨询的真实表单与提取弹窗，业务和文件接口全部模拟，不写业务数据库。"""
import argparse,json,re
from pathlib import Path
from urllib.parse import parse_qs,urlparse
from urllib.request import urlopen
from playwright.sync_api import expect,sync_playwright
from verify_existing_project_batch_ui import count_request, expect_count_column, expect_count_options, set_count_options

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/'tools/verify_consultation_pagination_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled ='):source.index('    with sync_playwright() as playwright:')]
scope=dict(urlopen=urlopen,re=re,json=json,BASE=BASE,urlparse=urlparse,parse_qs=parse_qs)
exec('def prepare():\n'+setup+'\n    return locals()\n',scope)
state=scope['prepare']()
parser=argparse.ArgumentParser()
parser.add_argument('--help-shots',action='store_true')
screenshots=parser.parse_args().help_shots

def capture_options(page,draft,tab):
    tabs=draft.locator('.temporary-order-mode-tabs')
    tabs.evaluate("el=>el.scrollIntoView({block:'start',behavior:'instant'})")
    top=tabs.bounding_box()
    bottom=draft.locator('.folder-extraction-options').bounding_box()
    page.mouse.move(0,0)
    page.screenshot(path=ROOT/'frontend/public/help/20261212'/f'consultation-count-{tab}.png',animations='disabled',
                    clip=dict(x=top['x'],y=top['y'],width=top['width'],height=bottom['y']+bottom['height']-top['y']+8))

with sync_playwright() as playwright:
    browser=playwright.chromium.launch(channel='msedge',headless=True)
    for extraction,location in [('full','unc'),('pages_only','unc'),('pages_only','local')]:
        rows=[];writes=[];modes=[];errors=[];calls=[];options=[]
        removed = location == 'unc' and extraction == 'pages_only'
        kept = ['sample.et', 'sample.wps']
        original = [{'relative_path': '资料', 'files': kept + (['排除.zip'] if removed else [])}]
        def api(route):
            request=route.request;path=urlparse(request.url).path;calls.append(path);data=[]
            if path=='/api/consultations/page':data={'items':rows,'total':len(rows)}
            elif path=='/api/business-numbers/reserve':data={'token':'qa-consultation','number':'EQ-261208-999'}
            elif path.startswith('/api/business-numbers/'):data={}
            elif path=='/api/users/':data=[{'id':'qa','full_name':'测试人员','is_active':True,'email':'qa@example.test'}]
            elif '/editor-drafts' in path:data={'payload':None,'revision':0}
            elif path.endswith('/statement-preference'):data={'statement_default':'unknown'}
            elif path=='/api/consultations/translation-folder/tree':data={'storage_path':r'\\qa-server\share\资料','folder_entries':original}
            elif path=='/api/document-word-count/discover':data={'files':[{'relative_path':name,'size':3} for name in ['sample.et','sample.wps']]}
            elif path=='/api/document-word-count/single-path':
                options.append(count_request(request))
                data={'job_id':'single','name':'sample.et'}
            elif path=='/api/document-word-count/jobs/single':
                data={'status':'completed','files':[{'name':'sample.et','status':'counted','pages':2,
                    'words':20,'characters_no_spaces':30,'cjk_chars_korean_words':13,'foreign_words':7}]}
            elif path in ['/api/document-word-count/paths','/api/document-word-count/upload']:
                options.append(count_request(request))
                mode=request.post_data_json['extraction_mode'] if path.endswith('/paths') else ('pages_only' if b'pages_only' in request.post_data_buffer else 'full')
                modes.append(mode);data={'job_id':str(len(modes))}
            elif '/api/document-word-count/jobs/' in path:
                mode=modes[int(path.rsplit('/',1)[1])-1]
                data={'status':'completed','completed':2,'files':[{'name':name,'file_index':index,'status':'counted',
                    'pages':None if index==1 and mode=='pages_only' else 2+index,'words':(20+index) if mode=='full' else None,
                    'characters_no_spaces':30 if mode=='full' else None,'cjk_chars_korean_words':13 if mode=='full' else None,
                    'foreign_words':(7+index) if mode=='full' else None,
                    'page_note':'Excel 返回可见工作表数量，非打印页数' if index==0 else 'Word 页数读取文档属性'} for index,name in enumerate(['sample.et','sample.wps'])]}
            elif path=='/api/consultations/' and request.method=='POST':
                writes.append(request.post_data_json);data={**writes[-1],'id':'c1','consultation_code':'EQ-261208-999'};rows[:]=[data]
            elif path=='/api/consultations/c1':data=rows[0]
            elif path.endswith('/work-report'):data={'consultation_id':'c1','completed':True}
            route.fulfill(json=data)
        context=browser.new_context(viewport={'width':1550,'height':1000}, service_workers='block')
        context.route('**/*',lambda route: route.continue_() if route.request.url.startswith(BASE+'/') and route.request.method == 'GET' else route.abort())
        context.add_init_script("localStorage.setItem('user_id','qa');localStorage.setItem('user_permissions','[\"consultations:read\",\"consultations:write\"]');localStorage.setItem('user_roles','[]')")
        context.route(BASE+'/api/**',api)
        context.route(BASE+'/consultation-pagination-test',lambda route:route.fulfill(content_type='text/html',body=state['html']))
        page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/consultation-pagination-test')
        page.get_by_role('button',name='新增咨询',exact=True).click()
        editor=page.locator('.consultation-dialog:visible')
        page.evaluate("""()=>{let c=document.querySelector('.consultation-dialog').__vueParentComponent;while(c&&!c.setupState?.form)c=c.parent;window.consultationState=c.setupState;Object.assign(c.setupState.form,{client_name:'测试客户全称',client_short_name:'客户',consultation_type:'口译项目',consultation_method:'email',client_source:'邮件',consultation_description:'咨询需求',status:'following',contact_people:[{name:'联系人',contact_method:'',description:''}]});}""")
        expect(editor.locator('.folder-extraction-options')).to_have_count(0)
        page.evaluate("()=>{consultationState.form.consultation_type='笔译项目';Object.assign(consultationState.form.project_intake,{service_content:'翻译',language_pair:'中文→英语'})}")
        draft=editor.locator('.consultation-translation-orders')
        controls=draft.locator('.folder-extraction-options')
        expect(draft.get_by_role('tab',name='新增（临时）母订单',exact=True)).to_have_attribute('aria-selected','true')
        expect(controls.get_by_role('radio',name='A：文件名、份数、页数和字数',exact=True)).to_be_checked()
        expect_count_options(controls,'full',(False,False))
        set_count_options(controls,True,False)
        if location=='unc':
            if extraction=='pages_only':
                controls.locator('label.el-radio').filter(has_text='B：文件名').click()
            elif screenshots:
                capture_options(page,draft,'single')
            expect_count_options(controls,extraction)
            draft.get_by_placeholder('单文件可留空').fill(r'\\qa-server\share\资料\sample.et')
            draft.get_by_role('button',name='提取文件名与工作量',exact=True).click()
            summary=draft.locator('.single-source-counts')
            expect(summary).to_contain_text('份数 1')
            expect(summary).to_contain_text('页数／工作表数 2')
            single=page.evaluate('consultationState.form.project_intake.word_count_matrix.company')
            assert single['documents']==1 and single.get('foreign_words')==(7 if extraction=='full' else None),single
            if extraction=='pages_only':
                expect(summary).not_to_contain_text('字数')
            else:
                expect(summary).to_contain_text('字数 20')
                expect(summary).to_contain_text('外文字数 7')
            assert options.pop()==('unc',extraction,extraction=='full',False)
        draft.get_by_role('tab',name='新增（临时）母子订单',exact=True).click()
        if location=='unc':
            page.locator('.el-message-box:visible .el-button--primary').click()
        expect(controls).to_contain_text('按可见工作表计页')
        if extraction=='pages_only':
            controls.locator('label.el-radio').filter(has_text='B：文件夹名').click()
            expect_count_options(controls,'pages_only')
        else:
            set_count_options(controls,False,True)
            if screenshots:capture_options(page,draft,'folder')
        draft.get_by_role('button',name='读取路径',exact=True).click()
        folder=page.locator('.suborder-batch-create-dialog:visible')
        expect(folder.get_by_role('radio',name=re.compile('^B：' if extraction=='pages_only' else '^A：'))).to_be_checked()
        expect_count_options(folder,extraction,(False,extraction=='full'))
        if location=='unc':
            folder.get_by_placeholder('请输入企业 UNC 共享文件夹路径',exact=True).fill(r'\\qa-server\share\资料')
            folder.get_by_role('button',name='读取共享文件夹',exact=True).click()
        else:
            folder.get_by_role('tab',name='本地',exact=True).click()
            page.evaluate("""window.xinshiDesktop={chooseTranslationFolder:async()=>({rootPath:'D:\\\\资料',folderId:'qa',entries:[{relativePath:'资料',files:['sample.et','sample.wps']}]}),translationFolderFileSize:async()=>3,readTranslationFolderFile:async()=>new Uint8Array([1,2,3])}""")
            folder.get_by_role('button',name='选择本地文件夹',exact=True).click()
        expect(folder.locator('.pending-file-counts:visible')).to_contain_text('已完成')
        assert modes==[extraction],modes
        assert options==[(location,extraction,False,extraction=='full')],options
        if removed:
            folder.get_by_role('button', name='删除排除.zip', exact=True).click()
            expect(folder.locator('.pending-file-counts:visible')).to_contain_text('已完成')
            expect(folder).not_to_contain_text('排除.zip')
        preview=folder.locator('.pending-file-counts:visible')
        expect_count_column(preview,'份数',['1', '1'])
        expect_count_column(preview,'字数',['20','21'] if extraction=='full' else None)
        expect_count_column(preview,'外文字数',['7','8'] if extraction=='full' else None)
        folder.get_by_role('button',name='应用到新增表单',exact=True).click()
        expect(folder).not_to_be_visible()
        saved=page.evaluate('()=>consultationState.form.project_intake.translation_draft')
        assert saved['extraction_mode']==extraction,saved
        plan = saved['folder_import']
        assert plan['entries'] == [{'relative_path': '资料', 'files': kept}], plan
        assert plan.get('original_entries') == (original if removed else None), plan
        company=saved['sub_order_details']['001']['word_count_matrix']['company']
        assert company['documents']==1,company
        assert company['pages']==2 and company.get('words')==(None if extraction=='pages_only' else 20),company
        second=saved['sub_order_details']['002']['word_count_matrix']['company']
        assert second['documents']==1 and second.get('pages')==(None if extraction=='pages_only' else 3),second
        def check_counts(intake):
            totals=intake['word_count_matrix']['company']
            assert totals['documents']==2 and totals.get('foreign_words')==(15 if extraction=='full' else None),totals
            details=intake['translation_draft']['sub_order_details']
            actual=[details[key]['word_count_matrix']['company'].get('foreign_words') for key in ('001','002')]
            assert actual==([7,8] if extraction=='full' else [None,None]),actual
        check_counts(page.evaluate('consultationState.form.project_intake'))
        editor.get_by_role('button',name='保存',exact=True).click()
        expect(editor).not_to_be_visible(timeout=15000)
        assert len(writes)==1 and writes[0]['project_intake']['translation_draft']['extraction_mode']==extraction,writes
        assert writes[0]['project_intake']['translation_draft']['folder_import'] == plan
        check_counts(writes[0]['project_intake'])
        page.get_by_role('button',name='编辑',exact=True).first.click()
        expect(editor).to_be_visible()
        expect(draft.get_by_role('tab',name='新增（临时）母子订单',exact=True)).to_have_attribute('aria-selected','true')
        assert page.evaluate('()=>consultationState.form.project_intake.translation_draft.folder_import') == plan
        check_counts(page.evaluate('consultationState.form.project_intake'))
        expect(draft.get_by_role('radio',name=re.compile('^B：' if extraction=='pages_only' else '^A：'))).to_be_checked()
        page.set_viewport_size({'width':900,'height':700})
        draft.locator('.folder-extraction-options').scroll_into_view_if_needed()
        expect(draft.locator('.folder-extraction-options')).to_be_in_viewport()
        expect(editor.locator('.el-dialog__footer')).to_be_in_viewport()
        page.evaluate("()=>{const value=JSON.parse(JSON.stringify(consultationState.form.project_intake.translation_draft));value.conversion={order_no:'TP-261208-999',orders:[]};consultationState.form.project_intake.translation_draft=value}")
        expect(draft.get_by_role('radio',name=re.compile('^B：' if extraction=='pages_only' else '^A：'))).to_be_disabled()
        expect(draft.get_by_role('button',name='读取路径',exact=True)).to_be_disabled()
        assert not any(path.startswith('/api/projects/translation') or path.startswith('/api/sub-orders/folders/import') for path in calls),calls
        assert not errors,errors
        context.close()
        print(extraction,location,'PASS',flush=True)
    browser.close()
