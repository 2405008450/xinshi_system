import {projectSubClientHelp, translationClientFileTypesHelp} from './subClientEntryHelp.js'
const shot=(name,caption)=>({src:`/help/20261212/${name}`,alt:caption,caption:caption+'（实际组件、演示数据，点击放大）'})

export const quickDirectionsHelp={id:'translation-quick-directions',group:'登记与翻译方向',title:'多方向快捷输入：文档粘贴、逐项确认与目录删除',steps:[
  '在翻译方向旁点击多方向快捷输入，选择或输入一个或多个原语言。笔译新增／编辑、小量新增、按数量批量新增、按文件名导入、待建子订单、同客户历史方向、新咨询笔译及建项确认均可使用。',
  '从文档复制目标语言，粘贴到大输入框，一行一项。自动去除表格、字体、颜色等格式，去除格式按钮可再次整理内容；这个字段不提供截图或附件上传。',
  '点击解析并匹配：重复目标语种合并；连续相同文字达到双方长度2/3时提供候选，名称、简称和别名也参与匹配。多个地区变体可能同时出现，请核对每一项。',
  '逐个点击原语言→目标语言的确认添加。只改变当前表单，保存项目／咨询后才正式保存方向。单方向字段再次确认其他方向时替换当前值，不突破层级限制。',
  '没有匹配时可直接添加复制的目标语言。新语种立即进入笔译、口译共享目录，取消外层项目不会删除它。',
  '删除添加会先要求确认，再从共享可选目录删除该语种，并移除当前表单中涉及它的全部方向；历史项目记录保留。取消项目不撤销目录删除。请求失败时保留表单和原候选，可重试。',
],images:[shot('translation-quick-direction-instructions.png','快捷输入的本窗口使用说明'),shot('translation-quick-direction-candidates.png','去重后的候选与逐方向确认'),shot('translation-quick-direction-delete.png','删除共享语种前明确确认影响范围')]}

export const directionFilterHelp={id:'translation-shortcut-filter-and-click',group:'列表查询与查看',title:'翻译方向：点击查看全部、简称筛选与项目子类型',paragraphs:[
  '列表翻译方向及+N现在点击展开全部方向，不再移入显示。完整方向在小窗中逐项展示，点击窗口外部关闭。',
  '点击翻译方向表头漏斗，输入中英、中译英等简称，会列出中文到英语的实际目录方向。选择具体地区方向后再点确定，列表、总数和分页同步筛选；选择候选不提前提交。保留空白筛选和取消筛选，不再提供校对快捷项。',
  '项目子类型支持多选，新增NAATI翻译、修订；校对、盖章、润色、审核仍在项目子类型选择，不作为语种方向。项目子类型随会话概览、邮件带出。',
  '新增笔译项目恢复普通窗口大小，不默认最大化；仍可手动最大化，关闭再打开恢复预设大小。',
],images:[shot('translation-direction-shortcut-filter.png','翻译方向漏斗中的简称候选'),shot('translation-create-normal-window.png','新增笔译项目默认普通窗口')]}

export const translationResearchHelp={id:'translation-non-zh-en-research',group:'项目研究',title:'非中英项目研究：自动范围与情况分析',paragraphs:[
  '入口位于笔译项目管理模块的稿件安排右侧。自动排除中文→英语和英语→中文，包含简体、繁体、美英、英英等变体；中文→法语、英文→德语、韩文→中文等均可纳入。空方向、校对等非方向标记不纳入。',
  '母订单或其子订单任意一个有效方向不是中英互译，整个项目即纳入；混合方向项目保留全部原始方向供核对。筛选在后端分页前执行，列表、总数和导出使用同一范围。',
  '默认展示订单号、客户简称、项目名称、项目子类型、项目经理、项目状态、翻译方向、工作量统计、已分配译员。详情、排序、表头筛选及字段设置沿用笔译项目管理；研究页的字段选择和查询条件独立保留。',
  '点击情况分析，选择1—10分总体评价，在大编辑框填写分析并保存；重新打开可继续修改。仅有查看权限时只读。其他人同时修改时提示版本冲突，重新打开核对后再保存，避免覆盖。',
  '展开母订单后的子订单列表增加独立序号；该列表与子订单管理页都在操作列左侧提供情况分析。母订单、各个子订单分别保存自己的评分和分析；从两个入口打开同一个子订单会回显同一份内容。',
],images:[shot('translation-research-list.png','非中英项目研究选项卡与默认字段'),shot('translation-research-analysis.png','总体评价1—10分与情况分析编辑窗口'),shot('expanded-suborder-research.png','展开子订单列表的序号与情况分析入口'),shot('suborder-management-research.png','子订单管理页独立情况分析列')]}

