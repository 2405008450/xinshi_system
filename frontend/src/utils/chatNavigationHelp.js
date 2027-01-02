import { chatIconsHelp } from './jan03OperationsHelp.js'
import { incomingNotifyHelp } from './jan02OperationsHelp.js'
import { chat31, incoming31 } from './dec31OperationsHelp.js'
import { forwarding29 } from './dec29OperationsHelp.js'
import { thread25, audience25 } from './dec25OperationsHelp.js'
import { payerDec24, threadDec24, reviewDec24, shot24 } from './dec24OperationsHelp.js'
import {shot23,pictureDec23} from './dec23OperationsHelp.js'
import {chatDec22,reviewDec22} from './dec22OperationsHelp.js'
import {departmentHelp,projectChatFinanceHelp} from './dec21OperationsHelp.js'
import {weekendHelp} from './dec20OperationsHelp.js'
import {chatDec17Help,incomingThreadHelp} from './dec17OperationsHelp.js'
import {chatDec16Help,projectContextDec16Help} from './dec16OperationsHelp.js'
import {mentionGroupingHelp, chatLocalPreviewHelp} from './dec15LaterHelp.js'
import {reportReminderHelp, weeklyShiftOrderHelp} from './dec15OperationsHelp.js'
import {chatDec14HelpSections} from './dec14CollaborationHelp.js'
import {dec10ChatSummaryHelp} from './dec10ChatSummaryHelp.js'
import {chatDec11FixesHelp,chatAiPlatformHelp} from './dec12ProjectHelp.js'
import {chatMentionReplyHelp,annotationUnifiedChatHelp} from './dec08LateHelp.js'
import {chatRecoveryWindowHelp} from './dec05RegressionHelp.js'
import {technicalManagementHelpSections} from './technicalManagementHelp.js'
import {savedChatHelp,imageCopyHelp,headerHelp} from './dec02AfternoonHelp.js'
import {chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,chatLoadingHelp,chatProjectFieldsHelp} from './dec02HelpContent.js'
import {morningProjectContextHelp} from './dec02MorningHelp.js'
import {mentionSenderWorkflowHelp,taskProgressWorkflowHelp,filePreviewWorkflowHelp} from './workflowNov30Help.js'
import {translationDeadlineHelpSection} from './nov30HelpContent.js'
import {linkedClockCorrectionHelp} from './dec01HelpContent.js'
import {chatShiftHelpSection,chatAcknowledgementHelpSection,selectedMentionHelpSection} from './nov30HelpContent.js'
export const chatNavigationHelpUpdatedAt='2027-01-03'
export const chatNavigationHelpSections=[
 chatIconsHelp,
  incomingNotifyHelp,
 chat31,incoming31,forwarding29,thread25,audience25,chatDec22,pictureDec23,reviewDec22,reviewDec24,payerDec24,threadDec24,departmentHelp,projectChatFinanceHelp,
 weekendHelp,
 incomingThreadHelp,
 chatDec17Help,
 chatDec16Help,projectContextDec16Help,
 mentionGroupingHelp, chatLocalPreviewHelp,
 reportReminderHelp, weeklyShiftOrderHelp,
 ...chatDec14HelpSections,
 ...dec10ChatSummaryHelp,
 chatAiPlatformHelp,
 technicalManagementHelpSections.find(section=>section.id==='chat-development-subtask'),
 chatMentionReplyHelp,annotationUnifiedChatHelp,
 {id:'chat-project-header-actions',group:'通知与协作',title:'会话中查看经理、添加项目经理与调整项目状态',images:[
  {src:'/help/20261207/chat-project-managers-status.png',alt:'关联标注项目会话的经理与状态入口',caption:'项目经理、直接添加入口和调整项目状态并列显示（实际组件、演示数据）'},
  {src:'/help/20261207/chat-add-project-manager.png',alt:'从会话打开项目经理编辑表单',caption:'添加或移除项目经理，已有分配的调整须说明原因（实际组件、演示数据）'},
  {src:'/help/20261207/chat-adjust-project-status.png',alt:'在会话中选择项目状态',caption:'状态选项沿用该项目类型的现有规则（实际组件、演示数据）'}
 ],paragraphs:[
  '标注、笔译项目会话可显示客户经理及项目经理；关联这些项目的讨论群按真实关联订单显示经理信息，不根据会话标题猜测，普通讨论群不显示无关项目操作。多人经理可展开查看。',
  '标注项目经理旁的添加项目经理按钮直接打开当前订单的人员编辑窗口。可增减项目经理，已有分配的调整需填写原因，点击保存并同步后才正式生效；取消不会保存。母订单、子订单和下级订单独立管理，编辑入口按当前账号权限提供。',
  '笔译、口译、标注、招聘四类项目及真实关联的讨论群提供调整项目状态入口，需具备项目修改权限。状态选项、必要说明和调整记录沿用对应模块原有规则；保存失败时保留原状态。普通群或无修改权限时不显示该操作。'
 ]},
 technicalManagementHelpSections.find(section=>section.id==='technical-chat-edit-progress'),
 {id:'chat-cloud-drafts',group:'消息与草稿',title:'未发送草稿：数据库同步与本机备份',paragraphs:[
  '聊天文字、提及、引用及已上传附件引用按当前账号和会话同步到数据库，本机仍保留断网恢复备份。另一设备以同一账号打开同一会话时可恢复草稿；草稿不会自动发送。',
  '延迟返回的草稿不会覆盖当前刚输入的内容；另一窗口保存导致版本冲突时保留本机内容并提示，不直接覆盖云端。发送成功或清空输入后同步清除对应草稿。未上传文件、设备待发重试队列及已撤回消息的个人恢复区保持原有设备范围。',
 ]},
 linkedClockCorrectionHelp,
 {id:'chat-start',group:'入口与目录',title:'帮助入口与四个区域',paragraphs:[
  '系统顶栏收藏夹旁，以及会话分组区收藏夹旁的问号，可打开本帮助；会话设置中也保留入口。支持关键词搜索和目录定位。',
  '从左到右为功能导航区、会话分组区、会话列表区、聊天内容区。拖动分隔线调整宽度，按账号记忆；恢复默认分区可还原宽度。',
  '系统侧栏点击会话进入；旁边箭头可在新浏览器标签页打开。侧栏收起时，在会话图标的提示框中点击箭头。']},
 {id:'chat-folders',group:'入口与目录',title:'群目录与项目文件夹',images:[{src:'/help/20261203/chat-folder-unified-settings.png',alt:'左下角统一会话分组与日期文件夹设置',caption:'设置→会话分组与日期文件夹：分组显示和3／7／30天范围（演示数据）'},{src:'/help/20261203/chat-project-month-folders.png',alt:'项目月份目录与按月日期设置',caption:'月份在日期上方：每月独立保留最新日期，其余可展开（演示数据）'}],paragraphs:[
  '左侧包括全体大群、内部管理群、资源开拓与讨论，以及标注、笔译、口译、招聘等项目文件夹。选择具体分组后，会话列表切回近期并限定该分组。点击“会话分组”标题，可回到所有分组的近期群聊，同时清除关键词及标注筛选；不会切换右侧当前聊天。',
  '项目目录的“我的”按本人项目归属筛选。项目状态目录进一步限定范围；展开目录、收藏或打开窗口均不会扩大查看权限。',
  '左下角“设置→会话分组与日期文件夹”可勾选自己要显示的一级分组，点击“显示全部”可恢复。只改变当前账号的目录显示，隐藏分组不会删除会话。',
  '四类项目在日期上方显示月份（如2612、2611），最新两个月直接显示，其他月份收在“更早日期（N个月）”，点击可展开。每个月独立显示最新3个日期目录；在统一设置的“项目日期文件夹”选择7／30天，也分别按月生效。每月其他日期收在该月份的“更早日期”，管理讨论和项目状态保留原入口。月份和日期均从新到旧排列，设置及展开状态按账号保留。',
  '技术需求按创建日期归入每日文件夹，并保留总目录。分组识别色用于辨别来源，选中项和发送按钮沿用深蓝色。']},
 {id:'chat-recent-all',group:'入口与目录',title:'近期群聊与全部群聊的区别',headers:['范围','当前规则'],rows:[
  ['近期群聊','显示群聊（包括已置顶会话），不包含私聊；标签下显示当前列表的会话总数，按筛选结果及合并订单后的条目统计，不是当前页条数。没有固定的7天或30天限制。所有会话都按最新消息时间倒序，置顶会话保留向上箭头标志，但不优先排列；切到全部群聊才优先显示置顶会话。'],
  ['全部群聊','按当前账号参与和访问权限列出群聊完整目录（不含单聊），不要求收藏或近期活跃。置顶优先，其余按最新消息时间倒序排列，暂无消息的按名称排在后面。'],
  ['标注近期会话','参与会话，且有关注、置顶、收藏或未读提及等纳入条件。'],
  ['笔译近期会话','有权参与，且沟通已启用、存在个人会话偏好、本人创建或已有用户消息等。'],
  ['单聊及讨论群','单聊需属于双方且未被隐藏；普通讨论群按成员及访问权限纳入。不同类型不以同一时间截点划分。']
 ],paragraphs:[
  '点击全部群聊会清除具体分组范围；展开或折叠目录只改变目录显示。关闭窗口不删除记录，不同类型关闭后仍可能继续出现在完整目录或日常列表。',
  '列表每页可选10、20、50条，默认20条。切换范围后核对分页和筛选。']},
 {id:'chat-favorites',group:'收藏与窗口',title:'收藏夹、会话收藏与消息收藏',headers:['入口或操作','作用'],rows:[
  ['收藏夹入口','顶栏星星或会话分组区收藏夹只打开列表，不会收藏当前页面。'],
  ['会话顶部星星','收藏或取消收藏整个会话；空心未收藏、实心已收藏。界面统一为一颗星，标注旧关注记录继续保留。'],
  ['消息右键→消息收藏','只收藏单条消息，不会自动收藏整个会话。'],
  ['收藏夹→消息收藏','跨会话搜索已收藏消息，并定位回原消息。'],
  ['其他收藏分类','各类项目、技术/开发项目、其他会话/群分别整理对象。项目按类型归类，数量较多时按日期分组。'],
  ['列表置顶与桌面置顶','向上箭头影响列表排序；图钉打开桌面置顶窗口，与星星收藏独立。']
 ],paragraphs:[
  '在加入收藏中搜索候选项目或会话，点击加入，可连续添加。收藏及类型顺序按账号独立保存，取消收藏不删除消息。',
  '小窗内列表独立滚动，底部可选10、20、50条/页；已取消的标注项目可从恢复入口找回。']},
 {id:'chat-recent-closed',group:'收藏与窗口',title:'最近关闭、最小化与退出',paragraphs:[
  '最近关闭位于会话标签区域最右侧，不再只保留10条；点击记录可恢复窗口。可移除单条记录或清空目录，只移除关闭记录，不删除聊天内容。',
  '点击减号统一收至右下角，始终显示会话名称；不同单会话各占一条，平铺多窗及另开一窗整体只占一条。点击小条恢复原来的会话、布局与展开状态，×关闭该条对应的窗口，不删除聊天记录。']},
 {id:'chat-mentions',group:'消息与检索',title:'@提及、人员筛选与未读数字',
  images:[shot24('personal','点红色“提及我”定位到消息'),shot24('all','全员提及与个人提及分开标识'),
    shot24('recipients','消息上方默认显示前三名提及人员'),shot24('recipients-open','展开查看其余人员，再点收起'),
    shot24('read','会话搜索框右侧的全部已读'),shot24('read-confirm','确认前核对范围，也可点取消')],paragraphs:[
  '正文未列出的提及人员显示在消息上方，默认展示三人。点“展开其余 N 人”查看完整名单，再点“收起”。',
  '获得此权限的账号可在搜索框旁点“全部已读”。确认后，本人的群聊、私聊、子订单、隐藏分组和未读提及都会标为已读，不受当前筛选条件限制，不影响其他人。只想处理一个会话时，请点“取消”并使用该会话的菜单。',
  '红色数字表示未读提及条数。点击数字或带“提及我”“全员提及”的预览可定位到原消息。有个人提及时优先定位个人消息。合并会话会打开实际收到提及的订单。',
  '核实消息后，打开会话菜单点“标为已读”。合并订单菜单中的“全部标为已读（含子订单）”会同时处理关联订单。如只想处理当前订单，进入对应会话使用顶部的“标为已读”。',
  '发送时明确选择人员、部门、所有人或经理范围，按实际解析对象生成提及。项目经理范围按当前项目责任人员解析；正文出现姓名不等于对方已被通知。',
  '会话消息及系统侧栏会话数字统计未读提及，普通留言只在具体会话显示灰色未读点，灰点表示普通未读消息，不是在线状态；数字表示未读@提及。发送人区域默认折叠；展开后支持多选（所选人员之间为“或”），并与其他条件同时筛选。快速切换不会采用旧查询结果。',
  '提及箭头支持首尾循环：第一条向前到最后一条，最后一条向后到第一条。@我与@所有人按当前入口分别查看。',
  '普通群聊、私聊不额外弹Windows提醒；系统业务通知和实际@提及可主动提醒，仍受浏览器授权和系统通知设置限制。']},
 {id:'chat-history-search',group:'消息与检索',title:'聊天记录、图片和组合搜索',images:[{src:'/help/20261202/chat-search-intersection.jpg',alt:'图片类型、发送人和日期同时筛选',caption:'同时满足全部条件：图片与视频、Bob、12月2日（当前组件，演示数据）'}],steps:[
  '点击聊天记录，按关键词、发送人、日期和内容类型查找，需要时勾选消息收藏。关键词按空白分词，各词都要命中，忽略大小写，顺序不限。',
  '图片页包含附件和正文中的截图；结果保留原会话权限，点击可定位原消息。',
  '多个条件按“同时满足全部条件”组合。例如选择图片与视频、某发送人和日期范围，只显示该人员在该时间段内发送的图片或视频；关键词、收藏及文字格式也继续同时限制结果。没有交集时显示没有匹配的消息，不退回其他条件的结果。',
  '修改条件会清除旧结果；文本停止输入400毫秒后查询，回车和查询按钮可立即执行。加载更早记录沿用全部条件，旧请求与普通消息轮询不会混入筛选结果；点击重置恢复全部记录。',
  '文字格式可多选，同时满足才命中。例如红字与加粗同时勾选，只找同时带这两种格式的内容。']},
 {id:'chat-emoji',group:'消息与检索',title:'发送表情和翻译行业贴图',steps:[
  '在聊天输入框的工具栏点击笑脸，选择「常用」「翻译梗」「工作交流」或「自定义」。选中的内容会插入光标所在位置，已选中的文字会被替换。',
  '「常用」里有 32 张小猫贴图。把鼠标移到表情上可预览配文，例如「笑出两行泪」「气到炸毛」。最后一行是「鞠躬闪了腰」和「丝滑下跪」。单独发送时显示大图，和文字一起发送或连续插入多张时按顺序显示小图。',
  '「自定义」仅本人可见。可上传 3 张 PNG、JPEG、GIF 或 WebP 图片，另可点击他人表情旁的「＋」收藏 3 张。每张上限 10 KB。点击右上角的 × 并确认删除后，可补充同类表情。已发送的表情仍保留在原消息中。']},
 {id:'chat-text-format',group:'消息与检索',title:'红字、高亮、加粗与下划线',steps:[
  '先选中输入框中的文字，再点击文字格式。支持红字、蓝字、浅蓝高亮、黄色高亮、加粗，以及黑/红/蓝色下划线。',
  '清除格式只清除选中范围；继续编辑时按文字变化调整已有标记。未选中文字时会提示先选择。',
  '发送后的正文保留格式；回复、引用和草稿按对应入口保留文字和截图。',
  '发送截图或附件时，系统会将文字格式与最终正文同步。旧失败消息重试也会重新校准；遇到“文字格式与消息正文不一致”时，更新页面后在原失败消息上重试，不必删除正文或重新上传附件。重试保留原消息编号，避免重复发送。']},
 {id:'chat-notifications',group:'通知与协作',title:'会话通知、系统铃铛与五项筛选',headers:['入口','主要内容'],rows:[
  ['会话消息','聊天、@我及@所有人，不与系统铃铛重复统计。'],
  ['会话通知','资源需求发送与回执、总结分类保存后的定向通知。'],
  ['系统铃铛/收到的通知','项目交接、任务、发票、行政考勤、报告沟通及会议等业务提醒。'],
  ['会议回执','不另发通知；历史回执不显示、不计入通知未读。在会议列表和回执窗口查看。']
 ],paragraphs:[
  '会话通知、系统通知及收到的通知提供关键词、类型、阅读状态、发送人、执行状态五项条件，可组合查询。发送人只列当前账号可见通知涉及的人员。',
  '阅读不代表执行。执行状态包括待执行、已收到、执行中、已完成、已取消和不涉及执行，仅按业务已有记录判断。',
  '总结的通知对象、可查看人员和跟进人员是不同设置；仅添加跟进人不表示已发送通知。']},
 {id:'chat-project-events',group:'通知与协作',title:'项目自动通知、状态简报与路径',paragraphs:[
  '同一订单首次建立有效会话后，后续通知继续发送到原会话，跨天不另建第二个。日期目录只用于首次归档。自动通知注明【登记时自动发送】。',
  '新建及完整项目通知中，口译、标注、招聘带项目路径，笔译带原文路径。空路径不展示，发送时不重新读取本地或网络目录。',
  '口译编辑保存会自动发送会话，邮件仍需对应发送操作。若本次改变状态，只发新状态和原因，不重发原项目详情；自动状态说明登记/选定的人选，手动变更使用填写的原因。未改变状态仍发送完整项目信息。',
  '未保存内容按账号和项目隔离保留，不等于正式保存，也不会因保存草稿发送邮件或会话。项目已保存而发送失败时，按提示重试发送，避免重复新建订单。']},
 {id:'chat-project-report',group:'通知与协作',title:'项目身份、工作报告与反馈',images:[{src:'/help/20261217/report-fill-choice.png',alt:'自动带入或空白填写',caption:'普通群聊点击工作报告后的填写方式（演示数据）'}],paragraphs:[
  '相关窗口标题显示项目类型、订单号、名称、状态和负责人。点击订单号查看详情，操作前先核对项目身份。',
  '点击“工作报告”后选“自动带入”或“空白填写”。普通技术群及其他未关联项目的群聊默认带入“沟通与协作 → 系统群聊沟通”，具体任务填入会话名称。私聊只选“沟通与协作”。关联开发任务的技术群带入“开发工作”和任务资料。关联项目的群聊带入项目分类及订单资料。旧草稿可继续使用，提交前核对任务和耗时。',
  '报告工作项沟通可发给报告作者及当前参与人、所有人、部门或指定多人。报告作者同步收到，接收人从系统通知进入对应工作项继续回复。',
  '客户联系方式沿用原权限，不能因为收藏、检索、打开会话或自动通知而扩大查看范围。']}
]

