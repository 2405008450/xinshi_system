const shot = (name, caption) => ({ src: `/help/20261215/${name}.png`, alt: caption, caption: caption + '（真实组件、隔离演示数据，点击放大）' })

export const bidQualificationHelp = {
  id: 'sales-required-qualifications', group: '招投标管理', title: '所需资质：登记、搜索、编辑及填写工作报告',
  steps: [
    '销售/营销管理 → 招投标管理，在招投标资料下方点击默认收起的“所需资质”标题展开。点击“新增资质”，填写资质名称，选择翻译、翻译技术、通用技术、AI技术或其他（自定义）。选择其他后必须填写自定义需求场景。',
    '安排人可按姓名或账号搜索选择；实施人支持从公司人员中多选，勾选后点击确认。按实际情况填写预定完成日期、实际完成日期。点击保存后由系统记录填写人和填写日期，编辑不改变首次填写人及日期。取消不会保存本次输入。',
    '需求场景右侧的详情列，点击“查看／编辑”打开资质详情窗口，补充材料要求、标准、流程等文字后点击保存。详情独立保存；仅有查看权限时显示查看详情。弹窗可通过标题栏拖动。',
    '查询框覆盖资质名称、需求场景、安排人、实施人及填写人。多个空格分隔关键词须同时匹配，停输400毫秒查询，也可回车或点击查询。清空恢复列表，重置清空查询并返回第一页。',
    '点击行内编辑修改已保存资质，核对后保存。多人同时修改出现版本冲突时，保留当前输入，重新读取最新记录后核对，不要连续重复保存。',
    '区域标题右侧的“工作报告”打开本人工作报告填写窗口，按实际工作选择日期并填写任务、成果和耗时。资质登记与工作报告分别保存；保存资质不会自动提交一份工作报告。',
  ], images: [shot('qualification-collapsed', '所需资质默认收起，点击标题展开'), shot('qualification-details-list', '需求场景右侧详情列：查看／编辑'), shot('qualification-details-editor', '资质详情：补充说明并独立保存'), shot('qualification-multiple-implementers', '实施人支持公司人员多选，确认后保存资质'), shot('qualification-report', '展开所需资质 → 工作报告填写窗口')],
}

export const reportMissingHelp = {
  id: 'report-recent-missing-alerts', group: '查看与统计', title: '工作日缺报统计：红色人数、每日明细与今日忽略',
  steps: [
    '工作台 → 查看工作报告 → 工作日缺报统计。选项卡右侧的红色数字表示符合近期缺报条件的人数，同时符合两个周期也只计1人。行政部成员（包括跨部门兼任）均可查看人数和缺报名单，无需另配个人日报权限；报告正文仍沿用原查看权限。',
    '从昨天向前，按每个人有上班打卡的实际工作日统计：近5个工作日已写不超过3次，或近22个工作日已写不超过20次，即进入提醒。只算已确认报告，草稿视为未写；工作日不足相应周期时不按该周期判断。',
    '点击红色人数或查看名单，核对人员、部门、符合条件及每一天已写／未写情况。部门、人员和关键词条件共同限定名单，点击刷新提醒更新结果。',
    '点击某人的“今日忽略”，从当前提醒人数和名单中临时移除。点击“今日已忽略”，可查看被忽略人员并点击“恢复提醒”。忽略只影响本人在当前浏览器的提醒，UTC+8次日零点恢复，不改变已保存报告及下方常规缺报统计。',
  ], images: [shot('report-missing-count', '工作日缺报统计右侧红色人数与缺报名单'), shot('report-missing-days', '逐日已写、未写及今日忽略按钮'), shot('report-missing-ignored', '今日已忽略 → 恢复提醒')],
}

export const reportReminderHelp = {
  id: 'report-next-workday-reminder', group: '会话与提醒', title: '下一个工作日16点的补报提醒',
  steps: [
    '本人前一个实际工作日未提交报告时，在下一个实际出勤日16:00（UTC+8）通过会话铃铛提醒本人补填，并提醒填写今天的工作报告。按实际打卡工作日判断，不简单等于前一个自然日。',
    '已补交的不再提醒，草稿仍视为未提交，每人每天最多提醒一次。提醒不会自动创建或提交报告，也不会代替行政缺报统计。',
    '打开会话铃铛／通知，在类型筛选中选择“工作报告补填提醒”。点击通知进入所提示日期的工作报告，补充实际工作后确认提交；需要今日报告时再切回今天。',
  ], images: [shot('report-reminder-notification', '会话通知 → 工作报告补填提醒 → 点击打开对应日期'), shot('report-reminder-type', '通知类型筛选 → 工作报告补填提醒')],
}