export const talentWorkWillingnessHelp={id:'talent-work-willingness',group:'人才档案',title:'人才库：工作意愿与标注意愿分别保存',paragraphs:[
  '非招聘人才档案中，工作意愿位于标注意愿左侧，选择高、中、低，也可清空。工作意愿表示一般合作意愿，标注意愿表示标注任务意愿，两个字段分别保存。',
  '填写后保存人才档案，编辑重新打开可回显；只关闭窗口不等于保存。档案详情按相同高、中、低展示，历史未填写记录显示未填写。',
],images:[shot('talent-work-willingness.jpg','人才编辑中的工作意愿与标注意愿')]}

export const chatDec11FixesHelp={id:'chat-dec11-recovery-and-context',group:'会话与提醒',title:'截图重试、午休状态、笔译项目子类型及默认群成员',paragraphs:[
  '刚粘贴或刚发出的截图，消息暂未同步时不会直接判断为附件过期，可点击重新加载。真正超过聊天截图保留期时才提示过期；普通业务附件和聊天截图按各自规则处理。',
  '截图或附件与文字一起发送、重试时，文字格式跟随最终正文重新校准。遇到原有格式与正文不一致的失败消息，可在原消息上重试，不必重新上传文件。',
  '人员状态在实际排班的午休时段显示当班·午休中，使用中性色；不会误标为非当前班次或加班中。电脑离线状态仍单独显示。',
  '笔译会话顶部依次显示客户交稿时间、项目子类型、翻译方向；下方订单号可点击查看项目详情，不重复显示两份订单号。普通窗口、小窗及关联讨论会话使用相同资料。',
  '标注新项目会话按已配置默认名单建立，不把所有拥有项目权限的人员自动拉群。修复不自动清理历史群成员，已有成员调整仍按群管理操作执行。',
  '项目窗口关闭时，如有未保存内容，确认框在当前窗口上方显示；取消继续编辑，放弃则关闭。背景变暗时先查看最上层关闭确认。',
],images:[shot('chat-project-subtype-heading.png','普通与窄屏笔译会话顶部项目信息'),shot('chat-screenshot-retry.png','截图暂未同步的重试提示与真正过期提示')]}

export const pathPreviewHelp={id:'translation-path-preview-remove-clear',group:'登记与文件提取',title:'路径提取预览：删除行与清空内容',steps:[
  '笔译新增／编辑、子订单管理和新咨询笔译的读取路径共用此功能，本地文件、本地文件夹和服务器UNC路径均支持。项目文件中的原文文件选择，以及复制／文件导入清单也可使用。',
  '在预览右侧点击删除，只移除当前待导入行；删除文件夹时同时移除全部下级，同名但位于其他目录的文件保留。文件夹数、文件数和待生成订单数同步更新，提交时不包含已移除内容。',
  '点击清空提取内容，清除全部提取结果、勾选项和工作量统计，保留已填写的本地根路径、服务器路径或清单根路径。可重新读取；清空后没有可提交内容时，确认按钮禁用。清空选择只取消勾选，不移除预览内容。',
  '删除和清空仅影响本次导入，不删除磁盘或服务器原文件，也不删除已保存订单；读取或提交期间相关按钮禁用。',
],images:[shot('path-preview-unc-delete.png','服务器路径预览：逐行删除并同步层级统计'),shot('path-preview-local-clear.png','本地路径预览：清空提取内容并保留根路径')]}

