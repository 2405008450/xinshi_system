import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import { fileURLToPath, URL } from 'node:url'
import { transcriptionReportPlugin } from './tools/transcription-report-package.mjs'
import localhostAlias from './plugins/localhostAlias.js'
import lazyDisclosures from './plugins/lazyDisclosures.js'
import deferredWindows from './plugins/deferredWindows.js'
import screenshotValues from './plugins/screenshotValues.js'
import {routeSupportChunks} from './tools/route-support-chunks.mjs'
import previewAssetCache from './plugins/previewAssetCache.js'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiProxyTarget = env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000'

  return {
    define: {
      __APP_BUILT_AT__: JSON.stringify(env.VITE_RELEASE_BUILT_AT || new Date().toISOString()),
    },
    plugins: [
      transcriptionReportPlugin(),
      localhostAlias(),
      previewAssetCache(),
      deferredWindows(),
      lazyDisclosures(),
      screenshotValues(),
      vue(),
      Components({ resolvers: [
        name => name==='ScreenshotValue' ? {name:'default',from:fileURLToPath(new URL('./src/components/common/ScreenshotValue.js',import.meta.url)).replaceAll('\\','/')} : undefined,
        name => ({ElCollapseItem:'LazyCollapseItem',ElTabPane:'LazyTabPane',LazyDisclosureBody:'LazyDisclosureBody'}[name]?{name:'default',from:fileURLToPath(new URL(`./src/components/common/${{ElCollapseItem:'LazyCollapseItem',ElTabPane:'LazyTabPane',LazyDisclosureBody:'LazyDisclosureBody'}[name]}.js`,import.meta.url)).replaceAll('\\','/'),...(name==='ElTabPane'?{sideEffects:'element-plus/es/components/tab-pane/style/css'}:{})}:undefined),
        name => name === 'ElFormItem' ? { name: 'default', from: fileURLToPath(new URL('./src/components/common/ClientLinkFormItem.js', import.meta.url)).replaceAll('\\', '/'), sideEffects: 'element-plus/es/components/form/style/css' } : undefined,
        name => name === 'ElCheckboxGroup' ? { name: 'SelectionCheckboxGroup', from: fileURLToPath(new URL('./src/components/common/selectionCheckboxGroup.js', import.meta.url)).replaceAll('\\', '/'), sideEffects: 'element-plus/es/components/checkbox-group/style/css' } : undefined,
        name => name === 'ElPopover' ? { name: 'default', from: fileURLToPath(new URL('./src/components/common/WindowPopover.vue', import.meta.url)).replaceAll('\\', '/'), sideEffects: 'element-plus/es/components/popover/style/css' } : undefined,
        name => name==='ElInput' ? {name:'default',from:fileURLToPath(new URL('./src/components/common/ScreenshotInput.vue',import.meta.url)).replaceAll('\\','/')} : undefined,
        name => ({ElTableColumn:'ScreenshotTableColumn',ElDescriptions:'ScreenshotDescriptions'}[name]?{name:{ElTableColumn:'ScreenshotTableColumn',ElDescriptions:'ScreenshotDescriptions'}[name],from:fileURLToPath(new URL('./src/components/common/screenshotDisplays.js',import.meta.url)).replaceAll('\\','/'),sideEffects:`element-plus/es/components/${name==='ElTableColumn'?'table':'descriptions'}/style/css`}:undefined),
        name => ({ ElSelect: 'SearchSelect', ElSelectV2: 'SearchSelectV2', ElCascader: 'SearchCascader', ElTransfer: 'SearchTransfer' }[name]
          ? { name: { ElSelect: 'SearchSelect', ElSelectV2: 'SearchSelectV2', ElCascader: 'SearchCascader', ElTransfer: 'SearchTransfer' }[name], from: fileURLToPath(new URL('./src/components/common/searchableControls.js', import.meta.url)).replaceAll('\\', '/'), sideEffects: `element-plus/es/components/${name === 'ElSelectV2' ? 'select-v2' : name.slice(2).toLowerCase()}/style/css` } : undefined),
        ElementPlusResolver(),
      ] })
    ],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url))
      }
    },
    server: {
      // Vue 警告含组件实例；Vite 在 agent 环境自动转发 warn/error 时会
      // JSON.stringify 整棵响应式组件树，导致大型咨询表单保存时主线程卡死。
      // 控制台原始日志仍保留在浏览器，只转发未捕获异常的名称、消息和堆栈。
      forwardConsole: { unhandledErrors: true, logLevels: [] },
      host: '127.0.0.1', // 本 PC 默认入口；局域网调试时通过命令行显式指定 host
      port: 3000,
      strictPort: true, // 避免端口被占用时静默改到其他地址
      proxy: {
        '/api': {
          target: apiProxyTarget,
          changeOrigin: true,
          ws: true,
          rewrite: (path) => path.replace(/^\/api/, '')
        }
      }
    },
    build: {
      manifest: true,
      ...(process.env.WINDOW_PERFORMANCE_BUILD==='1'?{outDir:'../tmp/window-performance-dist'}:{}),
      rollupOptions:{
        ...(process.env.WINDOW_PERFORMANCE_BUILD==='1'?{input:{app:fileURLToPath(new URL('./index.html',import.meta.url)),performance:fileURLToPath(new URL('./tmp/window-performance.html',import.meta.url))}}:{}),
        output:{codeSplitting:routeSupportChunks()},
      },
    }
  }
})
