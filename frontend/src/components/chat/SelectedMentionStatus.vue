<template>
  <div v-if="active&&peopleList.length" class="selected-mention-status" aria-label="已选提及人员状态" aria-live="polite">
    <span v-for="person in peopleList" :key="person.id" class="selected-mention-person" :title="workStatusLabel(workStatuses[person.id],loading)"><span>@{{person.name}}</span><strong v-if="notes(person).warning">{{notes(person).warning}}</strong><small v-if="notes(person).notice">{{notes(person).notice}}</small><small v-if="notes(person).unknown">{{notes(person).unknown}}</small></span>
  </div>
</template>
<script setup>
import {computed} from 'vue'
import {useDesktopPresence} from '@/composables/useDesktopPresence'
import {mentionStatusNotes} from '@/utils/mentionStatus'
import {workStatusLabel} from '@/utils/chatWorkStatus'
const props=defineProps({people:{type:Array,default:()=>[]},active:{type:Boolean,default:true}})
const peopleList=computed(()=>[...new Map(props.people.filter(person=>person.id&&!['__all__','__managers__'].includes(person.id)&&!person.all&&!person.managerGroup&&!person.departmentGroup).map(person=>[person.id,{...person,name:person.name||person.full_name||person.username||person.id}])).values()])
const {statuses,workStatuses,loading}=useDesktopPresence(computed(()=>peopleList.value.map(person=>person.id)),computed(()=>props.active&&peopleList.value.length>0))
const notes=person=>mentionStatusNotes(statuses.value[person.id],workStatuses.value[person.id]?.workState,loading.value)
</script>
<style scoped>.selected-mention-status{display:flex;flex-wrap:wrap;gap:4px 14px;padding:4px 0;font-size:12px;line-height:1.6}.selected-mention-person{display:inline-flex;align-items:baseline;flex-wrap:wrap;gap:5px;color:#475569}.selected-mention-person strong{color:#dc2626;font-weight:500}.selected-mention-person small{color:#64748b}</style>