export const singleSourceHelp={id:'translation-single-source-modes',group:'登记与文件提取',title:'新增母订单的原文路径与 A、B 提取方式',steps:[
  '在笔译「新增母订单」或新咨询笔译「新增（临时）母订单」选择提取内容。A 提取文件名、页数和字数，B 只提取文件名和页数，不统计字数，也不运行 OCR。Excel 和 ET 的页数指可见工作表数。',
  '填写原文路径后点击「提取文件名与工作量」。UNC 共享路径由服务器按权限直接读取，不用再输入路径。服务器必须能访问对应共享目录。',
  '本机盘符路径会直接打开系统选择窗口。首次请选中对应文件或文件夹，尤其要核对不同目录中的同名文件。支持复用授权的浏览器在当前表单、同一路径且授权仍有效时可再次读取，无需重选。更换路径或关闭窗口后需重新授权。',
  '指向文件夹时只处理一个文件。如果有多个文件或子文件夹，请到「新增母子订单」处理。新咨询中请使用「新增（临时）母子订单」。',
  '识别成功后，含扩展名的文件名会立即填入必填的「项目名称」。统计完成只更新我司统计，不覆盖等待期间手改的名称。改选 B 后重新提取，上次自动填入且未改动的字数会清除，手工修改的数值保留。',
],images:[shot('translation-single-pages.png','选择 B 后的项目名称与页数回填'),shot('translation-single-multiple.png','目录有多个文件时的提示')]}

export const batchChildOrderHelp = {
  id: 'translation-existing-folder-import', group: '登记与文件提取', title: '编辑项目时如何选择批量新增子订单或小量新增？',
  steps: [
    '只有母订单、还没有子订单时，可在“编辑项目详情”中选择“批量新增子订单”。如果只需要逐单补录，或项目已有子订单，请到“补充子订单”中点击“小量新增”。',
    '批量新增时，点击“读取路径”，选择本地文件夹或 UNC 共享目录。A 提取文件夹名、文件名、页数和字数。B 只提取文件夹名、文件名和页数，跳过正文和 OCR。切换模式后，请等待统计完成。',
    '核对根路径、目录层级和逐文件统计，移除不需要的行。点击“按目录导入”会立即保存子订单，用根文件夹名和路径更新母订单。若原母订单代表一份文件，请确认该文件也在导入清单内。',
    '导入后自动打开“查看全部子订单”。在工作量统计区切换口径，核对每个文件的我司统计，补填未能自动取得的数值。本次编辑期间，“补充子订单”不重复列出这批文件。关闭母订单编辑窗口不会撤销已确认的导入。',
    '已有子订单时，可在“子订单管理”中点击“读取路径”，选择本地文件夹或按文件夹层级导入 UNC 目录。同样可选 A 或 B，A 还可勾选计入 Excel 隐藏内容和备注、页眉页脚等。只提供文件名清单时无法提取工作量。',
    '按相对路径核对每份文件。若有文件未取得统计，可选“返回检查”，也可选“仍然导入”后手动补填。已经导入的订单可直接补填工作量，无须重复导入。',
    '在“补充子订单”中点击“小量新增”，每次填写一份文件。笔译新增、编辑窗口内请在“基础信息”中填写文件名称、翻译方向和工作量。“分配与预估”和“进度跟踪”标有“暂停使用”。',
    '首次用“小量新增”给名称带文件扩展名且没有下级的订单补单时，原文件保留为 .001，新文件为 .002。请把上级名称改为不带扩展名的汇总名称，并核对提示。',
    '新增项目的待建子订单随母订单一起保存。编辑已有项目时，“补充子订单”最多预览前 10 条。点击“查看全部子订单”可查看完整层级。文件名称列的“保存全部”只保存表格内改过的文件名称，磁盘上的文件名保持不变。'
  ],
  images: [
    shot('translation-batch-counts.png', '按目录导入前核对文件和工作量'),
    shot('translation-batch-manager.png', '导入后在查看全部子订单中核对统计和文件'),
    shot('suborder-manager-counts.png', '子订单管理中读取路径，按相对路径逐份核对统计'),
    shot('suborder-missing-counts.png', '部分文件未取得统计时可返回检查'),
    shot('translation-supplement-after-import.png', '返回补充子订单后，从提示上方进入查看全部子订单'),
    shot('translation-small-entry.png', '小量新增时在基础信息中逐份填写文件资料')
  ]
}

