export function participatesInMeetingAgenda(meeting,agenda,userId) {
  if(!userId)return false
  const id=String(userId)
  return (agenda.user_ids||[]).some(value=>String(value)===id)
    || (!!agenda.same_people&&(meeting.participants||[]).some(person=>String(person.user_id)===id))
}

export function defaultMeetingAgendaPanels(meeting,userId) {
  const agendas=meeting.agendas||[]
  if(!agendas.length)return []
  if(meeting.is_organizer)return ['0']
  const participant=userId&&(meeting.my_response!=null||(meeting.participants||[]).some(person=>String(person.user_id)===String(userId)))
  if(participant)return agendas.flatMap((agenda,index)=>participatesInMeetingAgenda(meeting,agenda,userId)?[String(index)]:[])
  return ['0']
}
