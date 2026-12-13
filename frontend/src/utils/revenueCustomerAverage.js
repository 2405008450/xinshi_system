export const averageBands=[
  {key:'below',label:'低于客均金额'},
  {key:'equal',label:'等于客均金额'},
  {key:'above',label:'高于客均金额'},
]

export function customerAverage(orders,basis,currency){
  const customers=new Map()
  let total=0
  for(const order of orders){
    const raw=order['amounts_'+basis]?.[currency]
    if(!order.client_id||raw==null||raw===''||!Number.isFinite(Number(raw)))continue
    const cents=Math.round(Number(raw)*100)
    const customer=customers.get(order.client_id)??{cents:0,orders:[]}
    customer.cents+=cents
    customer.orders.push(order)
    customers.set(order.client_id,customer)
    total+=cents
  }
  const mean=customers.size?Math.sign(total)*Math.round(Math.abs(total)/customers.size):null
  const counts=Object.fromEntries(averageBands.map(({key})=>[key,{count:0,orders:[]}]))
  const amounts=new Map()
  for(const [id,customer] of customers){
    const band=counts[customer.cents<mean?'below':customer.cents>mean?'above':'equal']
    band.count++
    band.orders.push(...customer.orders)
    amounts.set(id,[{currency,amount:customer.cents/100}])
  }
  return {average:mean==null?null:mean/100,size:customers.size,counts,amounts}
}
