import { defineAsyncComponent, h, toDisplayString } from 'vue'

const ScreenshotText = defineAsyncComponent(() => import('./ScreenshotText.vue'))

// 普通插值保留 Vue 的文本格式及转义行为，仅在有截图时加载预览组件。
export default function ScreenshotValue({ value }) {
  const text = toDisplayString(value)
  return /screenshot:\/\/[0-9a-f-]{36}/i.test(text) ? h(ScreenshotText, { text }) : text
}
ScreenshotValue.props = ['value']