chatNavigationHelpSections.push(
 {id:'chat-message-tags',group:'收藏与窗口',title:'消息收藏标签：新增、多选、取消与双回车',steps:['消息右键→消息收藏，会弹出标签小窗；已有收藏可从收藏夹中的“标签”再次编辑。标签名称及颜色共享，收藏消息与标签关联只属于当前账号。','输入新标签后第一次 Enter 将名称选入，第二次 Enter 保存；已有标签可用下箭头选择，第一次 Enter 选定，第二次 Enter 保存。支持多选，也可点击保存。','点击标签旁×只移除当前消息的该标签，不删除共享标签。点击取消收藏会移出个人消息收藏；标签弹窗取消仅放弃本次标签编辑。','在收藏夹→消息收藏，按关键词搜索消息、项目或客户名，也可用色块+名称的标签下拉筛选；点击“打开会话并定位此消息”回到原记录。'],tip:'截图中的待回复、待处理等为演示标签，可按实际需要自定义。'},
 {id:'chat-personal-folders',group:'入口与目录',title:'自定义：个人五级文件夹及拖入群聊/单聊',steps:['在会话分组找到“自定义”，点击右侧＋创建个人文件夹；子文件夹可继续创建，最多五级。','从近期列表或全部群聊拖入会话；单聊可从单聊列表拖入。点击个人文件夹，可在列表中同时查看其中的群聊和单聊。','拖动个人文件夹或其中会话可调整顺序和归档位置；自定义根目录也可通过左侧拖动手柄在公共目录间移动。','个人目录、名称及归档按账号保存，其他账号无法查看；移除归档或文件夹不删除原会话、消息，也不会扩大会话访问权限。'],paragraphs:['点击“全部分组（折叠/展开）”整块区域可统一收起或展开。各文件夹上次的展开/折叠状态会保留。']},
 {id:'chat-development-notes',group:'通知与协作',title:'开发笔记、截图、文件与保存历史',images:[
   shot23('split','点笔记标题展开，拖动分隔线调节两栏宽度'),shot23('note','在本人笔记中保存、查看历史或删除笔记'),shot23('delete','确认删除前核对笔记标题和删除范围')
 ],paragraphs:[
   '笔记默认折叠，点标题展开。拖动中间分隔线调整两栏宽度，点“默认宽”复位。点“收起”专看另一栏，点“恢复双栏”返回。',
   '有编辑权限的区域可点“增加编辑框”。点“删除笔记”后先核对标题，点“取消”保留。点“确认删除”会同时删除正文、草稿、历史版本和附件，无法恢复。获授权管理两个区域的账号也可在另一栏创建、编辑及删除笔记。操作前先核对所属区域，保存历史记录实际保存人。',
   '已授权账号可从会话导航进入开发笔记。支持文字格式、截图和文件，点击保存笔记保存正文，保存历史用于核对每次保存的内容。','入口和编辑权限按账号授权，未授权账号不会因为打开帮助而取得笔记访问权限。未保存提示及本机草稿不代表已经保存到正式记录。']})