export const annotationDec15Help = {
  id: 'annotation-region-matches-single-card', group: '项目登记与会话', title: '包含匹配全部地区语种，项目登记只发送一张卡片',
  steps: [
    '标注项目 → 语种详情 → 公开基准与人工听写对照。搜索词被报告语种名称包含时均可匹配，例如西班牙语可显示拉丁美洲、欧洲等多个地区结果。各地区分别展示名称、模型、样本数及结果，不把多个地区合成一条数值。',
    '创建项目及首次创建会话时逐条带入匹配的语种人才储备与转写评估。双语方向仍分别核对原语种与目标语种；没有结果显示暂无数据，不能据此推算项目识别准确率。',
    '新增标注项目核对资料后，选择“保存并发送会话”或“（紧急）项目预告知”，统一发送一条项目卡片，保留详情、截图、人才储备、转写评估和补充说明，并合并去重需要@的人员。选择“保存”只保存，不发送。',
    '邮件及会话同时发送时仍按原发送流程处理，查看结果提示；发送失败按原项目重试，不重复创建项目。此次合并不修改历史已发消息。',
  ], images: [shot('annotation-region-evaluations', '语种详情分别列出拉丁美洲、欧洲等地区的匹配结果'), shot('annotation-delivery-actions', '标注项目底部：仅保存、发送会话和紧急预告入口')],
}

export const weeklyShiftOrderHelp = {
  id: 'chat-weekly-shift-order', group: '排班与考勤', title: '本周班次安排按早早、早、晚、晚晚排序',
  steps: [
    '会话 → 排班与考勤 → 团队概览 → 本周班次安排。各部门内部默认按早早班、早班、晚班、晚晚班、其他班次排列，同班次按姓名排序。',
    '可按部门、人员或班次查询。先合并同一人员同一班次的适用日期、排序后再分页；筛选与翻页保持相同排序规则。重置恢复完整范围，不改变实际排班。',
  ], images: [shot('chat-weekly-shift-order', '本周班次安排：同部门按早早班、早班、晚班和晚晚班排列')],
}

export const catWorkflowHelp = {
  id: 'translation-cat-workflow-stages', group: 'AI 翻译平台', title: 'CAT项目流程：翻译阶段与两种校对方式',
  steps: [
    '笔译项目 → AI 平台 → 展开项目基础信息，选择项目流程。下拉同时显示流程名称及阶段顺序，先核对流程再创建任务。',
    '翻译类流程首个翻译阶段固定；后续阶段可改名，点击添加阶段增加，点击删除移除相应后续阶段。切换流程会重新带入模板阶段，创建前请重新核对。',
    '仅校对已有对应关系的Excel原文列与译文列时，选择对应的直接校对流程，无需对齐；分别上传原文、译文文档时，选择需要先对齐再校对的流程。两种校对流程的阶段固定，不能增删修改。',
    '校对流程的源、目标语种可同时留空，也可成对填写；不能只填一个或选择相同语种。翻译流程仍须填写不同的源、目标语种。',
    '已关联项目的语种和项目流程为只读。修改其他允许编辑的资料后点击同步项目变更；连接较慢时等待结果，失败时先刷新核对是否已创建或关联，避免重复新建。',
  ], images: [shot('cat-workflow-stages', 'AI平台 → 项目基础信息 → 项目流程与可编辑阶段'), shot('cat-proofread-workflow', '校对流程：固定阶段及源、目标语种提示')],
}

export const consultationVolumeHelp = {
  id: 'consultation-daily-volume', group: '数据分析', title: '咨询数量：每日曲线、日期范围与自然日／工作日／周末',
  steps: [
    '打开数据分析，选择新增的咨询数量页签。其他页签简化为客户来源、咨询方式、咨询类型、关键词、咨询状态等名称，原有统计仍在对应页签。',
    '默认最近30天。选择开始、结束日期后点击查询，也可在日期变更后查看自动更新结果；点击重置恢复默认日期及自然日。日期范围最多十年。',
    '自然日显示范围内每天的咨询次数；工作日仅显示周一至周五，周末仅显示周六日。目前不调整法定节假日及调休，这里的工作日不同于员工实际出勤日。',
    '按咨询时间的UTC+8日期计数，同一客户多次咨询分别累计，没有咨询的日期补0；未填写咨询时间的记录不计入。上方总量、天数、日均、曲线及下方明细使用同一日期类型，日均包含范围内符合类型的零咨询日期。',
    '曲线中的圆点可查看日期和当日数量，日期较多时可横向滚动；下方表格核对逐日日期类型和咨询数量。统计仅查询，不修改原始咨询记录。',
  ], images: [shot('consultation-volume-days', '数据分析 → 咨询数量 → 日期查询、总量及自然日曲线'), shot('consultation-volume-workdays', '切换工作日：仅周一至周五并重新计算日均'), shot('consultation-volume-weekend', '切换周末：逐日曲线和数量明细')],
}

export function dec15ModuleHelp(path = '', title = '') {
  const scope = path + ' ' + title
  return [
    ...(/data-analysis|数据分析/.test(scope) ? [consultationVolumeHelp] : []),
    ...(/translation|笔译/.test(scope) && !/finance/.test(path) ? [catWorkflowHelp] : []),
    ...(/sales-management|销售\/营销|招投标/.test(scope) ? [bidQualificationHelp] : []),
    ...(/workbench|schedule|工作台|工作报告/.test(scope) ? [reportMissingHelp, reportReminderHelp] : []),
    ...(/chat|会话|聊天/.test(scope) ? [reportReminderHelp, weeklyShiftOrderHelp] : []),
    ...(/annotation|标注项目/.test(scope) ? [annotationDec15Help] : []),
  ]
}
