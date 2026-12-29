import api from './index'
import { clearIdempotencyKey, resolveIdempotencyKey } from '@/utils/idempotency'
import { invalidateOptionCache } from '@/utils/optionCache'
import { exportProjectWorkbook } from './projectExports'

const projectCreateState = { key: '', signature: '' }

function toCamelCase(str) {
    return str.replace(/([-_][a-z])/g, (group) =>
        group.toUpperCase().replace('-', '').replace('_', '')
    )
}

function toSnakeCase(str) {
    return str.replace(/[A-Z]/g, letter => `_${letter.toLowerCase()}`)
}

function convertKeys(obj, converter) {
    if (Array.isArray(obj)) {
        return obj.map(v => convertKeys(v, converter))
    } else if (obj != null && obj.constructor === Object) {
        return Object.keys(obj).reduce((result, key) => {
            // API expects/returns strings and simple objects mostly, just recursively convert
            result[converter(key)] = convertKeys(obj[key], converter)
            return result
        }, {})
    }
    return obj
}

export const getProjects = (params, config = {}) => {
    return api.get('/projects/translation/', { ...config, params }).then(res => convertKeys(res, toCamelCase))
}

export const getProjectCount = (params, config = {}) => {
    return api.get('/projects/translation/count', { ...config, params })
}

export const getProjectPage = (params, config = {}) => {
    return api.get(params?.fields !== undefined ? '/projects/translation/list-page' : '/projects/translation/page', { ...config, params }).then(res => convertKeys(res, toCamelCase))
}
export const getProjectListChildren = (id, fields, config = {}) => api.get(`/projects/translation/list-children/${id}`, {
    ...config, params: { fields },
}).then(res => convertKeys(res, toCamelCase))

// 兼容原有 API 导出名称，下载与错误处理统一使用公共能力。
export const exportTranslationProjects = (params) => exportProjectWorkbook('translation', 'projects', params)
export const exportTranslationReconciliation = (params) => exportProjectWorkbook('translation', 'reconciliation', params)
export const exportTranslationTranslatorReconciliation = (params) => exportProjectWorkbook('translation', 'translator_reconciliation', params)

export const getProject = (id, config = {}) => {
    return api.get(`/projects/translation/${id}`, config).then(res => convertKeys(res, toCamelCase))
}

export async function findCreatedProject(key) {
    const result = await api.get('/projects/translation/creation-result', {
        headers: { 'X-Idempotency-Key': key, 'Cache-Control': 'no-cache' },
        timeout: 5000,
    })
    return result?.id ? convertKeys(result, toCamelCase) : null
}

export async function createWithRecovery(payload, key, onChecking) {
    // 请求拦截器可能调整预留单号等参数，核对时始终使用提交前的业务内容。
    const submitted = convertKeys(payload, toSnakeCase)
    try {
        return await createProject(payload, key)
    } catch (error) {
        const status = error?.response?.status
        if (status && status < 500 && status !== 408) throw error
        onChecking()
        // 只读核对，不能再次调用创建接口，也不能仅凭旧标识继续写路径和发信。
        for (const delay of [0, 2000, 5000]) {
            if (delay) await new Promise(resolve => setTimeout(resolve, delay))
            const saved = await api.post('/projects/translation/creation-result', submitted, {
                headers: { 'X-Idempotency-Key': key }, timeout: 5000,
            }).catch(checkError => {
                if (checkError?.response?.status === 409) throw checkError
                return null
            })
            if (saved?.id) {
                invalidateOptionCache('source-projects:translation:')
                return convertKeys(saved, toCamelCase)
            }
        }
        throw error
    }
}

// 只有明确不依赖共享目录的提交才允许分流。旧客户端没有标记时仍由局域网处理。
function translationWriteHeaders(payload) {
    const needsLocal = value => typeof value === 'string'
        ? /^\s*[\\/]{2}/.test(value)
        : value && typeof value === 'object' && (value.identity_split || Object.values(value).some(needsLocal))
    if (payload.initial_folder_import || payload.selected_source_files?.length || needsLocal(payload)) return {}
    return { 'X-Xinshi-Database-Only': '1' }
}

export const createProject = async (data, idempotencyKey) => {
    const payload = convertKeys(data, toSnakeCase)
    const key = resolveIdempotencyKey(projectCreateState, payload, idempotencyKey)
    const response = await api.post('/projects/translation/', payload, {
        // 母单、目录子单及工作流在同一事务写入，不能沿用列表查询的10秒限制。
        timeout: 120000,
        headers: { 'X-Idempotency-Key': key, ...translationWriteHeaders(payload) },
    })
    clearIdempotencyKey(projectCreateState, key)
    invalidateOptionCache('source-projects:translation:')
    return convertKeys(response, toCamelCase)
}

export const updateProject = (id, data) => {
    const payload = convertKeys(data, toSnakeCase)
    return api.put(`/projects/translation/${id}`, payload, { timeout: 120000, headers: translationWriteHeaders(payload) }).then(res => {
        invalidateOptionCache('source-projects:translation:')
        return convertKeys(res, toCamelCase)
    })
}

export const deleteProject = (id) => {
    return api.delete(`/projects/translation/${id}`).then((res) => {
        invalidateOptionCache('source-projects:translation:')
        return res
    })
}

export const getNextOrderNo = () => {
    return api.get('/projects/translation/next-order-no').then(res => res.orderNo)
}

export const updateProjectTextField = (id, field, value, expectedUpdatedAt) => (
    api.patch(`/projects/translation/${id}/text-field`, {
        field: toSnakeCase(field),
        value,
        expected_updated_at: expectedUpdatedAt,
    }).then(res => convertKeys(res, toCamelCase))
)

let languageVariantsPromise

export const getLanguageVariants = () => {
    if (!languageVariantsPromise) {
        languageVariantsPromise = api
            .get('/projects/translation/language-variants')
            .catch((error) => {
                languageVariantsPromise = null
                throw error
            })
    }
    return languageVariantsPromise
}
