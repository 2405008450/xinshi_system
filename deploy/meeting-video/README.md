# 信实会议音视频服务

2026-12-23（UTC+8）在云端 VM-0-9-ubuntu 上按生产提交 ec4e2752 单独构建前端，加入 MeetingBoard.vue 的入会入口。没有修改生产数据库或重启业务后端。

2026-12-24（UTC+8）云端前后端版本为 579afca7。两个后台浏览器会话使用模拟设备和隔离测试房间，分别经公网 UDP 7882 和 TCP 7881 双向收发音视频。已创建 app/enabled，https://www.oa.xinshify.com.cn/meeting-video/ready 返回 204，匿名入会返回 401。未使用员工账号验证真实会议。无 www 的域名指向内网，不属于本次发布范围。

## 发布结构

- 云端目录为 ~/apps/xinshi_system/meeting-rtc，Compose 项目为 xinshi_meeting，运行命令为 docker-compose -p xinshi_meeting -f compose.yaml -f bridge.compose.yaml up -d。保留桥接服务使用的 xinshi_prod-backend:ec4e2752 镜像，升级时先校验依赖。桥接容器不挂载业务配置或数据库。
- livekit.yaml 只在服务器上维护。端口为内部 7880、TCP 7881、UDP 7882，node_ip 使用实例公网 IP，use_external_ip 为 false。room.max_participants 为 8，empty_timeout 为 120 秒。API 键名 xinshimeet，密钥随机生成，app/secret 由 UID 65534 只读使用。不要将这两个文件打包入库。
- app/bridge.py 和 app/public 来自本目录。另将 npm pack livekit-client@2.26.3 中的 dist/livekit-client.umd.js 和 LICENSE 放到 app/public。网关片段 gateway.conf 位于现网 OA 域名的 server 内。后续网关重建需保留这段配置。
- 本次将前端增量文件复制到当前前端容器，旧哈希资源仍可用。容器重建时请从包含本次 MeetingBoard.vue 改动的源码构建。云端 ui.tgz 是基于 ec4e2752 的产物，不能覆盖更新版本。

## 启用和核验

1. 安全组仅向参会来源开放 TCP 7881 和 UDP 7882，禁止公开 7880。确认出口带宽。LiveKit 启动提示 UDP 接收缓冲区偏小，扩容前进行丢包和负载验证。
2. 使用隔离测试房间和短时令牌从公网验证音视频双向收发，不能用 SSH 转发测试代替公网验收。确认后在发布目录创建空文件 app/enabled。HTTPS 下 /meeting-video/ready 应返回 204。入口关闭时返回 503。
3. 召开人将会议状态改为进行中。召开人和受邀成员可从会议列表或议程详情加入。在独立浏览器账号验证主持人静音、移出、共享屏幕和本机录屏。邀请链接只含会议 ID，仍需同域登录并受邀。移出只断开本次连接，无永久封禁。状态变更由正常客户端每 30 秒复核，不保证强制终止非标准客户端。会议签发令牌有效期 90 秒。无 AI 或服务端录制。
4. 关闭入口时将 app/enabled 更名移出，刷新后入口隐藏。若需要立即终止全部音视频连接，需确认影响后再停媒体容器。

## 回滚

仅在生产版本仍与本次发布一致时使用 index.before 恢复前端容器 /usr/share/nginx/html/index.html。网关先比较 gateway.after 与现网配置，有后续变更时只撤销会议片段。无差异时将 gateway.before 内容写回原挂载文件，nginx -t 通过后平滑 reload。按需停止 xinshi_meeting 项目，保留配置和备份。
