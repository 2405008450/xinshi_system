export function chatTabTitle(title, opened, unreadMention) {
  const base = title.replace(/^💬\s*/, '').replace(/^\[(?:有人@我|有未读提及)\]\s*/, '')
  return (opened ? '💬 ' : '') + (unreadMention ? '[有未读提及] ' : '') + base
}
