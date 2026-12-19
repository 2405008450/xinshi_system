import api from './index'

const endpoint = (client, module) => `/customer-contracts/${client}/${module}`
export const readCustomerContract = (client, module, signal) =>
  api.get(endpoint(client, module), { signal })
export const saveCustomerContract = (client, module, data) =>
  api.put(endpoint(client, module), data)
export const readProjectContracts = (client, module, params, signal) =>
  api.get(endpoint(client, module) + '/projects', { params, signal })
