export const jan3Shot = (name,caption) => ({src:'/help/20270103/'+name+'.png',alt:caption,caption})

export const chatIconsHelp = {
  id:'chat-icons-restore',group:'入口与目录',title:'会话图标、隐藏导航与开发笔记',
  paragraphs:[
    '在宽屏最大化会话中，左侧导航只显示图标。把鼠标停在图标上查看名称，再点击进入。消息图标有未读提及时，悬停还能看到未读提及数。',
    '找不到入口时，点左侧带斜线的眼睛打开“会话隐藏导航”。可直接打开已隐藏的入口，或点“管理导航 · 排序与隐藏”调整顺序和可见性。',
    '有权限的账号可点铅笔图标打开“开发笔记”。若窗口已经最小化，再点同一入口即可恢复。右上角的横线只最小化窗口，编辑后请点“保存笔记”。'
  ],
  images:[jan3Shot('rail','指向左侧图标查看名称，实际入口随权限和个人设置变化'),jan3Shot('hidden','在隐藏导航底部进入排序与隐藏设置'),jan3Shot('notes','开发笔记标题栏右侧依次为最小化、最大化和关闭')]
}

export const talentPagesHelp = {
  id:'talent-overview-pages',group:'人才概览',title:'切换每页条数与跳转页码',
  paragraphs:[
    '人才概览默认每页 20 条。点表格底部的每页条数，可选 10、20 或 50 条。点页码或输入目标页码并回车可跳转，翻页后从表格顶部查看。',
    '更改每页条数、筛选条件或切换编辑状态会回到第一页。新增行后会跳到筛选结果的末页。翻页只结束当前单元格编辑，完成修改后仍需保存。'
  ],
  images:[jan3Shot('pages','在表格底部查看筛选后的总数、切换页码或跳转'),jan3Shot('sizes','点每页条数下拉框选择 10、20 或 50 条')]
}
