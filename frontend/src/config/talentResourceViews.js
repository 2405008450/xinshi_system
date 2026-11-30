export const TALENT_RESOURCE_VIEWS = Object.freeze([
  {
    label: '人才概览',
    path: '/resource-management/talent-overview',
  },
  {
    label: '人才总库',
    path: '/resource-management/talents',
    children: [
      {
        label: '笔译资源',
        path: '/resource-management/translators',
      },
      {
        label: '口译资源',
        path: '/resource-management/interpreters',
      },
      {
        label: '标注资源',
        path: '/resource-management/annotators',
      },
      {
        label: '全职资源',
        path: '/resource-management/recruitment-talents',
      },
      {
        label: '团队资源',
        path: '/resource-management/teams',
      },
    ],
  },
  {
    label: '资源开拓',
    path: '/resource-management/resource-development',
    permissions: ['projects:read', 'talents:read', 'talents:write', 'translators:read', 'translators:write', 'resource_development:delegate'],
  },
  {
    label: '渠道管理',
    path: '/resource-management/resource-channels',
    permissions: ['talents:read', 'talents:write', 'translators:read', 'translators:write', 'resource_development:delegate'],
  },
  {
    label: '推荐拓展',
    path: '/resource-management/referral-development',
    permissions: ['talents:read', 'talents:write', 'translators:read', 'translators:write', 'resource_development:delegate'],
  },
  {label:'简历处理',path:'/resource-management/resume-processing',permissions:['talents:read','talents:write','translators:read','translators:write','recruitment_talents:read','recruitment_talents:write']},
  {
    label: '开拓须知',
    path: '/resource-management/development-notices',
  },
])
