import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {incomingPaymentsHelp,incomingMatchingHelp,settlementAmountsHelp,statementInvoiceEntryHelp,financeNoticesHelp,chatDec17Help,projectContactSaveHelp} from '../src/utils/dec17OperationsHelp.js'

test('12月17日帮助接入对应业务与专用入口，章节去重',()=>{
  for(const [path,title,expected] of [
    ['/finance-management/translation','笔译财务',[incomingPaymentsHelp,incomingMatchingHelp,settlementAmountsHelp,statementInvoiceEntryHelp]],
    ['/finance-management/interpretation','口译财务',[incomingPaymentsHelp,settlementAmountsHelp]],
    ['/chat','会话',[chatDec17Help]],
    ['/translation-details','笔译项目',[projectContactSaveHelp,settlementAmountsHelp]],
    ['/annotation-details','标注项目',[settlementAmountsHelp]],
  ]){
    const sections=buildModuleHelp(path,title)
    for(const section of expected)assert.ok(sections.some(row=>row.id===section.id),section.id)
    assert.equal(new Set(sections.map(row=>row.id)).size,sections.length)
  }
  assert.ok(chatNavigationHelpSections.includes(chatDec17Help))
  assert.ok(financeWorkflowSections.includes(incomingPaymentsHelp))
  assert.ok(financeWorkflowSections.includes(statementInvoiceEntryHelp))
})

test('四类财务入口和须知页均可找到财务须知的查看、维护及权限说明',()=>{
  for(const module of ['translation','interpretation','annotation','recruitment','notices']){
    const sections=buildModuleHelp('/finance-management/'+module,'财务管理')
    assert.equal(sections.filter(row=>row.id===financeNoticesHelp.id).length,1,module)
  }
  assert.ok(financeWorkflowSections.includes(financeNoticesHelp))
  assert.match(financeNoticesHelp.steps.join(''),/财务须知.*共用.*搜索栏目名称或内容.*编辑权限.*栏目管理.*编辑内容.*附件/)
})

test('进账帮助说明流水详情、户名匹配、状态多选和纠正已匹配流水',()=>{
  const receipts=incomingPaymentsHelp.steps.join('')
  const manual=incomingMatchingHelp.steps.join('')
  assert.match(receipts,/点击对方户名.*流水详情.*交易摘要.*交易类型.*交易渠道.*只显示提取到标签和内容/)
  assert.match(receipts,/中文全称和英文全称.*任意一个.*空格.*大小写.*原文/)
  assert.match(receipts,/核对汇总.*全部截图.*匹配方式.*截图编号.*已覆盖.*已剔除.*不计入进账/)
  assert.match(receipts,/全部核对状态.*多选.*系统已成功核对.*系统已推荐，待人工确认.*需人工选择匹配/)
  assert.match(receipts,/系统中无法查到该客户的全称.*客户无项目/)
  assert.match(manual,/人工匹配.*不会自动匹配或入账.*留空.*查询/)
  assert.match(manual,/客户中文全称、英文全称、简称.*订单号、结算单号或金额.*笔译、口译、标注和招聘/)
  assert.match(manual,/其他金额.*收款差额.*结算差额.*不含单价/)
  assert.match(manual,/勾选订单号.*选择填写项目.*打开价格与付款.*保存后.*刷新/)
  assert.match(manual,/编辑此笔.*保存修改.*确认修改并撤销匹配.*重新核对.*仅修改摘要.*保留匹配.*修改记录/)
  assert.doesNotMatch(receipts+manual,/“系统中无法查到该客户”|点击查询结算单元|用途随流水显示|已核对、需人工核对/)
})

test('进账帮助区分筛选后跨页查候选、逐笔确认与已入账流水的重复历史',()=>{
  const receipts=incomingPaymentsHelp.steps.join('')
  const manual=incomingMatchingHelp.steps.join('')
  assert.match(receipts,/“公司账户”“个人银行”“其他账户”.*默认折叠的“进账汇总”.*只显示本类账户.*全部账户.*“核对汇总”/)
  assert.match(receipts,/下拉选项右侧显示各状态的笔数.*勾选状态后仍可查看其他状态的笔数/)
  assert.match(receipts,/“进账截图”和“进账核对”默认折叠.*收起分区不会中断上传或提取/)
  assert.match(receipts,/核对结果”列默认显示两行.*客户名：已匹配.*客户名：未匹配.*点击状态可展开核对步骤.*再次点击收起/)
  assert.match(receipts,/主表保留原付款.*历史记录.*不重复计入进账.*重复流水历史记录/)
  assert.match(receipts,/广州 358.*收款账户名.*直接搜索并选择收款账户/)
  assert.match(receipts,/按截图提取时间选择.*最近 3 次提取.*加载更早的 3 次.*同一截图再次提取会分开列出/)
  assert.match(receipts,/“对方户名”“收入”“结算单元”“核对结果”或“提取时间”.*升序.*降序.*恢复默认顺序.*全部筛选结果/)
  assert.match(receipts,/系统已成功核对（可能需退定金）.*未匹配客户.*客户无项目.*未匹配结算单元.*识别异常，待核实.*重复流水.*已取消.*已剔除/)
  assert.match(manual,/未匹配结算单元.*不会自动查询候选.*人工匹配.*近似匹配中.*查看近似匹配结果.*打开弹窗/)
  assert.match(manual,/全选本页.*翻页后保留勾选.*全选筛选结果.*跨页.*批量人工匹配.*逐笔确认入账/)
  assert.match(manual,/进度款1.*进度款2.*已收的期次不能重复选择/)
  assert.match(manual,/编辑此笔.*直接在该行修改.*确认修改并撤销匹配/)
  for(const name of ['incoming-match-steps','incoming-batch-match','incoming-stage-numbers']){
    assert.ok(incomingMatchingHelp.images.some(image=>image.src.endsWith('/'+name+'.png')),name)
  }
})

