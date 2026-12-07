"""真实咨询窗口，所有业务接口全模拟；不访问现有业务数据。"""
import json,re,sys
from pathlib import Path
from urllib.parse import parse_qs,urlparse
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
source=Path('tools/verify_consultation_pagination_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled ='):source.index('    with sync_playwright() as playwright:')]
scope=dict(urlopen=urlopen,re=re,json=json,BASE=BASE,urlparse=urlparse,parse_qs=parse_qs)
exec('def prepare():\n'+setup+'\n    return locals()\n',scope)
state=scope['prepare']()
ROOT=r'\\qa-server\share\资料'
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for case in sys.argv[1:] or ['missing-contact','unprepared-confirm','unprepared-save','single-convert','folder-save','converted','small','customer-defaults']:
  writes=[];errors=[];rows=[];api_calls=[]
  if case=='large-directory':
   plan={'version':1,'mode':'folder','source_path':ROOT,'source_file_name':'资料','extracted':True,'folder_import':{'root_path':ROOT,'source_kind':'local','entries':[{'relative_path':'资料','files':['文件'+str(index)+'.pdf' for index in range(120)]}]},'sub_order_details':{f'{index+1:03d}':{'word_count_matrix':{'company':{'words':index}}} for index in range(120)}}
   rows=[{'id':'c1','consultation_code':'EQ-261201-018','client_short_name':'客户','consultation_type':'笔译项目','status':'success','project_intake':{'translation_draft':plan,'language_pair':'中文→英语'}}]
  if case=='confirmed-unlinked':rows=[{'id':'c1','consultation_code':'EQ-261201-018','client_short_name':'客户','consultation_type':'笔译项目','status':'success','translation_project_id':None}]
  if case=='converted':rows=[{'id':'c1','consultation_code':'EQ-261201-001','client_short_name':'客户','consultation_type':'笔译项目','status':'success','translation_project_id':'p1','project_intake':{'translation_draft':{'version':1,'mode':'single','source_path':ROOT+'\\a.pdf','source_file_name':'a.pdf','extracted':True,'conversion':{'order_no':'TP-261201-101','orders':[{'temporary_order_no':'EQ/TP-261201-001','order_no':'TP-261201-101','project_name':'a.pdf'}]}}}}]
  def api(route):
   request=route.request;path=urlparse(request.url).path;data=[];api_calls.append((request.method,path))
   if path=='/api/consultations/page':data={'items':rows,'total':len(rows)}
   elif path=='/api/business-numbers/reserve':data={'token':'mock-'+request.post_data_json['kind'],'number':'EQ-261201-001' if request.post_data_json['kind']=='consultation' else 'TP-261201-101'}
   elif path.startswith('/api/business-numbers/'):data={}
   elif path=='/api/users/':data=[{'id':'qa','full_name':'测试人员','email':'qa@example.test','is_active':True},{'id':'qa2','full_name':'另一位测试人员','email':'qa2@example.test','is_active':True,'department':'客户部'}]
   elif path=='/api/consultations/translation-chat/audience':data={'audience':[{'value':'user:u2','label':'测试提醒人员'}]}
   elif path.endswith('/statement-preference'):data={'statement_default':'unknown'}
   elif path=='/api/document-word-count/single-path':data={'name':'原文.pdf','job_id':'single-job'}
   elif path=='/api/document-word-count/jobs/single-job':data={'status':'completed','files':[{'name':'原文.pdf','status':'counted','words':100,'characters_no_spaces':120,'cjk_chars_korean_words':90}]}
   elif path=='/api/consultations/translation-folder/tree':data={'storage_path':ROOT,'folder_entries':[{'relative_path':'资料','files':['a.pdf']},{'relative_path':'资料/二级','files':['b.docx']}]}
   elif path=='/api/document-word-count/discover':data={'files':[{'relative_path':'a.pdf','size':100},{'relative_path':'二级/b.docx','size':100}]}
   elif path=='/api/document-word-count/paths':data={'job_id':'folder-job'}
   elif path=='/api/document-word-count/jobs/folder-job':data={'status':'completed','files':[{'name':name,'status':'counted','words':count,'characters_no_spaces':count,'cjk_chars_korean_words':count} for name,count in [('a.pdf',100),('二级/b.docx',200)]]}
   elif path=='/api/consultations/' and request.method=='POST':
    payload=request.post_data_json;writes.append((path,payload));data={**payload,'id':'c1','consultation_code':'EQ-261201-001'};rows[:]=[data]
   elif path=='/api/consultations/confirmation-preview':
    payload=request.post_data_json;draft=payload.get('project_intake',{}).get('translation_draft',{})
    data={'project_type':'translation','order_no':'TP-261201-101','project_name':draft.get('source_file_name'),'client_short_name':'客户','language_pair':'中文→英语','customer_deadline_time':'2026-12-02T18:00:00+08:00','sub_order_count':0,'subject_parts':[],'email_subject_preview':'TP-261201-101，客户，中译英','missing_fields':[],'to_users':[{'user_id':'qa','display_name':'测试人员','email':'qa@example.test'}],'cc_users':[],'email_body':'原文路径：'+draft.get('source_path','')+'\n报价明细\n客户要求','can_send':True,'blocking_reasons':[],'sender_mode':'system','sender_verified':True}
   elif path in ['/api/consultations/confirm','/api/consultations/c1/confirm']:
    payload=request.post_data_json;writes.append((path,payload));data={'consultation':{'id':'c1','consultation_code':'EQ-261201-001'},'project_id':'p1','project_type':'translation','order_no':'TP-261201-101','mail':{'id':'m1','status':'sent'},'chat':{'room_id':'room1'},'delivery_errors':[]}
    if case=='chat-timeout':
     rows[:]=[{'id':'c1','consultation_code':'EQ-261201-001','translation_project_id':'p1','project_intake':payload['consultation']['project_intake']}]
     route.abort('timedout');return
   elif path=='/api/consultations/c1/work-report':data={'consultation_id':'c1','report_date':'2026-12-01','task_name':'客户咨询','progress_content':'咨询对接','completed':True}
   elif path=='/api/consultations/c1':data=rows[0]
   elif '/editor-drafts' in path:data={'payload':None,'revision':0}
   route.fulfill(json=data)
  context=browser.new_context(viewport={'width':1600,'height':1000})
  context.add_init_script("localStorage.setItem('user_id','qa');localStorage.setItem('user_roles','[]');localStorage.setItem('user_permissions','[\"consultations:read\",\"consultations:write\"]')")
  context.route(BASE+'/api/**',api)
  context.route('**/editor-drafts/**',lambda route:route.fulfill(json={}))
  context.route(BASE+'/consultation-pagination-test',lambda route:route.fulfill(content_type='text/html',body=state['html']))
  page=context.new_page();page.set_default_timeout(12000);page.on('pageerror',lambda error:(errors.append(str(error)),print('PAGEERROR',str(error),flush=True)))
  page.goto(BASE+'/consultation-pagination-test')
  page.wait_for_timeout(1000)
  if errors:raise AssertionError(errors)
  page.get_by_role('button',name='编辑' if case in ['converted','confirmed-unlinked','large-directory'] else '新增咨询',exact=True).first.click()
  editor=page.locator('.consultation-dialog:visible')
  if case=='converted':
   expect(editor).to_contain_text('已转到笔译 TP-261201-101')
   expect(editor.get_by_role('textbox',name='临时订单号',exact=True)).to_have_value('EQ/TP-261201-001')
   assert not writes
   context.close();print(case,'PASS',flush=True);continue
  page.evaluate("""()=>{let c=document.querySelector('.consultation-dialog').__vueParentComponent;while(c&&!c.setupState?.form)c=c.parent;window.consultationState=c.setupState;Object.assign(c.setupState.form,{client_name:'测试客户全称',client_short_name:'客户',consultation_type:'笔译项目',consultation_method:'email',client_source:'邮件',consultation_description:'咨询需求',status:'following',contact_people:[{name:'联系人',contact_method:'',description:''}]});Object.assign(c.setupState.form.project_intake,{service_content:'翻译',language_pair:'中文→英语',customer_deadline_time:'2026-12-02T18:00:00'})}""")
  draft=editor.locator('.consultation-translation-orders')
  expect(draft.get_by_role('textbox',name='临时订单号',exact=True)).to_have_value('EQ/TP-261201-018' if case in ['confirmed-unlinked','large-directory'] else 'EQ/TP-261201-001')
  if case=='missing-contact':
   page.get_by_role('textbox',name='客户联系人1',exact=True).fill('')
   editor.get_by_role('button',name='保存',exact=True).click()
   expect(editor.locator('.el-form-item__error').filter(has_text='请填写联系人姓名')).to_be_visible()
   assert not writes
  elif case=='unprepared-confirm':
   page.evaluate("()=>consultationState.form.status='success'")
   editor.get_by_role('button',name='保存',exact=True).click()
   expect(page.get_by_role('dialog').filter(has_text='建项准备')).to_contain_text('项目名称')
   expect(editor.locator('.el-form-item.is-error')).to_have_count(0)
   expect(page.locator('.consultation-confirmation-dialog:visible')).to_have_count(0)
   assert not writes
  elif case=='customer-defaults':
   page.evaluate("()=>{consultationState.clientDetailCache.ca={customer_type:'企业客户'};consultationState.form.client_id='ca'}")
   type_field=draft.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^客户类型$')))
   expect(type_field).to_contain_text('企业客户')
   page.evaluate("()=>{consultationState.availableSubClients.push({id:'sc1',customer_type:'个人客户'});consultationState.form.sub_client_id='sc1'}")
   expect(type_field).to_contain_text('个人客户')
   expect(draft.get_by_role('radio',name='不需要',exact=True)).to_be_checked()
  elif case=='small':
   page.set_viewport_size({'width':480,'height':840})
   expect(draft.get_by_role('textbox',name='原文路径',exact=True)).to_be_visible()
   box=editor.bounding_box();footer=editor.locator('.el-dialog__footer').bounding_box()
   assert box['width']<=480 and footer['y']+footer['height']<=842,(box,footer)
  elif case in ['optional-confirm','chat-only','chat-timeout']:
   draft.get_by_role('textbox',name='项目名称（文件名）',exact=True).fill('手工项目名称')
   editor.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^咨询状态$'))).locator('.el-select__wrapper').click()
   page.get_by_role('option',name='已确认',exact=True).click()
   alert=page.get_by_role('dialog').filter(has_text='已确认 · 建项准备')
   expect(alert).to_contain_text('未标星内容可暂不填写')
   alert.get_by_role('button',name='知道了',exact=True).click()
   editor.get_by_role('button',name='保存',exact=True).click()
   confirm=page.locator('.consultation-confirmation-dialog:visible')
   expect(confirm).to_be_visible()
   expect(confirm.get_by_role('textbox',name=re.compile('(项目名称|文件名称)$'))).to_have_value('手工项目名称')
   expect(editor.locator('.el-form-item.is-error')).to_have_count(0)
   if case=='chat-only':
    page.wait_for_function('()=>!consultationState.confirmationPreviewLoading')
    page.evaluate("()=>Object.assign(consultationState.confirmationForm,{projectName:'',managerContact:'',toUserIds:[],ccUserIds:[],emailSubject:'',emailBody:'',emailBodyHtml:''})")
    confirm.get_by_role('button',name='确认建项并发送会话',exact=True).click()
    expect(confirm.locator('.el-dialog__footer .el-alert')).to_contain_text('请输入项目名称')
    assert not writes
    page.evaluate("()=>consultationState.confirmationForm.projectName='手工项目名称'")
   confirm.get_by_role('button',name='确认建项并发送会话' if case in ['chat-only','chat-timeout'] else '只建项（不发邮件）',exact=True).click()
   if case=='chat-timeout':
    expect(confirm.locator('.el-dialog__footer .el-alert')).to_contain_text('已生成')
    expect(confirm.locator('.el-dialog__footer .el-alert')).to_contain_text('发送结果尚未确认')
    expect(confirm.get_by_role('button',name='确认建项并发送会话',exact=True)).to_be_disabled()
    expect(confirm.get_by_role('button',name='查看已生成项目',exact=True)).to_be_visible()
    assert len(writes)==1,writes
    assert not errors,errors
    context.close();print(case,'PASS',flush=True);continue
   expect(confirm).not_to_be_visible()
   payload=next(payload for path,payload in writes if path=='/api/consultations/confirm')
   assert payload['confirmation']['project_intake']['translation_draft']['source_path']==''
   assert payload['confirmation']['project_intake']['translation_draft']['customer_type'] is None
   if case=='chat-only':
    assert payload['confirmation']['send_project_chat'] is True
    assert payload['confirmation']['to_user_ids']==[] and payload['confirmation']['email_body'] is None
  elif case=='confirmed-unlinked':
   draft.get_by_role('textbox',name='项目名称（文件名）',exact=True).fill('已确认但尚未建项')
   page.evaluate("()=>consultationState.form.status='success'")
   editor.get_by_role('button',name='保存',exact=True).click()
   confirm=page.locator('.consultation-confirmation-dialog:visible')
   expect(confirm).to_be_visible()
   assert ('POST','/api/consultations/confirmation-preview') in api_calls
   assert not any(path=='/api/consultations/' for path,payload in writes)
   confirm.get_by_role('button',name='取消',exact=True).click()
   expect(confirm).not_to_be_visible()
   editor.get_by_role('button',name='保存',exact=True).click()
   expect(confirm).to_be_visible()
   confirm.get_by_role('button',name='只建项（不发邮件）',exact=True).click()
   expect(confirm).not_to_be_visible()
   expect(editor).not_to_be_visible()
   submitted=next(payload for path,payload in writes if path=='/api/consultations/c1/confirm')
   assert submitted['consultation']['status']=='success'
   assert submitted['consultation']['project_intake']['translation_draft']['source_file_name']=='已确认但尚未建项'
  elif case=='large-directory':
   page.evaluate("()=>{const snapshot=JSON.parse(JSON.stringify(consultationState.form.project_intake.translation_draft));snapshot.folder_import=JSON.parse(JSON.stringify(snapshot.folder_import));consultationState.form.project_intake.translation_draft=snapshot;consultationState.form.status='success'}")
   start=page.evaluate('performance.now()')
   editor.get_by_role('button',name='保存',exact=True).click()
   confirm=page.locator('.consultation-confirmation-dialog:visible')
   expect(confirm).to_be_visible()
   elapsed=page.evaluate('performance.now()')-start
   assert elapsed<5000,elapsed
   print('120 file save ms',round(elapsed),flush=True)
  elif case=='unprepared-save':
   editor.get_by_role('button',name='保存',exact=True).click()
   try:expect(editor).not_to_be_visible(timeout=15000)
   except:
    print('FAILED_SAVE',case,'WRITES',writes,'TEXT',page.locator('body').inner_text()[-2000:],flush=True);raise
   assert len(writes)==1 and writes[0][0]=='/api/consultations/',writes
   assert not writes[0][1]['project_intake']['translation_draft']['extracted']
  elif case=='single-convert':
   draft.get_by_role('textbox',name='原文路径',exact=True).fill(ROOT+'\\原文.pdf')
   draft.get_by_role('button',name='提取文件名与工作量',exact=True).click()
   expect(draft.get_by_role('textbox',name='项目名称（文件名）',exact=True)).to_have_value('原文.pdf')
   draft.get_by_role('textbox',name='项目名称（文件名）',exact=True).fill('原文修订.pdf')
   draft.get_by_role('button',name='展开工作量统计',exact=True).click()
   matrix=page.locator('.word-count-matrix-popper:visible');matrix.get_by_role('spinbutton',name='我司统计-字数',exact=True).fill('123');matrix.get_by_role('button',name='关闭',exact=True).click()
   draft.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^客户类型$'))).locator('.el-select__wrapper').click();page.get_by_role('option',name='个人客户',exact=True).click()
   draft.get_by_role('button',name='填写报价明细、合计及备注',exact=True).click()
   quote=page.locator('.customer-quotation-dialog:visible')
   quote.get_by_role('spinbutton',name='数量',exact=True).fill('10');quote.get_by_role('spinbutton',name='单价',exact=True).fill('20')
   quote.get_by_role('textbox',name='说明/报价条件',exact=True).fill('报价备注')
   quote.get_by_role('button',name='应用到项目',exact=True).click();expect(quote).not_to_be_visible()
   draft.get_by_role('textbox',name='补充说明',exact=True).fill('项目补充说明')
   page.evaluate("()=>consultationState.form.status='success'")
   editor.get_by_role('button',name='保存',exact=True).click()
   confirm=page.locator('.consultation-confirmation-dialog:visible');expect(confirm).to_be_visible()
   before=confirm.bounding_box();header=confirm.locator('.el-dialog__header').bounding_box()
   page.mouse.move(header['x']+200,header['y']+15);page.mouse.down();page.mouse.move(header['x']+230,header['y']+35,steps=4);page.mouse.up()
   after=confirm.bounding_box();footer=confirm.locator('.el-dialog__footer').bounding_box()
   assert after['y']!=before['y'] and after['x']>=0 and footer['y']+footer['height']<=1002,(before,after,footer)
   expect(confirm).to_contain_text('不需要')
   expect(confirm.get_by_role('textbox',name=re.compile('(项目名称|文件名称)$'))).to_have_value('原文修订.pdf')
   confirm.get_by_role('textbox',name='客户专业要求',exact=True).fill('专业要求')
   confirm.get_by_role('textbox',name='客户特殊要求',exact=True).fill('特殊要求')
   confirm.get_by_role('button',name='会话补充 @',exact=True).click()
   picker=page.locator('.el-popover:visible').filter(has_text='补充本次发送会话')
   picker.locator('.el-select__wrapper').click();page.get_by_role('option',name='测试提醒人员',exact=True).click()
   confirm.locator('.el-dialog__header').click()
   confirm.get_by_role('button',name='确认建项并发送会话和邮件',exact=True).click()
   expect(confirm).not_to_be_visible(timeout=15000)
   payload=next(payload for path,payload in writes if path=='/api/consultations/confirm')
   fields=payload['confirmation'];assert fields['send_project_chat'] and fields['chat_request_key'] and fields['chat_audience']==['user:u2'],fields
   plan=fields['project_intake'];assert plan['translation_draft']['source_file_name']=='原文修订.pdf'
   assert plan['word_count_matrix']['company']['words']==123,plan
   assert plan['translation_draft']['quotation_draft']['notes']=='报价备注'
   assert plan['customer_requirement_special']=='特殊要求'
  elif case=='folder-save':
   draft.get_by_role('tab',name='新增（临时）母子订单',exact=True).click()
   draft.get_by_role('button',name='读取路径',exact=True).click()
   folder=page.locator('.suborder-batch-create-dialog:visible')
   folder.get_by_placeholder('请输入企业 UNC 共享文件夹路径',exact=True).fill(ROOT)
   folder.get_by_role('button',name='读取共享文件夹',exact=True).click()
   apply=folder.get_by_role('button',name='应用到新增表单',exact=True)
   expect(apply).to_be_enabled(timeout=15000);apply.click();expect(folder).not_to_be_visible()
   expect(draft).to_contain_text('EQ/TP-261201-001.002.001')
   expect(draft.get_by_role('textbox',name='项目名称（文件名）',exact=True)).to_have_value('资料')
   draft.get_by_role('button',name='登记 EQ/TP-261201-001.002.001 工作量',exact=True).click()
   manager=page.locator('.pending-suborder-manager:visible')
   expect(manager).to_be_visible()
   expect(manager.locator('tbody tr')).to_have_count(3)
   expect(manager.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile('^编辑子订单$')))).to_contain_text('EQ/TP-261201-001.002.001 / b.docx')
   manager.get_by_role('textbox',name='EQ/TP-261201-001.002.001 我司统计',exact=True).fill('333')
   manager.get_by_role('textbox',name='EQ/TP-261201-001.002.001 我司统计',exact=True).press('Tab')
   manager.get_by_role('button',name='汇总至母订单并确认',exact=True).click()
   expect(manager).not_to_be_visible()
   draft.get_by_role('button',name='登记 EQ/TP-261201-001.002.001 工作量',exact=True).click()
   expect(manager.get_by_role('textbox',name='EQ/TP-261201-001.002.001 我司统计',exact=True)).to_have_value('333')
   manager.get_by_role('button',name='返回母订单',exact=True).click()
   expect(manager).not_to_be_visible()
   editor.get_by_role('button',name='保存',exact=True).click()
   try:expect(editor).not_to_be_visible(timeout=15000)
   except:
    print('FAILED_SAVE',case,'WRITES',writes,'TEXT',page.locator('body').inner_text()[-2000:],flush=True);raise
   plan=writes[0][1]['project_intake']['translation_draft']
   assert plan['mode']=='folder' and plan['extracted'] and plan['sub_order_details']['002.001']['word_count_matrix']['company']['words']==333,plan
  assert not any(method=='POST' and (path.startswith('/api/projects/translation') or path=='/api/sub-orders/folders/import') for method,path in api_calls),api_calls
  assert not errors,errors
  context.close();print(case,'PASS',flush=True)
 browser.close()
