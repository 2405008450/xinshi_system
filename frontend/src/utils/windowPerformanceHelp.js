export const windowPerformanceHelp = {
  id: 'window-demand-loading', group: '通用操作', title: '窗口与模块按需加载',
  paragraphs: [
    '鼠标指向模块或用 Tab 键移到入口时，系统会提前加载页面。点击后才打开窗口并查询业务数据。',
    '部分编辑窗口、折叠区和页签首次打开时才加载。首次展开后保留已经加载的内容，关闭再打开时继续沿用原有草稿规则，不会因为本次加载优化自动清空输入。',
    '找不到字段时，在弹窗标题栏搜索部分字段名，选择结果即可定位到相应页签或折叠区。保存时也会检查尚未打开的分区。首次展开加载失败时请重试，不会跳过未加载字段直接保存。',
    '发票提示与窗口同时显示，不再等待提示结束才打开窗口。请等表单加载完成再填写。',
    '口译新增窗口保留“价格与付款”按钮，点击后再加载完整价格编辑器；其中折叠的结算、计价和付款区域仍可分别展开。',
  ],
  images: [
    {src:'/help/window-performance/opened-editor.png',alt:'首次打开编辑窗口并填写说明',caption:'真实公共组件演示：首次打开后创建正文，关闭后保留已填写内容'},
    {src:'/help/window-performance/opened-filter.png',alt:'首次打开条件浮层',caption:'真实公共组件演示：浮层首次打开再创建输入区，随后保留已输入内容；筛选结果仍以确认值为准'},
    {src:'/help/window-performance/folded-fields.png',alt:'首次打开时折叠低频字段',caption:'真实公共表单演示：先显示首屏字段，低频资料保留折叠入口'},
    {src:'/help/window-performance/expanded-fields.png',alt:'展开后显示低频字段',caption:'展开后再创建字段；保存时仍会校验隐藏必填项，底部操作栏保持可见'},
    {src:'/help/window-performance/interpretation-pricing.png',alt:'口译新增窗口打开价格与付款',caption:'隔离演示：从口译新增窗口点击价格按钮，打开完整价格与付款窗口；使用模拟订单，不含真实业务资料'},
  ],
}
