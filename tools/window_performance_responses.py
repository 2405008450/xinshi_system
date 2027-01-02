"""从本地接口定义生成合法的空列表/零汇总，用于隔离性能验收，不读取业务数据库。"""
import json,re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
class ResponseFixtures:
 def __init__(self):
  path=ROOT/'tmp/window-performance-openapi.json'
  self.spec=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
  self.routes=[]
  for route,operations in self.spec.get('paths',{}).items():
   pattern=re.compile('^'+re.sub(r'\{[^}]+\}',r'[^/]+',route.rstrip('/'))+'/?$')
   self.routes.append((route,pattern,operations))
  # 静态 page/status 等路径必须优先于 {project_id}，否则会返回错误的 DTO。
  self.routes.sort(key=lambda row:(row[0].count('{'),-len(re.sub(r'\{[^}]+\}','',row[0]))))
 def value(self,schema,name='',depth=0):
  if depth>12:return None
  if '$ref' in schema:return self.value(self.spec['components']['schemas'].get(schema['$ref'].split('/')[-1],{}),name,depth+1)
  # 模拟已初始化、管理员可操作的环境，不能把未就绪/无权限页面算作正常打开。
  if schema.get('type')=='boolean' and not schema.get('enum') and (name in ['ready','enabled','available','is_active'] or name.startswith('can_')):return True
  if 'default' in schema and schema['default'] is not None:return schema['default']
  if schema.get('enum'):return schema['enum'][0]
  if schema.get('anyOf') or schema.get('oneOf'):
   options=schema.get('anyOf',schema.get('oneOf'))
   return self.value(next((item for item in options if item.get('type')!='null'),{}),name,depth+1)
  kind=schema.get('type')
  if kind=='array':return []
  if kind=='boolean':return False
  if kind in ('number','integer'):return schema.get('minimum',0)
  if kind=='object' or schema.get('properties'):return {key:self.value(value,key,depth+1) for key,value in schema.get('properties',{}).items()}
  if kind=='string':
   if schema.get('format')=='date':return '2026-12-01'
   if schema.get('format')=='date-time':return '2026-12-01T09:00:00+08:00'
   if schema.get('format')=='uuid':return '00000000-0000-4000-8000-000000000001'
   if name in ('month','year_month'):return '2026-12'
   return ''
  return {}
 def response(self,path,method='GET'):
  path=path.removeprefix('/api')
  for _,pattern,operations in self.routes:
   operation=operations.get(method.lower())
   if operation and pattern.match(path):
    responses=operation.get('responses',{})
    content=responses.get('200',responses.get('201',{})).get('content',{}).get('application/json',{})
    if 'schema' in content:return True,self.value(content['schema'])
  return False,None
