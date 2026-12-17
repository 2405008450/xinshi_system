"""本机界面回归，拦截全部业务请求，使用虚构路径与证件类型。"""
from urllib.parse import urlparse
from pathlib import Path
import sys
from playwright.sync_api import expect, sync_playwright
from verify_suborder_manager_folder_counts_ui import BASE, ROUTE, MOCK_REQUESTS, manager_html


def verify(browser):
    html = manager_html().replace("const app=createApp({render:()=>h(Manager,{projectId:'p1'})});", """
    import Recount from '/src/views/project/translation/components/RecountOrdersDialog.vue'
    const app=createApp({render(){return [h(Manager,{projectId:'p1'}), h(Recount,{ref:'recount'}),
      h('button',{onClick:()=>this.$refs.recount.open([],{id:'p1'},'project')},'母订单重算')]}})
    """)
    children = [dict(id=str(i),parent_project_id='p1', sub_order_no=f'TP-TEST.{i:03}',
        sub_project_name=f'{i}.pdf',network_file_path=fr'\\demo.invalid\share\{i}.pdf',
        certificate={'category':'身份证','review':False},word_count_matrix={'company':{'documents':1}}) for i in [1,2]]
    root = dict(id='p1',order_no='TP-TEST',client_short_name='凯琛留学教育',project_name='模拟.pdf',sub_orders=children)
    children[0]['network_file_path']=r'\\demo.invalid\share\folder'
    children[0]['certificate']={'category':'银行流水','review':True,'variant':'下载版'}
    root['network_file_path']=r'\\demo.invalid\share'
    root['word_count_matrix']={'company':{'words':800}}
    writes,errors=[],[]
    scans=[]
    reject=set()
    single_type='成绩单'
    single_status='counted'
    def names(path):
        if path.endswith(('share','root')):return ['folder/a.pdf','folder/nested/a.pdf','2.pdf']
        return ['a.pdf','nested/a.pdf'] if path.endswith('folder') else ['2.pdf']

    def respond(route):
        req=route.request
        path=urlparse(req.url).path
        if not req.url.startswith(BASE+'/'):
            return route.abort()
        if path==ROUTE:
            return route.fulfill(content_type='text/html',body=html)
        data=[]
        if path=='/api/projects/translation/p1':
            data=root
        elif path=='/api/project-files/project/p1':
            data=[dict(id='file1',file_type='证件类',file_type_secondary='银行流水',bank_variant=None)]
        elif path=='/api/sub-orders/project/p1':
            data=children
        elif path=='/api/sub-orders/1':
            data=children[0]
        elif path=='/api/document-word-count/discover':
            assert req.post_data_json['recursive']
            data={'files':[{'relative_path':name,'size':50} for name in names(req.post_data_json['path'])]}
        elif path=='/api/document-word-count/paths':
            body=req.post_data_json
            assert body['certificate'] and body['refresh'] and body['relative_paths']==names(body['path'])
            scans.append(body['path'])
            data={'job_id':'root' if len(body['relative_paths'])==3 else 'folder' if len(body['relative_paths'])==2 else 'single'}
        elif path.startswith('/api/document-word-count/jobs/'):
            data={'status':'completed','files':[{'name':name,'status':single_status,'pages':2,'words':20,
                'certificate':{'category':single_type if name=='2.pdf' else '身份证' if 'nested' in name else '银行流水',
                               'documents':2,'review':single_status=='counted'}} for name in names(path)]}
        elif path=='/api/word-count-matrices/project/p1':
            data=root['word_count_matrix']
            if req.method=='PATCH':writes.append(req.post_data_json)
        elif path.startswith('/api/word-count-matrices/suborder/'):
            child=children[int(path[-1])-1]
            data=child['word_count_matrix']
            if req.method=='PATCH':
                if child['id'] in reject:
                    return route.fulfill(status=409,json={'detail':'工作量已被修改，请重新提取后核对'})
                writes.append(req.post_data_json)
                if 'certificate' in req.post_data_json:
                    child['certificate']=req.post_data_json['certificate']
                else:
                    assert set(req.post_data_json)=={'changes','expected_path'}
                for cell in req.post_data_json['changes']:
                    assert cell['dimension']=='company'
                    data['company'][cell['metric_type']]=cell['value']
        elif req.method!='GET' and path.startswith('/api/'):
            errors.append(path)
        return route.fulfill(json=data)

    context=browser.new_context(viewport={'width':1450,'height':950},service_workers='block')
    context.route(MOCK_REQUESTS,respond)
    context.add_init_script("""localStorage.setItem('user_roles','["admin"]');localStorage.setItem('user_id','demo')""")
    page=context.new_page()
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(BASE+ROUTE)
    expect(page.locator('.statistics-scroll')).to_contain_text('文件类型二级')
    batch=page.get_by_role('button',name='批量重新提取工作量')
    dialog=page.locator('.recount-orders:visible')
    batch.click()
    expect(dialog).to_be_visible()
    start=dialog.bounding_box()
    header=dialog.locator('.el-dialog__header').bounding_box()
    page.mouse.move(header['x']+20,header['y']+20)
    page.mouse.down()
    page.mouse.move(1580,1030,steps=10)
    page.mouse.up()
    edge=dialog.bounding_box()
    assert edge['x']>start['x']+10 and edge['x']+edge['width']<=1451 and edge['y']+edge['height']<=951
    dialog.get_by_role('button',name='关闭窗口').click()
    expect(dialog).to_have_count(0)
    batch.click()
    expect(dialog).to_be_visible()
    assert abs(dialog.bounding_box()['x']-start['x'])<2
    expect(dialog).to_contain_text('已选 2 单')
    if '--help-shots' in sys.argv:
        out=Path('frontend/public/help/20261215');out.mkdir(parents=True,exist_ok=True)
        dialog.screenshot(path=out/'recount-original-path.png',animations='disabled')
    dialog.get_by_text('开始提取',exact=True).click()
    expect(dialog).to_contain_text('待更新 2 单')
    expect(dialog).to_contain_text('2 个文件')
    if '--help-shots' in sys.argv:
        dialog.screenshot(path=out/'recount-compare-results.png',animations='disabled')
    assert not writes
    dialog.get_by_role('button',name='确认更新（2）').click()
    expect(dialog).to_contain_text('已更新 2 单')
    assert len(writes)==2 and set(writes[0])=={'changes','expected_path'}
    assert writes[1]['expected_category']=='身份证' and writes[1]['expected_variant'] is None
    assert children[0]['certificate']=={'category':'银行流水','review':True,'variant':'下载版'}
    assert children[1]['certificate']=={'category':'成绩单','review':True}
    assert children[0]['word_count_matrix']['company']=={'words':40,'pages':4,'documents':4}
    dialog.get_by_role('button',name='关闭',exact=True).click()
    expect(dialog).to_have_count(0)
    page.get_by_role('button',name='重新提取工作量',exact=True).first.click()
    dialog.get_by_text('开始提取',exact=True).click()
    expect(dialog).to_contain_text('无变化')
    dialog.locator('.el-select:has([aria-label="银行流水版本"])').click()
    page.get_by_role('option',name='柜台打印版',exact=True).click()
    dialog.get_by_role('button',name='确认更新（1）').click()
    expect(dialog).to_contain_text('已更新 1 单')
    assert writes[-1]['certificate']=={'category':'银行流水','review':True,'variant':'柜台打印版'}
    assert writes[-1]['changes']==[] and writes[-1]['expected_variant']=='下载版'
    dialog.get_by_role('button',name='关闭',exact=True).click()
    expect(dialog).to_have_count(0)
    children[0]['network_file_path']=root['network_file_path']+r'\folder\a.pdf'
    scans.clear()
    page.get_by_text('母订单重算',exact=True).click()
    dialog.get_by_text('开始提取',exact=True).click()
    expect(dialog).to_contain_text('待更新 2 单')
    expect(dialog).to_contain_text('800 → 60')
    dialog.locator('.el-select:has([aria-label="银行流水版本"])').first.click()
    page.get_by_role('option',name='下载版',exact=True).click()
    assert scans==[root['network_file_path']],scans
    dialog.get_by_role('button',name='确认更新（2）').click()
    expect(dialog).to_contain_text('已更新 2 单')
    assert len(writes)==5 and set(writes[-1])=={'changes','expected_path'},writes
    assert writes[-2]['project_file_id']=='file1' and writes[-2]['expected_variant'] is None
    assert writes[-2]['certificate']=={'category':'银行流水','review':False,'variant':'下载版'}
    dialog.get_by_role('button',name='关闭',exact=True).click()
    expect(dialog).to_have_count(0)

    # 无扩展名的母单仍可见，但全选、读取和更新均只作用于七张文件子单。
    root['project_name']='1. 原文'
    children[:]=[dict(id=str(i),parent_project_id='p1',sub_order_no=f'TP-TEST.{i:03}',
                      sub_project_name=f'{i}.pdf',network_file_path=fr'\\demo.invalid\share\{i}.pdf',
                      word_count_matrix={'company':{'words':1}}) for i in range(1,8)]
    scans.clear()
    writes.clear()
    page.get_by_text('母订单重算',exact=True).click()
    mother=dialog.get_by_role('checkbox',name='选择 TP-TEST',exact=True)
    expect(mother).to_be_disabled()
    expect(mother).not_to_be_checked()
    expect(dialog.locator('.el-table__body tr').first).not_to_contain_text('银行流水')
    expect(dialog).to_contain_text('已选 7 单')
    toggle=dialog.get_by_role('checkbox',name='全选可提取订单')
    toggle.press('Space')
    expect(dialog).to_contain_text('已选 0 单')
    toggle.press('Space')
    expect(dialog).to_contain_text('已选 7 单')
    expect(mother).not_to_be_checked()
    dialog.get_by_text('开始提取',exact=True).click()
    dialog.get_by_role('button',name='确认更新（7）').click()
    expect(dialog.locator('.recount-result.el-alert--success')).to_contain_text('工作量更新成功，已更新 7 单')
    assert scans==[row['network_file_path'] for row in children]
    assert [item['expected_path'] for item in writes]==scans
    assert all(item['expected_category'] is None and item['certificate']['category']=='成绩单' for item in writes)
    dialog.get_by_role('button',name='关闭',exact=True).click()
    expect(dialog).to_have_count(0)

    for child in children[:2]:
        child['word_count_matrix']['company']['words']=1
    reject.add('2')
    page.get_by_text('母订单重算',exact=True).click()
    expect(dialog).to_contain_text('已选 7 单')
    expect(dialog.locator('.recount-result')).to_have_count(0)
    dialog.get_by_text('开始提取',exact=True).click()
    dialog.get_by_role('button',name='确认更新（2）').click()
    expect(dialog.locator('.recount-result.el-alert--warning')).to_contain_text('已更新 1 单，失败 1 单')
    dialog.get_by_text('开始提取',exact=True).click()
    dialog.get_by_role('button',name='确认更新（1）').click()
    expect(dialog.locator('.recount-result.el-alert--error')).to_contain_text('已更新 0 单，失败 1 单')
    dialog.get_by_role('button',name='关闭',exact=True).click()
    expect(dialog).to_have_count(0)
    # 统计完全相同也能单独保存新分类，OCR 无文字时只改分类并标红核实。
    children.clear()
    root['project_name']='证明.pdf'
    root['network_file_path']=r'\\demo.invalid\share\2.pdf'
    root['word_count_matrix']={'company':{'words':20,'pages':2,'documents':2}}
    single_type='获奖证书'
    for single_status in ('counted','needs_ocr'):
        page.get_by_text('母订单重算',exact=True).click()
        dialog.get_by_text('开始提取',exact=True).click()
        expect(dialog.locator('.certificate-field')).to_contain_text('获奖证书')
        expect(dialog.locator('.certificate-field')).to_contain_text('需人工核实')
        if single_status=='needs_ocr':
            expect(dialog).to_contain_text('保留原工作量')
        dialog.get_by_role('button',name='确认更新（1）').click()
        expect(dialog.locator('.recount-result')).to_contain_text('文件类型二级更新成功')
        assert writes[-1]['changes']==[] and writes[-1]['project_file_id']=='file1'
        assert writes[-1]['expected_category']=='银行流水'
        assert writes[-1]['certificate']=={'category':'获奖证书','review':True}
        dialog.get_by_role('button',name='关闭',exact=True).click()
        expect(dialog).to_have_count(0)
    assert not errors,errors
    context.close()


