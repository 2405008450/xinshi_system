<template>
  <div class="transfer-note-editor">
    <RichTextComposer
      :model-value="modelValue.contentJson"
      placeholder="填写交接说明、当前进度和注意事项…"
      @update:model-value="patch({ contentJson: $event })"
      @update:plain-text="patch({ content: $event })"
    />
    <ScreenshotPasteArea :busy="uploading" :disabled="attachments.length>=9" accept="image/jpeg,image/png,image/gif,image/webp,.ai" label="交接截图与附件粘贴框" hint="支持图片及AI设计文件；图片10MB，AI文件20MB，最多9个附件" @files="addImages" />
    <div v-if="attachments.length" class="attachment-tags">
      <el-tag
        v-for="attachment in attachments"
        :key="attachment.id"
        closable
        @close="removeAttachment(attachment.id)"
      >
        {{ attachment.originalName }}
      </el-tag>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import RichTextComposer from '@/components/RichTextComposer.vue'
import { uploadProjectChatAttachment } from '@/api/projectChat'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import ScreenshotPasteArea from '@/components/common/ScreenshotPasteArea.vue'
import { screenshotFileError } from '@/utils/screenshotFiles'
import {isIllustratorFile,checkIllustratorFile} from '@/utils/illustratorFiles'

const props = defineProps({
  modelValue: {
    type: Object,
    required: true
  }
})

const emit = defineEmits(['update:modelValue'])
const uploading = ref(false)
const attachments = computed(() => props.modelValue.attachments || [])

const patch = (value) => {
  emit('update:modelValue', { ...props.modelValue, ...value })
}

const handleUpload = async ({ file }) => {
  let error=''
  if(isIllustratorFile(file)){try{checkIllustratorFile(file)}catch(e){error=e.message}}
  else error=screenshotFileError(file,['image/jpeg','image/png','image/gif','image/webp'],10*1024*1024)
  if(error){ElMessage.warning(error);return}
  if (attachments.value.length >= 9) {
    ElMessage.warning('每次交接最多添加9个附件')
    return
  }
  try {
    const attachment = await uploadProjectChatAttachment(file)
    patch({ attachments: [...attachments.value, attachment] })
  } catch (error) {
    ElMessage.error(getLocalizedErrorMessage(error, '图片上传失败'))
  }
}
async function addImages(files){if(uploading.value)return;uploading.value=true;try{for(const file of files)await handleUpload({file})}finally{uploading.value=false}}

const removeAttachment = (attachmentId) => {
  patch({ attachments: attachments.value.filter(item => item.id !== attachmentId) })
}
</script>

<style scoped>
.transfer-note-editor {
  display: grid;
  gap: 10px;
}

.attachment-row,
.attachment-tags {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.attachment-tip {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
