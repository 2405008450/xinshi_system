const shot = (name, caption) => ({ src: `/help/20261215/${name}.png`, alt: caption, caption: caption + '（真实组件、隔离演示数据，点击放大）' })

export const recountCoverageHelp = {
  id: 'translation-recount-original-folders', group: '登记与工作量', title: '按原路径重新提取整个文件夹，核对后覆盖工作量',
  steps: [
    '母订单、子订单管理、批量子订单、咨询临时订单及工作量统计窗口均支持重新提取。使用原文路径，文件夹包含下级目录；本机文件需重新授权，可选择共同上级目录，同名文件按相对路径匹配。',
    '打开“重新提取工作量”，核对路径、模式和 OCR 选项，再点击“开始提取”。无扩展名的上级订单复选框置灰，全选时自动跳过。子订单按原路径匹配。',
    '提取后核对新旧值，点击“确认更新”，底部显示更新成功和失败的数量。只覆盖我司统计中成功取得的项目，文件名、路径、订单号和层级保持不变。直接关闭窗口不会保存。',
    '凯琛留学教育在 A 模式重新提取时自动填入文件类型二级，可下拉修改。一个订单对应多份不同类型的文件时，逐份显示识别结果，保留原订单分类供人工核实。',
    '凯琛留学教育的银行流水沿用原版本，可人工改选版本并随确认更新保存。拆页订单需先撤销拆页，再重新统计。UNC路径须运行服务的机器具有实际共享权限，本机演示不代表共享目录验收通过。',
  ], images: [shot('recount-original-path', '重新提取：原路径、递归目录、OCR选项及银行流水版本'), shot('recount-compare-results', '核对逐文件统计及新旧值后点击确认更新')],
}

export const certificateSyncHelp = {
  id: 'kaichen-certificates-pricing-sync', group: '客户单价与文件分类', title: '凯琛：文件类型二级、银行流水版本和含税参考价联动',
  steps: [
    '新增笔译项目先填写客户简称；未选客户就操作其他业务字段或读取路径时，会提示请先填写客户简称，确认后定位到该字段。编辑已有项目仍按原流程。',
    '凯琛留学教育在A模式提取时自动判断文件类型二级及份数；文件类型可搜索下拉选择，页数、份数、字数及字符数可人工核对补填。B模式不识别正文证件类型。红色需人工核实必须结合原文件核对。',
    '项目子订单、子订单管理、财务主表客户单价区及当前对账单的文件类型二级互相同步。修改成功后其他已打开页面更新；失败时保留原值并显示原因。历史已保存快照不会随当前分类回写。',
    '凯琛的中译英方向统一显示为中文（简体）→英语（美国），原始语种数据仍保留，其他客户不受影响。项目子类型新增NAATI盖章，位于NAATI翻译之后，与普通盖章分别选择和筛选。',
    '识别为银行流水后，使用银行流水版本下拉人工选择柜台打印版或下载版。参考含税价分别为35元/页和25元/页；未选择时不自动猜测单价。重新提取保留版本，可直接修改，无需再次统计。',
    '凯琛参考价还提供NAATI盖章25元/页。财务按客户、方向、项目子类型、文件类型二级、CNY、统计口径及含税条件共同匹配；普通证明文件按我司原文字符数（不计空格）分档，不能用普通字数替代。',
    '自动匹配用于合适的空白价格项；已保存的财务金额不会被静默覆盖。先核对文件分类、版本和统计值，再采用参考价及保存。单笔分类读取失败时可单独重试，不应阻断整个财务主表。',
  ], images: [shot('certificate-project-sync', '项目子订单中的文件类型二级与标准中译英方向'), shot('certificate-manager-sync', '子订单管理：文件类型二级和银行流水版本'), shot('certificate-finance-sync', '财务主表客户单价区：分类、版本和匹配条件'), shot('certificate-rate-catalog', '客户参考价：翻译及NAATI盖章、币种与统计口径')],
}

export const studentStatementLayoutHelp = {
  id: 'kaichen-statement-compact-layout', group: '对账单', title: '凯琛对账单：合并来稿日期和学生姓名，紧凑金额列',
  paragraphs: [
    '凯琛留学教育对账单中，来稿日期相同的相邻行合并，学生姓名相同的相邻行单独合并；不是按整个表格任意跨行合并。其他客户沿用原排版。',
    '翻译方向自动适配宽度，最多显示两行；单价、小计去掉CNY，列宽及备注列缩窄，合计仍保留CNY，其他外币标识保留。预览、Excel及PDF保持相同排版规则。',
    '当前对账单读取最新文件类型二级，导出前核对分类与统计；已保存历史快照保持原样。下载后应核对分页、合计、币种及相邻合并行。',
  ], images: [shot('statement-student-layout', '同来稿日期及学生姓名分别合并，合计保留CNY')],
}

