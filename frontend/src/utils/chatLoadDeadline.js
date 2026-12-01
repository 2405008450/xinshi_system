// 包含浏览器请求排队时间，避免等待连接/锁时永远停留在加载状态。
export async function chatLoadDeadline(task, controller, milliseconds = 20000) {
  let timer
  try {
    return await Promise.race([
      Promise.resolve().then(task),
      new Promise((_, reject) => {
        timer=setTimeout(()=>{
          const error=new Error('消息加载超时，请点击重新加载；其他会话可继续使用。')
          error.code='CHAT_LOAD_TIMEOUT'
          reject(error)
          controller.abort()
        },milliseconds)
      }),
    ])
  } finally { clearTimeout(timer) }
}
