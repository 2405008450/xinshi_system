const image=(name,caption)=>({src:`/help/20261202/${name}${name.startsWith('interpretation-release')?'.png':'.jpg'}`,alt:caption,caption:caption+'（当前组件，演示数据，点击放大）'})
export const savedChatHelp={id:'saved-chat-reference-chain',group:'消息与检索',title:'收藏、任务进度及分类保存：查看来源与引用',images:[image('chat-saved-references','保存内容打开原消息和后续引用链')],steps:['消息收藏中点击内容；任务进度中点击保存的内容或“查看来源及引用”；分类保存的事项中点击来源或原消息内容。','弹窗显示原消息及完整引用链，后续引用可点击刷新读取，也可定位回原会话。适用于项目群、讨论群及单聊。','任务进度支持多个来源，逐条点击来源查看。仅在本次更新后从聊天新增保存的进度自动记录来源；历史进度不会凭文字推断关联。'],tip:'只能查看当前账号仍有权限访问的会话；收藏和保存不会增加访问权限。'}
export const imageCopyHelp={id:'chat-copy-image-word',group:'消息与检索',title:'复制聊天图片到 Word',images:[image('chat-image-copy','聊天图片的复制图片按钮')],steps:['点击图片旁“复制图片”，再到 Word 或其他支持图片的软件粘贴。系统写入图片本身，保留原始像素尺寸。','纯图片消息的右键“复制”也复制图片；多张图片可分别点击复制图片。文字与图片混合的消息请使用对应图片旁的按钮。','浏览器不支持图片剪贴板或写入失败时会提示，可先下载原图。']}
export const headerHelp={id:'chat-header-readable',group:'收藏与窗口',title:'项目标题、交稿时间与窗口操作',images:[{src:'/help/20261203/chat-header-measured-maximized.png',alt:'最大化会话的完整项目标题',caption:'实际聊天窗口：正文从标题栏下方开始（演示数据）'},{src:'/help/20261203/chat-header-measured-small.png',alt:'小窗的完整项目标题',caption:'还原小窗后，项目名称、订单号和交稿时间独立显示（演示数据）'}],paragraphs:['项目详情和交稿时间可在窄窗中自动换行，项目名称与订单资料分行展示；标题栏随内容增高，正文跟随实际标题栏高度，不会覆盖文字。长名称可悬停查看。小窗、最大化和平铺窗口共用顶部布局。','最小化、最大化与关闭按钮独立操作；会话条按显示方式设置保留。']}
export const reportSubmissionHelp={id:'report-submission-status',group:'保存与提交',title:'提交报告、状态及提交时间',images:[image('report-submission-status','草稿、已提交一次和已提交两次')],paragraphs:['正式操作按钮统一为“提交报告”。晚餐区域显示草稿、已提交一次或已提交两次；鼠标移到状态可查看对应提交时间（UTC+8），两次提交分别保留。','自动保存草稿不代表正式提交；已提交报告的再次修改仍遵循一次修改限制。']}
export const commonTypesHelp={id:'report-common-types',group:'填写报告',title:'我的常用与全部常用',images:[image('report-common-types','任务类型选择器的常用分类')],paragraphs:['任务／项目类型选择器统一使用“我的常用”和“全部常用”。支持跨级多关键词搜索、加入我的常用和个人自定义分类。']}
export const screenshotInputHelp={id:'screenshot-paste-import',group:'填写与保存',title:'截图：粘贴、导入及拖入',images:[image('work-report-screenshot-paste','工作报告打卡截图粘贴框')],steps:['点击截图输入框后按 Ctrl+V，或点击导入选择电脑中的图片文件；支持的输入区也可拖入图片。','上传完成后核对预览；不需要的图片可移除。实际业务表单仍需点击保存或提交，截图上传不替代业务提交。']}
export const arrangementDateHelp={id:'arrangement-default-date',group:'查询与查看',title:'每日安排的默认日期',images:[image('arrangement-default-date-settings','按账号设置昨天、今天或明天')],paragraphs:['在每日安排点击“设置”，选择默认显示昨天、今天或明天。保存后立即切换，刷新和下次进入继续按当前账号设置读取。顶部保留统一“工作报告”入口。']}
export const attendancePopoverHelp={id:'attendance-rules-scroll',group:'排班与考勤',title:'规则说明的定位与滚动',paragraphs:['点击“全部规则说明”打开规则小窗，内容较长时在小窗内部纵向滚动，点击外部关闭。','晚餐固定抵扣与工作报告中的实际晚餐统计分别处理：签退超过考勤日18:50且确认用餐时扣20分钟，管培生免扣，同一天最多扣一次；实际晚餐记录不重复抵扣。']}
export const financeSubjectHelp={id:'finance-subject-synchronization',group:'对账与开票',title:'四类项目共用主体及对账单预览',images:[image('finance-subject-sync','普通结算的对账单／开票主体选择')],paragraphs:['笔译、口译、标注、招聘的普通结算主体关联“财务管理→设置→对账单设置”。修改主体后按入口点击保存，或在明确提示自动保存的控件中选择，相关普通对账单、开票主体及财务表单同步使用对应主体。','广州公司、广州总公司等明确指信实广州公司的名称归并至广州信实翻译服务有限公司。特殊结算窗口保留自身设置。','四类项目均可从对账单入口查看只读预览，先核对主体、账期、币种、明细和金额，再进行后续操作；预览不修改已生成账单。']}
export const interpretationFormatHelp={id:'interpretation-demand-format',group:'需求发布',title:'需求发布格式、固定文本与生成前提示',images:[image('interpretation-release-format','口译设置中逐行设置发布文案'),image('interpretation-release-before-generate','生成需求前核对提示及截图')],steps:['打开“口译设置→需求发布格式”，默认带入原有15段内容，包括固定文本。逐行勾选显示、修改文字、调整顺序及行后空行数，再保存。','同一设置中可修改生成前提示文字及截图。默认提示为“补充写上/或者没有的自行删除”。','点击生成发布需求先弹出提示，核对后确认生成；取消则不继续生成。']}
export function dec02AfternoonModuleHelp(path='',title=''){
 const value=path+' '+title,sections=[]
 if(/chat|会话|聊天|消息|开发事项|开拓事项/.test(value))sections.push(savedChatHelp,imageCopyHelp,headerHelp)
 if(/workbench|schedule|工作报告|工作台|日报/.test(value))sections.push(reportSubmissionHelp,commonTypesHelp,screenshotInputHelp,attendancePopoverHelp)
 if(/resource|资源|每日安排/.test(value))sections.push(screenshotInputHelp,arrangementDateHelp)
 if(/finance|invoice|statement|财务|对账|开票/.test(value))sections.push(financeSubjectHelp)
 if(/interpretation|口译/.test(value))sections.push(interpretationFormatHelp)
 return [...new Map(sections.map(section=>[section.id,section])).values()]
}