export const managerDealsHelp = {
  id: 'consultation-manager-deals', group: '数据分析', title: '客户经理成交：饼图、项目类型和具体咨询明细',
  steps: [
    '数据分析 → 客户经理成交，按需选择日期后查询；未指定日期时包含全部可统计记录，重置清除日期及当前选中的经理、项目类型。',
    '按新咨询记录的客户经理和咨询时间（UTC+8）统计。接单数为咨询记录数，成交数为当前状态已确认的记录数；同客户多次咨询分别计数。这里的成交率不是回款率。',
    '点击经理饼图或查看项目类型，展开该经理的各项目类型，显示接单量、成交量及成交率。点击接单数量或查看具体项目查看该类型全部记录；点击成交数量只看已确认记录。',
    '点击查看全部项目返回该经理全部类型。下方明细可分页、切换每页条数，在详情列点击查看详情，以小窗核对客户、联系人、咨询描述、来源、跟进情况及未成交原因。',
  ], images: [shot('manager-deals-pies', '数据分析 → 客户经理成交 → 各经理饼图'), shot('manager-deals-projects', '点击饼图展开项目类型、接单量和成交量'), shot('manager-deals-detail', '查看具体项目 → 查看详情小窗')],
}

export const mentionGroupingHelp = {
  id: 'chat-mention-session-time-grouping', group: '阅读与回复', title: '@我近期群聊：按会话和按时间',
  paragraphs: [
    '会话 → @我 → 近期群聊，在发送人·展开右侧选择按会话或按时间。按会话将同一会话的提及集中显示，并按各会话最新提及时间倒序。按时间为默认，保留原有未读优先顺序。',
    '按会话默认只加载今天的提及。可直接选择昨天至今、过去一周、过去一个月或全部，也可以在列表底部继续加载。过去一周和过去一个月分别包含今天在内的 7 天和 30 天，按香港时间零点换日。发送人和条数随范围更新。',
    '按时间下，连续属于同一会话的消息只显示一次会话名称；同一会话中间穿插其他会话时仍保留时间上下文。两种模式均保留每条消息的发送人、时间、未读标记和独立点击定位。',
    '发送人筛选仍可多选，与关键词、项目及状态条件组合；切换排序不删除消息，也不改变访问权限。',
  ], images: [shot('mention-group-time', '按时间：连续同会话只显示一次名称'), shot('mention-group-session', '按会话：同会话全部提及集中显示')],
}

export const developmentReportCountHelp = {
  id: 'resource-development-registered-count', group: '工作报告', title: '登记成功条数与已添加微信／企微条数分别统计',
  paragraphs: [
    '资源开拓生成工作报告时，“开拓记录登记成功X条”统计已登记记录；“其中已添加微信或企微Y条”只统计已添加联系方式的记录。Y为0不等于登记失败。',
    '重新打开旧草稿会更新这段统计文案；已确认、已发送报告保留原内容。核对登记记录和当日实际工作后再提交报告。',
  ], images: [shot('development-report-counts', '工作报告具体任务中分别展示登记量与添加量')],
}

export const chatLocalPreviewHelp = {
  id: 'chat-local-preview-retry', group: '加载与网络恢复', title: '本机记录预览、重试与断线补发',
  paragraphs: [
    '打开已有会话，等待服务器同步时可能先显示“本机记录，可能有更新”。这里只读展示最近加载的文本，附件或卡片显示占位；不代表已经同步，也不会因此提交已读。首次打开仍会向服务器核对权限和未读位置。',
    '同步失败时点击重试；恢复连接后以服务器内容为准。浏览器不支持本机缓存时继续正常读取服务器。退出登录、登录状态变化或权限被拒绝后，旧预览会清理；指定消息定位时直接读取服务器。',
    '网络错误或超时导致发送失败的消息，在30分钟内恢复连接且会话处于活动状态时，会使用原消息标识重试，避免重复发送。业务或权限错误、取消请求不自动重试；关闭浏览器后没有后台补发服务。项目沟通仅重试与原发送内容一致的本机草稿。',
  ], images: [shot('chat-local-preview-retry', '本机记录预览中的同步提示及重试按钮')],
}

export function dec15LaterModuleHelp(path = '', title = '') {
  const scope = path + ' ' + title
  return [
    ...(/translation|笔译/.test(scope) ? [certificateSyncHelp, studentStatementLayoutHelp, ...(!/finance/.test(path) ? [recountCoverageHelp] : [])] : []),
    ...(/consultation|新咨询/.test(scope) ? [recountCoverageHelp] : []),
    ...(/data-analysis|数据分析/.test(scope) ? [managerDealsHelp] : []),
    ...(/chat|会话|聊天/.test(scope) ? [mentionGroupingHelp, chatLocalPreviewHelp] : []),
    ...(/resource|资源开拓/.test(scope) ? [developmentReportCountHelp] : []),
  ]
}