export const subOrderMetricHelp = {
  id: 'translation-suborder-cell-metrics', group: '登记与文件提取', title: '子订单工作量如何逐格选择或整列切换统计方式？',
  steps: [
    '在笔译项目或新咨询的子订单工作量表中，点击数字右边的下拉框。每个订单的我司统计、客户统计、预统计、译员预定都能独立选择统计方式。',
    '例如在我司统计一列，给 .001 选字数并填 2000，给 .002 选页数并填 5，给 .003 选份数并填 3。此时表头显示“多种口径”。',
    '要统一填写一列，用表头下拉框切换当前显示的行。筛选或折叠后隐藏的行保持原样。切换只改变查看和录入的项目，不换算或清空原值。已填的其他数量显示在下方。',
    '选择“按已有统计显示”，每格按下拉列表顺序显示第一项已有值，0 也会显示。分钟和小时二选一。方向子订单若跟随上级，请点“调整工作量统计”单独修改。',
    '先选好各格的统计方式，再从 Excel 粘贴多行、最多四列数字。用 Tab 跳到下一格。已有订单点“保存工作量”，待建订单点“暂存工作量”后还要保存外层表单。重新打开时按已有数值显示。'
  ],
  images: [
    shot('suborder-cell-metrics.png', '同一列的三个子订单分别按字数、页数、份数统计'),
    shot('suborder-cell-paste.png', '按每格选定的统计方式粘贴四列数字并保存')
  ]
}

export const countOptionsHelp = {
  id: 'translation-document-count-options', group: '登记与文件提取', title: '工作量提取的 A、B 选项与隐藏内容',
  steps: [
    '笔译新增、编辑、新咨询的“新增（临时）母订单”和“新增（临时）母子订单”都可选择提取内容。读取文件夹时，选择会带入“读取路径”窗口。',
    'A 提取文件名、页数和字数。“计入 Excel 隐藏内容”和“计入备注、页眉页脚等额外内容”默认不勾选，可单独或同时勾选。勾选隐藏内容会影响字数，Excel 页数仍按可见工作表数计算。',
    'B 只提取文件名和页数，两个字数选项置灰，不读取正文或运行 OCR。读取文件夹时，两种模式都会保留目录名称和层级。',
    '调整选项后，已读取的目录预览会重新统计。单个原文路径请重新点击“提取文件名与工作量”。已经导入的子订单可在工作量统计中重新选择文件并回填。',
    '在笔译新增或编辑的“补充子订单”以及“查看全部子订单”中，点击“小量新增”可按文件逐个填写新增。选择一份文件开始统计，会自动填入空白文件名称。请选定预统计或我司统计及回填口径，点击“回填统计结果”，核对后保存。回填页数会保留原有字数。'
  ],
  images: [
    shot('consultation-count-single.png', '新咨询临时母订单的 A、B 和两项字数设置'),
    shot('consultation-count-folder.png', '新咨询临时母子订单的目录提取设置'),
    shot('translation-small-pages.png', '小量新增选择 B 后回填页数并保留原有字数')
  ]
}

