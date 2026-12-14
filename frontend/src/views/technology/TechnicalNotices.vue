<template>
  <DocumentSectionsPage page-title="开发须知" description="集中查看和维护开发规范、注意事项及各类操作流程。" allow-all-users-edit navigation-mode="drilldown" section-query-key="technicalNoticeSectionId" allow-group-selection :adapter="adapter">
    <template #attachments="{section,canEdit,refreshKey}">
      <DocumentSectionAttachments :key="`${section.id}:${refreshKey}`" :section-id="section.id" :can-edit="canEdit" :adapter="adapter.attachments" />
    </template>
  </DocumentSectionsPage>
</template>
<script setup>
import DocumentSectionsPage from '@/components/common/DocumentSectionsPage.vue'
import DocumentSectionAttachments from '@/components/common/DocumentSectionAttachments.vue'
import {createProjectNoticeAdapter} from '@/api/projectNotices'
const adapter=createProjectNoticeAdapter('technical')
</script>
