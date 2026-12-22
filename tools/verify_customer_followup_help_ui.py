"""客户跟进双向同步、附件与帮助截图；所有业务接口拦截为演示数据。"""
import io,json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse,quote
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'frontend/public/help/20261210'
OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/ClientFollowUpActions.vue').read().decode()).group(1)
router=re.search(r'from ["\']([^"\']*vue-router[^"\']*)',urlopen(BASE+'/src/views/client/Clients.vue').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/common.css"><style>body{font-family:Arial,"Microsoft YaHei",sans-serif;color:#334155;margin:20px}h2{font-size:20px}small.demo{color:#64748b}</style><div id="app"></div><script type="module">
import {createApp,h,ref,provide} from VUE;import {createRouter,createMemoryHistory} from ROUTER;import Actions from '/src/components/common/ClientFollowUpActions.vue';import Annual from '/src/views/schedule/components/AnnualLeavePanel.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
const mode=ref('actions');window.followupHelpDemo={setMode:value=>mode.value=value};const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});
createApp({setup(){provide('attendance-department-display',{grouped:ref(true),collapsible:ref(true)});return()=>[h('h2',mode.value==='actions'?'客户管理 · 客户跟进':'人事管理 · 年假汇总'),h('small',{class:'demo'},'操作演示数据，不涉及实际客户、人员或业务记录'),mode.value==='actions'?h(Actions,{canWrite:true}):h(Annual,{admin:true})]}}).use(router).component('DraggableFormDialog',Dialog).mount('#app');</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('from ROUTER','from '+json.dumps(router))
staff=[dict(id='u1',name='演示主负责人'),dict(id='u2',name='演示二级负责人'),dict(id='u3',name='演示三级负责人')]
items=[dict(id='i'+str(i),client_id='c'+str(i),client_short_name='演示客户'+str(i),client_name='演示客户全称'+str(i),client_code='CL-DEMO-'+str(i),customer_description='客户近期有新增翻译需求，需确认交付安排。',content='已电话联系，等待客户确认。',followed_by='演示主负责人',followed_on='2026-12-10',followed_at='2026-12-10T10:00:00+08:00',revision=1) for i in range(1,7)]
nodes=[dict(id='n1',user_id='u1',name=staff[0]['name'],parent_id=None),dict(id='n2',user_id='u2',name=staff[1]['name'],parent_id='n1'),dict(id='n3',user_id='u3',name=staff[2]['name'],parent_id='n2')]
# 持久业务层级是主负责人 → 一级 → 二级，结构小窗按层次显示主/二/三级。
nodes=[dict(id='n1',user_id='u1',name=staff[0]['name'],parent_id=None),dict(id='n2',user_id='u2',name=staff[1]['name'],parent_id='n1'),dict(id='n3',user_id='u3',name=staff[2]['name'],parent_id=None)]
action=dict(id='a',action_name='十二月客户回访',action_description='核对客户近期需求、确认合作时间，并逐项记录本次联系结果。',action_date='2026-12-10',responsible_id='u1',responsible_name=staff[0]['name'],revision=1,first_level_names='、'.join([staff[0]['name'],staff[2]['name']]),second_level_names=staff[1]['name'],client_count=len(items),items=items,created_by_name=staff[0]['name'],created_at='2026-12-10T09:00:00+08:00',plan=dict(nodes=nodes,assignments={'i1':'n2','i2':'n3'},revision=1),current_user_id='u1',current_user_name=staff[0]['name'])
deleted=False;events=[];image_id='11111111-1111-4111-8111-111111111111';file_id='22222222-2222-4222-8222-222222222222'
image=Image.new('RGB',(420,120),'#eef5ff');draw=ImageDraw.Draw(image);draw.rectangle((10,10,410,110),outline='#496888',width=2);draw.text((30,35),'DEMO CUSTOMER REQUIREMENTS',fill='#334155');draw.text((30,65),'Project brief / timeline / delivery format',fill='#496888');buf=io.BytesIO();image.save(buf,format='PNG');png=buf.getvalue()
people=[dict(id='p'+str(i),name='演示人员'+str(i),username='demo'+str(i),department_name='销售部' if i<24 else '行政与财务部' if i<27 else '项目部',annual_leave_days=5,used_days=1,reserved_days=0,remaining_days=4,wage_minutes=0,makeup_required_minutes=0,history=[],entries=[]) for i in range(30)]
def mock(route):
 global deleted
 path=urlparse(route.request.url).path;method=route.request.method
 if '/editor-screenshots/' in path and method=='GET':
  is_file=path.endswith(file_id);route.fulfill(body=b'%PDF-1.4\n%demo file' if is_file else png,content_type='application/pdf' if is_file else 'image/png',headers={'x-editor-attachment-name':quote('演示需求说明.pdf')} if is_file else {});return
 if '/editor-screenshots' in path and method=='POST':result=dict(reference='screenshot://'+(file_id if path.endswith('/file') else image_id)+'#'+'a'*64)
 elif '/follow-up-actions/a/items/' in path and method=='PUT':
  row=next(row for row in items if row['id']==path.split('/')[-1]);before=dict(row);row.update(route.request.post_data_json);row['revision']+=1;events.append(dict(before=before,after=dict(row),actor_name='演示修改人',created_at='2026-12-10T11:00:00+08:00'));result={'revision':row['revision']}
 elif path.endswith('/deleted/a'):result=dict(action_id='a',action_date=action['action_date'],responsible_name=action['responsible_name'],client_count=len(items),deleted_by_name='演示删除人',deleted_at='2026-12-10T12:00:00+08:00',snapshot=dict(action,history=events))
 elif path.endswith('/deleted'):result=dict(items=[dict(action_id='a',action_date=action['action_date'],responsible_name=action['responsible_name'],client_count=len(items),deleted_by_name='演示删除人',deleted_at='2026-12-10T12:00:00+08:00')],total=1)
 elif path.endswith('/match'):result=dict(items=[dict(input='演示客户',candidates=[dict(row,id=row['client_id']) for row in items[:2]])])
 elif path.endswith('/a'):result=action
 elif re.search(r'/clients/c\d/follow-ups$',path):
  row=next(row for row in items if row['client_id']==path.split('/')[-2]);result=dict(items=[dict(row,source='action',action_id='a',action_date=action['action_date'],responsible_name=action['responsible_name'],action_name=action['action_name'],action_description=action['action_description'])],total=1,defaults=dict(followed_by=staff[0]['name']))
 elif re.search(r'/clients/c\d$',path):
  row=next(row for row in items if row['client_id']==path.split('/')[-1]);result=dict(id=row['client_id'],client_code=row['client_code'],client_short_name=row['client_short_name'],client_name=row['client_name'],contact_people=[],contact_names=[],sub_clients=[],customer_type='enterprise',client_status='cooperating')
 elif '/follow-up-actions' in path:result=dict(items=[action],total=1,staff_options=staff,defaults=dict(responsible_id='u1',user_id='u1'))
 elif '/annual-leave' in path:result=dict(people=people)
 elif '/draft' in path:result=None
 else:result=[]
 route.fulfill(json=result)