chatNavigationHelpSections.push({id:'chat-work-report-entry',group:'通知与协作',title:'会话工作报告按钮与带入确认',paragraphs:['群聊、项目沟通、单聊的顶部工具栏提供工作报告按钮。点击后先选择自动带入或空白填写。项目会话带入真实关联项目的订单号、项目名称和客户名称。','没有关联项目或开发任务的群聊按「沟通与协作 → 系统群聊沟通」填写，单聊按「沟通与协作」填写。系统把会话名称填入具体任务，请核对内容并填写工作量、单位和耗时。','合并会话、小窗和平铺窗口的置顶、收藏、已读工具各显示一组。工作报告弹窗停止编辑400毫秒后本机保存草稿、约3秒同步云端；正式确认前仍需核对实际内容。']})

chatNavigationHelpSections.push(chatShiftHelpSection,chatAcknowledgementHelpSection,selectedMentionHelpSection)

chatNavigationHelpSections.push(translationDeadlineHelpSection)

chatNavigationHelpSections.push(mentionSenderWorkflowHelp,taskProgressWorkflowHelp,filePreviewWorkflowHelp)

chatNavigationHelpSections.push(
 chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,chatLoadingHelp,chatProjectFieldsHelp,morningProjectContextHelp,
 {id:'chat-file-drop',group:'消息与检索',title:'拖入图片和文件到聊天窗口',images:[shot23('file','点击回形针发送文件，发送前点 × 移除待发附件'),{src:'/help/20261202/chat-file-drop-target.jpg',alt:'拖入文件时显示接收提示',caption:'拖到会话后松开鼠标，添加图片或文件（当前组件，演示数据）'},{src:'/help/20261202/chat-file-drop-ready.jpg',alt:'拖入文件上传后等待发送',caption:'附件上传后可移除；点击发送才发送到会话（当前组件，演示数据）'}],steps:[
  '标注群、单聊、讨论群和笔译会话支持从电脑拖入图片及文件。可拖到聊天内容区、输入框或标题栏；小窗、最大化和桌面置顶窗口沿用相同入口。',
  '普通会话、项目群、讨论群和进账子会话支持翻译文件、字幕、设计源文件及其他普通格式。点回形针“发送文件”或子会话的“上传附件”，核对待发文件名。可执行程序、安装包、脚本、快捷方式、含宏文档及部分高风险内容会被拦截。请核实文件来源，压缩包内部未进行病毒扫描。',
  '松开鼠标后复用现有附件上传与校验；一次可拖入多个文件。上传完成后可继续填写文字，点击发送才会发布消息；待发送附件可移除。',
  '发送中、发送失败等待重试或会话不可用时不接收新附件。普通文字、链接和会话条拖动不会被当作文件上传。',
 ]},
 {id:'chat-desktop-pin',group:'收藏与窗口',title:'图钉：跨软件的桌面置顶会话',images:[{src:'/help/20261201/chat-desktop-window.png',alt:'桌面置顶会话窗口',caption:'真实桌面置顶会话组件（演示数据）；已验证切换标签和最小化宿主浏览器后仍可见，点击放大'}],paragraphs:['点击会话标题栏图钉，使用支持此能力的桌面版Chrome或Edge打开独立置顶窗口。切换浏览器标签页、切到其他软件或最小化宿主浏览器时，置顶会话仍保持显示；不支持的浏览器会明确提示。','使用HTTPS或localhost访问。浏览器最多保留一个这种置顶窗口；再次固定不同会话会切换其内容。窗口继续沿用当前账号与会话权限，不会给其他人增加权限。','置顶窗口中的最小化可将会话收入原页面右下角；关闭置顶只关闭这个桌面窗口。关闭或刷新来源标签页、关闭浏览器或退出登录时，置顶窗口也会关闭。'],tip:'图钉与右上角还原按钮不同：图钉打开桌面置顶窗口；还原只是恢复网页内会话窗口大小。'})