def verify_drafts(browser):
    html = manager_html().replace("const app=createApp({render:()=>h(Manager,{projectId:'p1'})});", r"""
    import Draft from '/src/views/project/translation/components/DraftFolderRecount.vue'
    import Single from '/src/views/project/translation/components/SingleSourceExtraction.vue'
    import Matrix from '/src/components/common/WordCountMatrixForm.vue'
    import Counter from '/src/components/common/WordCountMatrixPopover.vue'
    const path='\\\\demo.invalid\\share\\folder'
    const app=createApp({
      data(){return {form:{orderNo:'T',originalStoragePath:path,sourceFileName:'原名称',fileExtractionMode:'full',
        pendingFolderImport:{rootPath:path,sourceKind:'unc',entries:[{relativePath:'folder',files:['a.pdf','b.pdf']}]},
        pendingSubOrderDetails:{'001':{remarks:'保留',certificate:{category:'银行流水',review:false,variant:'下载版'},wordCountMatrix:{company:{words:900},customer:{words:888}}}}},
        total:999,matrix:{company:{words:700}},filename:'原名称',certificate:null}},
      render(){return [
        h('section',{id:'single'},h(Single,{path,companyCounts:{words:this.total},canApplyCounts:()=>true,
          onCounts:r=>this.total=r.words,onFileName:v=>this.filename=v})),
        h('section',{id:'folder'},h(Draft,{form:this.form,certificate:true})),
        h('output',{id:'draft-variant'},this.form.pendingSubOrderDetails['001'].certificate.variant),
        h('section',{id:'matrix'},h(Matrix,{modelValue:this.matrix,'onUpdate:modelValue':v=>this.matrix=v,
           certificateClient:true,certificate:this.certificate,'onUpdate:certificate':v=>this.certificate=v})),
        h('section',{id:'saved-project'},h(Counter,{entityId:'p1',entityType:'project',
          bankOrder:{id:'p1',projectFileTypeLevel2:'银行流水'}})),
        h('section',{id:'missing-type'},h(Counter,{entityId:'s2',entityType:'suborder',
          bankOrder:{id:'s2',parentProjectId:'p1',certificate:null}})),
        h('section',{id:'saved-suborder'},h(Counter,{entityId:'s1',entityType:'suborder',
          bankOrder:{id:'s1',parentProjectId:'p1',certificate:{category:'银行流水',review:true,variant:'下载版'}}})),
        h('output',[this.filename,this.total,this.form.wordCountMatrix?.company.words,this.matrix.company.words,
          this.form.pendingSubOrderDetails['001'].remarks,this.form.pendingSubOrderDetails['001'].wordCountMatrix.customer.words].join('/'))
      ]}
    })
    """)
    errors,writes=[],[]
    def respond(route):
        req=route.request
        path=urlparse(req.url).path
        if path==ROUTE:return route.fulfill(content_type='text/html',body=html)
        names=['a.pdf','b.pdf']
        if path=='/api/project-files/project/p1':
            return route.fulfill(json=[dict(id='file1',file_type='证件类',file_type_secondary='银行流水',bank_variant='下载版')])
        if path.startswith('/api/word-count-matrices/'):
            if req.method=='PATCH':
                writes.append(req.post_data_json)
            return route.fulfill(json={'company':{'pages':2,'words':35}})
        if path.endswith('/upload'):
            return route.fulfill(json={'job_id':'bank'})
        if path.endswith('/jobs/bank'):
            return route.fulfill(json={'status':'completed','files':[{'file_index':0,'name':'流水.pdf','status':'counted','words':35,'pages':2,
                'certificate':{'category':'银行流水','review':True,'documents':2}}]})
        if path.endswith('/discover'):return route.fulfill(json={'files':[{'relative_path':name,'size':50} for name in names]})
        if path.endswith('/paths'):
            assert req.post_data_json['refresh'] and req.post_data_json['relative_paths']==names
            return route.fulfill(json={'job_id':'test'})
        if path.endswith('/jobs/test'):
            return route.fulfill(json={'status':'completed','files':[{'name':name,'status':'counted','words':20,'pages':1,
                'certificate':{'category':'银行流水' if name=='a.pdf' else '获奖证书','documents':1,'review':name=='b.pdf'}} for name in names]})
        if req.method!='GET':errors.append(path)
        route.fulfill(json=[])
    context=browser.new_context(service_workers='block')
    context.route(MOCK_REQUESTS,respond)
    page=context.new_page()
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.set_default_timeout(9000)
    page.goto(BASE+ROUTE)
    for area in ['single','folder']:
        page.locator('#'+area).get_by_text('重新提取工作量',exact=True).click()
    expect(page.locator('output:not(#draft-variant)')).to_have_text('原名称/40/40/700/保留/888')
    expect(page.locator('#draft-variant')).to_have_text('下载版')
    expect(page.locator('#folder .certificate-field').last).to_contain_text('获奖证书')
    expect(page.locator('#folder .certificate-field').last).to_contain_text('需人工核实')
    page.locator('#folder .el-select:has([aria-label="银行流水版本"])').click()
    page.get_by_role('option',name='柜台打印版',exact=True).click()
    expect(page.locator('#draft-variant')).to_have_text('柜台打印版')
    matrix=page.locator('#matrix')
    matrix.get_by_text('UNC 共享路径',exact=True).click()
    matrix.get_by_label('统计共享路径').fill(r'\\demo.invalid\share\folder')
    matrix.get_by_text('重新提取工作量',exact=True).click()
    matrix.get_by_text('确认覆盖我司工作量',exact=True).click()
    expect(matrix).to_contain_text('合计回填按一个订单计价')
    expect(page.locator('output:not(#draft-variant)')).to_have_text('原名称/40/40/40/保留/888')
    matrix.get_by_text('选择本机文件',exact=True).click()
    file = matrix.get_by_label('选择待统计文件')
    file.set_input_files({'name':'甲流水.pdf','mimeType':'application/pdf','buffer':b'test'})
    count = matrix.get_by_text('开始统计',exact=True)
    count.click()
    inline = matrix.locator('.document-counter .el-table__body .el-select:has([aria-label="银行流水版本"])')
    field = matrix.locator('.certificate-field')
    inline.click()
    page.get_by_role('option',name='下载版',exact=True).click()
    expect(field).to_contain_text('下载版')
    expect(field).to_contain_text('需人工核实')
    count.click()
    expect(inline).to_contain_text('下载版')
    file.set_input_files({'name':'乙流水.pdf','mimeType':'application/pdf','buffer':b'file2'})
    count.click()
    expect(inline).to_contain_text('请选择银行流水版本')
    expect(field).not_to_contain_text('下载版')
    for order_type in ['project','suborder']:
        page.locator('#saved-'+order_type).get_by_text('工作量统计',exact=True).click()
        popover = page.locator('.word-count-matrix-popper:visible')
        popover.get_by_text('选择文件／UNC 共享路径自动统计',exact=True).click()
        popover.get_by_label('选择待统计文件').set_input_files({'name':'甲流水.pdf','mimeType':'application/pdf','buffer':b'test'})
        popover.get_by_text('开始统计',exact=True).click()
        selector = popover.locator('.el-table__body .el-select:has([aria-label="银行流水版本"])')
        expect(selector).to_contain_text('下载版')
        selector.click()
        page.get_by_role('option',name='柜台打印版',exact=True).click()
        expect(selector).to_contain_text('柜台打印版')
        popover.get_by_role('button',name='保存',exact=True).click()
        expect(popover).not_to_be_visible()
        assert writes[-1]['certificate']=={'category':'银行流水','review':True,'variant':'柜台打印版'}
        assert writes[-1]['changes']==[] and writes[-1]['expected_variant']=='下载版'
        assert writes[-1].get('project_file_id')==('file1' if order_type=='project' else None)
    page.locator('#missing-type').get_by_text('工作量统计',exact=True).click()
    popover=page.locator('.word-count-matrix-popper:visible')
    popover.get_by_text('选择文件／UNC 共享路径自动统计',exact=True).click()
    popover.get_by_label('选择待统计文件').set_input_files({'name':'流水.pdf','mimeType':'application/pdf','buffer':b'test'})
    popover.get_by_text('重新提取工作量',exact=True).click()
    expect(popover).to_contain_text('需人工核实')
    popover.get_by_role('button',name='保存',exact=True).click()
    expect(popover).not_to_be_visible()
    assert writes[-1]['certificate']=={'category':'银行流水','review':True,'variant':None}
    assert writes[-1]['expected_category'] is None and writes[-1]['changes']==[]
    assert not errors,errors
    context.close()


if __name__=='__main__':
    with sync_playwright() as playwright:
        with playwright.chromium.launch(channel='msedge') as browser:
            verify(browser)
            verify_drafts(browser)
            print('PASS: batch, single, preview, confirm, certificate, drag and reset')
