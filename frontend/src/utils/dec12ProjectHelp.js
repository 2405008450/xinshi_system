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

export const dec12TranslationHelp=[quickDirectionsHelp,directionFilterHelp,translationResearchHelp]
export function dec12ModuleHelp(path='',title=''){
  const text=path+' '+title
  return [...(/translation|consultations|笔译|翻译方向|情况分析/.test(text)?dec12TranslationHelp:[]),...(/talent|resource|translator|annotator|人才|资源/.test(text)?[talentWorkWillingnessHelp]:[]),...(/chat|聊天|会话/.test(text)?[chatDec11FixesHelp]:[])]
}
