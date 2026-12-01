"""新增母订单隔离：所有业务接口模拟，验证实际提交及跨选项卡保护。"""
import json,re,sys
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
source=Path('tools/verify_translation_submission_ui.py').read_text(encoding='utf-8')
setup=source[source.index('    compiled='):source.index('    with sync_playwright() as p:')]
scope=dict(urlopen=urlopen,re=re,json=json,BASE=BASE,urlparse=urlparse)
exec('def prepare():\n'+setup+'\n    return locals()\n',scope)
state=scope['prepare']()
state['rows'].clear()
state['root'].update(source_file_name='来稿.pdf',project_name='来稿.pdf',sub_orders=[],word_count_matrix={'company':{'words':100}},word_count_sub_order_count=0)
base_form=dict(sourceFileName='来稿.pdf',projectName='来稿.pdf',clientName='测试客户全称',clientShortName='测试客户',contactName='测试联系人',customerType='企业客户',statementRequired=True,serviceContent='翻译',languagePair='中文→韩语',customerRequirementProfessional='无',customerRequirementSpecial='无',originalStoragePath='D:\\测试原文',customerReceptionTime='2026-12-01 09:00:00',customerDeadlineTime='2026-12-02 18:00:00',projectStatus='confirmed',wordCountMatrix={'company':{'words':100}})
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for case in sys.argv[1:] or ['single','restored','multiple','pending-files','pending-folder','supplement','edit']:
  creates=[];updates=[];errors=[]
  def api(route):
   path=urlparse(route.request.url).path
   if path=='/api/business-numbers/reserve':route.fulfill(json={'number':state['root']['order_no'],'token':'test-token'});return
   if path.startswith('/api/business-numbers/'):route.fulfill(json={});return
   if path=='/api/projects/translation/' and route.request.method=='POST':
    creates.append(route.request.post_data_json);route.fulfill(json=state['root']);return
   if path=='/api/projects/translation/p1' and route.request.method in ['PUT','PATCH']:
    updates.append(route.request.post_data_json);route.fulfill(json=state['root']);return
   state['api'](route)
  page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(8000)
  page.on('pageerror',lambda error:errors.append(str(error)))
  page.add_init_script("localStorage.setItem('user_id','qa');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"projects:read\",\"projects:write\"]')")
  if case=='restored':
   draft={'create':{'ownerId':'qa','version':'translation-create-account-v2','savedAt':'2026-12-01T12:00:00+08:00','form':{**base_form,'id':'','createWithSubOrders':True,'wordCountMatrixSource':'suborder_aggregate','wordCountSubOrderCount':1,'pendingSubOrderDetails':{'001':{'languagePair':'中文→英语'}}}}}
   page.add_init_script("localStorage.setItem('form-drafts:translation-project:qa',"+json.dumps(json.dumps(draft,ensure_ascii=False))+")")
  if case=='edit':
   state['root']['mother_split_review']={'required':True,'first_sub_order_id':'s1','first_sub_order_no':state['root']['order_no']+'.001','first_sub_order_name':'留学文件.zip','original_name':'原证明.pdf'}
  page.route(re.compile(r'^http://localhost:3000/api/'),api)
  page.route(BASE+'/five-level-test',lambda route:route.fulfill(content_type='text/html',body=state['html']))
  page.goto(BASE+'/five-level-test')
  page.get_by_role('button',name='编辑' if case=='edit' else '新增项目',exact=True).first.click()
  dialog=page.locator('.project-editor-dialog:visible')
  expect(dialog.get_by_role('tab',name='补充子订单（暂停使用）',exact=True)).to_be_visible()
  expect(dialog.get_by_role('tab',name='进度跟踪（暂停使用）',exact=True)).to_be_visible()
  expect(dialog.locator('.el-form-item').filter(has_text='子订单文件名称')).to_have_count(0)
  if case=='restored':
   expect(dialog.locator('[data-field-key="sourceFileName"] input')).to_have_value('来稿.pdf')
   assert page.evaluate("()=>{let c=document.querySelector('.project-editor-dialog').__vueParentComponent;while(c&&!c.setupState?.form)c=c.parent;return c.setupState.form.createWithSubOrders}")==False
  if case=='edit':
   notice=dialog.locator('.el-alert--warning').filter(has_text='母订单信息需要调整')
   expect(notice).to_contain_text('留学文件.zip');expect(notice).to_contain_text('不代表保存失败')
   dialog.get_by_text('已核对并调整母订单名称及上述项目内容，随本次保存确认',exact=True).click()
  page.evaluate("""values=>{let c=document.querySelector('.project-editor-dialog').__vueParentComponent;while(c&&!c.setupState?.form)c=c.parent;window.editorState=c.setupState;Object.assign(editorState.form,values)}""",base_form)
  if case in ['single','multiple']:
   page.evaluate("""multiple=>Object.assign(editorState.form,{createWithSubOrders:true,initialSubOrderNamesText:'',initialSubOrderNames:['旧文件.pdf'],pendingSubOrderDetails:{'001':{languagePair:'中文→英语',wordCountMatrix:{company:{words:80}}},'001.001':{languagePair:'中文→日语'}},languagePair:multiple?'中文→韩语；中文→法语':'中文→韩语'})""",case=='multiple')
  if case in ['pending-files','supplement']:
   page.evaluate("()=>Object.assign(editorState.form,{createWithSubOrders:true,initialSubOrderNamesText:'补充.pdf',pendingSubOrderDetails:{'001':{wordCountMatrix:{company:{words:100}}}}})")
  if case=='pending-folder':
   page.evaluate("()=>Object.assign(editorState.form,{createWithSubOrders:true,pendingFolderImport:{rootPath:'D:\\\\测试原文',entries:[{relativePath:'测试原文',files:['a.pdf']}]}})")
  if case=='supplement':dialog.get_by_role('tab',name='补充子订单（暂停使用）',exact=True).click()
  dialog.get_by_role('button',name='保存',exact=True).click()
  if case in ['pending-files','pending-folder']:
   target='补充子订单（暂停使用）' if case=='pending-files' else '新增母子订单'
   expect(dialog.get_by_role('tab',name=target,exact=True)).to_have_attribute('aria-selected','true')
   assert not creates
   value=page.evaluate("()=>editorState.form.initialSubOrderNamesText" if case=='pending-files' else "()=>editorState.form.pendingFolderImport.rootPath")
   assert value==('补充.pdf' if case=='pending-files' else 'D:\\测试原文'),value
  else:
   if case in ['multiple','supplement']:
    pending=page.locator('.pending-suborder-manager:visible');expect(pending).to_be_visible()
    if case=='multiple':
     expect(pending).to_contain_text('韩语');expect(pending).to_contain_text('法语')
    pending.get_by_role('button',name='确认子订单资料' if case=='multiple' else '汇总至母订单并确认',exact=True).click()
   try:expect(dialog).not_to_be_visible(timeout=15000)
   except:
    print('FAIL',case,'CREATES',creates,'UPDATES',updates,'TEXT',page.locator('body').inner_text()[-2200:],'ERRORS',errors,flush=True);raise
   if case=='edit':assert len(updates)==1 and not creates and updates[0]['mother_split_reviewed']
   else:
    assert len(creates)==1,creates
    payload=creates[0]
    if case in ['single','restored']:
     assert not payload.get('initial_sub_order_names') and not payload.get('initial_sub_order_details') and not payload.get('initial_folder_import'),payload
    if case=='multiple':
     assert not payload.get('initial_sub_order_names') and not payload.get('initial_folder_import'),payload
     details=payload['initial_sub_order_details']
     assert set(details)=={'001','002'},details
     assert [details[key]['language_pair'] for key in ['001','002']]==['中文→韩语','中文→法语'],details
    if case=='supplement':assert payload['initial_sub_order_names']==['补充.pdf'],payload
  assert not errors,errors
  print(case,'PASS',flush=True);page.close()
 browser.close()
