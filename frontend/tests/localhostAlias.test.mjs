import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer, get } from 'node:http'
import { connect } from 'node:net'
import { once } from 'node:events'
import { listenLocalhostAlias } from '../plugins/localhostAlias.js'

test('localhost IPv6 uses the same HTTP and upgrade handlers and closes with IPv4', async () => {
  const primary = createServer((req, res) => res.end(req.url))
  primary.on('upgrade', (_req, socket) => socket.end('HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n'))
  primary.listen(0, '127.0.0.1'); await once(primary, 'listening')
  const alias = listenLocalhostAlias(primary)
  try {
    await once(alias, 'listening')
    assert.equal(alias.address().address, '::1')
    const port = primary.address().port
    for (const host of ['127.0.0.1', '::1']) {
      const body = await new Promise((resolve, reject) => get({ hostname: host, port, path: '/api/health/db', agent: false }, res => {
        let value = ''; res.on('data', data => { value += data }); res.on('end', () => resolve(value))
      }).on('error', reject))
      assert.equal(body, '/api/health/db')
    }
    const socket = connect({ host: '::1', port }); await once(socket, 'connect')
    const response = once(socket, 'data')
    socket.write('GET /socket HTTP/1.1\r\nHost: localhost\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n')
    assert.match(String((await response)[0]), /101 Switching Protocols/)
    socket.destroy()
  } finally {
    const closed = once(alias, 'close'); primary.close(); await closed
  }
})
