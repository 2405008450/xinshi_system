// Only full module forms retain the module guide. A large set of fields or tabs
// (for example a sub-order editor) is still a single operation.
const moduleForms = new Set([
  'client-form-dialog', 'sub-client-editor-dialog', 'consultation-dialog',
  'project-editor-dialog', 'interpretation-editor-dialog', 'annotation-editor-dialog',
  'recruitment-editor', 'project-suborder-manager-dialog',
])

export function resolveDialogHelpScope({scope='auto',title='',classes=''}={}){
  if(scope==='none' || /帮助|使用说明/.test(title)) return 'none'
  if(scope==='local'||scope==='module') return scope
  if(String(classes).split(/\s+/).some(name=>moduleForms.has(name))) return 'module'
  if(/^(?:客户管理[·\s／/]*编辑窗口|(?:新增|编辑)(?:(?:笔译|口译|标注|招聘)?项目(?:详情)?|客户|子客户|咨询|人才))$/.test(title)) return 'module'
  return 'local'
}

export function dialogUsageContent({title='',fields=[],buttons=[],tabs=[]}={}){
  const fieldNames=fields.map(field=>typeof field==='string'?field:field.label)
  const required=fields.filter(field=>field.required).map(field=>field.label)
  const text=String(title).split(' · ')[0]
  let purpose=''
  let steps=[]
  if(/恢复自动统计/.test(title)){
    purpose='撤销当前客户或子客户人工指定的主负责人，恢复自动判断。'
    steps=[
      '填写恢复原因，点击「保存」并确认。此操作不转交项目，也不修改客户联系人。',
      '系统按四类项目统计，登记项目最多的客户经理为主负责人，并列最多时共同负责。子订单不重复计数。母客户还会重新汇入子客户主负责人，包括此前移除的人员。',
      '仍无主负责人时，系统取关联新咨询中最早一条已登记有效客户经理的记录。子客户只查自身的咨询，母客户包含子客户的咨询。',
      '没有符合条件的咨询时，再采用档案中已核实的客户经理。仍找不到时显示「未确定」。系统不会按联系人姓名推断归属。',
    ]
  }else if(/交接主负责人/.test(title)){
    purpose='将当前客户或子客户的主负责关系交给接收人，并可同时转交勾选项目。'
    steps=['选择交接人、接收人并填写原因。其他共同负责人保留。','下方仅列当前客户范围内的未结束项目，不是该经理全系统的项目；子客户窗口仅列当前子客户。只可勾选交接人登记的项目。','目前按项目状态排除已结束、已结款、结案、取消、终止、主动放弃及资源寻找已取消；笔译还排除已发客户、反馈后发客户、已完成。并非按付款情况或日期判断。','勾选项目后点击确认交接；不勾选可只交接客户负责关系。仅更换所选项目的客户经理，原文件、报价、账款、联系人和跟进内容保持原记录。','保存前需确认。原／新负责人、原因、实际操作人、时间和所选项目留有记录；未勾选项目不更换经理。']
  }else if(/调整主负责人/.test(title)){
    purpose='调整当前客户或子客户的主负责客户经理名单。'
    steps=['当前有效负责人已全部选中，含子客户汇入的人员。点击姓名标签的叉可移除，也可下拉选择增加；至少保留一人。','移除子客户汇入的负责人只影响当前母客户名单，子客户自身的负责人和项目登记经理不变；保存后不会再次自动汇入同一母客户。','填写原因，点击保存并确认。原名单、新名单、原因、操作人和时间会保留记录。','需要恢复时，可重新选回该人员，或使用恢复自动统计恢复默认统计及子客户汇入。']
  }else if(/删除|清空/.test(title)){
    steps=['核对本窗口列出的对象、范围和数量，再执行操作。','如出现确认提示，核对提示内容后确认；取消不执行本次操作。']
  }else if(/导入/.test(title)){
    steps=['按本窗口显示的文件类型和填写要求选择文件。','如提供预览或校验，先检查结果和错误提示，再执行导入。']
  }else if(/导出/.test(title)){
    steps=['选择本次导出的范围、格式及本窗口提供的选项。','点击导出或下载，按浏览器提示保存生成的文件。']
  }else if(/预览|查看|记录|历史/.test(title)){
    steps=['核对本窗口显示的内容；可使用本窗口提供的搜索、筛选或分页。','查看完毕点击关闭。只有本窗口提供编辑或恢复操作时才会产生修改。']
  }else if(/同步/.test(title)){
    steps=['核对本窗口标明的来源、目标及差异，选择本次需要同步的内容。','按本窗口的同步方向执行；如出现确认提示，核对后再确认。']
  }
  if(!purpose){
    if(tabs.length>1) steps.push(`按需要切换到“${tabs.slice(0,6).join('”“')}”页签。`)
    if(required.length) steps.push(`请先填写必填项：${required.join('、')}。`)
    const otherFields=fieldNames.filter(name=>!required.includes(name))
    if(otherFields.length) steps.push(`核对并按需填写${otherFields.slice(0,6).join('、')}。`)
    const actions=[...new Set(buttons.filter(label=>!/帮助|使用说明|最大化|最小化|还原|拖动|窗口|展开|折叠|收起/.test(label)))]
    if(actions.some(label=>!['取消','关闭','返回'].includes(label))){
      steps.push(`核对后，可按需选择${actions.slice(0,6).join('、')}。`)
    }
    if(!steps.length) steps.push(`查看${text||'当前窗口'}的内容，完成后点击右上角的关闭按钮。`)
  }
  steps.push('可拖动窗口边缘调整宽度和高度；窄窗口中的搜索框与表单会换行，内容超出时在窗口内滚动。')
  return {title:text||'当前窗口',purpose,steps}
}
