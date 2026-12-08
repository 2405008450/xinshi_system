const shot=(name,caption)=>({src:`/help/20261208/pricing-binding-${name}.png`,alt:caption,caption:`${caption}（实际组件、演示数据，点击放大）`})

export const pricingScopeHelp={id:'pricing-subtype-direction-binding',group:'客户单价与同步',title:'四类项目：按项目子类型、方向或职位绑定客户单价',steps:[
 '先在项目新增或编辑窗口登记项目子类型，以及笔译／口译／标注的语种方向或招聘职位，再填写对应单价。四大类项目与项目子类型是两个层次。',
 '笔译在价格与付款→客户单价，为每条单价选择项目子类型、语种方向、币种和计量单位。财务主表客户单价列也可直接调整项目子类型；方向、货币及单位在单价设置中核对。单价与价格窗口共用收费明细。',
 '口译在价格与付款→组合单价选择项目子类型和口译方向，再维护月、周、天、半天、小时等单位单价。同方向的不同项目子类型分开保存；财务主表的编辑组合单价进入同一套明细。',
 '客户管理→财务信息中，笔译参考价和口译参考价也逐条登记项目子类型及方向。保存后只同步完整匹配的项目；同客户但项目子类型、方向、币种或单位不同，不互相覆盖。笔译还核对单价对应数量；口译还核对天／半天时长和午餐口径。',
 '招聘项目先登记职位和项目子类型。价格窗口及财务主表从该项目带出职位、项目子类型；客户管理的招聘参考价按同职位、同项目子类型、同币种及计价口径匹配。薪资倍数区分月薪／年薪及对应组合，实际薪资、入职人数仍取当前候选人。',
 '历史未关联项目子类型的单价保留原内容，不猜测归属。需要使用新的匹配规则时，编辑该条单价确认关联后保存。客户参考价同步保留项目数量、候选人薪资及独立总价调整；已生成的历史单据仍须核对其快照。',
],images:[shot('translation','笔译价格窗口：项目子类型＋方向＋单价'),shot('translation-table','笔译财务主表：直接修改单价关联'),shot('translation-reference','客户管理笔译参考价的关联字段'),shot('interpretation','口译组合单价按项目子类型与方向维护'),shot('recruitment','招聘价格窗口带出职位与项目子类型'),shot('recruitment-reference','客户管理招聘参考价：职位与项目子类型')]}

export const annotationPreliminaryScopeHelp={id:'annotation-preliminary-scope',group:'标注登记与报价',title:'标注客户单价（初步）：按项目子类型＋语种分组',steps:[
 '在标注项目新增或编辑窗口上方登记项目子类型及语种／语言方向。客户单价（初步）默认折叠，点击标题展开。',
 '展开后按已登记的项目子类型与语种组合显示分组。在相应分组点击添加报价，再填写含税／不含税单价、币种、单位和备注；报价直接显示关联名称，不再重复选择项目类型或语言范围。',
 '历史报价无法唯一匹配时，展开原报价的关联需要确认，点击关联至对应组合。修改上方类型或语种后，原报价不会被静默改成其他组合，保存前先确认归属。',
 '项目管理主表及财务主表的客户单价（初步）用于核对原报价。财务客户单价与价格窗口维护实际收费，验收工作量单独填写。客户参考价按项目子类型、语种方向、币种和单位匹配；初步报价与实际收费不是两笔费用。',
],images:[shot('annotation','标注初步报价按项目子类型及语种分组')]}

export const recruitmentSubtypeHelp={id:'recruitment-project-subtype',group:'招聘项目登记',title:'招聘项目子类型：全职外派、兼职猎头、全职猎头',steps:[
 '招聘项目管理→新增或编辑，在职位名称旁选择项目子类型：全职外派、兼职猎头或全职猎头。该字段与项目状态分别记录，选择项目子类型不会代替进度登记。',
 '保存后在招聘项目主表的项目子类型列查看；字段设置可显示或隐藏该列。价格窗口与财务主表带出同一项目子类型，客户参考价也按此类型和职位匹配。',
 '旧项目未登记时显示空值，不按状态推测类型。补填项目子类型后重新打开价格窗口，核对客户单价和参考价；实际薪资及人数继续按候选人资料处理。',
],images:[shot('recruitment-form','招聘新增／编辑窗口的三个项目子类型选项'),shot('recruitment-reference','招聘参考价同时绑定职位与项目子类型')]}

export const projectSubtypeSelectionHelp={id:'project-subtype-selection-and-hints',group:'项目信息与筛选',title:'项目子类型多选、筛选及校对／润色／审核说明',paragraphs:[
 '笔译、口译、标注使用项目子类型名称，与笔译／口译／标注／招聘四大类项目区分。笔译原服务内容字段现在称项目子类型，支持翻译、校对、盖章、润色、审核及多种排版等多选，旧组合值仍可回显。',
 '笔译新增／编辑窗口项目子类型旁的说明默认折叠。展开后查看校对、润色和审核的侧重点，以及Word、PPT、InDesign、CorelDRAW、Illustrator、CAD和其他排版的适用场景。',
 '笔译项目列表的高级筛选中按项目子类型筛选。选择下拉项不会关闭外层筛选窗，点击确定后按选择更新列表、总数并回到第一页；清空可恢复默认范围。',
 '所选项目子类型会显示在笔译会话上部，并随项目概览和邮件内容带出。多个子类型都保留，不只显示其中一个。',
],images:[shot('types','笔译项目子类型多选与默认折叠说明'),shot('type-filter','笔译高级筛选中的项目子类型及确定按钮'),shot('chat','项目会话上部显示全部项目子类型与翻译方向')]}

export const chatHeadingIdentityHelp={id:'chat-heading-subclient-and-red-mentions',group:'会话与提醒',title:'会话标题中的客户／子客户，以及 @我的红色标记',paragraphs:[
 '笔译会话上部按订单号、客户简称、子客户简称、项目名称识别项目。子客户简称紧随客户简称右侧；未关联子客户时不显示空的子客户段。',
 '@我列表中的项目名称及[@我]标记用红色显示。打开对应消息后按需要引用回复；只有回复发送成功，才清除所引用那条消息对应的未读提醒，其他提醒保留。',
],images:[shot('chat','会话标题中客户简称右侧显示子客户简称'),shot('mentions','@我列表的项目名称和提醒标记显示红色')]}

export const workReportLoadingHelp={id:'work-report-visible-refresh',group:'工作报告查询',title:'查看工作报告：切换回页面后刷新',paragraphs:['工作台→查看工作报告仅在该页面和报告标签可见时自动刷新，离开页面后暂停后台列表读取；回到报告页时按当前条件核对更新。人员、部门、日期和内容搜索条件继续保留。','列表、总数和空闲时间超限统计使用相同查询条件。读取失败可按页面提示重试，不能把尚未返回的列表误认为没有报告。']}

export function pricingScopeModuleHelp(path='',title=''){
 const value=path+' '+title
 return [...(/schedule|workbench|工作报告|工作台/.test(value)?[workReportLoadingHelp]:[]),...(/finance|clients|translation|interpretation|annotation|recruitment|财务|价格|单价/.test(value)?[pricingScopeHelp]:[]),...(/annotation|标注/.test(value)?[annotationPreliminaryScopeHelp]:[]),...(/recruitment|招聘/.test(value)?[recruitmentSubtypeHelp]:[]),...(/translation|interpretation|annotation|笔译|口译|标注/.test(value)?[projectSubtypeSelectionHelp]:[]),...(/chat|会话|聊天|消息/.test(value)?[chatHeadingIdentityHelp]:[])]
}
