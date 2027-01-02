export function uncertainResponse(error){
  return [500,502,503,504].includes(error.response?.status) ||
    ['ECONNABORTED','ETIMEDOUT','ERR_NETWORK'].includes(error.code)
}

// 只读轮询。旧提取事件和其他人的操作不能作为本次成功的依据。
export async function recoverReceipt(read,operationId,image,active,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
  for(const delay of [0,1000,2000,3000,5000,8000,10000,15000,15000]){
    if(!active())return
    if(delay)await wait(delay)
    if(!active())return
    let result
    try{result=await read()}
    catch(error){
      if([401,403,404,409].includes(error.response?.status))return
      continue
    }
    if(!active())return
    if(result.state==='failed')throw Object.assign(new Error(result.error),{detail:result.error})
    if(result.state!=='saved')continue
    const event=result.results?._events?.findLast(item=>item.image===image)
    if(event?.operation_id===operationId && Array.isArray(result.results[image]?.rows))return result.results
    return
  }
}
