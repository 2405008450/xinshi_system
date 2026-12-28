const shot = (name, caption) => ({
  src: `/help/20261210/${name}.png`,
  alt: caption,
  caption: `${caption}（实际组件、演示数据，点击放大）`,
})

export const offboardingOverviewHelp = {
  id: 'offboarding-overview-workflow',
  group: '离职交接管理',
  title: '离职交接管理：发起入口、流程阶段与看板筛选',
  paragraphs: [
    '入口：人事管理 → 离职管理；员工本人也可在「个人中心」发起离职申请或查看指派给自己的审批与交接待办。',
    '页面顶部看板分别统计「待审批」「交接办理中」「3日内待停用」「已停用待收尾」「已办结离职」数量，点击卡片可快速筛选对应状态的离职单。',
    '发起方式分为两种：员工自发起需依次经过「直属主管审批 → 行政终审」后进入交接期；行政直接发起可免审批直接进入交接期，并支持针对失联/未走流程人员开启「立即停用账号」。',
  ],
  steps: [
    '点击右上角「发起离职办理」，选择离职员工、直属主管、行政跟进专员、最后工作日及计划停用时间。',
    '列表支持关键词（单号、姓名、账号、部门、释放邮箱）、办理状态、离职类型及高级筛选（部门、最后工作日范围、账号停用与邮箱释放状态）。',
    '点击「字段设置」可按当前账号自定义表格列显示；点击「交接模板配置」可维护默认生成的多部门交接清单模板。',
  ],
  images: [
    shot('offboarding-overview', '离职交接管理主页面：状态看板、查询栏、字段设置与办理列表'),
  ],
}

export const offboardingTimelineHelp = {
  id: 'offboarding-detail-timeline',
  group: '离职交接管理',
  title: '顶部流转进度条、节点气泡与总览操作',
  paragraphs: [
    '点击列表中的「办理」打开离职办理详情弹窗。顶部员工概览栏集中展示办理状态、账号停用状态、企业邮箱释放状态、最后工作日及当前账号可执行的操作按钮（审批通过、驳回、提前释放企业邮箱、立即停用账号、确认办结离职、取消/撤回）。',
    '下方 5 阶段流转进度条（提交申请 → 主管审批 → 行政终审 → 交接办理 → 办结归档）默认保持单行紧凑展示，仅显示阶段、负责人与简短状态。',
    '点击任意阶段节点即可弹出详情气泡卡片，查看该环节负责人、具体处理时间、在途业务/清单进度及审批意见或取消原因，方便快速定位当前卡点与跟进对象。',
  ],
  images: [
    shot('offboarding-detail-timeline', '离职详情弹窗：员工概览、5阶段进度条与点击节点弹出的详情气泡'),
  ],
}

export const offboardingBusinessHandoverHelp = {
  id: 'offboarding-business-handover',
  group: '离职交接管理',
  title: '业务全景扫描与四大板块项目归属交接',
  paragraphs: [
    '进入「业务全景扫描与一键联动」页签，系统实时扫描离职员工名下全部在途工作流执行任务、非项目任务、未来排班/周末值班，以及标注、笔译、口译、招聘四大板块的「项目经理 / 客户经理」主责归属。',
    '离职单在「待主管审批 / 待行政审批」阶段仅可预览待交接清单；审批通过进入「交接办理中」或「已停用待收尾」阶段后，行政专员与直属主管即可勾选项目并执行交接。',
    '交接操作与标注等板块原生的离职交接完全对齐：支持按板块（标注/笔译/口译/招聘）与主责角色（项目经理/客户经理）筛选，勾选部分项目后分批移交给不同在职同事，并可勾选「包含已结束/历史项目」处理跨期长周期项目。交接后自动写入各板块原生变更记录、同步子单字段并通知接收人。',
  ],
  steps: [
    '在上方联动栏选择在职交接人并填写交接原因（留空自动带出离职单号）。',
    '在「项目经理 / 客户经理主责」表格中勾选需要移交的项目，点击「移交已选主责（N）」，或直接点击「一键转交全部项目主责」。',
    '执行任务与个人任务点击「一键转交全部执行/个人任务」；最后工作日之后的排班与值班点击「一键清理未来排班与值班」（账号停用时也会按配置自动清理）。',
  ],
  images: [
    shot('offboarding-business-handover', '业务全景扫描与一键联动：按板块与角色筛选勾选、分批移交主责'),
  ],
}

export const offboardingChecklistHelp = {
  id: 'offboarding-checklist-and-deactivation',
  group: '离职交接管理',
  title: '离职交接清单、工作手机归还与账号/邮箱收尾',
  paragraphs: [
    '进入交接期后，系统按模板自动生成多部门离职交接清单，涵盖行政与办公资产（电脑外设、工作手机及工作号码归还）、IT 与外部账号、业务文档、财务报销及人事社保手续。如员工未配发工作手机等物品，经办人可标记为「不涉及」。',
    '清单区顶部展示完成进度条与「停用前必办 / 办结前必办」剩余项数。对应经办人或行政人员可逐条点击「确认完成」或「不涉及」，也可点击右上角「一键办结」将当前待处理交接项批量标记为已完成；行政或主管还可按需「增补临时交接项」。',
    '到达计划停用时间后，系统后台自动停用账号、强制踢出在线会话、释放企业邮箱（删除发件授权并清空邮箱绑定以便新员工复用）并清理未来排班；全部必办交接完成后点击「确认办结离职」归档。',
  ],
  images: [
    shot('offboarding-checklist', '离职交接清单：进度总览、工作手机及资产归还与分部门办理'),
  ],
}

export const offboardingHelpSections = [
  offboardingOverviewHelp,
  offboardingTimelineHelp,
  offboardingBusinessHandoverHelp,
  offboardingChecklistHelp,
]

export function offboardingModuleHelp(path = '', title = '', context = {}) {
  const joined = `${path} ${title} ${(context.currentTabs || []).join(' ')}`
  if (/offboarding|离职|交接模板/.test(joined)) return offboardingHelpSections
  if (/hr-management|profile/.test(path)) return offboardingHelpSections
  return []
}
