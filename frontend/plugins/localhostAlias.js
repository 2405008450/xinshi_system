import { createServer } from 'node:http'

// 同时接受两个回环地址，避免 Windows 对 localhost 的 IPv6 连接回退等待。
// 共享原 HTTP/WebSocket 处理器，不监听任何局域网地址。
export function listenLocalhostAlias(primary, warn = () => {}) {
  const address = primary.address()
  if (!address || typeof address === 'string' || address.address !== '127.0.0.1') return null
  const alias = createServer((request, response) => primary.emit('request', request, response))
  alias.on('upgrade', (request, socket, head) => primary.emit('upgrade', request, socket, head))
  alias.on('error', error => warn(`localhost IPv6 回环监听未启用：${error.code || 'unknown'}`))
  primary.once('close', () => alias.close())
  alias.listen({ host: '::1', port: address.port, ipv6Only: true })
  alias.unref()
  return alias
}

export default function localhostAlias() {
  return {
    name: 'localhost-loopback-alias',
    configureServer(server) {
      if (!server.httpServer || server.config.server.https) return
      server.httpServer.once('listening', () => listenLocalhostAlias(server.httpServer, message => server.config.logger.warn(message)))
    },
  }
}
