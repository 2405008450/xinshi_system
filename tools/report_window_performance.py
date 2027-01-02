"""汇总隔离性能验收；仅完整采样可标记整轮通过。"""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def read(name):
 path=ROOT/'tmp'/name
 return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
def passed(row):
 return not any(row.get(key) for key in ['failure','errors','http_errors','data_errors','form_errors','loading','create_failure','pricing_failure']) and max(row.get('ready_ms',10000),row.get('create_ms',0),row.get('pricing_ms',0))<1000
def table(rows):
 lines=['| 场景 | 可操作内容就绪 ms | 请求到就绪 ms | 新增窗口 ms | 二级价格窗口 ms | 结果 |','| --- | ---: | ---: | ---: | ---: | --- |']
 for row in rows:
  number=lambda key: str(round(row[key])) if key in row else '-'
  lines.append(f"| {row['module']} | {number('ready_ms')} | {number('request_to_ready_ms')} | {number('create_ms')} | {number('pricing_ms')} | {'通过' if passed(row) else '未通过'} |")
 return '\n'.join(lines)

cold=read('module-budget-accepted-final.json')
quick=read('module-budget-verified-intent.json')
rows=cold.get('samples',[])
complete=cold.get('completed') is True and len(rows)==cold.get('expected_samples')
accepted=complete and bool(rows) and all(passed(row) for row in rows)
lines=['# 窗口与模块性能验收',
 f"整轮状态：{'通过' if accepted else '未通过或未完成'}；已采样 {len(rows)} / {cold.get('expected_samples','未知')} 个入口。原始结果：module-budget-accepted-final.json。",
 '本报告使用本机生产构建、Edge 隔离浏览器和模拟接口，WebSocket 在浏览器内模拟，不接通业务后端，未读取或修改业务数据库。表格使用合法空列表；结果不能代替真实业务数据、真实网络及所有窗口状态的验收。',
 '公共框架准备完成后，在页面中记录打开动作到内容就绪的耗时；等待已挂载异步组件、全部在途接口、可操作内容及可见 loading 消失，检查脚本、接口与界面错误。标准 Vite preview 使用仅针对 manifest 内带哈希 JS/CSS 的本机静态缓存；不缓存接口、HTML 或附件。每个入口使用新的浏览器上下文，静态服务缓存可复用。快速点击场景计入页面线程排队；自动化协议往返耗时另列用于诊断。',
 '静态窗口清单见 window-performance-inventory.json。清单数量不代表逐个窗口均已验收。',
 '新增及二级价格窗口先悬停入口 120ms 模拟操作意图，再从点击开始计时，等待编辑区控件、异步组件及必要加载状态就绪后结束；悬停只取代码，不执行业务查询。模块进入耗时单独列出。',
 '## 鼠标停留 150 毫秒后打开',table(quick.get('samples',[])),
 '## 未预取的首次打开',table(cold.get('samples',[])),
 '## 尚未覆盖',
 '以下入口需要实际文档、订单或会话上下文，没有计作通过：']
lines.extend(f'- {path}：{reason}' for path,reason in cold.get('excluded',{}).items())
lines+=['', '其他未被自动点击的窗口、编辑态、非空列表及真实接口耗时尚未完成全量验收。',
 '本轮前端自动化测试见 window-performance-unit-final.log；正式构建及包体预算见 window-performance-build-final.log。这些检查不能替代上述真实业务场景验收。',
 '## 回归限制',
 '项目子客户选择的专项脚本在清空自动补全输入后，被候选列表遮挡确认按钮，未完成整段工作流。该项没有计作通过。公共窗口草稿保留、隐藏表单字段搜索、完整校验及下拉键盘确认另有独立回归日志。',
 '## 复现',
 '1. 在运行本机前端后，执行 node frontend/tools/window-performance-inventory.mjs。',
 '2. 使用项目虚拟环境导出 main.app.openapi() 到 tmp/window-performance-openapi.json；仅导出定义，不运行应用 startup。',
 '3. 执行 tools/prepare_window_performance_build.py；在 frontend 中设置 WINDOW_PERFORMANCE_BUILD=1 后运行 npm exec -- vite build。',
 '4. 使用 tools/serve_window_performance_fixture.py --port 9042 启动隔离模拟服务；设置 VITE_API_PROXY_TARGET=http://127.0.0.1:9042/api，在 frontend 运行 Vite preview --host 127.0.0.1 --port 9040 --outDir ../tmp/window-performance-dist。',
 '5. 执行 .venv/Scripts/python.exe tools/verify_module_open_budget_ui.py --production --direct-mock-server --base http://127.0.0.1:9040 --open-create --assert-budget --output module-budget-accepted-final。',
 '6. 性能测量期间不要同时构建或运行大批测试。原始日志与 JSON 位于 tmp/。']
output=ROOT/'tmp/window-performance-report.md'
output.write_text('\n\n'.join(lines)+'\n',encoding='utf-8')
print(f'{len(rows)} module samples; {sum(passed(row) for row in rows)} within budget; complete={complete}; accepted={accepted}; report: {output}')
