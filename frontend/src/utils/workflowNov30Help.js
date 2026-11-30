const image=(name,caption)=>({src:`/help/2026-11-30/${name}.jpg`,alt:caption,caption:caption+'（隔离演示数据，点击放大）'})
export const resumeWorkflowHelp=[
{id:'resume-intake',group:'简历处理',title:'入口、来源与人才同步',images:[image('resume-list','人才资源→简历处理：联系方式合并显示，只列出已填写项目'),image('candidate-sync','招聘项目→简历人选数：查看人才总库同步标识'),image('candidate-editor','新增候选人：全人才库搜索，姓名、联系方式和简历路径必填')],steps:['在人才资源的推荐拓展旁打开简历处理。可按姓名、路径、来源和处理状态查询，停止输入400毫秒后自动查询，也可按回车或点击查询。','招聘项目打开简历人选跟进情况表，新增或编辑候选人。复用人才档案搜索整个人才库；联系方式、简历路径必须填写，路径填写以个人名字命名的文件夹。','保存候选人同步姓名、联系方式、简历路径到关联人才档案，并进入简历处理；候选人卡片显示是否已同步。口译项目译员安排中新登记的译员也会进入简历处理。','手工新增简历处理记录时，可选招聘项目、口译项目、标注项目、每日资源开拓或其他来源；其他来源填写具体名称。手工新增处理记录不等于新建人才总库档案。'],paragraphs:['联系方式沿用人才联系方式查看权限；无权限的内容被遮蔽，不能通过本清单绕过权限。']},
{id:'resume-actions',group:'简历处理',title:'编辑简历与多项处理行动',images:[image('resume-editor','编辑／行动：维护简历基本信息'),image('resume-actions','简历处理行动：行动名称、路径、备注、是否处理及自动记录人员时间')],steps:['先保存简历信息，再在下方点击新增行动。可添加多个行动，每项填写行动名称、简历路径和备注。','每项行动点击保存行动独立保存。填写人、填写时间由系统自动记录，不能手工改写。','是否处理从否改为是时，自动带入处理人和处理时间；改回否后清除处理标记，再次处理会记录本次处理人和时间。','简历记录的处理状态与各行动的是否处理分别维护，按实际业务填写。']}
]
export const resourceWorkflowHelp=[
{id:'development-report-projects',group:'工作报告',title:'开拓工作报告与跨类型项目多选',images:[image('development-work-report','资源开拓→工作报告：右侧筛选项目，可跨四类多选')],steps:['打开工作报告，核对日期、开拓人员、工作时段及扣减分钟。是否完成、完成情况说明分行填入工作报告的具体任务。','筛选项目可选择笔译、口译、标注、招聘，搜索后多选；切换类型保留已选项目。也可不关联具体项目。','选择项目后由系统带入订单号、项目名称、客户；只有此类来源允许同一个工作报告单元格包含多个项目。保存后同步工作报告，避免重复手工添加同一项。']},
{id:'development-contacts',group:'资源登记',title:'联系方式选择与简历路径',images:[image('development-contact-picker','新增资源开拓→资源联系方式：按需勾选类型，旁边填写简历路径')],paragraphs:['资源手机、WhatsApp、微信、小红书集中在一个联系方式区域，先选类型，再填写对应内容。取消勾选仅隐藏输入，不会清空已填内容。','单条与批量录入均提供简历路径。填写路径后进入每日资源开拓来源的简历处理清单；批量录入仍逐行校验、保存，成功行移出，失败行保留。']}
]
export const tableWorkflowHelp={id:'main-table-tools',group:'查询与查看',title:'主表格字段筛选、排序与子编号折叠',images:[image('table-tools','主表格右上角→筛选和排序；有下级记录时提供折叠／展开子订单／子编号')],steps:['点击筛选和排序，再增加筛选字段。多个条件按AND组合；每个文本按空白分词，每个词都必须匹配，大小写不敏感。','选择排序字段及升序／降序，点击应用。清空筛选和排序恢复当前已加载的原始数据。','这些工具只处理当前已加载的数据；需要检索其他分页或全量记录时，使用页面原有查询和筛选，再应用本工具。','有下级记录的表格可折叠或展开子订单／子编号；不会删除下级记录。']}
export const taskProgressWorkflowHelp={id:'message-task-progress',group:'任务协作',title:'消息添加至任务进度',images:[image('message-task-progress','消息菜单→添加至任务进度：选择任务后预填具体进度，仍可编辑')],steps:['在技术开发沟通消息的菜单中，点击收到下面的添加至任务进度。选中部分文字时使用选中文字，否则使用整条消息。','搜索任务编号或名称并选择目标任务，点击打开进度并填入消息。','具体进度可继续编辑；核对完成比例，需要回退比例时填写修改原因，点击保存进度才会写入任务历史。']}
export const filePreviewWorkflowHelp={id:'file-preview',group:'附件',title:'直接查看文件与保留下载',images:[image('file-preview','点击附件名称或查看：打开预览，右下角可下载原文件'),image('pdf-preview','PDF页面内渲染：上一页、下一页、页码和缩放'),image('cloud-attachment-login','首次读取时如云端不认可本机凭证，会出现云端附件登录弹窗')],paragraphs:['聊天附件、任务文件、资料附件等点击文件名或查看可直接预览，下载入口仍保留。预览沿用原附件接口权限，不公开附件链接。','云端不接受本机登录凭证时，会弹出云端附件登录。核对云端地址及当前账号，填写该账号的云端登录密码；需要验证码时一并填写，点击登录并重试。登录成功自动重试刚才的附件读取。密码不保存；云端凭证仅在本机后端内存中保存最多1小时，并绑定当前本机登录会话。更换账号或服务重启后可能需要重新登录。','下载和查看使用同一套附件读取权限。历史附件有记录但文件不在当前服务器时，需要配置正确的附件读取源站；提示文件缺失或认证失败时，刷新页面不能代替修复存储配置。','支持图片、PDF、音视频和文本；DOCX、XLSX、PPTX提供正文／表格／幻灯片文字预览，ZIP显示文件目录。Office文字预览不等于原始排版；其他格式或预览失败时可下载原文件。']}
export const technicalFilesWorkflowHelp={id:'technical-files',group:'任务协作',title:'技术开发任务上传多个文件',images:[image('technical-files','技术开发→上传文件／查看：选择多个文件或点击文件名预览')],paragraphs:['在任务的上传文件列点击上传文件／查看，再点击选择多个文件。同一任务最多20个文件，每个不超过25MB。','上传成功后列表立即更新。部分文件上传失败时保留已成功文件；重新上传前先核对列表，避免重复。']}
export const mentionSenderWorkflowHelp={id:'mention-sender-search',group:'会话与提及',title:'搜索@我的人并定位未读',images:[image('mention-sender-search','@我→展开发送人：搜索姓名，多选发送人；点击有未读的发送人自动定位')],paragraphs:['展开发送人后，在搜索框输入姓名，多关键词模糊匹配。停止输入400毫秒自动筛选，也可点击查询；清空立即恢复全部发送人。','发送人可多选。点击新增选中的发送人后，如有该人的未读提及，会自动打开并定位该条消息；没有未读时保持筛选，不强行跳转。']}
export function workflowHelpFor(path,title=''){
const result=[]
if(/resume-processing|候选人|简历处理/.test(path+' '+title))result.push(...resumeWorkflowHelp)
else if(/recruitment/.test(path))result.push(resumeWorkflowHelp[0])
if(/resource-development|资源开拓|工作报告/.test(path+' '+title))result.push(...resourceWorkflowHelp)
if(/technology-management|技术开发|任务进度/.test(path+' '+title))result.push(technicalFilesWorkflowHelp,taskProgressWorkflowHelp)
if(/chat|会话|提及/.test(path+' '+title))result.push(mentionSenderWorkflowHelp,taskProgressWorkflowHelp)
if(path&&!/新增|编辑|选择任务|任务进度|查看文件|简历处理/.test(title))result.push(tableWorkflowHelp)
if(/上传|附件|查看文件/.test(title)||/chat|technology-management|project/.test(path)&&!/新增|编辑|任务进度/.test(title))result.push(filePreviewWorkflowHelp)
return result
}
