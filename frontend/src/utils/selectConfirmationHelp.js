export const selectConfirmationHelp = {
  id: 'select-enter-confirmation', group: '通用操作', title: '下拉框单选、多选统一按 Enter 确认',
  paragraphs: [
    '打开下拉框后，点击一个选项或连续勾选多个选项，再按 Enter 确认选定并收起下拉框。确认前属于临时选择，不触发该字段的业务查询或保存。多选面板原有的确认按钮也可使用。',
    '可以先搜索选项，再选择；键盘上下方向键定位候选项后，Enter 选定并确认。已用鼠标勾选后直接按 Enter，不会重复勾选或取消当前项。',
    '按 Esc 或点击下拉框外部，取消本次未确认的选择，保留原来已生效的值。中文输入法正在选字时，Enter 只确认文字，不提交下拉选择。',
    '普通下拉、远程搜索、虚拟列表及级联选择使用同一规则。表头复选筛选选好后也可按 Enter 应用。高级筛选有多项条件时，先确认各下拉选项，再在筛选面板按 Enter 或点确定应用整组条件。',
  ],
  images: [{src:'/help/keyboard-select/enter-confirm.png',alt:'下拉多选后按 Enter 确认',caption:'单选和多选统一先暂选，再用 Enter 确认（真实公共组件、演示数据）'}],
}
