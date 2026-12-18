const shot=(name,caption)=>({src:`/help/20261208/${name}.png`,alt:caption,caption:`${caption}（真实组件、演示数据，点击放大）`})
export const translationExtractionModesHelp={id:'translation-extraction-modes',group:'登记与文件提取',title:'A完整提取与B提取份数和页数：Office、WPS及咨询临时订单',images:[shot('translation-extract-full','A模式：文件名、层级、份数、页数及字数'),shot('translation-extract-pages','B模式：保留份数和页数，跳过正文及OCR'),shot('consultation-extract-full-unc','咨询临时母子订单中的A模式'),shot('consultation-extract-pages_only-local','咨询临时订单使用本地B模式'),shot('consultation-extract-pages_only-unc','咨询临时订单使用共享路径B模式')],steps:[
 '笔译新增母订单、母子订单、编辑时的批量新增子订单和小量新增均可选择 A 或 B。读取目录时先选择模式，再点击“读取路径”。路径弹窗与外层模式同步。',
 '需要统计隐藏内容时，在 A 模式勾选“计入 Excel 隐藏内容”或“计入备注、页眉页脚等额外内容”。选择 B 后这两项置灰。',
 '两种模式都读取文件夹名、文件名、份数和页数。常规文件每个计 1 份，文件夹不计。A 模式下，凯琛留学教育的文件按证件规则判断份数。A 还统计字数、不计空格的字符数、中朝统计和外文字数。B 跳过正文和 OCR，不重新分类。应用后，系统将结果填入对应订单的我司统计。外文字数为 0 时保留 0，未取得的结果留空。',
 'Excel／ET的页数表示可见工作表数量，不是打印页数，不计隐藏工作表；PPT／DPS为幻灯片数量；Word／WPS读取可用的文档页数属性，缺失时需人工核验。',
 '支持.wps、.et、.dps兼容格式识别或运行端转换组件处理。转换使用临时副本，不改原文件、名称或已登记的原文路径；转换组件不可用时按提示处理。',
 '新咨询的笔译临时母订单和临时母子订单使用相同的 A/B 选项。正式建项后相关字段只读。共享目录需要运行服务的电脑具有访问权限。',
]}
export const dec08TranslationHelp=[translationExtractionModesHelp,
 {id:'translation-small-add-original-file',group:'登记与补充子订单',title:'补充子订单、小量新增与原文件保留',images:[shot('translation-small-add','小量新增：文件名称、统计与保存'),shot('translation-original-retained','原文件保留后，母订单提示复核名称及资料')],paragraphs:[
  '补充子订单不再标为暂停使用。小量新增适合逐个填写文件；按数量批量新增使用命名规则；按文件名导入使用已有清单。读取目录层级的入口仍为新增母子订单或编辑时的批量新增子订单。',
  '首次给带文件扩展名且没有下级的上级订单补文件时，原文件和资料先保留为直属.001，本次新文件从.002开始。上级变成汇总节点，需按提示改为不带文件扩展名的汇总名称并复核。已有下级时不会再次复制原文件。',
  '新项目的待建子订单随外层保存正式登记；已有订单的小量新增会直接保存。子订单管理页可选择上级，继续新增下级，最多四级。',
  '编辑时的批量新增子订单只允许尚无子订单的母订单使用；已有子订单时禁用，继续通过补充子订单管理。目录导入已有项目会直接保存，其母订单名称及路径也可能更新，确认前请核对预览。',
 ]},
 {id:'translation-lazy-list-details',group:'列表查询与查看',title:'母订单分页、子订单展开与按需详情',images:[shot('translation-list-lazy','当前页母订单与展开的轻量子订单列表')],paragraphs:[
  '列表按后端分页读取当前页母订单和总数，不先下载全部项目。筛选、排序、分页及总数使用相同条件，查询变化回到第一页。',
  '首屏返回已勾选列和必要状态、子订单数量等摘要。点击母订单展开箭头后读取其轻量子订单，界面先预览前10条；同一次列表展示中收起再展开复用已加载数据。',
  '收费明细、译员价格及完整编辑资料在打开对应窗口时加载。切换字段组合会区分缓存及请求，避免旧结果覆盖；详情加载失败时先重试，不用不完整资料保存。',
 ]},
]
