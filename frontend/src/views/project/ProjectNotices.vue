<template>
  <DocumentSectionsPage
    :page-title="`${moduleLabel}须知`"
    :description="description || (module==='customer'?'集中查看和维护客户管理规范、沟通注意事项及操作流程。':`集中查看和维护${moduleLabel}业务中的报价、注意事项及各类操作流程。`)"
    :write-permission="writePermission"
    navigation-mode="drilldown"
    section-query-key="noticeSectionId"
    :route-section="routeSection"
    allow-group-selection
    :adapter="adapter"
  >
    <template #attachments="{ section, canEdit, refreshKey }">
      <DocumentSectionAttachments
        :key="`${module}:${section.id}:${refreshKey}`"
        :section-id="section.id"
        :can-edit="canEdit"
        :adapter="adapter.attachments"
      />
    </template>
  </DocumentSectionsPage>
</template>

<script setup>
import DocumentSectionsPage from '@/components/common/DocumentSectionsPage.vue'
import DocumentSectionAttachments from '@/components/common/DocumentSectionAttachments.vue'
import { createProjectNoticeAdapter } from '@/api/projectNotices'

const props = defineProps({
  module: { type: String, required: true },
  moduleLabel: { type: String, required: true },
  description: String,
  writePermission: { type: [String,Array], default:'projects:write' },
  routeSection: { type:String, default:'notices' },
})
const adapter = createProjectNoticeAdapter(props.module)
</script>
