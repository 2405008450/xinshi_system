"""本机界面回归，拦截全部业务请求，使用虚构路径与证件类型。"""
from urllib.parse import urlparse
from playwright.sync_api import expect, sync_playwright
from verify_suborder_manager_folder_counts_ui import BASE, ROUTE, MOCK_REQUESTS, manager_html


def verify(browser):
    html = manager_html()
    children = [dict(id=str(i),parent_project_id='p1', sub_order_no=f'TP-TEST.{i:03}',
        sub_project_name=f'{i}.pdf',network_file_path=fr'\\demo.invalid\share\{i}.pdf',
        certificate={'category':'身份证','review':False},word_count_matrix={'company':{'documents':1}}) for i in [1,2]]
    root = dict(id='p1',order_no='TP-TEST',client_short_name='凯琛留学教育',project_name='模拟',sub_orders=children)
    writes,errors=[],[]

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
        elif path=='/api/sub-orders/project/p1':
            data=children
        elif path=='/api/sub-orders/1':
            data=children[0]
        elif path=='/api/document-word-count/single-path':
            assert req.post_data_json['certificate']
            data={'job_id':'job'}
        elif path=='/api/document-word-count/jobs/job':
            data={'status':'completed','files':[{'status':'counted','pages':2,'words':20,
                'certificate':{'category':'成绩单','documents':2,'review':True}}]}
        elif path.startswith('/api/word-count-matrices/suborder/'):
            child=children[int(path[-1])-1]
            data=child['word_count_matrix']
            if req.method=='PATCH':
                writes.append(req.post_data_json)
                child['certificate']=req.post_data_json['certificate']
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
    dialog.locator('thead label.el-checkbox').first.click()
    dialog.get_by_text('开始提取',exact=True).click()
    expect(dialog).to_contain_text('待更新 2 单')
    expect(dialog.get_by_text('需人工核实',exact=True)).to_have_count(2)
    assert not writes
    dialog.get_by_role('button',name='确认更新（2）').click()
    expect(dialog).to_contain_text('已更新 2 单')
    assert len(writes)==2 and all(w['certificate']['category']=='成绩单' for w in writes)
    dialog.get_by_role('button',name='关闭',exact=True).click()
    expect(dialog).to_have_count(0)
    page.get_by_role('button',name='重新提取工作量',exact=True).first.click()
    dialog.get_by_text('开始提取',exact=True).click()
    expect(dialog).to_contain_text('无变化')
    assert not errors,errors
    context.close()


if __name__=='__main__':
    with sync_playwright() as playwright:
        with playwright.chromium.launch(channel='msedge') as browser:
            verify(browser)
            print('PASS: batch, single, preview, confirm, certificate, drag and reset')
