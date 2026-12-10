export function translationChatTitle(project = {}) {
  const client = String(project.clientShortName || project.clientName || '').trim()
  const subClient = String(project.subClientName || project.subClientShortName || '').trim()
  const name = String(project.projectName || project.sourceFileName || '').trim()
  return [client, subClient, name].filter(Boolean).join(' · ')
}