chatNavigationHelpSections.push(savedChatHelp,imageCopyHelp,headerHelp)

chatNavigationHelpSections.push({id:'chat-direct-unread-badge',group:'消息与检索',title:'私聊标签及每条会话的红色未读数字',images:[{src:'/help/20261205/direct-session-unread.jpg',alt:'私聊标签及每条会话的红色未读数字',caption:'实际会话组件，模拟新私聊及已读状态（演示数据）'}],paragraphs:['私聊消息（包括私聊中的@我）只在私聊区域显示，未读数字仍按实际未读消息统计；不会混入近期群聊的@我列表、提及总数和发送人筛选。','私聊标签旁的红色数字合计当前账号所有私聊的未读消息条数；新消息到达后更新，已读后减少，全部读完后隐藏，超过99条显示99+。鼠标悬停可查看实际条数。','每条私聊会话右侧也显示该会话的未读消息数，超过99条显示99+，已读后减少或隐藏；不是普通未读圆点。手动标记未读但没有实际未读消息时保留圆点，不虚构消息条数。切换到私聊标签不会直接清除未读；仍需查看对应会话。数字不受当前关键词、分组或分页限制，同一会话打开多个窗口不会重复计数。']})

chatNavigationHelpSections.push({id:'chat-private-list-search-scope',group:'入口与目录',title:'群聊与私聊的列表位置、搜索范围',images:[{src:'/help/20261204/chat-private-keeps-groups.png',alt:'私聊与中间近期群聊同时显示',caption:'选中私聊时，中间群聊保留且未选中的卡片为白底（演示数据）'},{src:'/help/20261204/chat-private-group-selected.png',alt:'仅选中的群聊显示底色',caption:'私聊列表仍在左侧，只有当前选中的群聊带选中底色（演示数据）'},{src:'/help/20261203/chat-private-search-scope.png',alt:'群聊私聊聊天记录的搜索范围',caption:'搜索下拉依次为群聊、私聊、聊天记录（演示数据）'}],paragraphs:['选择私聊后，私聊列表固定显示在左侧标签下；采用中间列表布局时，近期群聊仍保留在中间，不受私聊关键词筛选影响。选中私聊时，未选中的普通群聊为白底，未选中的置顶群聊为灰蓝底；当前选中的群聊使用浅绿色，收藏或普通未读不改变其他会话底色。中间可直接打开群聊，左侧私聊浏览仍保留。近期群聊只显示群聊。','搜索范围依次提供群聊、私聊、聊天记录；选择群聊或私聊时同步切换对应标签。群聊搜索不混入私聊，私聊搜索不混入群聊。关键词继续支持空格分词 AND 搜索，清空后恢复当前范围。']})

