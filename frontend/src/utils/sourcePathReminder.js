import { ElMessage } from 'element-plus'

// 只响应用户手动更改，载入订单或从同一次统计回填路径时不提示。
export function remindSourceRecount(value, root = false) {
  if (!String(value || '').trim()) return
  ElMessage.warning(root
    ? '保存后将同步原目录下匹配的子订单路径。已有统计会保留，请重新提取工作量。'
    : '原文路径已更改，已有统计会保留，请按新路径重新提取工作量。')
}
