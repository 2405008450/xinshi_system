export const selectConfirmationHelp = {
  id: 'select-enter-confirmation', group: '通用操作', title: '下拉框多选确认与单选直选',
  paragraphs: [
    '单选下拉框支持鼠标点击选项直接选定并收起，也支持先搜索或用方向键定位后按 Enter 选定、按 Esc 取消。',
    '多选下拉框打开后可连续勾选多个选项，点击面板底部的“确认”按钮或按 Enter 确认选定并收起下拉框。确认前属于临时选择，不触发该字段的业务查询或保存。',
    '多选按 Esc 或点击下拉框外部，取消本次未确认的选择，保留原来已生效的值。中文输入法正在选字时，Enter 只确认文字，不提交下拉选择。',
    '表头复选筛选选好后也可按 Enter 应用。高级筛选有多项条件时，先确认各下拉选项，再在筛选面板按 Enter 或点确定应用整组条件。',
  ],
  images: [{src:'/help/keyboard-select/enter-confirm.png',alt:'下拉多选后按 Enter 确认',caption:'多选先暂选，再点击确认或按 Enter 提交（真实公共组件、演示数据）'}],
}
