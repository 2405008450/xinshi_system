import { createApp, defineAsyncComponent } from 'vue'
import api from './api'
import {installSavedDataRegistry} from './utils/savedDataRegistry'
import {subscribe,setSavedDataWatch} from './utils/realtimeSocket'
import App from './App.vue'
import router from './router'
import { ElMessage, ElTable } from 'element-plus'
// ElMessage、ElMessageBox、ElNotification 通过 JavaScript 调用，按需组件插件
// 无法从模板中识别并自动引入样式，必须在应用入口显式加载。
import 'element-plus/theme-chalk/el-message.css'
import 'element-plus/theme-chalk/el-message-box.css'
import 'element-plus/theme-chalk/el-notification.css'
import './styles/theme.css'
import './styles/common.css'
import './styles/controlSizing.css'
import './styles/tableColumnResize.css'
import { installTableColumnResize } from './utils/tableColumnResize'
import './styles/tableScrollVisibility.css'
import { installTableScrollVisibility } from './utils/tableScrollVisibility'
import './styles/projectSubOrders.css'
import TableActionButton from './components/common/TableActionButton.vue'
const AppForm=defineAsyncComponent(()=>import('./components/common/AppForm.vue'))
const DraggableFormDialog=defineAsyncComponent(()=>import('./components/common/DraggableFormDialog.vue'))
import { installChineseMessageGuard } from './utils/errorMessages'
import { installChineseValidationMessages } from './utils/validationLocale'
import { installAutoDrafts } from './utils/autoDrafts'

const app = createApp(App)
app.mixin({mounted(){if(this.$options.name==='ElTable')import('@/utils/mainTableTools').then(module=>module.mountMainTableTools(this))}})
installSavedDataRegistry(app,{send:config=>api.request(config),watch:setSavedDataWatch,onEvent:handler=>subscribe('saved_data_changed',event=>handler(event.resources||[])),onResume:handler=>{subscribe('connected',handler);subscribe('foreground',handler)}})
installTableColumnResize(app)
installAutoDrafts(app)

installChineseValidationMessages()
installChineseMessageGuard(ElMessage)

// 表格的 show-overflow-tooltip 默认挂载在缩放后的 .el-table 内部，
// fixed 定位会因此重复计算缩放比例。统一挂到 body，保持与视口同一坐标系。
ElTable.props.tooltipOptions = {
  type: Object,
  default: () => ({ appendTo: 'body' }),
}

// 注册所有图标
app.component('TableActionButton', TableActionButton)

app.use(router)
// 增强新增、编辑表单：提交校验失败时滚动并聚焦到第一个错误字段。
app.component('AppForm', AppForm)
// 所有业务弹窗统一通过该组件获得拖拽、视口边界和位置复位能力。
app.component('DraggableFormDialog', DraggableFormDialog)
app.mount('#app')
const stopTableScrollVisibility = installTableScrollVisibility()
if (import.meta.hot) import.meta.hot.dispose(stopTableScrollVisibility)
