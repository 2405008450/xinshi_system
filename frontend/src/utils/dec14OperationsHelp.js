const shot = (name, caption) => ({ src: `/help/20261214/${name}.png`, alt: caption, caption: caption + '（实际组件、隔离演示数据，点击放大）' })

export const salesOperationsHelp = {
  id: 'sales-bid-materials', group: '销售与营销', title: '招投标资料：类别、项目、说明和附件',
  steps: [
    '从系统导航“招聘项目”下方打开“销售/营销管理”，选择“招投标管理”，点击“招投标资料”展开。资料区域、类别和项目默认折叠，点击各自标题逐层展开。',
    '在项目类别名称中输入名称，点击“新增项目类别”；展开类别，在招投标项目名称中输入名称，点击“新增招投标项目”。两级分别存储资料，不要把某个项目的文件放到公共类别中。',
    '类别和项目各有说明框。填写后点击所在区域的“保存说明”，看到成功提示才表示已保存。附件上传与说明保存分别操作，折叠区域不会代为保存说明。',
    '在相应类别或项目的附件区选择多个文件并上传，核对上传结果。支持常见 Office、PDF、图片及 AI 等设计文件；可上传不代表浏览器能够预览全部格式，不能预览的文件请下载后使用对应软件打开。失败项按提示重试。',
    '切换“销售/营销须知”，在“栏目管理”维护栏目，选中栏目后编辑正文或上传附件。须知和招投标资料分别保存。有查看权限但没有编辑权限时，不显示新增和保存入口。',
  ], images: [shot('sales-bids-collapsed', '销售/营销管理 → 招投标管理 → 默认折叠的资料区'), shot('sales-bids-category', '展开类别，编辑类别说明并新增招投标项目'), shot('sales-bids-project', '项目说明、保存说明和多文件附件区'), shot('sales-notices', '销售/营销须知 → 栏目管理与正文')],
}

export const reportStatisticsHelp = {
  id: 'report-idle-overtime-statistics', group: '查看与统计', title: '休息时间与加班时间：周期、日均和排序',
  steps: [
    '工作台 → 查看工作报告，先按有权查看的部门、人员查询，再打开“休息时间统计”或其右侧“加班时间统计”。两者均支持每日、每周、每月，日期及上方人员条件共同限定范围。',
    '休息时间的日均按本人已确认且填写休息时间的日期计算：休息合计÷已填工作日数。填写0分钟计入一天，未填不计入分母，周末值班有有效记录也计入。核对每日明细和未填报告，避免把无数据当成0。',
    '选择“部门内排序”时分别在各部门按日均排序；选择“不分部门排序”时跨部门统一排序并显示部门。选择“日均从高到低”或“日均从低到高”，排序在分页前执行。',
    '加班分两种口径，逐日计算后合计。任务加班＝已确认报告具体任务耗时－标准工时；打卡加班＝完整打卡时长－90分钟＋有效中午加班－晚餐时间－标准工时。标准工时周一至周五480分钟、周六日420分钟，每日不足按0计。',
    '任务、打卡分别按各自有效天数计算日均。没有完整打卡时显示无完整打卡；晚餐未登记暂不扣减，中午加班仅计已确认并与打卡重合部分。两种统计是对照口径，不直接代表考勤审批或薪资结算结果。',
    '在加班统计选择“日均任务加班”“日均打卡加班”或“日均休息时间”作为排序指标，再选择范围及方向。“刷新统计”重新读取当前条件，“重置”恢复每日、部门内默认排序和任务加班指标。',
  ], images: [shot('report-idle-average', '休息统计 → 日均休息时间、已填工作日及每日明细'), shot('report-idle-global-sort', '不分部门排序 → 日均从高到低'), shot('report-overtime-comparison', '加班统计 → 具体任务与打卡两套合计、日均及有效天数'), shot('report-overtime-sort', '加班统计排序指标 → 可选日均休息时间')],
}

export const annotationProgressLayoutHelp = {
  id: 'annotation-progress-readable-layout', group: '项目进度', title: '标注进度：状态、节点时间与完整说明',
  steps: [
    '标注项目列表点击项目名称或进度入口，打开进度窗口，在“进度归属”选择项目进度、客户进度或标注员情况。项目进度和客户进度分别录入、分别保存。',
    '在项目进度中核对项目状态和节点时间，状态提示独立换行；在下方填写说明并使用对应保存按钮。缩窄窗口时字段自动换行，说明框不应与提示或时间重叠。',
    '历史项目说明和客户进度说明直接完整展示，不再使用“操作提示”折叠正文。长内容在窗口内容区滚动，可核对填写人、时间和修改记录；关闭窗口不会自动保存尚未提交的输入。',
  ], images: [shot('annotation-progress-layout', '项目进度：状态提示、节点时间和说明分行展示'), shot('annotation-customer-progress', '客户进度历史直接展示说明、填写人及时间')],
}

export const subClientInvoiceTitlesHelp = {
  id: 'sub-client-multiple-invoice-titles', group: '开票资料', title: '同一子客户维护多个发票抬头',
  steps: [
    '客户管理 → 编辑母客户 → 财务信息 → 发票 → 子客户开票信息，选择对应子客户，点击“编辑子客户开票信息”。',
    '第一组“客户开票信息1（默认）”为默认抬头；点击表单下方“增加客户开票信息”，逐组填写抬头、税号及其他资料，最多保存30组。每组信息独立维护。',
    '点击“移除此组”只移除当前编辑表单中的该附加组。核对全部资料后点击固定底部的“保存开票信息”；取消不保存。重新打开检查各组回显。维护资料不会改写历史已开具发票。',
  ], images: [shot('subclient-invoice-entry', '子客户开票资料 → 编辑子客户开票信息'), shot('subclient-invoice-multiple', '增加客户开票信息 → 多组抬头与底部保存按钮')],
}

export function dec14OperationsModuleHelp(path = '', title = '') {
  const scope = path + ' ' + title
  return [
    ...(/sales-management|销售\/营销|招投标/.test(scope) ? [salesOperationsHelp] : []),
    ...(/workbench|schedule|工作台|工作报告/.test(scope) ? [reportStatisticsHelp] : []),
    ...(/annotation|标注项目/.test(scope) ? [annotationProgressLayoutHelp] : []),
    ...(/clients|客户管理/.test(scope) ? [subClientInvoiceTitlesHelp] : []),
  ]
}
