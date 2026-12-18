// 只改工作区和预览中的分类。金额、手工修改的项目名称及其他内容均保留。
export function syncStatementCertificates(statement, change) {
  if (!statement?.student_statement || !change?.id) return
  const category = change.certificateCategory ?? change.certificate?.category ?? ''
  function update(row) {
    const categories = row.certificate_categories
    if (categories && Object.hasOwn(categories, change.id)) {
      categories[change.id] = category
      row.file_type_secondary = [...new Set(Object.values(categories).filter(Boolean))].join('、')
    } else if (!categories && row.task_id === change.id) {
      row.file_type_secondary = category
    }
    row.direction_members?.forEach(update)
  }
  statement.rows?.forEach(update)
  statement.edit_rows?.forEach(update)
}