chatNavigationHelpSections.push({id:'chat-project-entry-count',group:'入口与目录',title:'近期群聊数量与标注项目操作入口',images:[{src:'/help/20261204/chat-count-project-menu.jpg',alt:'近期群聊数量和标注项目菜单',caption:'标签下显示总数，右上角四宫格展开标注项目操作（实际组件、演示数据）'}],paragraphs:['近期群聊标签下显示当前列表的会话总数，随筛选及会话增减同步变化；置顶或取消置顶不会移除该会话。私聊旁的中间群聊列表采用同一规则。','标注项目会话右上角四宫格提供项目编辑、项目进度、资源需求、技术需求、试标试采管理和 AI 分析；关联标注项目的讨论群也可识别该入口。具体操作依照当前账号权限显示，无查看权限时入口禁用并说明原因。']})

chatNavigationHelpSections.push(chatRecoveryWindowHelp)

chatNavigationHelpSections.push({id:'chat-all-recent-title',group:'入口与目录',title:'点击会话分组标题返回全部近期群聊',images:[{src:'/help/20261205/all-recent-groups-title.jpg',alt:'会话分组标题返回全部近期群聊',caption:'点击标题清除具体分组筛选，恢复所有分组的近期群聊（实际组件、演示数据）'}],paragraphs:['在某个分组、收藏夹或搜索结果中，点击左侧“会话分组”标题，列表会切回所有分组的近期群聊，重置到第一页并清除关键词、人员及标注筛选。','各分组的展开状态和右侧当前聊天保持不变；全部分组旁的上下双箭头独立控制目录折叠／展开。']})
chatNavigationHelpSections.push({id:'chat-dec09-folders-width-mentions',group:'入口与目录',title:'分组折叠图标、默认宽与已读提及',images:[{src:'/help/20261209/chat-folder-icons-and-width.png',alt:'会话列表的折叠图标与默认宽入口',caption:'上下双箭头折叠全部分组，向内双箭头折叠所有会话，右侧默认宽恢复列表宽度（实际组件、演示数据）'},{src:'/help/20261209/chat-recent-mention-read-state.png',alt:'近期群聊未读和已读提及样式',caption:'未读提及显示红色；已读保留浅黄色底、棕色文字的提及标记（实际组件、演示数据）'}],paragraphs:['全部分组使用上下双箭头表示折叠／展开，旁边向内收拢双箭头用于折叠所有会话；悬停可查看文字说明。标题靠左，收藏夹、帮助和默认宽靠右。','分组区域和会话列表分别提供默认宽。右侧列表顶部的默认宽只恢复该会话列表宽度，默认约300px；不改变另一区域的宽度，也不切换当前会话。','近期群聊中，未读提及的项目名称及[@我]标记显示红色；已读后项目名称恢复普通颜色，仍保留浅黄色底、棕色文字的[@我]标记。实际可见消息的阅读回执保存成功后，立即更新对应提及状态；目录和历史提及也按逐条回执判断已读，屏幕外尚未阅读的提及保持未读，不因查看某条消息而整群清除。若图片提示附件已过期或不存在，说明当前读取失败，不能仅凭该提示认定上传失败；刚粘贴或刚发送的截图若暂时加载失败，可点击图片位置的重新加载。只有系统确认超过保留期时才提示过期；消息暂未同步或关联未匹配会分别提示，不再统一显示为过期。']})
chatNavigationHelpSections.push({id:'technical-chat-report-prefill',group:'通知与协作',title:'DT开发会话填写工作报告',images:[{src:'/help/20261206/technical-chat-report-prompt.jpg',alt:'开发任务带入确认',caption:'开发任务编号、名称与具体任务的带入选择（演示数据）'},{src:'/help/20261206/technical-chat-report-filled.jpg',alt:'开发会话带入具体任务',caption:'自动带入后核对本次工作内容，并填写工作量、单位和耗时（演示数据）'}],paragraphs:['在已关联开发任务的DT会话点击工作报告，选择自动带入或空白填写。自动带入时，开发任务编号写入订单号，任务名称写入项目名称，任务正文写入具体任务，任务类型为开发工作。','编号和名称从真实关联任务读取，不从会话标题猜测。具体任务可按本次实际工作调整，再填写工作量、单位、耗时并保存；带入不会自动提交报告。任务正文超过报告单项10000字限制时会提示并带入前10000字，请核对。','普通讨论群或未关联具体开发任务的群仍沿用会话名称带入规则。开发任务及会话的原有成员、部门与报告权限继续生效。']})

