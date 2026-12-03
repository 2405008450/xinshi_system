"""四类项目日期控件的新增/编辑、原因校验、取号、记录及嵌套窗口；所有API隔离。"""
import json,re
from pathlib import Path
from urllib.parse import urlparse,unquote
from urllib.request import urlopen
from uuid import uuid4
from playwright.sync_api import sync_playwright,expect

BASE='http://127.0.0.1:3000';OUT=Path('frontend/public/help/20261203');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js',timeout=15).read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app"></div><script type="module">
import{createApp,h,reactive,ref}from VUE;import Control from '/src/components/common/ProjectDateAdjustment.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import Header from '/src/components/common/DialogFieldSearchHeader.vue';import Readonly from '/src/components/common/ReadonlyField.vue';import api from '/src/api/index.js';
localStorage.setItem('token','isolated-date-qa');localStorage.setItem('user_id','date-qa');localStorage.setItem('user_name','测试管理员');localStorage.setItem('user_full_name','测试管理员');localStorage.setItem('user_roles','["admin"]');
const kind=ref('translation'),mode=ref('create'),open=ref(true);const names={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'},prefix={translation:'TP',interpretation:'IP',annotation:'AP',recruitment:'HP'};const form=reactive({id:'',orderNo:'',updatedAt:'2026-12-03T10:00:00+08:00',projectDate:'',projectDateAdjustments:[]});window.qa={kind,mode,form};function choose(k,m){kind.value=k;mode.value=m;Object.assign(form,{id:m==='edit'?'11111111-1111-4111-8111-111111111111':'',orderNo:prefix[k]+'-261203-001',updatedAt:'2026-12-03T10:00:00+08:00',projectDate:'',projectDateAdjustments:[]});open.value=true}async function save(){const result=await api.post('/projects/'+kind.value,{project_name:'演示项目',project_date_window_order_no:form.orderNo});form.id=result.id;form.updatedAt=result.updated_at}
createApp({render:()=>h('main',[h('nav',{style:'padding:16px;display:flex;gap:12px'},Object.keys(names).flatMap(k=>['create','edit'].map(m=>h('button',{onClick:()=>choose(k,m)},names[k]+(m==='edit'?'编辑':'新增'))))),h(Dialog,{modelValue:open.value,'onUpdate:modelValue':v=>open.value=v,width:'min(1160px,calc(100vw - 32px))',top:'8vh'}, {header:()=>h(Header,{title:(mode.value==='edit'?'编辑':'新增')+names[kind.value]+'项目（演示数据）',fetchSuggestions:(_q,cb)=>cb([])}, {tools:()=>h(Control,{key:kind.value+mode.value,kind:kind.value,model:form})}),default:()=>h(AppForm,{model:form,numberScope:kind.value,numberField:'orderNo',numberDate:form.projectDate||undefined,numberActive:!form.id},()=>h('section',{style:'padding:20px'},[h('p','订单号（系统生成）'),h(Readonly,{modelValue:form.orderNo,source:'auto'}),h('p','当前窗口的其他填写内容保持不变。')])),footer:()=>[!form.id?h('button',{onClick:save},'保存新增项目'):null,h('button',{onClick:()=>open.value=false},'关闭项目窗口')]})])}).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).mount('#app');</script>'''.replace('VUE',json.dumps(vue))
codes=dict(translation='TP',interpretation='IP',annotation='AP',recruitment='HP');names=dict(translation='笔译',interpretation='口译',annotation='标注',recruitment='招聘')
history={};requests=[];errors=[];created=[]
def api(route):
 req=route.request;p=urlparse(req.url).path.removeprefix('/api');data=req.post_data_json if req.method=='POST'and req.post_data else {};requests.append((req.method,p,data));result={}
 if p=='/business-numbers/reserve':result=dict(token=str(uuid4()),number=codes.get(data['kind'],'CL')+'-'+(data.get('business_date')or'2026-12-03').replace('-','')[2:]+'-001')
 elif p.endswith('/history'):result=dict(items=history.get(p.split('/')[3],[]))
 elif p.startswith('/business-numbers/project-date/'):
  k=p.split('/')[3];old=data['expected_order_no'];number=codes[k]+'-'+data['business_date'].replace('-','')[2:]+'-002';row=dict(from_date='2026-12-03',to_date=data['business_date'],reason=data['reason'],actor_name='服务器操作人',occurred_at='2026-12-03T15:00:00+08:00',previous_order_no=old,order_no=number);history[k]=[row]+history.get(k,[]);result=dict(order_no=number,updated_at='2026-12-03T15:00:00+08:00')
 elif p.startswith('/projects/')and req.method=='POST':
  k=p.split('/')[2];changes=json.loads(unquote(req.headers.get('x-project-date-adjustments','[]')));created.append((k,changes,data));history[k]=[{**c,'actor_name':'服务器操作人','occurred_at':'2026-12-03T15:00:00+08:00','order_no':codes[k]+'-261120-001'}for c in changes];result=dict(id=str(uuid4()),updated_at='2026-12-03T15:00:00+08:00')
 elif 'field-errors' in p:result=[]
 else:result=dict(ok=True,items=[],total=0)
 route.fulfill(json=result)

with sync_playwright()as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1440,height=1080),timezone_id='America/New_York')
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.route(BASE+'/api/**',api);page.route(BASE+'/project-date-check',lambda r:r.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/project-date-check',wait_until='domcontentloaded')
 for kind,label in names.items():
  for mode in ['create','edit']:
   if kind!='translation'or mode!='create':page.get_by_role('button',name=label+('新增'if mode=='create'else'编辑'),exact=True).click()
   button=page.get_by_role('button',name='调整项目日期',exact=True);expect(button).to_be_visible(timeout=25000)
   if mode=='create':expect(page.locator('.el-dialog:visible').first.get_by_role('textbox').last).to_have_value(codes[kind]+'-261203-001')
   button.click();dialog=page.get_by_role('dialog',name='调整项目日期',exact=True);expect(dialog).to_be_visible()
   if kind=='translation'and mode=='create':
    panel=dialog.locator('.el-dialog');dialog.locator('.el-dialog__title').click();start=panel.bounding_box();head=dialog.locator('.el-dialog__header').bounding_box();page.mouse.move(head['x']+300,head['y']+10);page.mouse.down();page.mouse.move(head['x']+380,head['y']+50,steps=8);page.mouse.up();moved=panel.bounding_box();assert moved['x']>start['x']+20 and moved['x']>=0,(start,moved)
    dialog.get_by_role('button',name='关闭',exact=True).last.click();expect(dialog).not_to_be_visible();button.click();expect(dialog).to_be_visible();reset=panel.bounding_box();assert abs(reset['x']-start['x'])<3
   calendar=dialog.get_by_label('调整后的项目日期');calendar.fill('2026-11-20');calendar.press('Enter');dialog.get_by_role('button',name='确认调整',exact=True).click();expect(dialog.get_by_text('请填写调整原因',exact=True)).to_be_visible()
   dialog.get_by_placeholder('请说明为什么调整项目日期').fill('补录实际项目日期，按业务记录核对')
   dialog.get_by_role('button',name='确认调整',exact=True).click()
   expect(dialog.locator('.el-table')).to_contain_text('补录实际项目日期，按业务记录核对')
   expected=codes[kind]+'-261120-'+('001'if mode=='create'else'002')
   expect(dialog.get_by_role('textbox').first).to_have_value(expected)
   if mode=='create':expect(dialog.locator('.el-table')).to_contain_text('待项目保存')
   else:expect(dialog.locator('.el-table')).to_contain_text('服务器操作人')
   if kind=='recruitment'and mode=='edit':
    page.set_viewport_size(dict(width=760,height=720));expect(dialog.get_by_role('button',name='确认调整',exact=True)).to_be_visible();dialog.locator('.el-dialog__body').evaluate('(el)=>{el.scrollTop=el.scrollHeight}');expect(dialog.get_by_role('button',name='关闭',exact=True).last).to_be_visible()
   if mode=='edit'or kind=='translation':page.screenshot(path=str(OUT/f'project-date-{kind}-{mode}.png'),animations='disabled')
   dialog.get_by_role('button',name='关闭',exact=True).last.click();expect(dialog).not_to_be_visible()
   if mode=='create':
    page.get_by_role('button',name='保存新增项目',exact=True).click()
    page.wait_for_function('window.qa.form.id!==""');button.click();expect(dialog.locator('.el-table')).to_contain_text('服务器操作人');dialog.get_by_role('button',name='关闭',exact=True).last.click()
   page.get_by_role('button',name='关闭项目窗口',exact=True).click()
   expect(page.locator('.el-dialog:visible')).to_have_count(0)
 assert len(created)==4,created
 assert all(changes[-1]['to_date']=='2026-11-20'and 'project_date_window_order_no'not in data for _,changes,data in created)
 assert not errors,errors
 browser.close();print('PASS: 4类新增/编辑共8种场景、必填原因、按日期取号、创建时正式审计、编辑记录、跨时区、5张帮助截图；API全部隔离')