def shot(locator,name):locator.screenshot(path=str(OUT/(name+'.png')),animations='disabled')
def run():
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1760,'height':1120},service_workers='block')
  page.add_init_script("localStorage.setItem('user_roles',JSON.stringify(['admin']));localStorage.setItem('user_id','u1');localStorage.setItem('user_name','演示主负责人');")
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/followup-help-check',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=html));page.route(re.compile(r'^http://localhost:3000/api/'),mock);page.goto(BASE+'/followup-help-check')
  expect(page.get_by_role('button',name='更多操作',exact=True)).to_be_visible();shot(page.locator('#app'),'customer-followup-actions')
  page.get_by_role('button',name='更多操作',exact=True).click();shot(page.locator('.el-dropdown__popper:visible'),'customer-followup-menu');page.keyboard.press('Escape')
  page.get_by_role('button',name='新增客户跟进行动',exact=True).click();dialog=page.locator('.el-dialog:visible');dialog.get_by_placeholder('行动名称（选填）').fill('十二月客户回访');dialog.get_by_placeholder('请输入行动说明').fill(action['action_description']);shot(dialog,'customer-followup-create');dialog.get_by_role('button',name='取消',exact=True).click()
  page.get_by_role('button',name='更多操作',exact=True).click();page.get_by_text('添加客户与编辑',exact=True).click();dialog=page.locator('.el-dialog:visible');expect(dialog.locator('[data-region]')).to_have_count(4);shot(dialog.locator('.follow-up-board'),'customer-followup-board')
  dialog.get_by_role('button',name='查看负责人结构',exact=True).click();tree=page.locator('.el-dialog:visible').filter(has=page.locator('.el-tree'));shot(tree,'customer-followup-structure');tree.get_by_role('button',name='关闭',exact=True).click()
  dialog=page.locator('.el-dialog:visible').filter(has=page.locator('.follow-up-board'));dialog.get_by_placeholder('请粘贴客户名单，一个客户一行').fill('演示客户');dialog.get_by_role('button',name='匹配客户',exact=True).click();expect(dialog.locator('.follow-up-matcher .el-table__body tr')).to_have_count(1);shot(dialog.locator('.follow-up-matcher'),'customer-followup-match');dialog.locator('.el-dialog__footer').get_by_role('button',name='保存',exact=True).click()
  page.get_by_role('button',name='更多操作',exact=True).click();page.get_by_role('menuitem',name='填写跟进情况',exact=True).click();report=page.locator('.follow-up-report-dialog:visible');expect(report.get_by_role('button',name='演示客户1',exact=True)).to_be_visible();shot(report,'customer-followup-report')
  report.get_by_role('button',name='演示客户1',exact=True).click();client=page.locator('.client-form-dialog:visible');expect(client.get_by_role('tab',name='基本信息',exact=True)).to_have_attribute('aria-selected','true');client.get_by_role('button',name='最大化窗口',exact=True).click();client.get_by_role('tab',name='客户跟进',exact=True).click();profile=client.locator('.client-follow-ups');expect(profile.get_by_text('主负责人',exact=True)).to_be_visible();shot(profile,'customer-followup-profile')
  profile.get_by_role('button',name=re.compile('客户跟进行动')).click();pop=page.locator('.follow-up-action-details-popover:visible');expect(pop.get_by_text(action['action_description'],exact=True)).to_be_visible();shot(pop,'customer-followup-details');client.locator('.dialog-field-search-header__title').click()
  profile.get_by_role('button',name='演示主负责人',exact=True).click();pop=page.locator('.follow-up-action-details-popover:visible');expect(pop.get_by_text('三级负责人：演示二级负责人',exact=True)).to_be_visible();shot(pop,'customer-followup-owner-tree');client.locator('.dialog-field-search-header__title').click()
  note=profile.get_by_role('textbox',name='客户情况说明 i1',exact=True);note.fill('客户档案更新的情况说明。');cell=note.locator('xpath=ancestor::div[contains(@class,"app-screenshot-input")][1]');cell.locator('input[type=file]').first.set_input_files(dict(name='需求截图.png',mimeType='image/png',buffer=png));expect(cell.locator('.el-image img')).to_be_visible();cell.locator('input[aria-label="上传附件"]').set_input_files(dict(name='演示需求说明.pdf',mimeType='application/pdf',buffer=b'%PDF-1.4\n%demo'));expect(cell.get_by_text('下载 演示需求说明.pdf',exact=True)).to_be_visible()
  profile.get_by_role('textbox',name='跟进情况 i1',exact=True).fill('已同步客户补充资料，等待确认。');shot(profile,'customer-followup-attachments');profile.get_by_role('button',name='保存客户跟进',exact=True).click();expect(page.get_by_text('客户跟进已保存并同步',exact=True)).to_be_visible();expect(profile.get_by_role('button',name='保存客户跟进',exact=True)).to_be_disabled();assert 'screenshot://' in items[0]['customer_description'],items[0]
  client.get_by_role('button',name='关闭窗口',exact=True).click();report=page.locator('.follow-up-report-dialog:visible');field=report.get_by_role('textbox',name='演示客户1客户情况说明',exact=True);expect(field).to_have_value(re.compile('客户档案更新的情况说明'))
  report.get_by_role('textbox',name='演示客户1跟进情况说明',exact=True).fill('主页面更新的跟进内容。');report.locator('.el-dialog__footer').get_by_role('button',name='保存',exact=True).click();expect(page.locator('.follow-up-report-dialog:visible')).to_have_count(0)
  page.get_by_role('button',name='更多操作',exact=True).click();page.get_by_text('添加客户与编辑',exact=True).click();editor=page.locator('.el-dialog:visible');editor.locator('[data-customer="i1"]').get_by_role('button',name='客户情况',exact=True).click();client=page.locator('.client-form-dialog:visible');client.get_by_role('tab',name='客户跟进',exact=True).click();expect(client.get_by_role('textbox',name='跟进情况 i1',exact=True)).to_have_value('主页面更新的跟进内容。');client.get_by_role('button',name='关闭窗口',exact=True).click();editor.locator('.el-dialog__footer').get_by_role('button',name='保存',exact=True).click()
  page.get_by_role('button',name='删除记录',exact=True).click();deleted_dialog=page.locator('.el-dialog:visible');deleted_dialog.get_by_role('button',name='查看详情',exact=True).click();expect(page.locator('.deleted-action-detail')).to_contain_text('十二月客户回访');shot(page.locator('.deleted-followup-popover:visible'),'customer-followup-deleted');deleted_dialog.locator('.el-dialog__title').click();deleted_dialog.get_by_role('button',name='关闭',exact=True).click()
  page.evaluate("followupHelpDemo.setMode('annual')");expect(page.get_by_role('button',name=re.compile('行政与财务部')).first).to_be_visible();shot(page.locator('.annual-leave-panel'),'annual-all-departments');group=page.locator('.department-paged-list__group').filter(has=page.get_by_role('button',name=re.compile('销售部'))).first;group.get_by_role('button',name=re.compile('销售部')).click();expect(group.locator('.el-pagination')).to_be_visible();group.locator('.el-pager li.number').filter(has_text=re.compile('^2$')).click();shot(page.locator('.annual-leave-panel'),'annual-department-pagination')
  assert not errors,errors;browser.close()
 print('PASS linked two-way notes and attachment upload/download, detail/tree popovers; captured 14 help screenshots')
if __name__=='__main__':run()