test('34张操作图有效，明确自定义表情名额、自动匹配边界及实际结算金额',()=>{
  const sections=[incomingPaymentsHelp,incomingMatchingHelp,settlementAmountsHelp,statementInvoiceEntryHelp,chatDec17Help,projectContactSaveHelp]
  const images=sections.flatMap(row=>row.images||[])
  // 统计此目录中的操作图。其他目录的补图也逐张校验文件、描述及重复路径。
  assert.equal(images.filter(image => image.src.startsWith('/help/20261217/')).length,34)
  assert.equal(incomingPaymentsHelp.images.filter(image=>image.src.includes('/incoming-channels-')).length,3)
  assert.match(incomingMatchingHelp.steps.join(''),/8 个汉字.*12 个英文字母.*二级子客户.*中期款.*同额多期/)
  assert.ok(incomingPaymentsHelp.images.some(image => image.src.endsWith('/incoming-missing-projects.png')))
  assert.match(incomingPaymentsHelp.steps.join(''), /母客户与自己的一级子客户.*金额唯一命中.*多笔同额.*再次核对/)
  assert.ok(chatDec17Help.images.some(image => image.src.endsWith('/chat-custom-emojis.png')))
  assert.ok(incomingMatchingHelp.images.some(image => image.src.endsWith('/incoming-deposit-refund.png')))
  assert.match(incomingMatchingHelp.steps.join(''), /已收进度款.*人工核实.*已付全款（可能需退定金）/)
  assert.match(chatDec17Help.paragraphs.join(''), /自定义.*各有 3 个名额.*10 KB/)
  assert.equal(new Set(images.map(row=>row.src)).size,images.length)
  for(const image of images){
    assert.ok(image.alt&&image.caption)
    const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
    assert.ok(bytes.length>1000,image.src)
    assert.deepEqual([...bytes.subarray(0,8)],[137,80,78,71,13,10,26,10])
  }
  assert.match(incomingPaymentsHelp.steps.join(''),/店铺公司微信.*支付金额.*交易时间.*用户实付金额.*只关联原实付/)
  assert.match(incomingPaymentsHelp.steps.join(''),/深圳平安电脑网页版.*对方账号.*按广发规则.*用途/)
  assert.match(incomingPaymentsHelp.steps.join(''),/赵震锋农行.*交易附言.*人民币实付.*不折算外币/)
  assert.match(incomingPaymentsHelp.steps.join(''),/用途、交易附言和附言.*对方账户、账号、账户名/)
  assert.match(incomingPaymentsHelp.steps.join(''),/LULU微信.*上一年.*人民币实付.*星号.*仍需人工确认.*千分位.*搜索备注.*付款方备注/)
  assert.match(incomingPaymentsHelp.steps.join(''),/公司（赵震锋）支付宝.*来自.*下一行交易时间.*忽略余额.*不折算外币/)
  assert.match(incomingPaymentsHelp.steps.join(''),/卢剑琴中行.*LUU中行.*卢剑琴招行.*LUU招行/)
  assert.match(incomingPaymentsHelp.steps.join(''),/赵震锋招行.*外币近似匹配.*原币实付保留/)
  assert.match(incomingPaymentsHelp.steps.join(''),/赵震锋中行.*对方名称.*交易时间.*美元进账仅查询美元付款/)
  assert.match(incomingPaymentsHelp.steps.join(''),/赵震锋工行.*整百元.*5个自然日.*系统已关联，待人工确认/)
  assert.match(incomingMatchingHelp.steps.join(''),/取消不写入/)
  assert.match(settlementAmountsHelp.paragraphs.join(''),/差额＝实际结算金额−原项目计费金额合计/)
  assert.match(chatDec17Help.paragraphs.join(''),/最新一条消息已读.*仍标红/)
})

test('12月17日晚间帮助覆盖财务设置、证件、技术用量和报告入口',()=>{
  const sections=[
    ...financeWorkflowSections,...chatNavigationHelpSections,
    ...buildModuleHelp('/technology-management/ai-usage','AI 订阅与用量'),
    ...buildModuleHelp('/translation-details','笔译项目'),
  ]
  for(const id of ['dec17-invoice-recipients','dec17-finance-notices','dec17-certificate-recheck','dec17-ai-usage','chat-project-report']){
    const section=sections.find(item=>item.id===id)
    assert.ok(section?.images?.length,id)
    for(const image of section.images){
      assert.ok(image.alt&&image.caption)
      assert.ok(readFileSync(new URL('../public'+image.src,import.meta.url)).length>1000,image.src)
    }
  }
})