chatNavigationHelpSections.push({id:'chat-pinned-selected-colors',group:'入口与目录',title:'置顶灰蓝底与当前选中浅绿底',images:[{src:'/help/20261208/chat-pinned-selected.png',alt:'置顶未选中为灰蓝底，当前会话为浅绿底',caption:'全部会话目录使用相同的置顶、选中规则（实际组件、演示数据）'},{src:'/help/20261208/chat-pinned-active.png',alt:'已置顶会话选中后改为浅绿色',caption:'同一会话既置顶又选中时，优先显示选中底色（实际组件、演示数据）'}],paragraphs:['全部群聊、近期会话等列表中，未选中的置顶会话使用灰蓝色；当前选中会话使用浅绿色，已置顶且选中时也使用浅绿色。置顶向上箭头、桌面置顶图钉与收藏星号仍分别操作。','笔译会话顶部方向及交稿时间也适用于桌面置顶窗口。标注的客户经理、项目经理、我是项目经理与项目状态按钮，在关联项目讨论群及小窗中使用同一项目资料。']})

chatNavigationHelpSections.push({id:'chat-mention-inbox-read-colors',group:'入口与目录',title:'@我历史提及列表的已读与未读颜色',images:[{src:'/help/20261210/chat-mention-inbox-read-state.png',alt:'历史提及列表已读与未读颜色对照',caption:'实际历史提及组件：已读项目恢复普通标题颜色，保留非红色提及标记；未读仍标红（演示数据）'}],paragraphs:['@我、@所有人的历史提及列表按每条消息的未读状态显示颜色。同一会话合并显示时，只要这一组还有未读提及，会话名就保持红色。「按会话」还会检查当前筛选范围内下一页的未读提及。全部读完后标题恢复普通颜色。每条未读提及单独标红并显示「未读」，已读的[@我]保留浅黄底棕字，已读的@所有人保留浅蓝底。','近期群聊的@我列表及数量只包含群聊提及；私聊保留私聊区红色未读数字，不混入群聊提及。这个入口展示的是逐条历史提及，与按会话汇总的近期群聊列表不同。已读消息继续保留在历史列表；选择、定位消息不会直接把其他尚未阅读的提及改为已读。']})

chatNavigationHelpSections.push({id:'chat-urgent-project-notice-avatar',group:'入口与目录',title:'紧急项目预告知的红色急字图标',paragraphs:[
'近期群聊中，当前消息为紧急项目预告知时，左侧原姓名或群名首字改为红色急字。会话目录、历史会话列表使用同样规则，已读或未读不改变急字颜色。',
'按紧急预告知的标准前缀识别，并兼容旧版急字标记；不会仅因群名含紧急，或普通聊天提到紧急项目预告知，就替换图标。提及颜色、未读数字及会话打开操作沿用原规则。'
],images:[{src:'/help/20261211/chat-urgent-project-notice-avatar.png',alt:'紧急预告红色急字与普通会话图标对照',caption:'近期群聊：紧急预告显示红色急字，普通会话保留原图标（实际组件、演示数据）'}]})

chatNavigationHelpSections.push(chatDec11FixesHelp)