export const aiTranslationHelp = {
  id: 'translation-ai-platform', group: 'AI 翻译平台', title: '关联已有项目、上传文件与预翻译',
  steps: [
    '保存笔译项目后，在列表点击“AI 平台”列，或在编辑窗口打开“AI 翻译平台”。先核对按单号匹配的项目，也可输入单号或项目名称搜索。找到对应任务后点击“关联此项目”，避免重复创建草稿。',
    '确实需要新建时，展开“项目基础信息”，核对项目名称、源语种和目标语种，再点击“在 AI 平台新建任务”。关联后语种锁定。其他资料改动后可点击“同步项目变更”。',
    '在“从共享路径推送”中勾选原文，或切换到“上传本地文件”选择文件。看到同名提示时先核对平台已有文件。在“上传可选参数”中可指定解析模式和目标语种，多目标上传不使用记忆库和术语库。',
    '解析完成后，在“AI 平台已有文件”中勾选本次要处理的文件。展开“预翻译配置”，至少启用一种方式。指定记忆库、绑定术语库或启用词汇表时，请选中相应的库或词汇表。',
    '核对“开始预翻译”旁的文件数，点击后在“预翻译实时进度”查看每个文件。需要停止某一份时，点击该行的“取消”。整批结束后，再核对整体句段翻译进度，必要时点击“刷新进度”。'
  ],
  tip: '具备相应权限后可关联、上传和发起预翻译。点击“前往 AI 平台项目”可打开关联项目。“解除关联”只解除当前笔译项目与平台的关联，平台项目和文件仍会保留。',
  images: [
    shot('ai-sync-files.png', '核对同名提示，在平台已有文件中勾选本次要处理的文件'),
    shot('ai-sync-config.png', '预翻译配置中的翻译方式、术语库与词汇表'),
    shot('ai-sync-progress.png', '查看整批和逐文件进度，按需取消单个文件的预翻译')
  ]
}

export const chatAiPlatformHelp = {
  id: 'chat-ai-platform', group: '会话与提醒', title: '用会话导航的 ↗ 在新标签页打开业务模块和 AI 翻译平台',
  steps: [
    '在电脑上打开会话。普通窗口的入口在会话列表上方，可横向滚动查看。最大化后，入口移到左侧导航栏。',
    '找到“标注项目”“笔译项目”“口译项目”“招聘项目”“技术管理”或“新咨询管理”。点击名称旁的 ↗ 小箭头，在新的浏览器标签页打开对应模块，原会话保留在当前页。最大化时，小箭头在各图标的右上角。',
    '点击项目或新咨询的名称，会在当前聊天窗口切换列表。点击“技术管理”的图标，会在当前窗口打开技术管理弹窗。',
    '“AI翻译”在笔译项目和口译项目之间。点击名称或 ↗ 都会在新标签页打开 AI 翻译平台的项目列表。要处理某个订单的文件，也可以从笔译项目的“AI 平台”列进入对应项目。'
  ],
  tip: '入口按账号权限和导航设置显示。找不到入口时，可点击导航末尾的“隐藏”，检查该模块是否已收起。',
  images: [
    {src:'/help/20261213/chat-module-tabs-normal.png',alt:'普通会话窗口上方的独立标签页箭头',caption:'普通窗口可横向滚动导航，点击模块名称旁的 ↗ 打开新标签页（演示数据，点击放大）'},
    {src:'/help/20261213/chat-module-tabs-rail.png',alt:'会话最大化后左侧六类业务入口及右上角箭头',caption:'最大化后，点击左侧模块图标右上角的 ↗，当前页保留原会话（演示数据，点击放大）'},
    shot('chat-ai-platform.png', '最大化聊天窗口左侧的 AI 翻译平台入口')
  ]
}

export const dec12TranslationHelp=[projectSubClientHelp,translationClientFileTypesHelp,quickDirectionsHelp,directionFilterHelp,translationResearchHelp,countOptionsHelp,singleSourceHelp,batchChildOrderHelp,subOrderMetricHelp,pathPreviewHelp,aiTranslationHelp]
export function dec12ModuleHelp(path='',title=''){
  const text=path+' '+title
  const orders = /finance|invoice|statement/.test(path) ? [] : /consultation|新咨询/.test(text)
    ? [countOptionsHelp,singleSourceHelp,subOrderMetricHelp,pathPreviewHelp,quickDirectionsHelp]
    : /\/(interpretation|annotation|recruitment)(-details|-projects)?\/?$/.test(path) ? [projectSubClientHelp]
    : /translation|笔译|翻译方向|情况分析/.test(text) ? dec12TranslationHelp : []
  return [...orders,...(/talent|resource|translator|annotator|人才|资源/.test(text)?[talentWorkWillingnessHelp]:[]),...(/chat|聊天|会话/.test(text)?[chatDec11FixesHelp,chatAiPlatformHelp]:[])]
}
