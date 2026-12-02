const image=(name,caption)=>({src:`/help/20261202/${name}.jpg`,alt:caption,caption:caption+'（当前组件，演示数据；点击放大）'})

export const chatTaskbarHelp={id:'chat-taskbar-dec02',group:'收藏与窗口',title:'会话条：三态循环、显示记忆、数量上限与关闭全部',images:[image('chat-display','显示方式：三种模式、最多打开10条、关闭全部'),image('chat-partial','部分折叠：至少一半放入折叠会话名单')],steps:[
 '会话条与会话窗口分别控制。点击条上的会话名称，按“小窗→最大化窗口→只保留会话条”循环；在当前网页内切换，不另跳页面或浏览器窗口。',
 '打开小窗或最大化后，会话条仍保留；关闭窗口只收起窗口。只有点击会话条的×，或显示方式中的关闭全部，才移除会话条及其对应窗口，聊天记录保留。',
 '全部铺开显示所有会话条；完全折叠全部放入折叠名单；部分折叠最多铺开总数的一半，奇数时多折叠一条。即使只有一个会话条，部分折叠也会将它收起。',
 '显示方式和最多打开条数按本浏览器、当前账号保存，下次打开继续使用。最多打开默认10条，可选择1～10条；该数字限制已打开会话条总数，包含折叠和已打开窗口的会话。',
 '达到上限时，再打开新会话会提示先关闭已有会话条；恢复已经打开的会话不占新名额。要调低上限，先关闭超过新上限的条数。',
 '多窗平铺、另开一窗仍可作为整体收起，保留会话名称和窗口数量。小窗平铺最多6个，中窗平铺最多3个。',
]}

export const chatFolderCollapseHelp={id:'chat-folder-collapse-dec02',group:'入口与目录',title:'全部分组折叠与折叠所有会话分别控制',images:[image('folder-conversations-collapsed','折叠所有会话：分组名称继续显示'),image('folders-hidden','全部分组（折叠）：连分组名称一起收起')],paragraphs:[
 '点击左侧“全部分组（折叠）”，收起整个分组列表，包括一级分组名称；再次点击“全部分组（展开）”恢复列表。不会清除已选分组、删除会话或改动聊天记录。',
 '右侧“折叠所有会话”只收起各分组内部的会话及子目录，保留一级分组名称。需要查看某组时，点击该分组的展开箭头。两种折叠互不替代。',
]}

export const teamAttendanceHelp={id:'team-attendance-dec02',group:'排班与考勤',title:'团队概览：部门分组、班次与人员搜索、分页和周末夜班',images:[image('team-weekly','本周班次按部门分组'),image('team-pagination','每页10／20／50条选择及分页'),image('team-search','按人员和班次组合搜索，查询结果与分页共用同一范围'),image('team-weekend','周末值班显示部门；所有夜间值班放在最后')],steps:[
 '从会话导航点击排班与考勤，展开本周班次安排。列表先按部门排列，再显示该部门的日期、人员、班次和时段；未分配部门单独标识。',
 '人员、班次分别提供搜索框，可同时使用。空白分隔多个关键词时需全部匹配，忽略大小写，顺序不限；输入停止400毫秒自动查询，回车和查询按钮也可主动执行。清空搜索框立即恢复对应范围，重置清除两个条件。',
 '每页可选10、20、50条，默认10条；先筛选排序再分页。切换查询条件或每页条数回到第一页，部门标题只对应本页实际显示的记录。',
 '本周末值班人员显示部门名称，普通值班按部门排列；周末夜间值班统一放在全部普通值班之后，夜班内部也按部门排列。',
]}

export const consultationReportClientHelp={id:'consultation-report-client-dec02',group:'咨询表单',title:'咨询保存后填写工作报告：自动带入客户名',images:[image('consultation-report-client','新咨询对接工作项：订单号、项目名称与客户名一并带入'),image('contact-collapsed','咨询联系人的联系方式默认折叠，已填写内容保留')],paragraphs:[
 '新增咨询保存后完成工作报告填写，系统将本次咨询关联的客户全称、客户简称和客户标识一并写入该工作项。回到我的工作报告查看“新咨询对接”行时，客户名直接显示，不必再次搜索选择。',
 '客户名来自本次咨询登记并关联的客户，不从任务名称猜测。该规则用于后续新保存的工作项，不自动改写历史报告。',
 '咨询联系人仍必填，联系方式选填；联系方式区域默认折叠，有值时显示已填写。展开后可填写手机、微信、邮箱等，再次打开咨询恢复折叠。',
]}

export const consultationSaveRecoveryHelp={id:'consultation-save-recovery-dec02',group:'咨询与正式建项',title:'已确认咨询：保存进入建项、错误定位与等待结果',images:[image('consultation-orders','新增（临时）母订单／母子订单及项目名称、工作量入口')],steps:[
 '临时订单页签现称“新增（临时）母订单”和“新增（临时）母子订单”。选择单文件方式时，填写项目名称或提取到文件名即可；文件夹方式需填写原文路径，并读取提取至少两个文件名。',
 '状态调整为已确认后，符合以上条件且必填项完整时，点击保存进入确认建项窗口。未标星的工作量、客户类型等可暂不填写；提示“未保存”表示尚未完成提交，不等于缺少某个必填项。',
 '在确认窗口核对资料，选择确认建项并发送会话等操作。只发送会话不要求先填写邮件收件人。缺少必填字段时，表单定位到需要处理的字段并显示原因。',
 '提交中等待结果，避免连续重复点击。请求超时会只读核对该咨询是否已关联正式项目；已完成时按实际结果处理。仍无法核实时保留填写内容，请先查看项目及会话结果再重试，不重复建项。',
]}

export const chatLoadingHelp={id:'chat-loading-dec02',group:'收藏与窗口',title:'会话加载、多窗布局与分组颜色',paragraphs:[
 '小窗平铺保持瘦长窗口，宽屏可并排显示6个小窗；按当前视口安排列数，消息在窗口内滚动。另开一窗沿用同一会话，保留独立窗口状态。',
 '会话初始化失败时显示原因并允许重试，不会永久停留在加载状态。会话目录使用独立读取队列，降低首页报表或上传阻塞目录加载的影响。',
 '会话标题和操作文字使用深蓝灰色，保留浅蓝色背景和各分组识别色；颜色只辅助识别，状态仍以文字和实际操作结果为准。',
]}

export const dec02Sections=[chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,consultationReportClientHelp,consultationSaveRecoveryHelp,chatLoadingHelp]
export function dec02ModuleHelp(path='',title=''){
 const value=path+' '+title,result=[]
 if(/consultation|咨询/.test(value))result.push(consultationReportClientHelp,consultationSaveRecoveryHelp)
 if(/workbench|attendance|排班|考勤|工作台/.test(value))result.push(teamAttendanceHelp)
 if(/chat|会话|沟通/.test(value))result.push(chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,chatLoadingHelp)
 return result
}
