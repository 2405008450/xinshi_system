"""验证本批实际 Vue 组件，全部业务 API 模拟；截图不包含真实人员或客户数据。"""
import json, re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
shots=Path('frontend/public/help/20261130');shots.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
element=re.search(r'from [\"\']([^\"\']*/element-plus\.js[^\"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app" style="box-sizing:border-box;height:calc(100vh - 16px);display:flex;flex-direction:column;padding:16px"></div><script type="module">
import {createApp,h,ref} from VUE;import {ElConfigProvider} from ELEMENT;import zhCn from "/node_modules/element-plus/dist/locale/zh-cn.mjs";
import MentionInput from '/src/components/chat/DiscussionMentionInput.vue';
import Actions from '/src/components/chat/ChatMessageActions.vue';
import Presence from '/src/components/chat/ChatDesktopPresence.vue';import Panel from '/src/views/schedule/components/DailyReportPanel.vue';import Consultations from '/src/views/client/Consultations.vue';
import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
import Tasks from '/src/views/schedule/components/UnifiedProjectTaskTable.vue';import Reports from '/src/views/schedule/components/ReceivedWorkReports.vue';
import Interpreter from '/src/views/project/interpretation/InterpreterArrangementFields.vue';import FollowUps from '/src/views/client/components/ConsultationFollowUps.vue';
import Analysis from '/src/views/client/DataAnalysis.vue';import Editor from '/src/views/schedule/components/DailyReportEditor.vue';
const mode=location.pathname.split('/').at(-1), Main={setup(){const mentionText=ref(''),mentionPeople=ref([]);const acks=ref(Array.from({length:8},(_,i)=>({userName:'演示成员'+(i+1),acknowledgedAt:'2026-11-30T10:00:00+08:00'})));window.setAckCount=n=>acks.value=Array.from({length:n},(_,i)=>({userName:'演示成员'+(i+1)}));const open=ref(false),row=ref({translatorId:'demo-person',languageIds:['cn','en'],rates:[],hasOvertime:false,contractPath:''});window.interpreter=()=>row.value;
return()=>mode==='mention-status'?h(MentionInput,{modelValue:mentionText.value,'onUpdate:modelValue':value=>mentionText.value=value,selectedUsers:mentionPeople.value,onSelection:value=>mentionPeople.value=value.selectedUsers,users:[{id:'demo-offline',name:'演示人员'}]}):mode==='acknowledgements'?h(Actions,{message:{id:'demo-message',senderUserId:'demo-user',acknowledgements:acks.value},currentUserId:'demo-user',viewsAvailable:true,stats:{seenCount:24,recipientCount:56}}):mode==='presence'?h('section',{style:'padding:20px;background:#f1f5f9'},[h('h3','本群成员'),h('strong','演示人员 '),h(Presence,{online:true,workStatus:{workState:'working',shiftLabel:'早班',shiftPeriods:['09:00–12:00','13:30–18:30']}})]):mode==='panel'?h(Panel,{reportDate:'2026-11-30'}):mode==='consultations'?h(Consultations):mode==='pagination'?h(Tasks):mode==='reports'?h(Reports):mode==='analysis'?h(Analysis):mode==='support'?h(Editor,{editable:true,rows:[{source_type:'manual',task_type:'技术支持',task_name:'',progress_content:'',duration_minutes:0,display_metadata:{report_types:['技术支持']}}],categories:{'技术支持':[]}}):mode==='follow-up'?h(FollowUps,{consultationId:'demo-consultation',editable:true,people:[{id:'demo-user',full_name:'演示跟进人'}]}):mode==='interpreter'?h(AppForm,{model:{row:row.value},labelWidth:'110px'},()=>[h('h3','译员安排'),h(Interpreter,{modelValue:row.value,'onUpdate:modelValue':value=>row.value=value,directions:[{label:'中文 ↔ 英语',languageIds:['cn','en']}],prefix:'row'})]):h('div',[h('button',{onClick:()=>open.value=true},'打开发票窗口'),h(Dialog,{modelValue:open.value,'onUpdate:modelValue':value=>open.value=value,title:'发票 · 演示项目',width:'min(900px, calc(100vw - 32px))'}, {default:()=>h('p','此处显示当前项目的发票资料。'),footer:()=>h('button',{onClick:()=>open.value=false},'关闭')})]);}};const app=createApp({render:()=>h(ElConfigProvider,{locale:zhCn},()=>h(Main))});app.component('AppForm',AppForm);app.mount('#app');
</script>'''.replace('VUE',json.dumps(vue)).replace('ELEMENT',json.dumps(element))
requests=[];followups=[]
def api(route):
    u=urlparse(route.request.url);p=u.path
    if not p.startswith('/api/'):route.continue_();return
    q=parse_qs(u.query);requests.append((p,q,route.request.method))
    if p.endswith('/chat/presence'):
        data=dict(items=[dict(user_id=uid,desktop_online=False,work_state='off_hours',shift_label='晚班',shift_periods=['13:30–18:30','19:00–22:00']) for uid in route.request.post_data_json['user_ids']])
    elif p.endswith('/consultations/page'):data=dict(items=[dict(id='demo-consultation',consultation_code='INQ-DEMO-001',client_short_name='演示客户',status='following',follow_up_count=2)],total=1)
    elif '/users' in p or p.endswith('/project-languages'):data=[]
    elif p.endswith('/daily-reports/preview'):data=dict(report_date='2026-11-30',status='draft',items=[],unfinished_tasks=[],supplemental_note='')
    elif p.endswith('/editor-context'):data=dict(work_categories={'技术支持':[]},common_types=[],user_name='演示人员',departments=[])
    elif p.endswith('/editor-drafts'):data=dict(payload=None,revision=0)
    elif p.endswith('/project-tasks'):
        size=int(q.get('page_size',['20'])[0]);page=int(q.get('page',['1'])[0]);items=[dict(id=str(i),row_key=str(i),project_type='translation',project_type_label='笔译项目',source='project',order_no=f'TP-DEMO-{i:03}',project_name=f'演示项目{i}',client_name='演示客户',content='示例任务') for i in range((page-1)*size,min(63,page*size))]
        data=dict(items=items,total=63,project_types=[])
    elif p.endswith('/review-directory'):data=dict(people=[],departments=[],can_statistics=True)
    elif p.endswith('/daily-reports/received'):
        data=dict(items=[dict(id='demo-report',user_id='demo-user',user_name='演示人员',department_name='演示部门',report_date='2026-11-30',duration_minutes=90,search_match_count=1,search_matches=[dict(label='具体任务',text='核对演示客户资料，完成音频复核。',target=dict(kind='item',item_id='task-12',index=12))])],total=1)
    elif p.endswith('/received/demo-report'):
        data=dict(id='demo-report',user_name='演示人员',report_date='2026-11-30',items=[dict(id=f'task-{i}',source_type='manual',task_type='技术支持',task_name=f'演示任务{i+1}',progress_content='核对演示客户资料，完成音频复核。' if i==12 else f'示例工作{i+1}',duration_minutes=5,display_metadata={'report_types':['技术支持']}) for i in range(15)])
    elif p.endswith('/follow-ups'):
        if route.request.method=='POST':
            payload=route.request.post_data_json;followups.append(dict(id=f'follow-{len(followups)}',**payload,person_name='演示跟进人',actor_name='演示人员'));data=followups[-1]
        else:data=dict(ready=True,items=list(reversed(followups)),total=len(followups),total_follow_up_count=2+len(followups),legacy=dict(count=2,status='等待反馈',remarks='原有历史跟进汇总'))
    elif p.endswith('/customer-sources'):
        data=dict(total=10,client_count=8,sources=[dict(source='客户推荐',count=6,client_count=5),dict(source='网络咨询',count=4,client_count=3)],periods=[],undated_count=0)
    else:data=dict(items=[],total=0)
    route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))

with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport=dict(width=1500,height=1000));errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.add_init_script("localStorage.setItem('token','mock');localStorage.setItem('user_id','demo-user');localStorage.setItem('user_roles','[\"admin\"]')")
    page.route('**/api/**',api);page.route('**/__nov30/**',lambda route:route.fulfill(content_type='text/html',body=html))
    def visit(mode):page.goto(BASE+'/__nov30/'+mode);page.wait_for_timeout(350)
    def shot(name,locator):locator.screenshot(path=str(shots/(name+'.png')))

    visit('pagination');expect(page.locator('.el-table__body tbody>tr')).to_have_count(20)
    page.locator('.el-pagination .el-select').click();page.get_by_role('option',name=re.compile('50')).click()
    expect(page.locator('.el-table__body tbody>tr')).to_have_count(50)
    assert any(path.endswith('/project-tasks') and params.get('page_size')==['50'] and params.get('page')==['1'] for path,params,_ in requests)
    shot('task-pagination',page.locator('.unified-project-tasks'))
    visit('reports');page.get_by_role('button',name='今日',exact=True).click();page.get_by_label('搜索全部工作报告内容',exact=True).fill('演示 复核')
    expect(page.locator('.report-search-matches')).to_be_visible();expect(page.get_by_text('搜索全部日期',exact=True)).to_have_count(0)
    shot('report-search-inline',page.locator('.received-reports'))
    page.locator('.report-search-matches button').first.click()
    target=page.locator('[data-search-item-id="task-12"]');expect(target).to_have_class(re.compile('search-focus'))
    page.wait_for_timeout(700)
    assert target.evaluate('(el)=>{const d=el.closest(".el-dialog__body"),a=el.getBoundingClientRect(),b=d.getBoundingClientRect();return a.top>=b.top-2&&a.top<b.bottom}')
    shot('report-search-locate',page.locator('.report-review-window'))
    visit('mention-status');field=page.locator('textarea').first;field.fill('@演示');page.locator('.discussion-mention-menu').get_by_role('option').filter(has_text='演示人员').click();expect(page.locator('.discussion-mention-menu')).not_to_be_visible();warning=page.locator('.selected-mention-person strong');expect(warning).to_have_text('电脑端离线、非当前班次');assert warning.evaluate('(el)=>getComputedStyle(el).color')=='rgb(220, 38, 38)';assert '电脑端离线' not in field.input_value();shot('selected-mention-warning',page.locator('.discussion-mention-input'));field.fill('');expect(page.locator('.selected-mention-status')).to_have_count(0)
    visit('acknowledgements');expect(page.locator('.chat-acknowledgements')).not_to_contain_text('演示成员6');shot('chat-received-collapsed',page.locator('#app'));page.get_by_role('button',name='展开全部（共8人）',exact=True).click();expect(page.locator('.chat-acknowledgements')).to_contain_text('演示成员8');shot('chat-received-expanded',page.locator('#app'));page.evaluate('window.setAckCount(5)');expect(page.get_by_role('button',name='收起',exact=True)).to_have_count(0);page.evaluate('window.setAckCount(6)');expect(page.get_by_role('button',name='展开全部（共6人）',exact=True)).to_be_visible()
    visit('presence');shot('chat-shift-presence',page.locator('#app'))
    visit('panel');expect(page.get_by_role('button',name='前一日',exact=True)).to_be_visible();shot('report-date-current',page.locator('.report-date'));shot('report-toolbar-current',page.locator('.report-panel').first if page.locator('.report-panel').count() else page.locator('#app'))
    visit('consultations');expect(page.locator('.consultation-list-table')).to_contain_text('INQ-DEMO-001');page.locator('.el-table__expand-icon').first.click();expect(page.locator('.consultation-follow-ups')).to_be_visible();shot('consultation-follow-up-entry',page.locator('.common-page-card').first);page.get_by_role('button',name='数据分析',exact=True).click();expect(page.locator('.consultation-analysis-dialog')).to_be_visible();shot('consultation-analysis-entry',page.locator('.consultation-analysis-dialog'))
    visit('interpreter');details=page.locator('details').filter(has=page.locator('summary',has_text='组合单价')).first
    assert not details.evaluate('(el)=>el.open');shot('interpreter-pricing-collapsed',page.locator('#app'))
    details.locator('summary').click();page.get_by_role('button',name='添加组合单价',exact=True).click()
    page.get_by_text('有加班费',exact=True).click();page.get_by_text('直接填写加班费',exact=True).click()
    expect(page.locator('.overtime-fields')).to_be_visible();shot('interpreter-pricing-expanded',page.locator('#app'))
    visit('follow-up');page.get_by_role('button',name='新增跟进',exact=True).click()
    dialog=page.locator('.consultation-follow-up-editor');dialog.get_by_placeholder('如：已联系，等待客户反馈').fill('已确认需求')
    dialog.locator('textarea').fill('电话确认服务时间和工作范围');shot('consultation-follow-up-editor',dialog)
    dialog.get_by_role('button',name='保存跟进',exact=True).click();expect(page.locator('.consultation-follow-ups')).to_contain_text('累计 3 次')
    shot('consultation-follow-ups',page.locator('.consultation-follow-ups'))
    visit('analysis');expect(page.locator('.statistics-pie svg')).to_be_visible();shot('consultation-analysis-pie',page.locator('#app'))
    visit('support');page.get_by_role('button',name='关联项目（选填）',exact=True).click()
    expect(page.get_by_role('combobox',name='关联项目类型',exact=True)).to_be_visible();shot('technical-support-picker',page.locator('.report-project-picker'))
    visit('invoice');page.get_by_role('button',name='打开发票窗口',exact=True).click()
    expect(page.locator('.el-message')).to_contain_text('上海分公司');expect(page.locator('.el-dialog')).not_to_be_visible()
    shot('invoice-priority-notice',page.locator('body'));expect(page.locator('.el-dialog')).to_be_visible(timeout=6000)
    details=page.locator('.invoice-tax-guidance');assert not details.evaluate('(el)=>el.open')
    shot('invoice-tax-entry',page.locator('.el-dialog'));details.locator('summary').click();expect(details).to_contain_text('企业所得税')
    shot('invoice-tax-guidance',details)
    initial=page.locator('.el-dialog').bounding_box();header=page.locator('.app-window-drag-strip').bounding_box();page.mouse.move(header['x']+header['width']/2,header['y']+12);page.mouse.down();page.mouse.move(header['x']+header['width']/2+100,header['y']+70,steps=5);page.mouse.up();moved=page.locator('.el-dialog').bounding_box();assert abs(moved['x']-initial['x'])>10
    page.get_by_role('button',name='关闭',exact=True).click();page.get_by_role('button',name='打开发票窗口',exact=True).click();expect(page.locator('.el-dialog')).to_be_visible(timeout=6000);assert not page.locator('.invoice-tax-guidance').evaluate('(el)=>el.open')
    assert not errors,errors
    browser.close()
print('PASS: pagination/search positioning/interpreter pricing/follow-ups/pies/support/invoice notice; all APIs mocked')
