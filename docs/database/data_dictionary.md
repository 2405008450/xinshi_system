# 数据字典

## 客户合同

`customer_contract` 的主键为 UUID 类型的 `id`，`module` 为 translation、interpretation、annotation 或 recruitment。通用合同通过 `client_id` 关联母客户，每个客户每类项目唯一。项目合同仅填写对应的 `translation_id`、`interpretation_id`、`annotation_id` 或 `recruitment_id`，各自唯一且指向同类项目。五种归属互斥，删除归属记录时级联清理合同引用。子客户项目按当前母客户归档。

`path` 保存通用合同路径或笔译项目路径。其他三类项目继续读取项目原表的 `contract_path`。`files` 为按序保存的业务附件引用 JSON 数组，原件存入已有的附件存储。`revision` 为乐观锁版本，`updated_at` 为带时区的修改时间。通过 `tools/apply_customer_contract_migration.py` 幂等建表，不修改原有项目表。

## 二级子客户（2026-12-13）

`sub_client_hierarchy` 只保存二级子客户与一级子客户的一对一上级关系。每个一级子客户可以有多个二级子客户。两列均为 UUID，引用 `sub_client.id`。`sub_client_id` 是二级档案的主键，删除该档案时级联删除关联。`parent_sub_client_id` 必填且有索引，外键延迟至事务结束时检查，不能删除仍有下级的一级档案。检查约束禁止自身关联。服务端锁定上级，核对同属一个母客户并限制层级。

原 `sub_client.parent_client_id` 仍指向母客户。没有上级关联的历史档案均为一级，不按编号推断。项目沿用单个 `sub_client_id`，选择二级时关联该二级档案。迁移脚本 `tools/apply_sub_client_hierarchy_migration.py` 仅创建新表、索引和约束。

## 每位客户联系人的联系方式和说明（2026-11-07）

新增 `client_contact_person_detail`：`person_id UUID` 主键/FK `client_contact_person.id`（删除级联），`contact_method text not null`（联系方式，空字符串默认），`description text not null`（说明，空字符串默认）。迁移 `tools/apply_client_contact_details_migration.py` 只创建新表。主/子客户接口增加 `contact_people` 数组，每条包含 name、contact_method、description；原 contact_names、client_manager 保持兼容，manager_contact同步第一位联系人的联系方式。明细随客户同事务保存，按稳定联系人记录关联，排序、移除或项目端追加姓名不会将其他人的联系方式混用；旧数据未维护明细时，将原联系方式显示在第一位联系人下。批量读取明细，避免逐客户追加查询。新增、编辑表单统一使用“联系人 / 联系方式 / 说明”条目，子客户表格关键列及详情小窗同步展示。

## 客户地址（2026-11-07）

新表 `client_address`（client_id UUID主键/FK client.id 删除级联）和 `sub_client_address`（sub_client_id UUID主键/FK sub_client.id 删除级联），均包含 `detail text not null`（手工详细地址）、`content text not null`（完整地址）。接口字段为 detailed_address、full_address，随原客户表单同事务保存；缺少字段或null不清空历史地址，显式空字符串清空。迁移 tools/apply_client_address_migration.py 仅创建新表，不修改原客户表。地区目录存放 data/geography/catalog.json.gz，由 geography_catalog.py 提供分页、分词AND搜索；来源及许可证见该目录README。中国大陆补充至区县，其他国家末级地区不保证穷尽；支持手工录入。选择地区或修改详细地址会将地区路径和详细地址合并同步至完整地址，完整地址也可手工编辑。

## 客户对账单（2026-11-03）

- 笔译客户财务窗口新增“收费设置 / 对账单”页签；对账单支持当前项目（含所选订单的下级）或该客户整月全部笔译项目（包含子客户）。账单月份优先采用本订单已登记月份，其次沿用最近上级，最后沿用母订单编号月份；编号无月份时回退客户接单时间月份。来稿日期直接使用母订单客户接单时间，按UTC+8展示。
- 新表 `customer_statement_preference`：`client_id UUID` 主键/FK `client.id`（删除级联），`tax_included boolean not null`（默认false），`revision integer not null`，`updated_by UUID` FK `app_user.id`（删除置空），`updated_at timestamptz not null`（UTC+8）。客户财务信息中的“单价含税”即时保存；未勾选时对账单采用不含税口径，已明确登记的两种税口径金额不互相推算或覆盖。
- 新表 `customer_statement_settings`：`key varchar(30)` 主键（公司配置使用company），`bank_name varchar(255)`，`account_name varchar(255)`，`account_number varchar(100)`，`stamp_image text`（经图片解码校验、去元数据及尺寸限制后的PNG data URL；空值采用示例章），`revision integer not null`，`updated_by UUID` FK `app_user.id`（删除置空），`updated_at timestamptz not null`（UTC+8）。账户及印章由全部客户对账单共用。
- `finance_collection_account_materials`：`key varchar(30)` 主键兼外键，关联 `customer_statement_settings.key`，级联删除；`notes text` 保存账户备注；`attachments json` 保存文件名和 Base64 内容，最多 9 件，原始文件合计最多 8 MB。三家公司分别使用与主体设置相同的 key；旧默认主体继续使用 company，其他主体使用 shenzhen/shanghai/guangzhou 对应键，不搬移原记录。资料与收款账户同事务保存，共用账户版本及更新审计字段。仅正式线上系统的账户编辑人员可访问该资料，公司备注与附件不进入账单预览及导出。
- 设置和税口径修改使用版本校验防止覆盖；读取需要客户或项目查看权限，修改需要客户管理写权限。迁移入口 `tools/apply_customer_statements_migration.py` 只创建这两张表及必要约束，不修改既有表；服务自动迁移保持关闭。
- `/translation-statements/preview` 和 `/translation-statements/excel` 使用同一生成逻辑：表头为“广州信实翻译服务公司 / 对账单”，包含来稿日期、项目名称、翻译方向、工作量及计价方式、含税/不含税单价、小计和备注。固定收费不做数量乘单价；只对最下级收费项或固定收费订单计费，父级明确调价单独列出差额，避免重复累计母子订单。
- 金额以Decimal逐条四舍五入到分，按币种合计；缺少单价、工作量或所选税口径时标为待补，合计注明仅含已登记金额。导出Excel携带预览内容SHA256，数据或账户印章变化时拒绝下载并要求重新生成。Excel和打印版均将透明印章作为合计左侧的浮动图层叠盖表格线；账户名、账号保持文本，避免丢失前导零及公式注入。

## 四类项目客户财务入口（2026-11-03）

- 项目客户财务窗口统一提供笔译财务、口译财务、标注财务、招聘财务页签，默认打开当前项目类型。其他页签仅按当前客户编号查询对应类型项目，不将不同类型财务写入当前项目。项目管理板块均提供“财务管理（客户）”子板块。
- 标注和招聘接口 `/project-customer-finance/{module}` 复用项目报价及税口径附表；标注保存保持报价ID和语言范围，沿用下级继承与独立修改规则；招聘仅修改税口径金额及货币。按币种分别汇总不含税、含税总价，未填金额不视为零。项目详情版本SHA256控制并发覆盖。
- 新表 `project_customer_finance_history`：`id UUID` 主键，`module varchar(20)`（标注/招聘），`project_id UUID`（多类型项目编号），`order_no varchar(50)`，`actor_id UUID`（FK `app_user.id`，删除置空），`actor_name varchar(255)` 姓名快照，`before JSON`、`after JSON` 财务快照，`created_at timestamptz`（UTC+8）。模块及项目ID索引；仅金额发生变更时与项目同事务写入。项目ID不设置单表外键，以保留不同类型及已删除项目的历史快照。
- 可重复执行脚本 `tools/apply_project_customer_finance_migration.py` 只创建上述新表及索引、约束，不修改既有表；启动自动迁移保持关闭。

## 四类项目的税口径价格附表

显式迁移 tools/apply_project_tax_prices_migration.py 只新增下列四张表，不修改旧表、不回填历史金额。各附表 id 是主键与业务行外键，随业务行级联删除。税口径与原业务记录同事务提交，由原模块的版本校验和权限规则控制。

| 新表 | id 关联对象 |
| --- | --- |
| annotation_project_price_item_tax | annotation_project_price_item.id |
| recruitment_project_tax | recruitment_project.id |
| customer_annotation_rate_tax | customer_annotation_rate.id |
| customer_translation_rate_tax | customer_translation_rate.id |

四表共用字段：unit_price_excl_tax（不含税单价）、unit_price_incl_tax（含税单价），均 numeric(18,6)；total_excl_tax（不含税总价）、total_incl_tax（含税总价），均 numeric(18,2)。全部可空，NULL 表示未明确填写，不表示零税率。客户参考价只使用单价两项；项目总价不写入参考价，也不随参考价同步或子项目复制而复制。

笔译项目收费继续使用既有收费表内的四项税口径字段；口译财务在既有 payload JSON 的每条 rates/overtime/adjusted_totals 内保存 tax_prices。同币种按口径分别汇总，含税/不含税不能混算。不预设税率，也不从一侧推算另一侧。未说明口径的原金额继续保留，显示“税口径未确认”。同步预览与版本比较包含含税/不含税单价，单独调整过的项目价格保留。

笔译项目计价方式从当前订单已填写的客户/我司字数统计生成，零值视为已填写；唯一项自动采用，多项必须选择。预统计沿用“不用以计算费用”的约定，不进入计价选项；客户参考价没有具体项目数量时继续保留口径配置。

### 笔译客户财务计价模式与表单入口

计价模式默认 metric（按数量），固定收费为 fixed。fixed 使用既有收费表 total_excl_tax / total_incl_tax 直接保存两种一口价，单价、统计口径与计价单位为空；不乘数量、不由子订单金额求和，也不被客户参考单价自动下发覆盖。模式切换保留在原财务审计链路。

母订单、子订单及独立子订单管理表单均在字数统计下提供“客户财务”入口，复用客户财务窗口，移除表单里的客户收费明细。表单内财务修改先保留在本地表单，随项目或子订单主表单同事务提交；取消主表单不另建项目或提前落库。按数量时新增 API 字段 language_pair 与 quantity_basis，写入既有 translation_charge_direction、translation_charge_quantity_basis 表，恢复后仍使用同一语种方向与统计来源；未新增旧表列。

## 客户标注单价（customer_annotation_rate）

客户管理 → 财务信息 → 标注中维护的多条客户单价；标注类型复用标注项目类型，货币与单位复用现有结算目录。只保存客户报价，不自动修改项目报价。显式运行 tools/apply_customer_annotation_rates_migration.py 初始化，不在服务启动时迁移。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| client_id | uuid | 关联 client.id，删除客户时级联删除，带索引 |
| project_type | varchar(50) | 标注类型，对应标注项目类型枚举 |
| amount | numeric(18,6) | 大于零的单价金额，最多六位小数 |
| currency | varchar(3) | CNY/USD/HKD/EUR/GBP，新增默认 CNY 人民币 |
| unit | varchar(30) | 复用结算单位键，如 item 条、minute 分钟、hour 小时 |
| revision | integer | 从 1 递增的并发版本，编辑及删除校验 |
| updated_by | uuid | 最后修改人，关联 app_user.id |
| updated_at | timestamptz | 最后修改时间，接口返回 +08:00 |

同一客户、标注类型、货币与单位组合唯一，允许同一类型配置不同单位的单价。

支持在客户资料查看关联标注项目的报价差异并逐条引入。读取、引入均校验客户及项目查看权限，引入另需客户管理权限与显式确认。引入前核对来源项目、报价及客户单价版本；类型缺失、单位或货币无法对应时提示补全。支持元/条等历史单位映射，保留项目原报价；不自动向标注项目下发客户单价。

口译客户参考价不录入数量，保存时固定数量为 1，项目实际数量及历史记录保持原语义；方向下拉复用系统语言对，保留项目财务表单自身的方向限制。

## 客户合作信息（client_cooperation）

客户管理“合作信息”选项卡的大文本内容，随客户新增/编辑同事务保存，复用客户 updated_at 乐观锁，与基本信息备注独立。通过显式迁移 tools/apply_client_cooperation_migration.py 创建，不在服务启动时迁移。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| client_id | uuid | 主键、外键关联 client.id，删除客户时级联删除 |
| content | text | 合作信息正文，非空，默认空文本 |


## 标注会话创建登记（annotation_chat_conversation）

显式创建入口登记独立状态；历史默认参与人不能代替创建记录。已有聊天消息的项目视为已创建，但不补造历史创建时间。历史仅有成员、没有消息及创建登记的项目显示未创建，成员与关注数据保留。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| project_id | uuid | 主键，关联标注订单，一个订单仅一个会话 |
| created_by | uuid | 显式创建人，关联 app_user |
| created_at | timestamptz | 实际登记时间，UTC+8，不回填历史 |

## 标注员情况记录（annotation_annotator_progress）

聊天“添加进度 → 标注员情况”与标注项目管理进度窗口共用本表，按准确的主／子订单 ID 隔离。独立于客户进度和项目状态，不回填历史记录；由显式迁移脚本初始化，不在服务启动时建表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 记录主键 |
| project_id | uuid | 标注订单 ID，关联 annotation_project |
| change_note | text | 标注员情况正文，1～10000 字，支持统一截图引用 |
| effective_on | timestamptz | 业务节点时间，UTC+8 |
| changed_at / changed_by | timestamptz / uuid | 首次登记时间／人员 |
| updated_at / updated_by | timestamptz / uuid | 版本时间／更新人员 |

> 目标结构快照：2026-08-27 中国标准时间；来源：ORM 与账号资产库迁移 DDL。部署后可再次运行 `tools/generate_database_docs.py` 以实际 PostgreSQL 为准复核。

## 阅读说明

### 2026-10-21 会话参与人访问边界

- `annotation_chat_member`、`chat_project_member_pref`、`chat_discussion_member` 中的记录分别表示标注、笔译、资源讨论的参与资格；模块查看权限、创建人身份、历史发言、关注和置顶不能在读取时新增参与人。单聊仍限定双方账号。
- `annotation_chat_default_participant`：所有账号共用的标注会话默认参与人名单，只在显式发起新会话时复制，并自动加入发起人；不修改已有会话参与人。
- 标注和笔译消息显式 @非参与人时，在同一发送事务中加入该人员；发送失败时一并回滚。新成员阅读基线设在本条消息之前，保留该条提及的未读提醒。
- 移出参与人或主动退出群组会删除对应成员记录并立即收回访问权，保留历史消息和附件；只有现有成员能够重新邀请，单纯退出会话窗口不改变成员资格。

| 字段 | 类型 | 约束 / 语义 |
| --- | --- | --- |
| user_id | uuid | PK，FK → app_user.id，删除账号时级联删除默认配置 |
| updated_by | uuid | NOT NULL，FK → app_user.id，最后配置人 |
| updated_at | timestamptz | NOT NULL，明确携带 UTC+8 的业务时间 |

显式迁移入口：`tools/apply_chat_participants_migration.py`。迁移不修改消息、附件、原有参与记录及默认参与人配置；可重复执行。首次迁移将原笔译项目负责人/历史参与人，以及原公共资源讨论的有权有效账号固化为参与记录。此后新账号不自动获得既有会话访问权。执行业务库迁移仍需单独授权。

- `PK`：主键；`FK`：外键；`UQ`：唯一约束；`组合 UQ`：字段参与组合唯一约束。
- 所有 `timestamp` 均为 PostgreSQL `timestamp without time zone`；应用连接会话时区固定为 `Asia/Hong_Kong`。
- JSONB 字段保存结构化快照或可扩展数据，具体 JSON 形状由应用层 schema/服务代码约束。
- 表级 CHECK、组合唯一约束和索引列在每张表字段清单后单独列出。

## 身份与权限

### `app_user`

系统登录用户、人员基础信息及固定任务配置。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `username` | `varchar(100)` | UQ；非空 | — | 登录用户名 |
| `password_hash` | `varchar(255)` | 非空 | — | 密码哈希；不是明文密码 |
| `full_name` | `varchar(255)` | 可空 | — | 用户姓名 |
| `email` | `varchar(255)` | 可空 | — | 电子邮箱 |
| `is_active` | `boolean` | 可空 | `true` | 账号是否启用 |
| `department` | `varchar(50)` | 可空 | — | 所属部门 |
| `fixed_tasks` | `jsonb` | 可空 | `'[]'` | 用户固定任务配置 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `role`

角色定义。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `role_name` | `varchar(50)` | UQ；非空 | — | 角色名称 |
| `description` | `text` | 可空 | — | 描述 |

### `user_role`

用户与角色的多对多关联。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `user_id` | `uuid` | FK → app_user.id；组合 UQ；非空 | — | 关联用户 |
| `role_id` | `uuid` | FK → role.id；组合 UQ；非空 | — | 关联角色 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

表级规则：组合唯一：`user_id`, `role_id`。

### `role_permission`

角色拥有的细粒度权限。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `role_id` | `uuid` | FK → role.id；组合 UQ；非空 | — | 关联角色 |
| `permission_code` | `varchar(100)` | 组合 UQ；非空 | — | 权限编码 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

表级规则：组合唯一：`role_id`, `permission_code`。

## 客户与咨询

### `client`

母客户/主客户档案。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `client_code` | `varchar(50)` | UQ；非空 | — | 客户编码 |
| `client_name` | `varchar(255)` | 非空 | — | 客户全称 |
| `client_short_name` | `varchar(100)` | 非空 | — | 客户简称 |
| `english_name` | `varchar(255)` | 可空 | — | 英文全称 |
| `english_short_name` | `varchar(100)` | 可空 | — | 英文简称 |
| `client_manager` | `varchar(100)` | 可空 | — | 客户方负责人 |
| `manager_contact` | `varchar(100)` | 可空 | — | 负责人联系方式 |
| `field_level1` | `varchar(100)` | 可空 | — | 一级业务领域 |
| `field_level2` | `varchar(100)` | 可空 | — | 二级业务领域 |
| `country` | `varchar(50)` | 可空 | — | 国家 |
| `province` | `varchar(50)` | 可空 | — | 省/州 |
| `city` | `varchar(50)` | 可空 | — | 城市 |
| `district` | `varchar(50)` | 可空 | — | 区县 |
| `client_status` | `varchar(20)` | 可空 | `'pending'` | 客户状态 |
| `cooperation_start_date` | `timestamp` | 可空 | — | 合作开始时间 |
| `remarks` | `text` | 可空 | — | 备注 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `sub_client`

母客户下属的子客户档案。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `parent_client_id` | `uuid` | FK → client.id；非空 | — | 所属母客户 |
| `sub_client_code` | `varchar(60)` | UQ；非空 | — | 子客户编码 |
| `client_name` | `varchar(255)` | 非空 | — | 客户全称 |
| `client_short_name` | `varchar(100)` | 非空 | — | 客户简称 |
| `english_name` | `varchar(255)` | 可空 | — | 英文全称 |
| `english_short_name` | `varchar(100)` | 可空 | — | 英文简称 |
| `client_manager` | `varchar(100)` | 可空 | — | 客户方负责人 |
| `manager_contact` | `varchar(100)` | 可空 | — | 负责人联系方式 |
| `field_level1` | `varchar(100)` | 可空 | — | 一级业务领域 |
| `field_level2` | `varchar(100)` | 可空 | — | 二级业务领域 |
| `country` | `varchar(50)` | 可空 | — | 国家 |
| `province` | `varchar(50)` | 可空 | — | 省/州 |
| `city` | `varchar(50)` | 可空 | — | 城市 |
| `district` | `varchar(50)` | 可空 | — | 区县 |
| `client_status` | `varchar(20)` | 可空 | `'pending'` | 客户状态 |
| `cooperation_start_date` | `timestamp` | 可空 | — | 合作开始时间 |
| `remarks` | `text` | 可空 | — | 备注 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `client_contact`

客户拜访与跟进记录。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `client_id` | `uuid` | FK → client.id；可空 | — | 关联客户 |
| `client_code` | `varchar(50)` | 可空 | — | 客户编码 |
| `client_name` | `varchar(255)` | 可空 | — | 客户全称 |
| `client_short_name` | `varchar(100)` | 可空 | — | 客户简称 |
| `client_manager` | `varchar(100)` | 可空 | — | 客户方负责人 |
| `manager_contact` | `varchar(100)` | 可空 | — | 负责人联系方式 |
| `visit_count` | `integer` | 可空 | `0` | 拜访次数 |
| `visit_date` | `date` | 可空 | — | 拜访日期 |
| `visit_type` | `varchar(50)` | 可空 | — | 拜访方式 |
| `client_attitude` | `varchar(50)` | 可空 | — | 客户态度 |
| `description` | `text` | 可空 | — | 本次拜访/沟通说明 |
| `follow_up_count` | `integer` | 可空 | `0` | 跟进次数 |
| `follow_up_date` | `date` | 可空 | — | 跟进日期 |
| `follow_up_status` | `text` | 可空 | — | 跟进状态 |
| `remarks` | `text` | 可空 | — | 备注 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `consultation`

售前咨询、来源及跟进过程。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `consultation_code` | `varchar(50)` | UQ；非空 | — | 咨询编号 |
| `client_id` | `uuid` | FK → client.id；可空 | — | 关联客户 |
| `sub_client_id` | `uuid` | FK → sub_client.id；可空 | — | 关联的 sub_client ID |
| `contact_name` | `varchar(255)` | 可空 | — | contact name |
| `customer_order_no` | `varchar(150)` | 可空 | — | customer order no |
| `project_name` | `varchar(500)` | 可空 | — | 项目名称 |
| `project_intake` | `jsonb` | 非空 | `'{}'` | project intake |
| `project_intake_version` | `integer` | 非空 | `1` | project intake version |
| `consultation_time` | `timestamp` | 可空 | — | 咨询时间 |
| `consultation_method` | `varchar(50)` | 可空 | — | 咨询方式 |
| `client_source` | `varchar(100)` | 可空 | — | 客户来源 |
| `source_keyword` | `varchar(255)` | 可空 | — | 来源关键词 |
| `consultation_description` | `text` | 可空 | — | 咨询内容描述 |
| `remarks` | `text` | 可空 | — | 备注 |
| `customer_service_id` | `uuid` | FK → app_user.id；可空 | — | 客服用户 |
| `sales_person_id` | `uuid` | FK → app_user.id；可空 | — | 销售用户 |
| `status` | `varchar(20)` | 可空 | `'pending'` | 咨询处理状态 |
| `consultation_type` | `varchar(50)` | 可空 | — | 咨询类型 |
| `handling_method` | `varchar(100)` | 可空 | — | 处理方式 |
| `editor_id` | `uuid` | FK → app_user.id；可空 | — | 编辑用户 |
| `follow_up_count` | `integer` | 可空 | `0` | 跟进次数 |
| `follow_up_time` | `timestamp` | 可空 | — | 最近/计划跟进时间 |
| `follow_up_status` | `varchar(20)` | 可空 | — | 跟进状态 |
| `follow_up_remarks` | `text` | 可空 | — | 跟进备注 |
| `follow_up_person_id` | `uuid` | FK → app_user.id；可空 | — | 跟进用户 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

## 译员资源

### `translator`

译员资源、能力、联系方式及可用性档案。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `resource_person_id` | `uuid` | FK → resource_person.id；UQ；可空 | — | 关联的 resource_person ID |
| `translator_code` | `varchar(50)` | UQ；可空 | — | 译员编码 |
| `translator_name` | `varchar(255)` | 非空 | — | 译员姓名 |
| `cooperation_type` | `varchar(50)` | 可空 | — | 合作类型 |
| `contact_info` | `varchar(255)` | 可空 | — | 综合联系方式 |
| `translation_type` | `varchar(255)` | 可空 | — | 翻译类型/擅长类型 |
| `interpretation_level` | `varchar(20)` | 可空 | — | interpretation level |
| `quality_score` | `varchar(10)` | 可空 | — | 质量评分 |
| `direction` | `varchar(20)` | 可空 | — | 主要翻译方向 |
| `default_priority` | `integer` | 可空 | `0` | 默认资源优先级 |
| `schedule_remarks` | `text` | 可空 | — | 排班备注 |
| `languages` | `varchar(255)` | 可空 | — | 可承接语种 |
| `gender` | `varchar(10)` | 可空 | — | 性别 |
| `height` | `varchar(20)` | 可空 | — | 身高信息 |
| `appearance` | `varchar(100)` | 可空 | — | 形象描述 |
| `nationality` | `varchar(50)` | 可空 | — | 国籍 |
| `ethnicity` | `varchar(50)` | 可空 | — | 民族 |
| `phone` | `varchar(50)` | 可空 | — | 主要电话 |
| `phone2` | `varchar(50)` | 可空 | — | 备用电话 |
| `email1` | `varchar(100)` | 可空 | — | 主要邮箱 |
| `email2` | `varchar(100)` | 可空 | — | 备用邮箱 |
| `resume_path` | `varchar(500)` | 可空 | — | 简历文件路径 |
| `other_contact` | `varchar(255)` | 可空 | — | 其他联系方式 |
| `overdue_count` | `integer` | 可空 | `0` | 历史逾期次数 |
| `overall_rating` | `text` | 可空 | — | 综合评价 |
| `first_contact_date` | `timestamp` | 可空 | — | 首次沟通时间 |
| `remarks` | `text` | 可空 | — | 备注 |
| `status` | `varchar(20)` | 可空 | `'standby'` | 译员资源状态 |
| `available_time_slot` | `varchar(100)` | 可空 | — | 可用时间段 |
| `daily_accept_count` | `integer` | 可空 | — | 每日可接单数量 |
| `hourly_speed` | `integer` | 可空 | — | 每小时处理速度 |
| `daily_word_capacity` | `integer` | 可空 | — | 每日字数产能 |
| `can_cloud_edit` | `boolean` | 可空 | — | 是否可云端编辑 |
| `can_revision` | `boolean` | 可空 | — | 是否可修订 |
| `domain_skills` | `jsonb` | 可空 | `'[]'` | 领域技能列表 |
| `availability_updated_at` | `timestamp` | 可空 | — | 可用性最后更新时间 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `translator_schedule`

译员按日的可用时段和剩余产能。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `translator_id` | `uuid` | FK → translator.id；组合 UQ；非空 | — | 关联译员 |
| `schedule_date` | `date` | 组合 UQ；非空 | — | 排班日期 |
| `availability_status` | `varchar(30)` | 非空 | `'available'` | availability status |
| `available_time_slot` | `varchar(100)` | 可空 | — | 可用时间段 |
| `remaining_capacity` | `integer` | 可空 | — | 当日剩余产能 |
| `source_type` | `varchar(30)` | 可空 | `'manual'` | 数据来源类型 |
| `source_ref` | `varchar(100)` | 可空 | — | 来源对象标识 |
| `last_confirmed_at` | `timestamp` | 可空 | — | 最近确认时间 |
| `remarks` | `text` | 可空 | — | 备注 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`translator_id`, `schedule_date`。

## 项目与文件

### `translation_project`

翻译主订单及各生产阶段进度。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `order_no` | `varchar(50)` | UQ；非空 | — | 主订单号 |
| `project_name` | `varchar(255)` | 非空 | — | 项目名称 |
| `source_file_name` | `varchar(255)` | 可空 | — | 母订单对应的真实文件名称 |
| `task_type` | `varchar(50)` | 可空 | — | 任务类型 |
| `consultation_id` | `uuid` | FK → consultation.id；UQ；可空 | — | 关联的 consultation ID |
| `file_type_secondary` | `varchar(100)` | 可空 | — | 二级文件类型 |
| `project_contract_type` | `varchar(100)` | 可空 | — | project contract type |
| `project_contract_status` | `varchar(100)` | 可空 | — | project contract status |
| `quotation_required` | `boolean` | 非空 | `false` | quotation required |
| `quotation_status` | `varchar(100)` | 可空 | — | quotation status |
| `quotation_path` | `text` | 可空 | — | quotation path |
| `customer_requirement_professional` | `text` | 可空 | — | customer requirement professional |
| `customer_requirement_special` | `text` | 可空 | — | customer requirement special |
| `client_id` | `uuid` | FK → client.id；可空 | — | 关联客户 |
| `sub_client_id` | `uuid` | FK → sub_client.id；可空 | — | 关联的 sub_client ID |
| `customer_order_no` | `varchar(100)` | 可空 | — | customer order no |
| `email_subject_preview` | `text` | 可空 | — | email subject preview |
| `service_content` | `varchar(255)` | 可空 | — | service content |
| `customer_reception_time` | `timestamp` | 可空 | — | 客户稿件接收时间 |
| `customer_deadline_time` | `timestamp` | 可空 | — | 客户要求截止时间 |
| `sent_to_client_time` | `timestamp` | 可空 | — | 发送客户时间 |
| `client_feedback` | `text` | 可空 | — | 客户反馈 |
| `language_pair` | `varchar(500)` | 可空 | — | 语言对 |
| `priority` | `varchar(50)` | 可空 | — | 优先级 |
| `project_status` | `varchar(50)` | 可空 | — | 项目状态 |
| `project_manager_id` | `uuid` | FK → app_user.id；可空 | — | 关联的 project_manager ID |
| `pm_confirmed_by` | `uuid` | FK → app_user.id；可空 | — | 项目经理确认人 |
| `major_project_manager_confirmation` | `varchar(255)` | 可空 | — | 大项目经理确认信息 |
| `translator_id` | `uuid` | FK → translator.id；可空 | — | 关联译员 |
| `translator_assignment_time` | `timestamp` | 可空 | — | 译员分配时间 |
| `translator_delivery_progress` | `varchar(20)` | 可空 | — | 译员交付进度 |
| `pre_review_qc_progress` | `varchar(20)` | 可空 | — | 审校前质检进度 |
| `review1_progress` | `varchar(20)` | 可空 | — | 一审进度 |
| `review2_progress` | `varchar(20)` | 可空 | — | 二审进度 |
| `post_review_qc_progress` | `varchar(20)` | 可空 | — | 审校后质检进度 |
| `layout_progress` | `varchar(20)` | 可空 | — | 排版进度 |
| `consolidation_progress` | `varchar(20)` | 可空 | — | 整合进度 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |
| `annotation_project_id` | `uuid` | 可空 | — | 关联的 annotation_project ID |
| `annotation_migrated_at` | `timestamp` | 可空 | — | 业务时间 |
| `network_file_path` | `varchar(500)` | 可空 | — | 网络共享文件路径 |
| `reference_file_path_one` | `varchar(500)` | 可空 | — | reference file path one |

### `translation_sub_order`

主订单拆分后的子订单。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `parent_project_id` | `uuid` | FK → translation_project.id；非空 | — | 所属翻译主订单 |
| `sub_order_no` | `varchar(60)` | UQ；非空 | — | 子订单号 |
| `sub_project_name` | `varchar(255)` | 可空 | — | 子订单文件名称（兼容保留的历史字段名） |
| `file_type_secondary` | `varchar(100)` | 可空 | — | 二级文件类型 |
| `language_pair` | `varchar(500)` | 可空 | — | 语言对 |
| `priority` | `varchar(50)` | 可空 | — | 优先级 |
| `customer_deadline_time` | `timestamp` | 可空 | — | 客户要求截止时间 |
| `sent_to_client_time` | `timestamp` | 可空 | — | 发送客户时间 |
| `client_feedback` | `text` | 可空 | — | 客户反馈 |
| `translator_id` | `uuid` | FK → translator.id；可空 | — | 关联译员 |
| `translator_assignment_time` | `timestamp` | 可空 | — | 译员分配时间 |
| `status` | `varchar(50)` | 可空 | `'pending'` | 子订单状态 |
| `translator_delivery_progress` | `varchar(20)` | 可空 | — | 译员交付进度 |
| `pre_review_qc_progress` | `varchar(20)` | 可空 | — | 审校前质检进度 |
| `review_progress` | `varchar(20)` | 可空 | — | 综合审校进度 |
| `review1_progress` | `varchar(20)` | 可空 | — | 一审进度 |
| `review2_progress` | `varchar(20)` | 可空 | — | 二审进度 |
| `post_review_qc_progress` | `varchar(20)` | 可空 | — | 审校后质检进度 |
| `layout_progress` | `varchar(20)` | 可空 | — | 排版进度 |
| `consolidation_progress` | `varchar(20)` | 可空 | — | 整合进度 |
| `network_file_path` | `varchar(500)` | 可空 | — | 网络共享文件路径 |
| `remarks` | `text` | 可空 | — | 备注 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `project_file`

项目文件及各生产环节路径。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `translation_project_id` | `uuid` | FK → translation_project.id；非空 | — | 关联翻译主订单 |
| `file_name` | `varchar(255)` | 非空 | — | 文件名 |
| `storage_path` | `text` | 非空 | — | 实际存储路径 |
| `dispatch_path` | `text` | 可空 | — | 派稿环节路径 |
| `translation_path` | `text` | 可空 | — | 翻译环节路径 |
| `translator_return_path` | `text` | 可空 | — | translator return path |
| `client_delivery_path` | `text` | 可空 | — | 客户交付路径 |
| `project_feedback_path` | `text` | 可空 | — | project feedback path |
| `feedback_delivery_path` | `text` | 可空 | — | feedback delivery path |
| `translation_domain_level1` | `varchar(255)` | 可空 | — | translation domain level1 |
| `translation_domain_level2` | `varchar(255)` | 可空 | — | translation domain level2 |
| `file_type` | `varchar(255)` | 可空 | — | 文件业务类型 |
| `file_type_secondary` | `varchar(255)` | 可空 | — | 二级文件类型 |
| `file_format` | `varchar(100)` | 可空 | — | file format |
| `file_attribute_level1` | `varchar(255)` | 可空 | — | file attribute level1 |
| `file_attribute_level2` | `varchar(255)` | 可空 | — | file attribute level2 |
| `file_attribute_level3` | `varchar(255)` | 可空 | — | file attribute level3 |
| `file_difficulty` | `varchar(100)` | 可空 | — | file difficulty |
| `file_ext` | `varchar(20)` | 可空 | — | 扩展名 |
| `file_size` | `bigint` | 可空 | — | 文件大小（字节） |
| `storage_type` | `varchar(50)` | 可空 | — | 存储介质/类型 |
| `uploaded_by` | `uuid` | FK → app_user.id；可空 | — | 上传用户 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

## 工作流与交接

### `workflow_instance`

主订单或子订单当前工作流状态。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `translation_project_id` | `uuid` | FK → translation_project.id；可空 | — | 关联翻译主订单 |
| `sub_order_id` | `uuid` | FK → translation_sub_order.id；可空 | — | 关联翻译子订单 |
| `difficulty` | `varchar(20)` | 可空 | — | 项目难度 |
| `file_editable` | `boolean` | 可空 | — | 文件是否可编辑 |
| `current_stage_key` | `varchar(50)` | 非空 | `'reception'` | 当前工作流阶段键 |
| `current_assignee_id` | `uuid` | FK → app_user.id；可空 | — | 当前处理人 |
| `group_assign_role` | `varchar(50)` | 可空 | — | 组内分配所需角色 |
| `project_status` | `varchar(30)` | 可空 | `'pending'` | 项目状态 |
| `stage_notes` | `jsonb` | 可空 | `'{}'` | 各阶段备注映射 |
| `stage_data` | `jsonb` | 可空 | `'{}'` | 各阶段扩展数据 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `workflow_log`

工作流阶段流转审计日志。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `workflow_instance_id` | `uuid` | FK → workflow_instance.id；非空 | — | 关联工作流实例 |
| `operator_id` | `uuid` | FK → app_user.id；可空 | — | 操作用户 |
| `from_stage` | `varchar(50)` | 可空 | — | 流转前阶段 |
| `to_stage` | `varchar(50)` | 可空 | — | 流转后阶段 |
| `direction` | `varchar(20)` | 可空 | — | 工作流流转方向 |
| `description` | `text` | 可空 | — | 流转动作描述 |
| `note` | `text` | 可空 | — | 流转备注 |
| `next_assignee_id` | `uuid` | FK → app_user.id；可空 | — | 下一处理人 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

### `workflow_handover_request`

请假/离职等场景的工作交接申请。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `requester_id` | `uuid` | FK → app_user.id；可空 | — | 交接发起人 |
| `target_user_id` | `uuid` | FK → app_user.id；非空 | — | 交接目标用户 |
| `handover_type` | `varchar(30)` | 非空 | — | 交接类型 |
| `reason_detail` | `varchar(500)` | 可空 | — | 交接原因 |
| `content` | `text` | 非空 | `''` | 正文内容 |
| `content_json` | `jsonb` | 可空 | — | 结构化富文本内容 |
| `status` | `varchar(20)` | 非空 | `'pending'` | 交接审批状态 |
| `decision_note` | `varchar(500)` | 可空 | — | 审批说明 |
| `decided_by` | `uuid` | FK → app_user.id；可空 | — | 审批人 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `decided_at` | `timestamp` | 可空 | — | 审批时间 |

表级规则：索引 `ix_wf_handover_target_status`：`target_user_id`, `status`。

### `workflow_handover_item`

交接申请所包含的工作流实例。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `request_id` | `uuid` | FK → workflow_handover_request.id；组合 UQ；组合 UQ；非空 | — | 关联交接申请 |
| `workflow_instance_id` | `uuid` | FK → workflow_instance.id；组合 UQ；可空 | — | 关联工作流实例 |
| `project_responsibility_id` | `uuid` | FK → project_workbench_responsibility.id；组合 UQ；可空 | — | 关联的 project_responsibility ID |
| `expected_assignee_id` | `uuid` | FK → app_user.id；可空 | — | 交接时预期处理人 |

表级规则：组合唯一：`request_id`, `workflow_instance_id`；组合唯一：`request_id`, `project_responsibility_id`；CHECK：`workflow_instance_id IS NOT NULL AND project_responsibility_id IS NULL OR workflow_instance_id IS NULL AND project_responsibility_id IS NOT NULL`。

### `workflow_handover_attachment`

交接申请与聊天附件的关联。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `request_id` | `uuid` | FK → workflow_handover_request.id；组合 UQ；非空 | — | 关联交接申请 |
| `attachment_id` | `uuid` | FK → chat_project_attachment.id；组合 UQ；非空 | — | 关联聊天附件 |

表级规则：组合唯一：`request_id`, `attachment_id`。

## 协作与通知

### `chat_project_enabled`

项目群聊启用状态。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → translation_project.id；UQ；非空 | — | 关联翻译主订单 |
| `enabled` | `boolean` | 非空 | `false` | 项目群聊是否启用 |
| `enabled_by` | `uuid` | FK → app_user.id；可空 | — | 启用/停用操作人 |
| `enabled_at` | `timestamp` | 可空 | — | 启用时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `chat_project_message`

项目群聊消息。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → translation_project.id；可空 | — | 关联翻译主订单 |
| `annotation_project_id` | `uuid` | FK → annotation_project.id；可空 | — | 关联标注项目 |
| `sender_user_id` | `uuid` | FK → app_user.id；可空 | — | 消息发送用户 |
| `sender_name` | `varchar(255)` | 非空 | — | 发送人姓名快照 |
| `content` | `text` | 非空 | — | 正文内容 |
| `message_type` | `varchar(30)` | 非空 | `'user'` | 消息类型 |
| `content_json` | `jsonb` | 可空 | — | 结构化富文本内容 |
| `metadata` | `jsonb` | 可空 | `'{}'` | 消息扩展元数据 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

表级规则：`project_id` 与 `annotation_project_id` 必须且只能填写一个；索引 `ix_chat_project_message_project_created_at`：`project_id`, `created_at`；索引 `ix_chat_project_message_annotation_created_at`：`annotation_project_id`, `created_at`；索引 `ix_chat_project_message_sender_user_id`：`sender_user_id`。

### `chat_project_mention`

群聊消息中的用户提及。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `message_id` | `uuid` | FK → chat_project_message.id；组合 UQ；非空 | — | 关联聊天消息 |
| `mentioned_user_id` | `uuid` | FK → app_user.id；组合 UQ；非空 | — | 被提及用户 |
| `mentioned_user_name` | `varchar(255)` | 非空 | — | 被提及用户名快照 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

表级规则：组合唯一：`message_id`, `mentioned_user_id`；索引 `ix_chat_project_mention_user_id`：`mentioned_user_id`。

### `chat_project_attachment`

项目群聊上传的附件实体。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `uploaded_by` | `uuid` | FK → app_user.id；可空 | — | 上传用户 |
| `original_name` | `varchar(255)` | 非空 | — | 上传时原始文件名 |
| `storage_name` | `varchar(255)` | UQ；非空 | — | 存储系统中的唯一文件名 |
| `content_type` | `varchar(100)` | 非空 | — | MIME 类型 |
| `file_size` | `bigint` | 非空 | — | 文件大小（字节） |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

表级规则：索引 `ix_chat_project_attachment_created_at`：`created_at`。

### `chat_project_message_attachment`

群聊消息与附件的多对多关联。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `message_id` | `uuid` | FK → chat_project_message.id；组合 UQ；非空 | — | 关联聊天消息 |
| `attachment_id` | `uuid` | FK → chat_project_attachment.id；组合 UQ；非空 | — | 关联聊天附件 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

表级规则：组合唯一：`message_id`, `attachment_id`；索引 `ix_chat_message_attachment_attachment_id`：`attachment_id`。

### `app_notification`

站内通知及已读状态。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `recipient_user_id` | `uuid` | FK → app_user.id；非空 | — | 通知接收用户 |
| `title` | `varchar(255)` | 非空 | — | 标题 |
| `content` | `text` | 非空 | — | 正文内容 |
| `notification_type` | `varchar(50)` | 非空 | `'workflow'` | 通知类型 |
| `is_read` | `boolean` | 非空 | `false` | 是否已读 |
| `read_at` | `timestamp` | 可空 | — | 阅读时间 |
| `related_project_id` | `uuid` | FK → translation_project.id；可空 | — | 通知关联的翻译主订单 |
| `related_project_type` | `varchar(30)` | 可空 | — | related project type |
| `related_entity_id` | `uuid` | 可空 | — | 关联的 related_entity ID |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |

## 财务

### `finance_record`

项目维度的报价、结算和开票信息。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → translation_project.id；UQ；非空 | — | 关联翻译主订单 |
| `sales_person_id` | `uuid` | FK → app_user.id；可空 | — | 销售用户 |
| `follow_up_person_id` | `uuid` | FK → app_user.id；可空 | — | 跟进用户 |
| `settlement_method` | `varchar(50)` | 可空 | — | 结算方式 |
| `unit_price_excl_tax` | `numeric(14, 2)` | 可空 | — | 未税单价 |
| `unit_price_incl_tax` | `numeric(14, 2)` | 可空 | — | 含税单价 |
| `total_excl_tax` | `numeric(14, 2)` | 可空 | — | 未税总额 |
| `total_incl_tax` | `numeric(14, 2)` | 可空 | — | 含税总额 |
| `invoice_status` | `varchar(20)` | 非空 | `'unissued'` | 开票状态 |
| `remarks` | `text` | 可空 | — | 备注 |
| `edited_by` | `uuid` | FK → app_user.id；可空 | — | edited by |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `finance_payment`

财务记录的定金/中期款/尾款明细。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `finance_id` | `uuid` | FK → finance_record.id；组合 UQ；非空 | — | 关联财务记录 |
| `stage_type` | `varchar(20)` | 组合 UQ；非空 | — | 款项阶段：定金/中期/尾款 |
| `stage_no` | `integer` | 组合 UQ；非空 | `1` | 同阶段序号 |
| `planned_amount` | `numeric(14, 2)` | 可空 | — | 计划收款金额 |
| `actual_amount` | `numeric(14, 2)` | 可空 | — | 实际收款金额 |
| `payment_time` | `timestamp` | 可空 | — | 收款时间 |
| `payment_method` | `varchar(50)` | 可空 | — | 收款方式 |
| `confirmed_by` | `uuid` | FK → app_user.id；可空 | — | 收款确认人 |
| `confirmed_at` | `timestamp` | 可空 | — | 确认时间 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`finance_id`, `stage_type`, `stage_no`。

## 任务与日报

### `non_project_task_recurrence`

非项目周期任务模板。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `task_type` | `varchar(50)` | 非空 | — | 任务类型 |
| `task_name` | `varchar(255)` | 非空 | — | 任务名称 |
| `assigner_id` | `uuid` | FK → app_user.id；非空 | — | 任务分配人 |
| `assignee_id` | `uuid` | FK → app_user.id；非空 | — | 任务执行人 |
| `frequency` | `varchar(20)` | 非空 | — | 重复频率 |
| `weekdays` | `jsonb` | 可空 | — | 每周执行日列表 |
| `month_day` | `integer` | 可空 | — | 每月执行日 |
| `default_due_time` | `time` | 可空 | — | 默认截止时刻 |
| `start_date` | `date` | 非空 | — | 开始日期 |
| `end_date` | `date` | 可空 | — | 结束日期 |
| `remark` | `text` | 可空 | — | remark |
| `is_active` | `boolean` | 非空 | `true` | 账号是否启用 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：CHECK：`frequency::text = ANY (ARRAY['daily'::character varying, 'workday'::character varying, 'weekly'::character varying, 'monthly'::character varying]::text[])`。

### `non_project_task`

一次性的或周期生成的非项目任务。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `task_type` | `varchar(50)` | 非空 | — | 任务类型 |
| `task_name` | `varchar(255)` | 非空 | — | 任务名称 |
| `assigner_id` | `uuid` | FK → app_user.id；非空 | — | 任务分配人 |
| `assignee_id` | `uuid` | FK → app_user.id；非空 | — | 任务执行人 |
| `assigned_at` | `timestamp` | 非空 | `当前时间` | 分配时间 |
| `planned_completion_at` | `timestamp` | 可空 | — | 计划完成时间 |
| `actual_completion_at` | `timestamp` | 可空 | — | 实际完成时间 |
| `status` | `varchar(20)` | 非空 | `'pending'` | 任务状态 |
| `remark` | `text` | 可空 | — | remark |
| `recurrence_template_id` | `uuid` | FK → non_project_task_recurrence.id；组合 UQ；可空 | — | 来源周期模板 |
| `occurrence_date` | `date` | 组合 UQ；可空 | — | 周期任务发生日期 |
| `source_key` | `varchar(128)` | UQ；可空 | — | 外部/生成来源幂等键 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`recurrence_template_id`, `occurrence_date`；CHECK：`status::text = ANY (ARRAY['pending'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'cancelled'::character varying]::text[])`；索引 `ix_non_project_task_assignee_status`：`assignee_id`, `status`；索引 `ix_non_project_task_planned_completion`：`planned_completion_at`。

### `non_project_task_event`

非项目任务状态变更事件。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `task_id` | `uuid` | FK → non_project_task.id；非空 | — | 关联任务 |
| `operator_id` | `uuid` | FK → app_user.id；可空 | — | 操作用户 |
| `event_type` | `varchar(30)` | 非空 | — | 事件类型 |
| `from_status` | `varchar(20)` | 可空 | — | 变更前状态 |
| `to_status` | `varchar(20)` | 可空 | — | 变更后状态 |
| `detail` | `jsonb` | 可空 | — | 事件扩展详情 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |

表级规则：索引 `ix_non_project_task_event_task_created`：`task_id`, `created_at`。

### `work_entry`

用户每日项目/非项目工作投入记录。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `user_id` | `uuid` | FK → app_user.id；非空 | — | 关联用户 |
| `work_date` | `date` | 非空 | — | 工作日期 |
| `workflow_instance_id` | `uuid` | FK → workflow_instance.id；可空 | — | 关联工作流实例 |
| `project_responsibility_id` | `uuid` | FK → project_workbench_responsibility.id；可空 | — | 关联的 project_responsibility ID |
| `non_project_task_id` | `uuid` | FK → non_project_task.id；可空 | — | 关联非项目任务 |
| `progress_content` | `text` | 非空 | — | 工作进展内容 |
| `duration_minutes` | `integer` | 非空 | `0` | 投入时长（分钟） |
| `result_content` | `text` | 可空 | — | 工作结果 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：CHECK：`duration_minutes >= 0`；CHECK：`( CASE     WHEN workflow_instance_id IS NOT NULL THEN 1     ELSE 0 END + CASE     WHEN project_responsibility_id IS NOT NULL THEN 1     ELSE 0 END + CASE     WHEN non_project_task_id IS NOT NULL THEN 1     ELSE 0 END) = 1`；索引 `ix_work_entry_user_date`：`user_id`, `work_date`。

### `daily_report`

用户日清日报头及定稿状态。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `user_id` | `uuid` | FK → app_user.id；组合 UQ；非空 | — | 关联用户 |
| `report_date` | `date` | 组合 UQ；非空 | — | 日报日期 |
| `status` | `varchar(20)` | 非空 | `'draft'` | 日报状态：草稿/已定稿 |
| `supplemental_note` | `text` | 可空 | — | 日报补充说明 |
| `generated_at` | `timestamp` | 非空 | `当前时间` | 日报生成时间 |
| `finalized_at` | `timestamp` | 可空 | — | 日报定稿时间 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`user_id`, `report_date`；CHECK：`status::text = ANY (ARRAY['draft'::character varying, 'finalized'::character varying]::text[])`；索引 `ix_daily_report_user_date`：`user_id`, `report_date`。

### `daily_report_idle_declaration`

工作报告空闲时间与声明确认。仅新增此表，不回填历史报告；不计入工作任务耗时。手工保存、确认及一次修订接口要求明确填写分钟数并确认声明。修改前后内容随报告修订快照保留。

| 字段 | 类型 | 规则 | 说明 |
| --- | --- | --- | --- |
| report_id | UUID | 主键、FK → daily_report.id，删除时级联 | 一份日报一条声明 |
| idle_minutes | integer | 非空，0～1440 | 空闲分钟数（含洗手间等所有非工作时间） |
| confirmed | boolean | 非空，必须为 true | 本人明确勾选确认 |
| declaration_text | text | 非空 | 确认时的完整声明原文 |
| declaration_version | integer | 非空 | 声明版本，目前为 1 |
| confirmed_at | timestamptz | 非空 | 实际确认时刻，接口 UTC+8 |

显式建表脚本：`tools/apply_work_report_idle_migration.py`；启动自动迁移保持关闭。

### `daily_report_item`

日报中的工作条目快照。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `report_id` | `uuid` | FK → daily_report.id；非空 | — | 关联日报 |
| `source_type` | `varchar(20)` | 非空 | — | 数据来源类型 |
| `source_id` | `uuid` | 可空 | — | 来源业务对象 ID |
| `task_type` | `varchar(50)` | 非空 | — | 任务类型 |
| `task_name` | `varchar(255)` | 非空 | — | 任务名称 |
| `progress_content` | `text` | 非空 | — | 工作进展内容 |
| `result_content` | `text` | 可空 | — | 工作结果 |
| `duration_minutes` | `integer` | 非空 | `0` | 投入时长（分钟） |
| `display_metadata` | `jsonb` | 可空 | — | 展示所需扩展快照 |
| `sort_order` | `integer` | 非空 | — | 显示顺序 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |

表级规则：CHECK：`source_type::text = ANY (ARRAY['project'::character varying, 'non_project'::character varying, 'manual'::character varying]::text[])`。

## 排班与请假

### `work_schedule`

部门每日排班快照及紧急任务表。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `schedule_date` | `date` | UQ；非空 | — | 排班日期 |
| `shift_table` | `jsonb` | 可空 | `'[]'` | 值班表 JSON 快照 |
| `leave_notes` | `jsonb` | 可空 | `'[]'` | 请假信息 JSON 快照 |
| `urgent_table_zh_en` | `jsonb` | 可空 | `'[]'` | 中译英紧急任务表 |
| `urgent_table_en_zh` | `jsonb` | 可空 | `'[]'` | 英译中紧急任务表 |
| `dept_person_data` | `jsonb` | 可空 | `'[]'` | 部门人员数据快照 |
| `not_scheduled_tasks` | `jsonb` | 可空 | `'[]'` | 未排期任务快照 |
| `pm_rotation_order` | `varchar(500)` | 可空 | — | 项目经理轮值顺序 |
| `updated_by` | `uuid` | 可空 | — | 最后更新用户；当前无数据库外键 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

### `employee_leave`

员工请假区间记录。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `employee_id` | `uuid` | FK → app_user.id；非空 | — | 员工 UUID；当前无数据库外键 |
| `employee_name` | `varchar(100)` | 非空 | — | 员工姓名快照 |
| `start_date` | `timestamp` | 非空 | — | 开始日期 |
| `end_date` | `timestamp` | 非空 | — | 结束日期 |
| `leave_type` | `varchar(50)` | 可空 | — | 请假类型 |
| `reason` | `varchar(500)` | 可空 | — | 请假原因 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `updated_by` | `uuid` | FK → app_user.id；可空 | — | 最后更新用户；当前无数据库外键 |
| `created_at` | `timestamp` | 可空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 可空 | `当前时间` | 最后更新时间 |

表级规则：索引 `ix_employee_leave_employee_time`：`employee_id`, `start_date`, `end_date`。

## 稿件安排

### `manuscript_dispatch`

一次主订单/子订单稿件派发批次。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `entity_type` | `varchar(20)` | 非空 | — | 业务实体类型：主订单或子订单 |
| `translation_project_id` | `uuid` | FK → translation_project.id；非空 | — | 关联翻译主订单 |
| `sub_order_id` | `uuid` | FK → translation_sub_order.id；可空 | — | 关联翻译子订单 |
| `order_no_snapshot` | `varchar(80)` | 非空 | — | 派发时订单号快照 |
| `project_name_snapshot` | `varchar(255)` | 非空 | — | 派发时项目名称快照 |
| `status` | `varchar(20)` | 非空 | `'draft'` | 派发批次状态 |
| `remarks` | `text` | 可空 | — | 派发批次备注 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_by_name` | `varchar(255)` | 可空 | — | 创建人姓名快照 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |
| `confirmed_at` | `timestamp` | 可空 | — | 确认时间 |
| `cancelled_at` | `timestamp` | 可空 | — | 取消时间 |
| `previous_order_status` | `varchar(50)` | 可空 | — | previous order status |

表级规则：CHECK：`entity_type::text = 'project'::text AND sub_order_id IS NULL OR entity_type::text = 'suborder'::text AND sub_order_id IS NOT NULL`；CHECK：`status::text = ANY (ARRAY['draft'::character varying, 'ready'::character varying, 'partially_sent'::character varying, 'sent'::character varying, 'cancelled'::character varying]::text[])`；索引 `ix_manuscript_dispatch_order_created`：`order_no_snapshot`, `created_at`；索引 `ix_manuscript_dispatch_project_status`：`translation_project_id`, `status`。

### `manuscript_arrangement`

派发批次内针对译员的稿件安排与邮件结果。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `dispatch_id` | `uuid` | FK → manuscript_dispatch.id；组合 UQ；可空 | — | 所属派发批次 |
| `entity_type` | `varchar(20)` | 非空 | — | 业务实体类型：主订单或子订单 |
| `translation_project_id` | `uuid` | FK → translation_project.id；非空 | — | 关联翻译主订单 |
| `sub_order_id` | `uuid` | FK → translation_sub_order.id；可空 | — | 关联翻译子订单 |
| `translator_id` | `uuid` | FK → translator.id；组合 UQ；非空 | — | 关联译员 |
| `order_no_snapshot` | `varchar(80)` | 非空 | — | 派发时订单号快照 |
| `project_name_snapshot` | `varchar(255)` | 非空 | — | 派发时项目名称快照 |
| `translator_name_snapshot` | `varchar(255)` | 非空 | — | 派发时译员姓名快照 |
| `cooperation_type_snapshot` | `varchar(50)` | 可空 | — | 派发时合作类型快照 |
| `recipient_email` | `varchar(255)` | 可空 | — | 译员收件邮箱 |
| `translation_scope` | `text` | 可空 | — | 翻译范围说明 |
| `settlement_method` | `varchar(100)` | 可空 | — | 结算方式 |
| `custom_settlement_method` | `varchar(100)` | 可空 | — | 自定义结算方式 |
| `translator_unit_price` | `numeric(14, 4)` | 可空 | — | 译员单价 |
| `translator_total_price` | `numeric(14, 2)` | 可空 | — | 译员总价 |
| `planned_delivery_at` | `timestamp` | 可空 | — | 计划交付时间 |
| `manuscript_source_path` | `text` | 可空 | — | 稿件源文件路径 |
| `email_subject` | `varchar(500)` | 可空 | — | 派稿邮件主题 |
| `email_body` | `text` | 可空 | — | 派稿邮件正文 |
| `remarks` | `text` | 可空 | — | 单个译员安排备注 |
| `status` | `varchar(20)` | 非空 | `'draft'` | 单个译员安排/邮件状态 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_by_name` | `varchar(255)` | 可空 | — | 创建人姓名快照 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |
| `send_attempted_at` | `timestamp` | 可空 | — | 最近发送尝试时间 |
| `sent_at` | `timestamp` | 可空 | — | 邮件发送成功时间 |
| `delivery_recipient` | `varchar(255)` | 可空 | — | 实际投递收件人 |
| `delivery_mode` | `varchar(20)` | 可空 | — | 投递模式：测试/正式等 |
| `smtp_message_id` | `varchar(255)` | 可空 | — | SMTP 服务返回的消息 ID |
| `send_error` | `text` | 可空 | — | 最近发送错误 |

表级规则：组合唯一：`dispatch_id`, `translator_id`；CHECK：`entity_type::text = ANY (ARRAY['project'::character varying, 'suborder'::character varying]::text[])`；CHECK：`status::text = ANY (ARRAY['draft'::character varying, 'ready'::character varying, 'sent'::character varying, 'failed'::character varying, 'cancelled'::character varying]::text[])`；索引 `ix_manuscript_arrangement_project_status`：`translation_project_id`, `status`；索引 `ix_manuscript_arrangement_translator_status`：`translator_id`, `status`。

### `manuscript_dispatch_number`

笔译译员派稿编号及改号记录。派稿、邮件、回稿和译员结算通过同一派稿明细读取编号。客户母子订单号及已发送的邮件原文保留。

| 字段 | 类型 | 说明 |
|---|---|---|
| `original_arrangement_id` | uuid PK | 派稿明细 ID 快照，用于幂等补录 |
| `arrangement_id` | uuid FK UNIQUE | 对应 manuscript_arrangement.id，原明细删除后置空，保留编号凭据 |
| `dispatch_id` | uuid 可空 | 原派稿批次 ID |
| `translation_project_id` | uuid | 原母项目 ID |
| `sub_order_id` | uuid 可空 | 原子订单 ID |
| `translator_id` | uuid | 译员 ID 快照 |
| `resource_code` | varchar(50) | 发号时的 RC 资源编号 |
| `project_day` | date | 从原项目号提取的日期，同日期所有母子单共用该资源当天的流水 |
| `sequence_no` | integer | 正整数，同资源同项目日期从 1 起，跨日派稿继续累加 |
| `previous_order_no` | varchar(80) | 原派稿引用的项目订单号，取自派稿明细的 `order_no_snapshot`，保留母订单或子订单的历史编号 |
| `dispatch_order_no` | varchar(80) UNIQUE | 如 RC000123-TP261216-01，流水最少两位 |
| `assigned_at` | timestamptz | 确认或改派时间，历史确认时间早于明细创建时间时以明细创建时间为下限 |
| `recorded_at` | timestamptz | 写入编号的实际时间 |
| `reason` | varchar(20) | confirm 确认、reassign 改派、backfill 历史改号 |
| `actor_id` | uuid 可空 | 确认、改派或补录操作人，迁移时为空 |
| `migration_id` | uuid 可空 | 批量补录的运行标识，可核对旧资源号删除记录 |

资源号、项目日期和流水号联合唯一。已确认后取消或改派，原编号永久保留。未确认草稿不占号。外键仅关联当前明细，原项目及译员 ID 快照随记录保留。

显式迁移工具为 `tools/apply_manuscript_dispatch_number_migration.py`。默认只读，只有预检摘要匹配才能写入。按批次写入本地受忽略的旧编号备份，旧 T_ 号替换为 RC 时在 `business_number_deletion_history` 和 `talent_edit_log` 同事务留痕。失败时回滚整个事务。提交后如需回退，先停用新发号流程并核查该批次此后是否已有派稿、发信或结算，按备份与删除历史比对人才及译员主键和现号，只有未被后续业务引用且未被重新占用时才可在另行授权下恢复旧编号，保留审计记录。

### `manuscript_delivery_milestone`

稿件安排的阶段性/最终交付节点。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `arrangement_id` | `uuid` | FK → manuscript_arrangement.id；组合 UQ；非空 | — | 关联稿件安排 |
| `milestone_type` | `varchar(20)` | 非空 | — | 节点类型：阶段/最终 |
| `name` | `varchar(100)` | 非空 | — | 节点名称 |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 节点顺序号 |
| `planned_at` | `timestamp` | 可空 | — | 计划节点时间 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`arrangement_id`, `sequence_no`；CHECK：`sequence_no >= 1`；CHECK：`milestone_type::text = ANY (ARRAY['phase'::character varying, 'final'::character varying]::text[])`；索引 `ix_manuscript_milestone_planned_at`：`planned_at`。

## 标注运营

### `annotation_project`

业务数据表。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `order_no` | `varchar(50)` | UQ；非空 | — | 主订单号 |
| `project_name` | `varchar(500)` | 可空 | — | 项目名称 |
| `project_types` | `jsonb` | 非空 | `'[]'` | project types |
| `task_description` | `text` | 可空 | — | task description |
| `consultation_id` | `uuid` | FK → consultation.id；UQ；可空 | — | 关联的 consultation ID |
| `client_id` | `uuid` | FK → client.id；可空 | — | 关联客户 |
| `sub_client_id` | `uuid` | FK → sub_client.id；可空 | — | 关联的 sub_client ID |
| `contact_name` | `varchar(255)` | 可空 | — | contact name |
| `customer_order_no` | `varchar(150)` | 可空 | — | customer order no |
| `email_subject_preview` | `varchar(1000)` | 可空 | — | email subject preview |
| `project_status` | `varchar(50)` | 非空 | `'initial_consultation'` | 项目状态 |
| `language_region` | `varchar(255)` | 可空 | — | language region |
| `status_effective_on` | `date` | 非空 | `CURRENT_DATE` | status effective on |
| `custom_values` | `jsonb` | 非空 | `'{}'` | custom values |
| `potential_demand` | `text` | 可空 | — | potential demand |
| `project_path` | `text` | 可空 | — | project path |
| `quotation_path` | `text` | 可空 | — | quotation path |
| `contract_path` | `text` | 可空 | — | contract path |
| `task_dispatched_at` | `timestamp` | 可空 | — | 业务时间 |
| `task_submitted_at` | `timestamp` | 可空 | — | 业务时间 |
| `client_manager_id` | `uuid` | FK → app_user.id；可空 | — | 关联的 client_manager ID |
| `customer_consultation_time` | `timestamp` | 可空 | — | customer consultation time |
| `customer_confirmation_time` | `timestamp` | 可空 | — | customer confirmation time |
| `legacy_translation_project_id` | `uuid` | FK → translation_project.id；UQ；可空 | — | 关联的 legacy_translation_project ID |
| `legacy_order_no` | `varchar(50)` | 可空 | — | legacy order no |
| `legacy_status` | `varchar(50)` | 可空 | — | legacy status |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：CHECK：`project_status::text = ANY (ARRAY['initial_consultation'::character varying, 'consultation_no_result'::character varying, 'resource_sourcing'::character varying, 'resource_sourcing_cancelled'::character varying, 'trial_preparation'::character varying, 'trial_in_progress'::character varying, 'trial_passed'::character varying, 'trial_failed'::character varying, 'trial_partially_passed'::character varying, 'project_in_progress'::character varying, 'sent_to_client'::character varying, 'client_feedback'::character varying, 'cancelled'::character varying, 'partially_cancelled'::character varying]::text[])`；CHECK：`task_submitted_at IS NULL OR task_dispatched_at IS NULL OR task_submitted_at >= task_dispatched_at`；索引 `ix_annotation_project_client`：`client_id`；索引 `ix_annotation_project_client_manager`：`client_manager_id`；索引 `ix_annotation_project_created_at`：`created_at`；索引 `ix_annotation_project_status`：`project_status`。

### `annotation_project_language_item`

业务数据表。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → annotation_project.id；组合 UQ；非空 | — | 关联翻译主订单 |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 节点顺序号 |
| `source_language_id` | `uuid` | FK → interpretation_language.id；非空 | — | 关联的 source_language ID |
| `target_language_id` | `uuid` | FK → interpretation_language.id；可空 | — | 关联的 target_language ID |

表级规则：组合唯一：`project_id`, `sequence_no`；CHECK：`target_language_id IS NULL OR source_language_id <> target_language_id`。

### `annotation_project_price_item`

业务数据表。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → annotation_project.id；组合 UQ；非空 | — | 关联翻译主订单 |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 节点顺序号 |
| `project_type` | `varchar(50)` | 可空 | — | project type |
| `source_language_id` | `uuid` | FK → interpretation_language.id；可空 | — | 关联的 source_language ID |
| `target_language_id` | `uuid` | FK → interpretation_language.id；可空 | — | 关联的 target_language ID |
| `amount` | `numeric(18, 6)` | 非空 | — | amount |
| `currency` | `varchar(3)` | 可空 | — | currency |
| `unit` | `varchar(50)` | 非空 | — | unit |
| `remarks` | `text` | 可空 | — | 备注 |

表级规则：组合唯一：`project_id`, `sequence_no`；CHECK：`amount > 0::numeric`；CHECK：`target_language_id IS NULL OR source_language_id IS NOT NULL`。

### `annotation_project_assignee`

业务数据表。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → annotation_project.id；组合 UQ；非空 | — | 关联翻译主订单 |
| `person_id` | `uuid` | FK → resource_person.id；非空 | — | 关联的 person ID |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 节点顺序号 |
| `assignment_status` | `varchar(30)` | 非空 | `'assigned'` | assignment status |
| `quality_score` | `varchar(50)` | 可空 | — | 质量评分 |
| `evaluation_note` | `text` | 可空 | — | evaluation note |
| `assignment_role` | `varchar(30)` | 非空 | `'annotator'` | assignment role |
| `language_item_id` | `uuid` | FK → annotation_project_language_item.id；可空 | — | 关联的 language_item ID |
| `audio_duration_value` | `numeric(18, 3)` | 可空 | — | audio duration value |
| `audio_duration_unit` | `varchar(20)` | 可空 | — | audio duration unit |
| `custom_values` | `jsonb` | 非空 | `'{}'` | custom values |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`project_id`, `sequence_no`；CHECK：`audio_duration_unit IS NULL OR (audio_duration_unit::text = ANY (ARRAY['second'::character varying, 'minute'::character varying, 'hour'::character varying]::text[]))`；CHECK：`audio_duration_value IS NULL OR audio_duration_value >= 0::numeric`；CHECK：`assignment_role::text = ANY (ARRAY['annotator'::character varying, 'quality_inspector'::character varying]::text[])`；索引 `ix_annotation_assignee_person`：`person_id`；唯一索引 `uq_annotation_project_assignee_scope`：`project_id`, `person_id`, `language_item_id`, `assignment_role`。

### `annotation_project_status_history`

标注项目状态实际生效日期与变更履历。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → annotation_project.id；非空 | — | 关联翻译主订单 |
| `from_status` | `varchar(50)` | 可空 | — | 变更前状态 |
| `to_status` | `varchar(50)` | 非空 | — | 变更后状态 |
| `effective_on` | `timestamp` | 非空 | — | 进度节点或状态实际生效时间 |
| `changed_at` | `timestamp` | 非空 | `当前时间` | 系统实际填写时间 |
| `changed_by` | `uuid` | FK → app_user.id；可空 | — | changed by |
| `change_note` | `text` | 可空 | — | change note |

表级规则：`from_status` 和 `to_status` 使用标注项目状态枚举 CHECK；索引 `ix_annotation_status_history_status_date`：`to_status`, `effective_on`；索引 `ix_annotation_status_history_timeline`：`project_id`, `effective_on DESC`, `changed_at DESC`；索引 `ix_annotation_status_history_effective_search`：`effective_on DESC`, `changed_at DESC`, `id DESC`；GIN trigram 索引 `ix_annotation_status_history_change_note_trgm`：非空 `change_note`，用于项目进度正文包含检索。

### `annotation_platform`

客户级标注平台资产。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `client_id` | `uuid` | FK → client.id；可空 | — | 关联客户 |
| `sub_client_id` | `uuid` | FK → sub_client.id；可空 | — | 关联子客户 |
| `origin_project_id` | `uuid` | FK → annotation_project.id；可空 | — | 首次登记来源项目 |
| `platform_name` | `varchar(150)` | 可空 | — | 平台名称 |
| `platform_url` | `text` | 非空 | — | 平台链接 |
| `platform_url_normalized` | `text` | 组合 UQ；非空 | — | 规范化链接 |
| `login_notes` | `text` | 可空 | — | 登录和二次验证说明 |
| `is_active` | `boolean` | 非空 | `true` | 是否启用 |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 客户内顺序 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`client_id`, `sequence_no`；唯一索引 `uq_annotation_platform_client_url`：`client_id`, `platform_url_normalized`（NULLS NOT DISTINCT）；索引 `ix_annotation_platform_normalized_url`：`platform_url_normalized`。

### `annotation_platform_account`

标注平台账号资产；登录账号和密码按业务约定明文存储。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `platform_id` | `uuid` | FK → annotation_platform.id；组合 UQ；非空 | — | 关联平台 |
| `parent_account_id` | `uuid` | FK → annotation_platform_account.id；可空 | — | 备用账号的主账号 |
| `nickname` | `varchar(255)` | 可空 | — | 账号昵称 |
| `login_account` | `text` | 可空 | — | 登录账号明文 |
| `login_account_normalized` | `text` | 组合 UQ；可空 | — | 平台内查重的规范化账号 |
| `password` | `text` | 可空 | — | 登录密码明文 |
| `account_status` | `varchar(20)` | 非空 | `'available'` | 账号状态 |
| `registration_status` | `varchar(30)` | 非空 | `'unregistered'` | 注册状态 |
| `account_source` | `varchar(30)` | 非空 | `'client_provided'` | 账号来源 |
| `expires_on` | `date` | 可空 | — | 到期日 |
| `remarks` | `text` | 可空 | — | 备注 |
| `custom_values` | `jsonb` | 非空 | `'{}'` | 全局账号动态字段值 |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 平台内顺序 |
| `password_updated_at` | `timestamp` | 可空 | — | 当前密码更新时间 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`platform_id`, `login_account_normalized`；组合唯一：`platform_id`, `sequence_no`；已注册账号必须同时存在账号和密码；账号状态、注册状态和来源均受 CHECK 约束。

### `annotation_account_assignment`

账号与标注员、项目的分配履历。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `account_id` | `uuid` | FK → annotation_platform_account.id；非空 | — | 账号资产 |
| `person_id` | `uuid` | FK → resource_person.id；非空 | — | 标注员 |
| `project_id` | `uuid` | FK → annotation_project.id；可空 | — | 使用项目 |
| `assigned_on` | `date` | 非空 | `CURRENT_DATE` | 分配日期 |
| `released_on` | `date` | 可空 | — | 释放日期 |
| `release_reason` | `varchar(30)` | 可空 | — | 释放原因 |
| `assignment_note` | `text` | 可空 | — | 分配说明 |
| `custom_values` | `jsonb` | 非空 | `'{}'` | 项目账号动态字段值，释放后随履历保留 |
| `assigned_by` | `uuid` | FK → app_user.id；可空 | — | 分配操作人 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：释放日期不得早于分配日期；唯一索引 `uq_annotation_assignment_active`：`account_id`（仅 `released_on IS NULL`）。

### `annotation_account_assignment_language`

账号分配所覆盖的项目语种。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `assignment_id` | `uuid` | PK；FK → annotation_account_assignment.id；非空 | — | 账号分配 |
| `language_item_id` | `uuid` | PK；FK → annotation_project_language_item.id；非空 | — | 项目语种 |

### `annotation_custom_field_image`

项目账号动态图片字段的受控文件元数据；原文件保存在 `ANNOTATION_CUSTOM_FIELD_IMAGE_DIR`。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | 图片 UUID |
| `project_id` | `uuid` | FK → annotation_project.id；非空 | — | 所属项目 |
| `field_definition_id` | `uuid` | FK → annotation_custom_field_definition.id；非空 | — | 图片动态字段 |
| `uploaded_by` | `uuid` | FK → app_user.id；可空 | — | 上传用户 |
| `original_name` | `varchar(255)` | 非空 | — | 原始文件名 |
| `storage_name` | `varchar(255)` | UQ；非空 | — | 服务端随机文件名 |
| `content_type` | `varchar(100)` | 非空 | — | 已校验 MIME |
| `file_size` | `bigint` | 非空 | — | 文件字节数 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 上传时间 |

### `annotation_account_assignment_image`

项目账号分配、动态字段与图片的关联；同一分配的同一字段最多一张图片，释放后的分配仍保留关联。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | 关联 UUID |
| `assignment_id` | `uuid` | FK → annotation_account_assignment.id；非空 | — | 账号分配履历 |
| `field_definition_id` | `uuid` | FK → annotation_custom_field_definition.id；非空 | — | 图片动态字段 |
| `image_id` | `uuid` | FK → annotation_custom_field_image.id；非空 | — | 图片资源 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 关联时间 |

表级规则：组合唯一：`assignment_id`, `field_definition_id`。

### `annotation_account_password_history`

账号历史密码明文及修改履历。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `account_id` | `uuid` | FK → annotation_platform_account.id；非空 | — | 账号资产 |
| `password` | `text` | 非空 | — | 历史密码明文 |
| `effective_from` | `timestamp` | 非空 | — | 原生效时间 |
| `replaced_at` | `timestamp` | 非空 | `当前时间` | 替换时间 |
| `changed_by` | `uuid` | FK → app_user.id；可空 | — | 修改用户 |

### `annotation_credential_access_log`

账号明文凭据查看审计。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `account_id` | `uuid` | FK → annotation_platform_account.id；非空 | — | 账号资产 |
| `user_id` | `uuid` | FK → app_user.id；可空 | — | 查看用户 |
| `accessed_at` | `timestamp` | 非空 | `当前时间` | 查看时间 |
| `access_reason` | `text` | 可空 | — | 查看原因 |
| `client_ip` | `varchar(64)` | 可空 | — | 客户端 IP |

### `annotation_trial_record`

标注员分轮次试标过程与结果。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → annotation_project.id；组合 UQ；组合 UQ；非空 | — | 关联翻译主订单 |
| `person_id` | `uuid` | FK → resource_person.id；组合 UQ；非空 | — | 关联的 person ID |
| `platform_account_id` | `uuid` | FK → annotation_platform_account.id；可空 | — | 试标使用的账号资产 |
| `round_no` | `integer` | 组合 UQ；组合 UQ；非空 | `1` | round no |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 节点顺序号 |
| `willingness_text` | `text` | 可空 | — | willingness text |
| `trial_status` | `varchar(30)` | 非空 | `'pending'` | trial status |
| `trial_result` | `varchar(30)` | 可空 | — | trial result |
| `result_note` | `text` | 可空 | — | result note |
| `custom_values` | `jsonb` | 非空 | `'{}'` | custom values |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`project_id`, `person_id`, `round_no`；组合唯一：`project_id`, `round_no`, `sequence_no`；CHECK：`trial_result IS NULL OR (trial_result::text = ANY (ARRAY['passed'::character varying, 'failed'::character varying, 'partially_passed'::character varying, 'withdrawn'::character varying]::text[]))`；CHECK：`round_no > 0 AND sequence_no > 0`；CHECK：`trial_status::text = ANY (ARRAY['pending'::character varying, 'in_progress'::character varying, 'submitted'::character varying, 'reviewing'::character varying, 'completed'::character varying, 'cancelled'::character varying]::text[])`；索引 `ix_annotation_trial_person`：`person_id`；索引 `ix_annotation_trial_project_status`：`project_id`, `trial_status`。

### `annotation_assignee_rate`

正式标注或质检安排的人员计价。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `assignee_id` | `uuid` | FK → annotation_project_assignee.id；UQ；非空 | — | 任务执行人 |
| `amount` | `numeric(18, 6)` | 非空 | — | amount |
| `currency` | `varchar(3)` | 可空 | — | currency |
| `unit` | `varchar(30)` | 非空 | — | unit |
| `remarks` | `text` | 可空 | — | 备注 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：CHECK：`amount > 0::numeric`；CHECK：`unit::text = ANY (ARRAY['item'::character varying, 'second'::character varying, 'minute'::character varying, 'hour'::character varying]::text[])`。

### `annotation_custom_field_definition`

标注域动态业务字段定义。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `project_id` | `uuid` | FK → annotation_project.id；可空 | — | 关联翻译主订单 |
| `table_code` | `varchar(30)` | 非空 | — | table code |
| `field_key` | `varchar(100)` | 非空 | — | field key |
| `field_label` | `varchar(150)` | 非空 | — | field label |
| `data_type` | `varchar(30)` | 非空 | — | data type |
| `options` | `jsonb` | 非空 | `'[]'` | options |
| `sequence_no` | `integer` | 非空 | — | 节点顺序号 |
| `is_required` | `boolean` | 非空 | `false` | is required |
| `is_active` | `boolean` | 非空 | `true` | 账号是否启用 |
| `created_by` | `uuid` | FK → app_user.id；可空 | — | 创建用户 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：CHECK：`sequence_no > 0`；`table_code` 支持 `project/account/trial/assignment/account_assignment`；项目和账号字段的 `project_id` 必须为空，试标、正式安排和项目账号字段的 `project_id` 必须非空；普通字段类型支持 `text/number/date/datetime/boolean/single_select/multi_select/url`，`image` 仅允许 `account_assignment`；索引 `ix_annotation_custom_field_sequence`：`project_id`, `table_code`, `sequence_no`；唯一索引 `uq_annotation_custom_field_scope_key`：`project_id`, `table_code`, `field_key`。

## 资源需求

### `resource_request`

跨业务来源的资源需求主记录与快照。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `request_no` | `varchar(50)` | UQ；非空 | — | request no |
| `source_type` | `varchar(30)` | 非空 | — | 数据来源类型 |
| `request_category` | `varchar(30)` | 非空 | — | request category |
| `annotation_project_id` | `uuid` | FK → annotation_project.id；可空 | — | 关联的 annotation_project ID |
| `recruitment_project_id` | `uuid` | FK → recruitment_project.id；可空 | — | 关联的 recruitment_project ID |
| `interpretation_project_id` | `uuid` | FK → interpretation_project.id；可空 | — | 关联的 interpretation_project ID |
| `translation_project_id` | `uuid` | FK → translation_project.id；可空 | — | 关联翻译主订单 |
| `other_source_name` | `varchar(500)` | 可空 | — | other source name |
| `source_project_types_snapshot` | `jsonb` | 非空 | `'[]'` | source project types snapshot |
| `source_order_no_snapshot` | `varchar(80)` | 可空 | — | source order no snapshot |
| `source_project_name_snapshot` | `varchar(500)` | 非空 | — | source project name snapshot |
| `source_status_snapshot` | `varchar(50)` | 可空 | — | source status snapshot |
| `client_id` | `uuid` | FK → client.id；可空 | — | 关联客户 |
| `sub_client_id` | `uuid` | FK → sub_client.id；可空 | — | 关联的 sub_client ID |
| `client_code_snapshot` | `varchar(60)` | 可空 | — | client code snapshot |
| `client_short_name_snapshot` | `varchar(100)` | 可空 | — | client short name snapshot |
| `request_detail` | `text` | 非空 | — | request detail |
| `progress_percent` | `smallint` | 非空 | `0` | progress percent |
| `priority` | `varchar(10)` | 非空 | `'medium'` | 优先级 |
| `request_status` | `varchar(30)` | 非空 | `'submitted'` | request status |
| `requested_by` | `uuid` | FK → app_user.id；可空 | — | requested by |
| `requested_at` | `timestamp` | 非空 | `当前时间` | 业务时间 |
| `owner_id` | `uuid` | FK → app_user.id；可空 | — | 关联的 owner ID |
| `completed_at` | `timestamp` | 可空 | — | 业务时间 |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：CHECK：`request_category::text = ANY (ARRAY['annotation_trial'::character varying, 'annotation_formal'::character varying, 'recruitment'::character varying, 'interpretation'::character varying, 'translation'::character varying, 'other'::character varying]::text[])`；CHECK：`source_type::text = 'annotation'::text AND (request_category::text = ANY (ARRAY['annotation_trial'::character varying, 'annotation_formal'::character varying]::text[])) OR source_type::text = request_category::text`；CHECK：`completed_at IS NULL OR completed_at >= requested_at`；CHECK：`priority::text = ANY (ARRAY['high'::character varying, 'medium'::character varying, 'low'::character varying]::text[])`；CHECK：`progress_percent >= 0 AND progress_percent <= 100`；CHECK：`source_type::text = ANY (ARRAY['annotation'::character varying, 'recruitment'::character varying, 'interpretation'::character varying, 'translation'::character varying, 'other'::character varying]::text[])`；CHECK：`source_type::text = 'annotation'::text AND annotation_project_id IS NOT NULL AND recruitment_project_id IS NULL AND interpretation_project_id IS NULL AND translation_project_id IS NULL AND other_source_name IS NULL OR source_type::text = 'recruitment'::text AND annotation_project_id IS NULL AND recruitment_project_id IS NOT NULL AND interpretation_project_id IS NULL AND translation_project_id IS NULL AND other_source_name IS NULL OR source_type::text = 'interpretation'::text AND annotation_project_id IS NULL AND recruitment_project_id IS NULL AND interpretation_project_id IS NOT NULL AND translation_project_id IS NULL AND other_source_name IS NULL OR source_type::text = 'translation'::text AND annotation_project_id IS NULL AND recruitment_project_id IS NULL AND interpretation_project_id IS NULL AND translation_project_id IS NOT NULL AND other_source_name IS NULL OR source_type::text = 'other'::text AND annotation_project_id IS NULL AND recruitment_project_id IS NULL AND interpretation_project_id IS NULL AND translation_project_id IS NULL AND other_source_name IS NOT NULL`；CHECK：`request_status::text = ANY (ARRAY['draft'::character varying, 'submitted'::character varying, 'in_progress'::character varying, 'fulfilled'::character varying, 'cancelled'::character varying]::text[])`；索引 `ix_resource_request_annotation`：`annotation_project_id`；索引 `ix_resource_request_client`：`client_id`；索引 `ix_resource_request_interpretation`：`interpretation_project_id`；索引 `ix_resource_request_owner_status`：`owner_id`, `request_status`；索引 `ix_resource_request_recruitment`：`recruitment_project_id`；索引 `ix_resource_request_source`：`source_type`, `requested_at`；索引 `ix_resource_request_status_priority`：`request_status`, `priority`, `requested_at`；索引 `ix_resource_request_translation`：`translation_project_id`。

### `resource_request_item`

资源需求的语种、人数与要求明细。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `request_id` | `uuid` | FK → resource_request.id；组合 UQ；非空 | — | 关联交接申请 |
| `sequence_no` | `integer` | 组合 UQ；非空 | — | 节点顺序号 |
| `source_language_id` | `uuid` | FK → interpretation_language.id；可空 | — | 关联的 source_language ID |
| `target_language_id` | `uuid` | FK → interpretation_language.id；可空 | — | 关联的 target_language ID |
| `required_count` | `integer` | 可空 | — | required count |
| `requirement_detail` | `text` | 可空 | — | requirement detail |
| `created_at` | `timestamp` | 非空 | `当前时间` | 创建时间 |
| `updated_at` | `timestamp` | 非空 | `当前时间` | 最后更新时间 |

表级规则：组合唯一：`request_id`, `sequence_no`；CHECK：`required_count IS NULL OR required_count > 0`；CHECK：`target_language_id IS NULL OR source_language_id IS NOT NULL AND source_language_id <> target_language_id`；CHECK：`sequence_no > 0`。

### `resource_request_progress_log`

资源开拓进度变化履历。

| 字段 | 类型 | 约束 | 默认值 | 中文说明 |
|---|---|---|---|---|
| `id` | `uuid` | PK；非空 | `gen_random_uuid()` | UUID 主键 |
| `request_id` | `uuid` | FK → resource_request.id；非空 | — | 关联交接申请 |
| `progress_percent` | `smallint` | 非空 | — | progress percent |
| `progress_note` | `text` | 可空 | — | progress note |
| `changed_by` | `uuid` | FK → app_user.id；可空 | — | changed by |
| `changed_at` | `timestamp` | 非空 | `当前时间` | 业务时间 |

表级规则：CHECK：`progress_percent >= 0 AND progress_percent <= 100`；索引 `ix_resource_request_progress_timeline`：`request_id`, `changed_at`。

## 视图

### `v_finance_record_display`

财务展示视图：以 `finance_record` 为主表，连接 `translation_project` 和 `client`，输出订单号、客户简称、项目名称、项目状态、报价金额、开票状态等列表展示字段。


### chat_message_view（逐条消息阅读回执）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| conversation_kind | varchar(20), PK | annotation / translation / direct / discussion |
| conversation_id | UUID, PK | 当前独立会话 ID，主子订单互相隔离 |
| message_id | varchar(64), PK | 项目/私聊 UUID 消息号或讨论整数消息号；读取与写入均核对所属会话 |
| user_id | UUID, PK, FK app_user | 实际查看者；按当前参与人筛选统计，不包含发送者 |
| seen_at | timestamptz | 首次实际可见且页面前台聚焦的时间；UTC+8 接口展示 |

迁移：`tools/apply_chat_message_views_migration.py`，幂等创建空表，不回填历史阅读，不与关注/未读游标/收到确认混用；需显式数据库维护授权后执行。

### system_department（统一部门目录）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID, PK | 稳定部门标识 |
| name | varchar(50), unique | 当前部门名称 |
| aliases | JSON | 本部门历史名称，供历史数据和旧请求映射 |
| revision | integer | 并发编辑版本号 |
| updated_by | UUID | 最近编辑账号 |
| created_at / updated_at | timestamptz | UTC+8 业务时间 |

管理仅允许实际登录用户名 ethan、jimmy（不区分大小写）和 admin/超级管理员角色；所有登录用户可读取部门选项。改名在同一事务同步 app_user.department 以及 work_schedule JSON 内 dept/department 字段，不修改任务、备注和历史审计自由文本。旧名称保留映射。迁移 `tools/apply_department_catalog_migration.py` 幂等创建目录，导入预置及现有非空部门；初始化不修改人员、排班，须另获明确数据库迁移授权后执行。

### 八类聊天总结（resource_development_issue 扩展）

`category`：arrangement=信息同步、request=提出需求、idea=想法讨论、decision=决策批复、execution=任务执行、problem=问题/异常、risk=风险隐患、standard=规则标准。沿用原四类编码，不删除或合并历史事项。

新增 `summary_data JSON NOT NULL DEFAULT '{}'`：specific_classification（具体分类，200字）、planned_completion_at（预定完成时刻，明确+08:00）、follower_user_ids（跟进人UUID数组）、actual_progress（实际进度，10000字）、notify_user_ids（显式选择的同步人员）、notify_department_ids（同步部门，稳定目录UUID）。任务时间、跟进人与进度仅适用于 execution。created_at 为保存时间，筛选日期按 UTC+8 的闭开区间查询。

新增 `resource_issue_audience`：issue_id UUID（FK resource_development_issue，级联删除）、kind varchar(24)（follower / notify_user / notify_department）、target_id UUID；三者组成主键，按 kind/target_id/issue_id 建索引。部门保存时解析当前有效成员，notify_user 保存去重后的实际通知及授权对象，不因部门后续新增人员自动开放历史总结。

保存与业务通知在同一事务内落库，提交后再推送；通知类型 chat_summary，目标实体为总结ID，业务通知可打开对应总结。跟进人仅可单独更新任务进度，不能修改正文或通知范围；来源聊天仍独立验证原会话参与人权限。迁移 `tools/apply_chat_summary_migration.py` 只扩展字段/约束及范围表，不补发历史通知；须明确数据库迁移授权。
# 标注进度默认提及配置（2026-10-22）

`annotation_progress_mention_defaults`：所有账号共用的标注项目默认 @ 名单。id=1 为进度发送默认名单，id=2 为新增项目默认名单；后者首次使用预选有效账号“赵震锋”，保存后使用人工配置。仅由显式保存设置维护，不修改历史会话或参与人。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| id | integer PK | 1=进度；2=新增标注项目 |
| user_ids | JSON | 默认人员 UUID 列表 |
| department_ids | JSON | 默认部门 UUID 列表；发送时展开有效人员 |
| updated_by | UUID FK app_user | 最后修改人 |
| updated_at | timestamptz | 最后修改实际时间，接口 UTC+8 |

迁移入口：`tools/apply_annotation_progress_mentions_migration.py`。每次结构迁移先取得用户单独确认。客户／项目进度可携带 `chat_delivery`：`send_to_chat`、`user_ids`、`department_ids`；进度和对应订单消息在同一事务保存，发送后沿用会话 @ 提醒、自动邀请规则，不修改主／子订单归属。

`annotation_project.task_image_upload_ids`：JSONB，非空、默认 `[]`，最多9个具体任务截图的资料上传 UUID。复用 `annotation_material_upload/file/version` 及文件授权、生命周期；只接收 PNG/JPEG/GIF/WebP，每张最多10MB。截图归入项目资料“具体任务截图”，文本继续保存在原 `task_description`，不将图片编码写入文本。

迁移入口：`tools/apply_annotation_task_images_migration.py`，执行前每次单独确认。新增项目的 `chat_delivery` 仅控制本订单通知；消息正文保留九项字段的可搜索文本，`content_json.type=annotation_creation` 保存字段卡片，截图通过 `chat_project_attachment` 的 `material:<upload UUID>:<随机 UUID>` 引用当前订单资料。下载须先验证会话参与权限及当前订单的资料版本关联。


### 通用编辑截图（2026-10-22 经用户确认建表）

- `editor_screenshot_blob`：`sha256 varchar(64)` 主键，`content bytea` 压缩图片（延迟加载），`content_type varchar(40)`、`byte_size integer`。相同图片内容去重，单图压缩后不超过2MB。
- `editor_screenshot`：`id uuid` 主键，`blob_sha256 varchar(64)` 可空外键，`uploaded_by uuid` 人员外键，`created_at timestamptz`，`retention_kind varchar(16)`（business/chat/emoji_upload/emoji_saved/emoji_archived），`expires_at timestamptz` 可空。业务图片永久；聊天截图90天后清除内容引用、保留过期占位。业务表中的原文字字段保存 `![截图](screenshot://UUID#签名)` 引用（签名阻止旧接口伪造图片引用；认证签名密钥轮换时须一并规划图片引用兼容），原历史文字不转换。
- 自定义表情按 `uploaded_by` 隔离，每个账号最多上传 3 张（`emoji_upload`），另可收藏他人发来的 3 张（`emoji_saved`）。两类每张均限 10 KB（10240 字节），支持 PNG、JPEG、GIF 和 WebP 原图。内置表情收藏使用 `text/plain` 保存原文。图片按内容去重，每份收藏使用独立 UUID。消息中的 `[表情#编号]` 以 UUID 字节的无填充 Base64URL 编码作为编号。读取或收藏消息图片时校验会话权限、未撤回的消息正文和发送人。移除已发送图片后保留 `emoji_archived` 引用供历史消息显示，不占名额。移除未发送图片时删除引用，无引用的字节由公共清理任务回收。表情不接受截图签名或授权。
- `editor_screenshot_grant`：`id uuid` 主键，`user_id uuid` 人员外键，`image_ids json`，`expires_at timestamptz`。只有已通过业务接口授权且实际返回的图片才能获得10分钟读取授权；授权与账号绑定，过期清理。聊天图片下载额外按原消息参与权限和消息时间验证。
- 将聊天截图保存到业务记录后，该引用提升为长期保存；聊天内仍按消息创建时间限制90天。清理图片字节不删除文字、业务资料及非图片文件。现有云端文件附件不在此建表迁移中删除。
- 可重复迁移：`tools/apply_editor_screenshots_migration.py`；服务启动不创建或迁移表。

### 组织架构与跨部门人员（2026-10-22，经用户确认创建并初始化）

`system_department_member`：`department_id uuid`（FK system_department，级联删除）、`user_id uuid`（FK app_user，级联删除）组成主键；`position varchar(50)` 非空默认空串，部门内业务职务，不赋予任何系统权限；`created_at`、`updated_at timestamptz`，UTC+8。按 user_id 建索引，以便查看一个人的全部部门。

迁移 `tools/apply_organization_members_migration.py` 导入现有主部门归属，保留 `app_user.department` 作为主部门，不改历史排班或权限。显式 `--initialize-annotation` 时仅在“标注项目部”不存在时创建并加入已核对的17位人员和职务；重复运行不恢复之后人工移出的标注项目部成员。结构变更必须先获得用户单独确认，不由服务启动触发。

系统管理统一入口为“组织架构”，人员管理与部门名册在同一板块。`GET /departments/organization` 返回姓名、账号、主部门及全部部门/职务；`PUT /departments/{id}/members` 仅 ethan、jimmy、超级管理员可保存，通过部门 revision 防止覆盖他人修改。移出主部门时使用其余部门作为主部门或置空。人员筛选、部门通知及标注默认@按跨部门名册匹配并去重。

### 资源需求多版本与通知回执（2026-10-23，经用户确认完成结构初始化）

- `resource_request.request_detail` 保留历史内容，界面改称总体需求；新增 `request_content JSONB NOT NULL DEFAULT '{}'`，保存 `versions:[{name,content}]`，不改写历史详情。新增 `partial_requested boolean NOT NULL DEFAULT false`、`partial_sequence integer NOT NULL DEFAULT 0`。仅母订单且有子订单可标记部分语种；发送时锁来源项目，以来源项目分配递增批次，标题保存为“部分语种（n）原项目名”。项目名本体不修改。`uq_resource_request_partial_batch` 对 annotation_project_id/partial_sequence（大于0）唯一。
- `resource_request_dispatch`：id UUID PK；request_id UUID FK resource_request（RESTRICT），sender_id UUID FK app_user（RESTRICT），kind varchar(16)（circle/post/development/cancellation），idempotency_key varchar(128) 全局唯一，snapshot JSON 不可变完整需求快照，created_at timestamptz。按 request_id、sender_id 建索引。
- `resource_request_dispatch_recipient`：dispatch_id UUID FK dispatch（CASCADE）与 user_id UUID FK app_user（RESTRICT）联合主键；received_at、processed_at timestamptz，可空。按 user_id/dispatch_id 建索引。回执仅本人操作，已处理必须先已收到；同状态重试不重复通知。
- 发送人及指定接收人可读快照；仅 active 的标注项目部成员可作为新发送目标。通知类型 `resource_request_dispatch` 属业务通知，继续使用红色未读数字。发送、接收和处理通知含项目名称；快照及新回执使用 UTC+8。通知入库与批次/回执同事务，提交后推送。
- 显式迁移：`tools/apply_resource_request_dispatch_migration.py`。仅新增三列、唯一索引和两表，不补发历史通知，不填造历史回执；每次执行云端结构迁移前单独确认。

资源需求三种发送方式分别最多5次；development 复用现有批次和回执表，快照的 send_log_id 关联原发送进度日志。历史发送只按原日志统计，不补造接收人和回执。重复请求使用幂等标识，不重复计数或通知。此次扩展不新增表或字段。

取消通知（2026-10-27）：复用批次与接收人表，kind=cancellation，sender_id 为取消操作人；snapshot 在原需求快照上附加 cancelled_kind、original_dispatch_id，幂等键 cancel-dispatch:{原批次UUID}。原批次与回执不改写；取消批次 received_at 表示“确认收到取消通知”，仅原接收人可确认，重复确认不重复通知。取消操作人收到确认通知。发圈／发帖分别取消所有尚未取消批次，资源开拓取消同时更新 demand_status、request_status 为 cancelled；新发送批次独立处理。发送、取消、处理回执按需求行锁串行执行；取消和通知同事务。此次扩展不新增表或字段，不补发历史通知。

### 人员逻辑删除（2026-10-23，已单独确认并执行迁移）
app_user 新增 is_deleted boolean NOT NULL DEFAULT false、deleted_at timestamptz NULL。删除时停用账号并写入 UTC+8 删除时间；人员列表及组织架构排除已删除人员，历史业务外键、姓名、排班、请假、消息及审计保留。用户名和邮箱继续保留唯一性，避免历史身份被新人员复用。

### 发帖平台执行回执（已单独确认并执行迁移）
resource_request_execution_reply：id UUID PK，dispatch_id UUID FK resource_request_dispatch（RESTRICT）并索引，user_id UUID FK app_user（RESTRICT），platforms JSON（平台 id/name/parent_name 快照），content TEXT，idempotency_key varchar(128) UNIQUE，created_at timestamptz。每次回复独立保留，不因渠道后续编辑或删除改写。

### 标注业务默认接收人（已单独确认并执行迁移）
resource_request_dispatch_default：kind varchar(16) PK（circle/post/development），user_ids JSON NULL（NULL 按初始规则生成，[] 明确清空），revision integer，updated_by UUID FK app_user，updated_at timestamptz。发帖可选全公司启用人员；发圈、需求可选标注项目部。共用配置不改写已发送通知。

资源需求 request_content.versions 的每个版本新增 copied_from_task 布尔 JSON 属性（默认 false），标记发帖版、询问版是否自动复制自标注项目 task_description；页面按此属性在内容首行显示红色加粗提示。复用现有 JSON 字段，无数据库结构变更；人工正文不会被覆盖。

### 总结查看权限（2026-10-24）
复用 resource_development_issue.summary_data JSON：view_all（true 全体；false 指定范围；null/缺失沿用历史关联权限）、view_user_ids（人员 UUID 字符串数组）、view_department_ids（部门 UUID 字符串数组）。新表单默认全体，历史记录不回填；保存人和已有统筹管理权限保留。部门按当前主部门及多部门成员动态匹配；通知对象必须在指定查看范围内。列表、详情及写入共用权限查询，原会话权限不变。本次无表、列或约束变更。


### work_report_category（工作报告自定义二级分类）

通过 `tools/apply_work_report_categories_migration.py` 显式初始化，不随服务启动迁移。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID | 主键，应用生成 |
| scope | varchar(36) | 项目分类使用 `*` 全局共享，其余分类使用用户 UUID 隔离 |
| parent | varchar(20) | 项目工作、非项目工作、外勤工作、管理工作 |
| name | varchar(80) | 自定义二级分类名称 |

`scope + parent + name` 唯一。默认分类由代码提供。只有超级管理员可新增项目分类；其他类别用户自行新增。
日报 `display_metadata.report_types` 保留旧项目值，新二级分类使用 `一级::二级`。仅纯非项目工作允许订单号、项目名称为空；其他手工行的订单号、项目名称、具体任务、工作量、单位、耗时必填。所有工作报告字段禁止截图引用。


### work_report_access_rule（工作报告查看匹配规则）

通过 `tools/apply_work_report_access_migration.py` 显式初始化；不在启动时建表，不自动写入授权规则。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID | 应用生成的规则主键 |
| name | varchar(100) | 匹配规则名称 |
| viewers_all | boolean | 是否允许全体在职启用人员查看 |
| viewer_ids | JSONB | 查看人 UUID 数组；保存时保留赵震锋 |
| senders_all | boolean | 全体启用成员（包括无部门人员） |
| all_departments | boolean | 当前目录全部部门，随名册动态变化 |
| department_ids | JSONB | 指定发送人部门 UUID 数组 |
| sender_ids | JSONB | 额外指定发送人 UUID 数组 |
| enabled | boolean | 规则启用状态 |
| revision | integer | 乐观锁版本，从 1 开始 |
| updated_at | timestamptz | UTC+8 业务时钟写入，接口携带 +08:00 |
| updated_by | UUID | 最后配置人 |

设置读写仅限已核对的赵震锋账号 `williamzhao`，超级管理员角色无额外绕过权限。查看范围是启用规则的并集；同一规则中部门与个人发送范围取并集。部门按当前主部门、历史别名和跨部门成员动态匹配；已停用/删除人员排除。只共享已确认日报，列表、可选发送人和详情都在后端应用同一范围，撤回和规则停用立即阻断新请求。初始查看人预选为 Ethan、Thomas、卢少妃、Lulu、黄运坚、刘家铭、梁翠珍、李宇琪及赵震锋；只在配置人显式保存规则后生效。本功能不自动发送邮件，沿用现有邮件发送操作。


### work_report_feedback（逐项反馈与来回沟通）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID | 消息主键 |
| report_id | UUID | 所属日报，外键 daily_report，删除时级联 |
| item_key | varchar(36) | 工作项稳定标识；新版保存于 display_metadata._feedback_key，历史行回退为明细 UUID |
| item_snapshot | JSONB | 原始工作类型、名称、具体任务；工作行删除或改写后仍保留沟通语境 |
| author_id | UUID | 发言人，外键 app_user |
| author_name | varchar(255) | 发言时姓名快照 |
| content | text | 纯文字沟通，最多4000字 |
| created_at | timestamptz | UTC+8 业务时钟；接口 +08:00 |

索引 report_id + item_key + created_at。当前有权查看人可发起反馈，报告作者可回复既有反馈，双方可多次沟通。赵震锋、Lulu 可查看全部沟通；该监督权不自动授予整份报告的查看权。普通查看人撤权后不能继续读取或回复；作者仍可查看自己的沟通。历史工作项删除后消息保留。

### work_report_revision（一次修订快照）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID | 主键 |
| report_id | UUID | 所属日报，唯一约束 uq_work_report_one_revision，外键 daily_report |
| before_data | JSONB | 修订前完整报告快照 |
| after_data | JSONB | 修订后完整报告快照 |
| created_by | UUID | 报告作者 |
| created_at | timestamptz | 修订时间，UTC+8 |

报告确认后最多修订一次（包括已发邮件报告），以日报行锁和唯一约束限制并发；保存前后快照与正文在同一事务中提交。无实际修改不消耗机会。已确认报告不再通过撤回绕过次数限制。修订后可再次发送，既有邮件投递快照保留。系统记录修订时沿用已确认快照，不重新汇总。所有新表由 tools/apply_work_report_review_migration.py 显式创建，不随启动建表。

### 工作日报告统计口径

仅赵震锋及当前行政与财务部（主部门或跨部门成员）可以统计。仅已确认报告计为已写；当前启用未删除人员，自账号创建日期起统计，未来日期不计。2025 至 2027 年使用国务院公布的放假及调休安排，未知年份拒绝统计，不按普通周末推测。按日给出应写、已写、未写人数与人员 UUID；按周/月返回每人缺报的全部具体工作日。部门及姓名筛选在同一查询范围内应用，跨部门人员去重。人员范围采用当前名册，不以此替代历史劳动关系或请假考勤。

### 新咨询对接及工作报告二级行（2026-10-24）

复用 consultation.project_intake 的保留键 `_work_report_capture`，不新增数据库字段。该键由后端写入及保护，普通创建、编辑和售前字段更新不得覆盖。保存 owner_id、pending/completed 状态、created_at、item_key；完成时增加 report_id、report_date、completed_at 以及 original_entry 初始录入快照。本人 pending 列表支持刷新恢复必填窗口；提交锁定用户、咨询与日报，重复请求返回同一结果，不重复追加。

新咨询对接写入既有 daily_report_item，display_metadata 保存 source=consultation_handoff、consultation_id、consultation_code、added_at（+08:00）及稳定 _feedback_key。已确认日报直接追加，保留旧明细、确认状态与确认时间，不占用一次修订机会；保存陈旧草稿或重新汇总不得删除自动追加项。有权查看者通过 daily_report_updated 实时通知重新读取；所有实际读取仍重新核验当前权限。

工作报告业务日按 UTC+8 每日 07:00 换日；自动归属及默认今天使用该业务日。显式选择的报告日期和历史记录不批量改写。按发生时刻汇总的事件范围为所选日期 07:00（含）至次日 07:00（不含）；按明确 work_date 填写的记录保持原日期语义。

二级工作项使用 daily_report_item.display_metadata.parent_item_key 指向同份报告父项的 _feedback_key；最多两级，同项目身份（订单号、类型、项目名称）沿用父项，具体任务、工作量、单位和耗时独立填写。后端校验父项属于同一报告、拒绝循环关系，手工重复订单自动归并，并按父项及其子项连续排序；界面、查看快照与 Excel 使用 1、1.1、1.2 编号体现层级。

查看规则复用 work_report_access_rule：除自动保留的赵震锋外仅指定一名查看人的启用规则视为该人的个人专属规则，优先于该人适用的多人共享或全体查看规则；同人的多条专属规则仍取并集。赵震锋仅含本人查看人的规则为其个人范围。停用个人规则后回退共享规则。个人范围可选择全体成员、全部部门，或搜索并多选指定部门及人员；部门与人员取并集并去重。只有赵震锋可以读取和编辑设置；赵震锋及 Lulu 的全部沟通监督权限独立于报告范围。
## 标注项目进度编辑与删除留痕（2026-10-25）

复用 `project_operation_audit`，`operation_type` 增加 `progress_edit`，保留原有 `progress_delete`；迁移脚本为 `tools/apply_annotation_progress_edit_audit_migration.py`，仅调整 `ck_project_operation_audit_operation` 约束，无新增列。未经单独授权不执行云端迁移。

`operation_source` 分别为 `progress_record_edit` / `progress_record_delete`。`project_snapshot` 保存 `record_part`（`progress` / `status_note`）、编辑前后 `before_progress_record` / `after_progress_record` 或删除前 `deleted_progress_record`。快照包含记录 ID、正文、节点时间、原创建人与更新时间；新快照时间明确携带 `+08:00`。审计操作人及操作时间沿用既有字段。

状态变更说明删除只清空说明，不删除状态节点或改变当前状态；普通进度删除后从审计重建只读占位和历史入口。所有有项目查看权限的登录用户可编辑、删除项目进度记录及查看其留痕，不授予其他项目管理权限。读取既有删除审计兼容旧无时区时间，按项目既有 UTC+8 本地时间解释，不回写历史值。


## 笔译项目安排与今日任务（2026-10-25）

### translation_project_arrangement

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid PK | 人员任务 ID |
| project_id | uuid FK | 笔译母项目，项目删除时级联删除 |
| assignee_id | uuid FK | 被安排人员，禁止删除引用人员 |
| assigned_by | uuid FK | 安排人 |
| content | text | 可修改的具体任务，必填 |
| work_date | date | 安排日期；默认使用工作报告 UTC+8 七点换日业务日 |
| estimated_minutes | integer | 预计需要时间，0 表示未填，最大 1440 分钟 |
| actual_minutes | integer | 实际花费时间，完成时取已验证报告耗时 |
| status | varchar(20) | pending 待进行、in_progress 进行中、completed 已完成 |
| revision | integer | 更新及完成请求必须携带的乐观锁版本 |
| created_at / updated_at / completed_at | timestamptz | 业务时刻，接口按 +08:00 序列化 |
| report_item_id | uuid nullable | 完成时创建的日报明细 ID；报告重写后通过 metadata.arrangement_id 追溯 |

索引：assignee_id + work_date；project_id。完成任务必须使用完整工作报告行校验，禁止直接设置 completed；任务状态与追加报告在单事务中提交。报告行以 manual 来源存储，source_id 为任务 ID，display_metadata.source 为 project_arrangement，带 arrangement_id、order_no、project_type 及稳定反馈键。陈旧报告编辑窗口或重新汇总不得丢弃该来源的现有记录。已确认日报先撤回才能继续追加，不自动撤回或修改已确认报告。

查看他人任务严格复用工作报告 receiving_rules / sender_ids_for_rules，按当前部门成员关系解析，不因项目写权限、统计权限或超级管理员身份扩大个人任务查看范围。项目列表中的项目安排仅供具有 projects:read 的账号查看，修改安排需 projects:write；本人可填写用时、更新执行状态，只有本人可完成并录入自己的工作报告。

迁移入口：tools/apply_project_arrangement_migration.py。仅显式执行，无启动自动迁移；执行云端结构调整须另行确认。

### translation_arrangement_plan（项目安排执行顺序）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| project_id | uuid PK / FK | 笔译项目；同项目全部安排批次共用执行顺序 |
| ordered_task_ids | json | 按执行先后保存任务 UUID 字符串，新安排追加末尾 |
| revision | integer | 方案并发版本，排序必须匹配所见版本 |
| updated_by | uuid nullable | 最近修改人 |
| updated_at | timestamptz | 最近修改时刻，接口按 +08:00 输出 |

### translation_arrangement_history（不可覆盖的安排快照）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid PK | 历史记录 ID |
| project_id | uuid FK | 笔译项目 |
| revision | integer | 与 project_id 组成唯一约束的历史版本 |
| operation | varchar(30) | assign 新增安排、edit 修改内容/状态/用时、reorder 调整顺序、complete 完成并入报告、baseline 已有安排首次快照 |
| actor_id / actor_name | uuid / varchar(255) | 操作人及姓名快照 |
| before_snapshot / after_snapshot | json | 前后项目状态、有序任务明细、安排人、日期、内容、状态和用时 |
| created_at | timestamptz | 操作时刻，接口按 +08:00 输出 |

索引：project_id + created_at。历史通过新增快照保存，不提供编辑或删除历史接口。第一次修改旧安排时补录 baseline，不伪造此前无法追溯的操作。

安排、修改、完成与排序先锁定项目；快照和变更在同一事务提交。排序必须提交全部任务 ID，拒绝遗漏、重复、跨项目及过期版本。个人今日任务返回步骤、姓名、状态和 ID 组成的顺序，不随序列返回其他人的任务内容。

项目状态新增 arranged（已安排），沿用现有字符字段，无须变更旧表。保存新安排时仅将前期状态改为已安排，不覆盖暂停、取消、交付等后续状态。历史安排不做批量状态改写。

迁移：tools/apply_arrangement_history_migration.py，仅创建上述两张新表，不修改原表或已有业务记录；按用户 2026-10-25 长期授权，执行前后醒目提示。

### personal_daily_task（自行填写的今日任务）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid PK | 自主任务 ID |
| user_id | uuid FK | 填写人，仅本人可编辑和完成 |
| work_date | date | 安排日期，默认沿用工作报告 UTC+8 七点换日业务日 |
| report_row | json | 任务类型、具体任务、项目身份、工作量及单位等填写内容；完成前允许暂不填工作量、单位和耗时 |
| estimated_minutes / actual_minutes | integer | 预计和实际分钟数，0 表示未填写，范围 0～1440 |
| status | varchar(20) | pending、in_progress、completed |
| revision | integer | 编辑、完成时的乐观锁版本 |
| report_item_id | uuid nullable | 完成时新增的工作报告明细 ID；报告重写后通过 metadata.personal_task_id 追溯 |
| created_at / updated_at | timestamptz | 创建及修改时刻，接口按 +08:00 输出 |

索引：user_id + work_date；状态及用时有 CHECK 约束。自行填写不改变项目的人员安排、执行顺序或项目状态。项目类型关联由统一项目身份目录选择，服务端核验类型和项目 ID，并带出规范订单号与项目名称。其他字段由人员填写。

个人任务完成与追加完整工作报告使用共同事务帮助函数，表单缺项、报告已确认或保存失败时不标记完成。报告来源为 manual，metadata.source=personal_daily_task，带 personal_task_id 和稳定反馈键；陈旧报告编辑器和重新汇总不得丢弃这类记录。

今日任务与分派任务通过数据库 UNION 统一分页、统计；查看他人任务沿用工作报告查看范围与部门筛选规则。默认今日查询包含此前未完成事项，显式日期范围查询严格按安排日期取值且包含已完成任务。昨日、前日为单日，上周和前一周为周一至周日的上一个、上上个自然周。

今日任务表单允许所有人员新增一行或多行，不要求已有分派任务。`POST /project-arrangements/personal-batch` 每次接收 1～100 行；所有行完成类型、项目关联校验后统一事务保存，任一行无效不创建任务。各行独立计时、编辑和完成，保存时保留项目继承值并移除表单内父行引用，不新增表或字段。

工作报告与任务查看共用规则；Lulu（lulu）、Ethan（ethan）使用赵震锋（williamzhao）当前生效的查看规则，包括个人规则优先级，并具有相同的报告统计及沟通查看能力。停用或删除的账号不生效。设置修改仍仅限赵震锋，界面标题统一为“工作报告与任务查看设置”；不改写已有规则数据。

迁移：tools/apply_personal_daily_task_migration.py，仅创建新表及必要索引、约束，不修改旧表或已有业务数据；按用户长期授权在执行前后醒目提示。

### monthly_shift_plan（月度班次安排，2026-10-25）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| month | date PK | 月份首日；界面与接口月份为 YYYY-MM，按 UTC+8 日历月份计算 |
| assignments | json | user_id、department、shift 数组；同一人员每月仅一项，均经后端校验 |
| revision | integer | 整月乐观锁版本，调班及撤销均检查版本后统一事务保存 |
| updated_by | uuid | 最近调整人 |
| updated_at | timestamptz | UTC+8 操作时间，接口显式 +08:00 |

排班管理归入侧栏“人事管理”，仅在用且未删除的行政与财务部成员可读写，包括当前跨部门名册及部门别名；超级管理员角色不绕过部门限制。工作台“排班安排”接口仅返回本人班次，无他人选择参数及编辑入口。六个排班行组：客户/销售部、HR部、项目部（翻译+标注）、排版部、IT部门、行政与财务部；每周、每月班次及周末值班均包含行政与财务部。客户与销售仅在本模块合并显示，不改组织架构、部门筛选或已有人员归属。班次存储保留全部工作时段，客户部居家晚班包括 21:00–23:00；不推断周末、节假日或请假制度，不改旧日排班数据。

迁移：tools/apply_monthly_shift_migration.py，仅创建新表，不修改旧表及已有业务记录。默认展示下月；快捷上月、本月按 UTC+8 当前日历月份定位。历史月份独立保存，切换月份不复制或覆盖其他月份。

### translation_arrangement_instruction（项目安排共同说明，2026-10-25）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| project_id | uuid PK/FK | translation_project.id，项目删除时级联删除 |
| content | text | 本项目所有被安排人员可见的共同说明；最多 10000 字 |
| revision | integer | 共同说明独立乐观锁版本 |
| updated_by | uuid | 最近编辑人 |
| updated_at | timestamptz | UTC+8 编辑时间 |

说明与每个人的具体任务分别保存。批量安排可在同一事务中保存说明和个人任务；说明版本冲突则全部不提交。修改共同说明须有 projects:write，使用与任务编辑一致的项目锁顺序，并记录安排历史的 before/after 快照。今日任务及有权查看任务的人可查看共同说明；完成任务加入工作报告时，仍以个人任务内容作为“具体任务”，不以共同说明代替。历史快照只在项目级保存说明，避免在每个任务中重复存储。旧任务无说明时返回空文字，无历史内容回填。

迁移：tools/apply_arrangement_instruction_migration.py，仅新建说明表，不修改已有任务表结构或业务记录；执行前后按长期授权醒目提示目标与结果。

### weekend_duty_plan（周末值班安排，2026-10-25）

仅行政与财务部可读取、调整，与 monthly_shift_plan 独立存储。由 tools/apply_weekend_duty_migration.py 幂等创建；启动不自动建表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| month | date，主键 | 所属月份第一天，如 2026-11-01 |
| assignments | JSON | 数组项含 user_id（UUID文本）、department（参与排班分组代码）、date（YYYY-MM-DD） |
| revision | integer | 乐观锁版本，空月为0，首次保存为1，后续递增 |
| updated_by | UUID | 最近调整人，复用现有账号目录 |
| updated_at | timestamptz | UTC+8 当前时刻，接口明确携带 +08:00 |

覆盖当前月所有周六及周日；不将该功能当作法定节假日安排或调休规则，节假日安排暂为待开发。参与分组沿用班次安排：客户/销售、HR、项目（翻译及标注）、排版、IT。相同人员可安排不同日期，每人同日只能出现一次，月份必须匹配；保存校验行政权限、当前参与人员名单、版本与日历范围，锁定月度行，并以月主键处理并发首次创建。停用人员的原安排可保留或移除，不能新增安排。左侧次数为本月右侧出现次数，含0次筛选及各次数人数，跨部门同人统计去重。左侧拖入为增加该日，右侧拖动为移动该次，拖回左侧只撤销对应日期；不修改既有班次表。

接口 GET/PUT /monthly-shifts/weekend-duty?month=YYYY-MM。GET包含 dates、departments、assignments、revision、ready、updated_at；PUT需携带 revision 和完整 assignments，冲突返回409。组织归属不随排班展示分组改变。

### weekly_shift_plan（每周班次安排，2026-10-25）

按香港时间日历周（周一至周日）单独保存，与既有 monthly_shift_plan、weekend_duty_plan 独立。管理入口默认每周安排，本周/上周/下周和月度快捷按钮默认收起、可展开；本人只读视图同步支持每周与月度选择，不混用或自动覆盖历史月度安排。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| week_start | date，主键 | 所属周的周一，跨月、跨年仍为同一条周记录 |
| assignments | JSON | 数组项 user_id、department、shift；同一人员每周只能安排一个班次，不同周可独立安排 |
| revision | integer | 版本，未创建为0；写入锁定周记录，冲突返回409 |
| updated_by | UUID | 最近调整人 |
| updated_at | timestamptz | UTC+8 当前时刻；接口携带 +08:00 |

GET/PUT /monthly-shifts/weekly?week=YYYY-MM-DD：行政与财务部可管理，输入周内任意日期归一至周一，响应包含 week_start、week_end、ready、revision、assignments、shifts、departments。GET /monthly-shifts/weekly/mine?week=YYYY-MM-DD：仅返回登录人自己的 assignment，不接受其他用户选择。参与部门及班次沿用 monthly_shift；停用人员旧记录可保留或移除，不允许新增无效人员。周与月保留各自版本及主键，不进行历史数据迁移。由 tools/apply_weekly_shift_migration.py 显式幂等建表，启动不自动迁移。


### fixed_shift_config（固定班次人员配置，2026-10-25）

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| id | integer PK | 单例配置键，业务固定为 1 |
| assignments | json | current 固定人员列表（user_id、department、shift，每人唯一）；versions 按 week_start/month_start 保留生效快照 |
| revision | integer | 乐观锁版本，防止覆盖其他管理员的修改 |
| updated_by | uuid | 最后设置的行政与财务部账号 |
| updated_at | timestamptz | UTC+8 业务更新时间 |

GET/PUT /monthly-shifts/fixed 仅允许在用行政与财务部成员访问。新增配置由 tools/apply_fixed_shift_migration.py 幂等创建，不修改既有表。固定班次按 UTC+8 当前日期应用于本周及以后周、本月及以后月：读取时合并到相同单元格，保存时服务端强制保留固定位置，员工只读视图同步生效。设置前的历史周期不受影响，已自动带入的历史周期按生效快照保留，不随之后改班或取消固定消失；停用或删除账号不再带入当前及未来周期。取消固定后，已保存的周期记录仍保留，未保存周期不再自动带入。周末值班不使用固定班次配置。启动不执行结构迁移。


### attendance_day / attendance_leave（旧版打卡兼容及现行请假，2026-10-25）

2026-10-28 起自动登录打卡已停用，以下登录打卡描述仅记录旧版字段来源。现行手动打卡及分段确认见 attendance_clock_session；旧已完成打卡不追溯重算。

`attendance_day`：id UUID 主键；user_id UUID 外键 app_user；day 业务自然日（UTC+8）；check_in / check_out timestamptz（首次电脑登录、首次下班按钮提交时间）；shift_snapshot JSON（打卡当日班次与各工作时段）；created_at timestamptz。唯一约束 uq_attendance_user_day(user_id, day)，日期索引 ix_attendance_day_date。重复登录和签退均不覆盖首次记录。

`attendance_leave`：id UUID 主键（同步旧 employee_leave 使用相同 id）；client_id UUID 唯一请求键；user_id UUID 外键 app_user；start_at / end_at timestamptz；reason text（1–500 字）；days JSON（逐日班次及班次内请假分钟快照）；created_at timestamptz。按 user_id/start_at/end_at 建索引。请假日期最多跨 31 天，时段不能重叠，必须至少覆盖一个有效工作班次；不计午休与班间休息。审批待开发，保存即生效。

接口 /attendance/today、/check-out、/leave/preview、/leave、/mine 只处理本人；/attendance/report 仅行政与财务部可读，姓名/账号关键词和组织部门范围同时用于明细、总数、人员累计及周期合计。统计按周一至周日或自然月。工作台“排班安排”更名“排班与考勤”，旧考勤页面只是空数据演示 UI，已替换；本迁移不删除其他现有业务表。

桌面端成功登录或有效会话次日重新进入系统（POST /attendance/arrival）时，由服务端时间生成上班打卡，校验 UA、Client Hints 及客户端设备类型（手机/平板不计）；登录失败不打卡。每日保留首次登录；没有有效班次不生成记录，并返回明确状态。登记失败不伪造成功，不影响正常登录。下班按钮必须成功提交事务并重读后才返回打卡成功；手机禁止签退。跨午夜最多取前一天未签退记录，自然日期独立于工作报告 07:00 规则。

班次优先取每周安排（含固定班次），其次月度；仅节假日/调休日历中的工作日或已安排周末值班的日期统计，无班次不推算迟到。未知年份日历明确报错。迟到时长为缺席的班次工作分钟减 15 分钟宽限，扣除合法请假与休息，超过才算一次；尚未签退不计算加班。加班为实际打卡区间扣除午休 12:00–13:30、其他班间休息和请假后的出勤分钟，减去班次应工作分钟（已扣合法请假），负数取零。每条记录、个人周/月和管理汇总使用同一计算函数。上班班次快照不受后续排班编辑影响。

请假与旧 employee_leave、全体在用未删除人员的业务铃铛通知、逐人私聊会话消息在同一事务落库，失败全部回滚，幂等重试不重复群发；提交后才 WebSocket 提醒。通知正文含请假人、时段、时长、原因。新请假暂不允许从旧管理入口改/删，避免通知与快照不一致。新表初始化使用 tools/apply_attendance_migration.py 显式幂等执行，不启用启动自动迁移。
## 资源开拓自定义字段（2026-10-26）

字段定义复用 `resource_development_option`，`kind=custom_field`、`name` 为名称（最多100字），不修改选项表结构；同名忽略大小写复用，最多100个字段。新建 `resource_development_custom_value`：`record_id` UUID 与 `field_id` UUID 为联合主键，分别外键指向开拓记录与选项表，均 ON DELETE CASCADE；`value` TEXT 非空默认空串，单字段最多20000字。通过 `tools/apply_development_custom_fields_migration.py` 显式幂等初始化，启动自动迁移保持关闭。

录入接口 `custom_fields` 为字段 UUID 到文本的映射；未提交字段保留旧值，显式空串清空。值与主记录同事务保存，记录到现有 `resource_development_audit`（`entity_type=record_custom_fields`），非授权人员的自由文本按受限内容展示。字段设置使用 `custom_field:<UUID>` 独立列；自定义资源账号使用 `custom_account:<小写名称>` 独立列，从已登记账号中只读汇总名称，不迁移历史账号。两类动态列都按本人或代录权限进行值筛选。

## 人才路径窗口修改记录（2026-10-26）

`talent_path_change`：`id` UUID 主键；`person_id` UUID 非空外键指向 `resource_person.id`（ON DELETE CASCADE）；`actor_id` UUID 可空外键指向 `app_user.id`（ON DELETE SET NULL）；`actor_name` VARCHAR(255) 非空保存操作人姓名快照；`changes` JSON 非空，按字段键保存 `{before, after}`；`created_at` TIMESTAMP 非空，使用业务 UTC+8 本地时间生成，接口带 `+08:00`。索引 `ix_talent_path_change_person_time(person_id, created_at, id)`。使用 `tools/apply_talent_path_history_migration.py` 显式幂等创建，不启用启动自动迁移。

路径窗口 PATCH `/talents/{id}/path-fields` 只允许人才编号、姓名、三种区域信息、路径及既有联系方式字段；`changes` 与 `expected_values` 字段集合须相同，逐字段核对原值防止并发覆盖，仅写入实际改动并与修改记录同事务提交。联系方式编辑及历史明文继续仅超级管理员可用，非授权用户历史值遮罩。GET `/talents/{id}/path-history` 分页查看本窗口自功能启用后的修改记录，不生成历史补记。

## 资源开拓扩展账号（2026-10-26）

新增表 `resource_development_resource_contact`，以 `record_id`（UUID）为主键及指向 `resource_development_record.id` 的外键，删除记录时级联删除扩展账号。`whatsapp` 为 VARCHAR(100)，非空默认空串；`custom_accounts` 为 JSON，非空默认空数组，元素为 `{name, value}`，名称最多 50 字、账号最多 100 字，每条开拓记录最多 30 个自定义账号，名称忽略大小写去重。旧客户端未提交时保留既有值，显式空值清空。保存与开拓记录处于同一事务，修改记录写入现有审计表（entity_type=`record_contacts`）。权限与资源手机、微信号一致；无权访问时账号值遮罩，账号检索限本人或有代录权限者。原记录表不增加列，不更改历史数据。使用 `tools/apply_resource_development_contacts_migration.py` 显式幂等初始化，不在启动时自动迁移。

人才总库“路径登记”复用 `resource_person.resume_path`，去除首尾空格、制表、换行及全角空格后非空为“有”，NULL、空串及纯空白为“无”；不检查文件或 UNC 的实际存在性，无结构变更。接口 field_filters 字段 `resume_path_registered`，布尔 eq，统一用于列表与总数。

## 资源需求三类发送说明（2026-10-26）

复用 `resource_request.request_content` JSONB 的 `dispatch_notes` 对象；`circle`、`post`、`development` 分别保存发圈需求、发帖需求、资源开拓需求管理的可选说明，每项最长 10000 字，默认空字符串，无新增表、列或数据库迁移。旧客户端未提交的说明保留原值，显式空字符串清空对应说明。发送批次继续冻结完整 `request_content` 快照，接收人查看本次对应类型的说明，后续修改不回写历史通知。


### chat_discussion_mention（讨论提及关系，2026-10-27）

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| message_id | BIGINT，联合主键，外键 | chat_discussion_message.id；随消息删除级联 |
| user_id | UUID，联合主键，外键 | 被提及的有效用户；发送者自动排除 |
| user_name | VARCHAR(255) | 发送时的被提及姓名快照 |
| is_all | BOOLEAN | 是否由 @所有人 展开；仅当前会话有效成员 |
| notification_id | UUID，可空、唯一、外键 | 对应 app_notification.id；通知删除后置空 |

索引：ix_discussion_mention_user_message(user_id, message_id)。发送时按显式选择记录提及，并对正文中明确的 @姓名 补齐唯一匹配的有效会话成员。讨论发送者确认仅作为文字发送时，skip_inline_mentions 可关闭补齐，已选人员仍保留。正文不能自动邀请群外人员或触发全体提醒。撤回消息不进入 @我 和未读统计。通知类型 discussion_chat_mention 归入聊天提醒。项目群及私聊沿用 chat_project_mention，并在消息 event_data.mention_all 标记全体提醒。


### 讨论消息操作与总结来源（2026-10-27）

- `chat_discussion_message_action`：复合主键 `message_id`（讨论消息 bigint 外键）、`user_id`（用户 UUID 外键）；`user_name` 为人员快照，`favorited_at`、`acknowledged_at` 为 UTC+8 带时区时间。收藏按用户隔离，收到回执仅当前会话成员可读。
- `chat_discussion_issue_source`：`issue_id` 为总结 UUID 主键及外键，`room_id` 为会话 UUID（索引），`message_id` 为讨论消息 bigint 外键，`category` 为收录类别；`message_id + category` 唯一，防止重复保存。保留既有总结来源枚举结构不变，讨论来源通过此表识别，接口返回真实 `discussion` 来源及消息编号。聊天撤回后保留已保存总结快照，但跳转原消息受当前成员权限和撤回状态约束。
- 迁移：`tools/apply_discussion_actions_migration.py` 仅幂等创建上述新表及必要约束、索引，不更改已有表。


### 项目技术需求（2026-10-27）

- `annotation_technical_room`：`project_id` 为标注项目 UUID 主键/外键，每项目一个独立技术会话；`room_id` 为独立讨论分类 UUID 唯一外键。`requirements` 是可编辑的需求汇总，`revision` 为乐观锁版本；`created_by/updated_by`、`created_at/updated_at` 记录人员与 UTC+8 带时区时间。默认加入点击者、当前项目经理、黎涛/黄萌/伟豪/赵震锋以及 IT 部全体现有有效员工；额外人员从有效员工目录多选。实际访问仍校验讨论成员。
- `annotation_technical_append`：`id` UUID 主键；`room_id` 技术会话 UUID 外键，`request_id` 与会话联合唯一，`message_id` 为来源讨论消息 bigint 外键，`created_by/created_at` 记录加入人和 UTC+8 时间。追加请求重试不重复写入；不同段落之间使用空行。
- 迁移 `tools/apply_technical_requirements_migration.py` 仅幂等创建上述两表及必要索引、约束，不修改已有表。

### 聊天电脑在线共享心跳（2026-10-28）

- `chat_desktop_heartbeat`：`user_id`（UUID）、`client_id`（UUID）组成主键，每个电脑页面独立租约；`sequence` 为递增请求序号，防止乱序心跳覆盖退出状态；`active` 表示页面是否主动结束；`last_seen_at` 为服务端生成的 UTC+8 带时区心跳时间，设时间索引。
- 电脑端独立 HTTP 心跳每 25 秒上报，WebSocket 心跳及恢复前台可触发补报；最近 120 秒内任何一条有效电脑租约或当前进程实时电脑连接存在即显示在线。已观察租约全部失效显示离线；从未观察或共享表未初始化时显示未知。手机不写入电脑租约。
- `tools/apply_chat_presence_migration.py` 幂等创建新表与索引，不修改已有表及业务数据；常驻服务不自动迁移。
- 2026-10-28 检测补充：后端自动从已鉴权的电脑 WebSocket 连接采集共享租约，建立、存活检查、断开分别更新，不要求旧前端实现 HTTP 心跳；Uvicorn 协议层 ping/pong 持续核对连接。独立 HTTP 心跳仍提供补偿，页面 pagehide 与退出登录前通过 keepalive 上报结束；每个连接/页面独立编号，关闭其中一个不使其他在线连接离线。无任何采集来源时仍为未知，不用登录时间、排班或未读状态推算电脑在线。


### weekly_shift_publication（周班次已同步快照，2026-10-28）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| week_start | date，主键 | 自然周周一；跨月周共用同一主键 |
| assignments | JSON | 已同步的人员、部门、班次及固定标记；不叠加实时草稿或固定配置 |
| revision | integer | 同步版本，从1递增 |
| draft_revision | integer | 本次同步所对应的 weekly_shift_draft.revision |
| editing_enabled | boolean | 是否已点击“同步后修改”；同步完成后关闭 |
| published_by | UUID | 同步操作人 |
| published_at | timestamptz | 实际同步时间，接口明确为 UTC+8 |

weekly_shift_plan 保留既有字段和兼容公开语义；行政管理草稿独立保存在 weekly_shift_draft，只有手动同步才更新旧公开表。停止操作400毫秒后保存草稿；GET /monthly-shifts/weekly/overview 与 /weekly/mine 只读取本快照，未同步的周返回空安排。固定配置变更只影响管理草稿，不自动更新已同步快照。考勤周安排同样读取已同步快照。同步成功后向全部在用人员广播 weekly_shift_published，工作台按所查看周期刷新，无新增高频轮询。

### weekly_shift_audit（周班次修改记录，2026-10-28）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID，主键 | 修改记录标识 |
| week_start | date，非空 | 所属自然周周一 |
| action | varchar(32) | draft_save、enable_edit、publish、copy、move、swap |
| revision | integer | 当时的草稿版本 |
| publication_revision | integer，可空 | 对应同步版本；为空表示尚未同步，不对普通人员公开 |
| changes | JSON | 人员姓名与逐人修改前后部门、班次、固定标记；不含请假详情 |
| actor_id / actor_name | UUID / varchar(255) | 操作人与当时姓名快照 |
| created_at | timestamptz | 实际操作时间，接口 UTC+8 |

索引 ix_weekly_shift_audit_week_time(week_start, created_at)。修改记录按周分页；行政人员可查看未同步记录，全部人员工作台仅可查看 publication_revision 非空的记录。POST /weekly/sync 校验草稿版本、同步版本和固定配置版本；POST /weekly/enable-edit 开启同步后修改。草稿无实质变化不重复递增版本或写审计。复制、转移、互换仅改变草稿，必须再手动同步。

tools/apply_weekly_shift_publication_migration.py 只幂等创建 weekly_shift_draft、weekly_shift_publication、weekly_shift_audit 三张新表及其索引；不改变旧表、不初始化发布现有排班，不在服务启动时迁移。

### weekly_shift_draft（独立周排班草稿，2026-10-28）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| week_start | date，主键 | 周一，跨月共用 |
| assignments | JSON | 尚未发布的排班草稿，不供工作台读取 |
| revision | integer | 草稿乐观锁版本；首次从旧公开表编辑时沿用其基线再递增 |
| updated_by | UUID | 最近草稿修改人 |
| updated_at | timestamptz | UTC+8 实际修改时间 |

新草稿、复制、转移和互换均只写本表。尚无独立草稿时，管理端只读旧 weekly_shift_plan 作为编辑基线，不自动复制或改写历史记录。手动同步同时发布快照并更新旧公开表，以免尚未升级的工作台读取到未同步的编辑。同步新建草稿基线属于用户主动同步动作，不由迁移脚本执行。


### 周末值班独立保存与同步（2026-10-28）

四张新表由 tools/apply_weekend_duty_management_migration.py 幂等创建；不在启动时迁移，不初始化发布历史数据，不改变已有表结构。

| 表 | 字段 | 类型与语义 |
| --- | --- | --- |
| weekend_duty_draft | month / assignments / revision | date 主键（每月首日）/ JSON 逐人逐日安排与固定标记 / integer 乐观锁版本 |
| weekend_duty_draft | updated_by / updated_at | UUID 最近修改人 / timestamptz UTC+8 实际时间 |
| weekend_duty_publication | month / assignments / revision / draft_revision | date 主键 / JSON 同步时完整快照 / integer 同步版本及对应草稿版本 |
| weekend_duty_publication | editing_enabled / published_by / published_at | boolean 同步后锁定、点击“修改”解锁 / UUID 同步人 / timestamptz |
| weekend_duty_audit | id / month / action / revision / publication_revision | UUID 主键 / date 月份 / varchar(32) draft_save、enable_edit、publish、copy、move、swap / integer 草稿版本 / nullable integer 同步版本 |
| weekend_duty_audit | changes / actor_id / actor_name / created_at | JSON 姓名与修改前后部门、日期、固定标记 / UUID / varchar(255) / timestamptz |
| weekend_duty_fixed_config | id / assignments / revision / updated_by / updated_at | integer 主键1 / JSON current 与按 effective_from 记录的 versions / integer 配置版本 / UUID / timestamptz |

索引 ix_weekend_duty_audit_month_time(month, created_at)。固定配置的 weekdays 使用 Python 周序号5（周六）、6（周日），配置自香港时间当天生效。旧日期沿用相应历史配置。固定生成结果只影响管理端待同步内容；工作台和考勤只读取 publication 快照。

停止操作400毫秒后 PUT /monthly-shifts/weekend-duty 只写独立草稿与私有审计，GET 保留无草稿时只读旧 weekend_duty_plan 的基线兼容。POST /weekend-duty/sync 校验草稿、发布与固定配置版本后更新快照及旧公开表，并广播 weekend_duty_published；同步后表单锁定，POST /weekend-duty/enable-edit 开启修改。修改记录随同步向全部在用人员公开，未同步审计仅行政可见。

POST /weekend-duty/transfer 将来源周六、周日对应到目标周六、周日。跨月时原子校验并锁定所有涉及月份与固定配置；只替换目标日期的非固定安排，保留其他日期和固定安排。操作本身不发布，需分别同步涉及的月份。


### attendance_clock_session（手动分段打卡及确认，2026-10-28）

由 tools/apply_attendance_clock_migration.py 仅创建新表，不改变 attendance_day / attendance_leave，不回填历史数据。上班打卡由本人阅读早餐提示后主动完成；登录与 /attendance/arrival 不再写入上班打卡。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID 主键 | 打卡段标识，下班确认必须传本人记录ID |
| user_id | UUID 外键 app_user.id | 所属人员，接口从登录身份取得 |
| day | date 非空 | UTC+8 上班打卡所属业务日期；跨日下班仍归此日 |
| segment | integer 非空 | 普通班次0；客户部居家白天0、晚间1 |
| check_in / check_out | timestamptz | 服务端实际时刻；重复点击保留首次值 |
| shift_snapshot | JSON | 打卡时班次、固定标记、完整时段和本段时段、clock_policy=manual-v1 |
| confirmations | JSON | 早餐提示确认、提前到达是否工作、早餐后打卡确认、晚餐选择、是否扣无效时间、分钟数和原因、确认时间；兼容本人主动延续的旧记录ID |
| created_at | timestamptz | UTC+8 创建时间 |

唯一约束 uq_attendance_clock_segment(user_id,day,segment)，索引 ix_attendance_clock_user_day(user_id,day)。服务端按人员事务锁串行处理，不能代他人打卡，手机端不得上下班打卡。未填写必需的是/否确认不得签退。

客户部居家班次白天包含10:30–12:00、13:30–18:00，晚间21:00–23:00单独打卡；两段不得重叠，第一段签退且预定结束后才能开始第二段。所有班次（含居家及居家加班）签退超过原考勤日18:50均须本人确认晚餐；有则扣20分钟，无则不扣，18:50整及之前不扣，同一天最多一次；跨日以原考勤日为准，补卡以实际应补下班时间为准。

提前于本段预定开始的有效时间，仅在本人签退确认已工作时计加班。加班排除午休、班间休息和请假。确认早餐前打卡则抵扣15分钟并记违纪一次。居家无效时间必须填写正数分钟及说明，从加班扣除。每日净额允许负值，用于同人同自然月抵扣；月累计最低0，尚余抵扣单独显示，不抵扣他人或跨月累计。原额、早餐、晚餐、无效时间和净额在查询时逐项返回，不隐藏抵扣过程。

新旧记录按人员日期去重；旧已完成记录保留原有计算语义，无确认数据不追溯补扣。旧未签退记录仅在本人主动打卡事务中延续并保留来源ID。个人 GET /attendance/mine 仅使用当前登录人ID；公司 GET /attendance/report 使用行政权限。两者共用计算，无自动绩效扣款动作。


### employee_employment（人员入职时间及年度年假额度来源，2026-10-28）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| user_id | UUID 主键、外键 app_user.id | 人员唯一对应，不修改 app_user 既有表结构 |
| hire_date | date 可空 | 组织架构—人员管理的“入职时间”，纯 UTC+8 业务日期；缺失不推定 |
| updated_at | timestamptz 非空 | 最后修改实际时刻，使用 UTC+8 业务时钟 |

由 tools/apply_employee_employment_migration.py 幂等创建新表，只创建新表及必要主外键，不回填现有人员入职日期。人员新增、编辑时与 AppUser 的变更共用事务；不传 hire_date 保持现值，显式 null 清空。仍遵循 system:users:write 权限。

现行公司年假额度规则：6月30日及以前入职，首年1天；7月1日起入职，首年0天，次年1月1日先获得1天且只发放一次。所有人员此后每满一个入职周年，再过3个月增加1天；除上述首次元旦发放外，不按每年1月1日重复增加。先计算周年日期，再顺延3个月；若目标月无对应日则取月末，闰日非闰年周年取2月末后再顺延。上限10天；未来尚未入职时0天；缺失日期时返回 null 并提示填写。

例如2025-06-30入职，2026-09-29额度1天，2026-09-30额度2天；2025-07-01入职，2026-09-30额度0天，2026-10-01额度1天。额度为年度可享天数，不代表扣除已休年假的余额，未从普通请假原因文字猜测年假使用量。

人员接口以批量读取补充 hire_date、annual_leave_year、annual_leave_days、annual_leave_next_increase；年假额度为按业务日实时推导的只读字段，不另存可被修改的计数。考勤个人接口只带当前人员额度，公司接口在权限内按人员返回。当前年份按当前 UTC+8 业务日计算，历史年度按该年12月31日计算。界面规则说明与表单即时预览采用同一算法，覆盖月底、闰年、首年、周年延迟及封顶边界。


### home_office_qualification / home_office_application / home_office_annual_usage（居家办公，2026-10-28）

三张新表由 tools/apply_home_office_migration.py 幂等创建，不改变已有表，不初始化历史居家天数。资格申请和日期申请只保存待审批并通知，审批操作待开发。

| 表 | 字段 | 类型与语义 |
| --- | --- | --- |
| home_office_qualification | id / client_id / user_id | UUID 主键 / UUID 唯一幂等标识 / UUID 外键 app_user |
| home_office_qualification | reason / status / approver_id / created_at | Text 必填理由 / varchar(24) pending / UUID 指定总经理 / timestamptz |
| home_office_application | id / client_id / user_id | UUID 主键 / UUID 唯一幂等标识 / UUID 外键 app_user |
| home_office_application | requested_date / reason / status / created_at | date 每次1个工作日 / Text 可选说明 / varchar(24) pending / timestamptz |
| home_office_annual_usage | user_id / year | UUID 外键 app_user + integer 联合主键 |
| home_office_annual_usage | used_days / revision / history | integer 普通居家系统外历史天数，可0，可据实记录超额 / integer 乐观锁 / JSON 补录前后、原因、操作人及UTC+8时刻 |
| home_office_annual_usage | updated_by / updated_at | UUID 外键 app_user / timestamptz |

| 表 | 字段 | 类型与语义 |
| --- | --- | --- |
| home_office_application_restriction | user_id | UUID 主键，外键 app_user。未登记时按现行资格及额度规则申请 |
| home_office_application_restriction | restricted | boolean。行政与财务部暂停或恢复该人员新的普通居家办公资格及日期申请 |
| home_office_application_restriction | updated_by / updated_at | UUID 外键 app_user / timestamptz。记录最近一次操作人及时间 |
| home_office_quota_reduction | user_id / year | UUID 外键 app_user + integer 联合主键。行政与财务部可维护当年与下一年 |
| home_office_quota_reduction | days / reason | integer 0～12，0 表示取消调减 / text 记录调整理由。年度上限最低为 0 天 |
| home_office_quota_reduction | updated_by / updated_at | UUID 外键 app_user / timestamptz。记录最近一次操作人及时间 |

索引 ix_home_office_qualification_user(user_id,created_at)、ix_home_office_application_user_date(user_id,requested_date)，唯一约束 uq_home_office_user_date(user_id,requested_date)。按人员事务锁串行校验，年度补录与申请使用相同锁，不能通过并发越过额度。

资格：按入职日期顺延日历月，满3个月可提交资格申请，理由必填，批准人为行政与财务部职务“总经理”的赵震锋；满6个月自动有资格。资格申请待审批不视为获批，满6个月自动资格不依赖审批状态。缺入职日期提示填写，不推定资格。tools/configure_home_office_approver.py 仅按用户明确指令配置赵震锋的行政与财务部总经理职务，先唯一匹配在用姓名与行政与财务部，保留其他部门成员、主部门及职务，不更改系统角色。

普通居家额度：按自然月最多2次、自然季度4天、自然半年8天、自然年最多12天，待审批和已批准申请均占用额度。自然季度为1–3月、4–6月、7–9月、10–12月，半年为1–6月、7–12月。年度额度按入职满3个月之后在该年剩余月份折算：一个月覆盖至少20个日历日计1天，不足20日不计；完整年度最多12天。多个上限同时达到时全部提示并阻止新增申请。用户已明确自然年口径，不附加滚动12个月上限。

年度占用＝行政补录的普通居家系统外历史天数＋系统内待审批/已批准日期申请。补录不得重复包含系统已有日期申请，不包含公司要求居家加班；只有年度总数时不编造月、季度或半年分配。当前年度未补录时不能申请，须先登记实际数（含0天）；未来尚未发生的年度按历史数0预留申请。历史超额可据实补录，后续申请一律禁止。补录只允许行政与财务部编辑当前年，记录每次修改，提交后推送 home_office_usage_changed 刷新本人工作台。个人接口只读本人，行政接口可看全体及最近500条申请。

普通有居家申请的日期，打卡快照标记 home_office_day；包括待审批日期也要求签退真实工作声明，但不因此授予资格或批准申请。客户部居家晚班仍两段；其他普通居家按原班次，签退可填写扣除无效分钟及原因。

### 公司要求居家加班（attendance_clock_session.segment=2）

独立类型 work_mode=company_home_overtime，无需居家资格或普通居家申请，不写 home_office_application，不占上述月、季度、半年、年度及补录额度。打卡快照 overtime_only=true、home_office_day=true，实际已打卡时间扣除午休、请假及本人确认的无效时间后计加班；早餐前打卡仍执行既有15分钟抵扣及违纪规则。公司居家加班不出现“提前到达公司”确认，不借用普通居家日期审批状态。

同一日一组独立上下班打卡，不能与尚未结束的普通打卡同时开始，重复点击保留首次时刻。日报统计按实际时刻排序并保留普通班次身份，详细分段明确标识公司要求居家加班。人事管理居家区域另列公司要求居家加班打卡记录，不混入普通居家次数。

### attendance_delay_start（延迟上班申请，2026-10-28）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id / client_id | UUID 主键 / UUID 唯一 | 申请与幂等标识 |
| user_id | UUID 外键 app_user | 申请人，取当前登录身份 |
| requested_start | timestamptz | 预计上班时刻，接口必须带时区并转换为UTC+8 |
| reason | Text | 必填事由 |
| created_at | timestamptz | 实际申请时刻 |

索引 ix_attendance_delay_start_user_time(user_id,requested_start)。tools/apply_attendance_delay_start_migration.py 仅幂等创建本表，不改变其他表。手机和电脑可申请；提交与全体在用人员的业务铃铛、私聊通知同事务，失败回滚，成功提交后才推送；重试不重复通知。沿用请假全体通知通道。没有定义新的延迟批准流程，申请只留档，不自动改变原班次或免除迟到；本人及权限内公司考勤明细显示申请理由和预计时刻。

排班考勤移动端写入仅允许请假、延迟上班申请；打卡、居家资格、普通居家申请、年度补录及排班写入在服务端阻止手机请求。手机可查看有权限的只读信息。

### 人才联系资料与企微群状态

- 现有 `resource_person.wechat_groups` 继续保存原多行群名，界面名称改为“所在企微小群”，不自动重分类或改写历史文本。
- `resource_person.wecom_large_groups` TEXT 可空：所在企微大群，接口最多 4000 字，多行手动填写。
- `resource_person.residence_timezone` VARCHAR(12) 可空：人才所在地固定 UTC 偏移，如 `UTC+8`、`UTC+5:30`、`UTC+5:45`，范围 UTC-12 至 UTC+14。不修改业务时间或日志的 UTC+8 规范，不推断未登记人才时区。
- `resource_person.contact_availability` VARCHAR(30) 可空：`anytime` 随时可联系、`morning` 上午、`afternoon` 下午、`evening` 晚间、`weekday_daytime` 工作日白天、`weekend` 周末、`appointment` 需提前预约。单选、允许清空，按人才所在地时区理解，不推算具体钟点。
- 详情响应 `wecom_small_group_status` / `wecom_large_group_status` 只读派生，分别通过开拓记录 `person_id` 及归档来源关联读取 `group` / `group_large` 最近跟进状态；历史 `已邀进群` 映射为 `已拉群`。无关联记录返回空；有关联但无该渠道跟进则显示未处理。未知历史状态只显示自定义状态，避免泄露原文。不开辟状态副本，不反向修改开拓记录及业绩。
- 使用 `tools/apply_talent_contact_profile_migration.py` 幂等新增三个可空字段及 `ck_resource_person_contact_availability` 检查约束，保留所有现有值，不接入启动自动迁移。云端已有表结构调整须单独授权。

### 人才商务与结算

新增独立表 `talent_settlement`，不增加人员主表字段：`person_id` UUID 主键及外键指向 `resource_person.id`（ON DELETE CASCADE）；`revision` INTEGER 非空从 1 递增；`bank_account`、`paypal_account`、`payoneer_account` VARCHAR(255) 可空，保留前导零及原始账号；`wechat_payment_code`、`alipay_payment_code` TEXT 可空，沿用受权截图引用及长期业务截图存储；`invoice_available` BOOLEAN 可空（未登记/可开票/不可开票），`invoice_entity` VARCHAR(255) 可空（可开票时必填实际实体或名义）；`gig_platform_calculation` BOOLEAN 非空默认业务值 false，表示是否参与灵工平台计算，不在此功能中自动执行结算计算；`prices` JSON 非空、按用户顺序保存价格明细；`updated_by` UUID 可空外键指向 `app_user.id`（ON DELETE SET NULL），`updated_at` TIMESTAMP WITH TIME ZONE 非空，后端 UTC+8 生成。

价格明细每行：`id` UUID 稳定标识；`category` 为 `interpretation` 口译、`written_translation` 笔译、`annotation` 标注、`collection` 采集；`amount` 非负 Decimal，最多 18 位、6 位小数，JSON 保存十进制字符串；`unit` 非空、最多 50 字，提供系统既有次、条、工作小时、有效小时及字、千字、小时、天、秒、分钟、页、张、项目，可填写其他单位；`currency` 使用 CNY/USD/HKD/EUR/GBP。每档案最多 100 行，允许多条同类价格，不自动覆盖项目管理中的正式计价。

2026-11-03 价格明细扩展沿用同一 `prices` JSON，不增加人员主表列，不改变物理表结构：新增 `status`（`pending` 待核对、`confirmed` 已确认）、`price_type`（`fixed` 固定价、`range` 区间价、`negotiable` 可协商）、`amount_max`（与 amount 同精度）、`service_type`（translation 翻译、proofreading 校对、editing 编辑、lqa）、`language_pair`（最多500字）、`raw_text`（最多20000字）、`source_file` / `source_sheet`（各最多255字）、`source_row`（正整数）、`source_column`（最多50字）、`notes`（最多4000字）。范围上限不能小于下限；非区间报价不允许保留金额上限。

新增报价默认待核对且币种为空；待核报价至少提供金额或原始报价，允许暂缺价格类型、计价单位、币种。已确认报价必须填写价格类型、单位、币种，固定价必须有金额，区间价必须有上下限，可协商价格允许金额为空。缺少状态的旧价格按已确认固定价兼容；同时缺少状态和币种的旧记录沿用原有 CNY 默认语义，显式待核记录不得推断币种。旧价格经读取后原样保存，按兼容默认值比较，不制造无意义 revision 变更。

币种补充 BRL、IDR。单位新增 `month` 月、`character` 字（字符）、`per_word` 词、`source_word` 源文词、`target_word` 译文词、`per_thousand_words` 千词；原有 `word` / `thousand_words` 保留原“字/千字”口径，不能批量解释为英文词或换算价格。原报价、来源、说明及状态与金额一起读写并沿用结算资料权限保护；报价类型不代表自动启用人员专业能力。

主档新增/编辑请求 `settlement` 为可选嵌套对象；不传或为 null 时保留原结算资料。提供时与主档在同一事务内保存，使用 revision 防止旧表单覆盖。沿用人才联系方式查看权限；受限请求不能读取或改写结算资料，普通主档编辑不会清空结算资料。核重不自动合并收款信息，原档案资料保留。协议状态仅界面标记“待开发”，不保存虚构协议数据。

该表已按新表创建授权于 2026-10-29 在 William 对 `43.132.156.72:15432/xinshi_system` 完成初始化。`tools/apply_talent_settlement_migration.py` 幂等创建新表及 `ck_talent_settlement_revision`、`ck_talent_settlement_invoice_entity` 约束，不更改已有表、不回填历史数据、不接入启动自动迁移。

### 人才评价自动署名与修改历史

`talent_evaluation_change`：`id` UUID 主键；`person_id` UUID 非空外键指向 `resource_person.id`（ON DELETE CASCADE）；`group_key` VARCHAR(40) 非空评价分区键；`actor_id` UUID 可空外键指向 `app_user.id`（ON DELETE SET NULL）；`actor_account` VARCHAR(255) 非空保存实际登录账号快照；`before_values` / `after_values` JSON 非空保存分区内各评价字段的原值与新值；`created_at` TIMESTAMP WITH TIME ZONE 非空，后端生成 UTC+8 时间，接口明确携带 `+08:00`。索引 `ix_talent_evaluation_change_person_group_time(person_id, group_key, created_at, id)`。

记录人才分级、标注总体评价、配合度、守时度、音频标注、非音频标注、采集、口译、笔译及三类专业能力评价；同一评价项目的评分与具体评价共用最新评价人/时间，历史保留实际变更字段。新增、编辑、核重合并及撤销中的评价变更均与业务保存使用同一事务；无变化不追加，清空也留痕。历史无署名数据显示“未记录”，不补造历史评价人和时间。客户端不能写入署名、时间或历史。

详情响应 `evaluation_meta` 提供各评价项目最新账号和时间；`GET /talents/{id}/evaluation-history?group_key=...&skip=0&limit=10` 分页返回原值、新值、实际账号、UTC+8 时间，归档来源历史只读汇总。使用 `tools/apply_talent_evaluation_audit_migration.py` 幂等创建新表并验证列；仅新表创建已按 2026-10-25 授权于 2026-10-29 在 William 对 `43.132.156.72:15432/xinshi_system` 完成。启动自动迁移关闭，其余已有表迁移继续待单独授权。

### 人才综合表现分区

原 `overall_score`（1–10 分）与 `overall_rating` 保留字段及历史值，界面移动到“标注”区域的音频标注表现之前；标注区域还含音频、非音频及采集表现。配合度、守时度不改变。

新增 `resource_person.interpretation_rating` INTEGER 可空，一至六星（1–6）；`interpretation_rating_note` TEXT 可空，口译说明；`interpretation_domains` TEXT 可空，口译领域自由文本；`written_translation_score` INTEGER 可空，笔译总体评价（1–10 分）；`written_translation_evaluation` TEXT 可空，笔译具体评价。口译区固定提示“四星以上为可担任大型会议交传与同传”，不自动变更人才专业能力、项目安排资格或历史评级。

五个新字段由人才总库维护，招聘端创建不写入、编辑不覆盖；新增及历史档案默认未评定。使用 `tools/apply_talent_performance_domains_migration.py` 幂等增加字段及 `ck_resource_person_interpretation_rating`、`ck_resource_person_written_translation_score` 检查约束；不改历史数据，不接入启动自动迁移。云端已有表结构调整须单独授权。

### 人才分级与档案状态

人才分级：`resource_person.talent_grade` VARCHAR(20) 非空，数据库及接口默认 `pending`（待评定），可选 `S`、`A`、`B`、`C`、`pending`。表单位于综合表现的总体评价之前，详情同步展示。新增字段时所有存量档案均默认为待评定，不根据评分推算等级。使用 `tools/apply_talent_grade_migration.py` 幂等添加字段及 `ck_resource_person_talent_grade` 约束；重复执行保留已评定等级。人才分级由人才总库维护，招聘端编辑不覆盖。属于已有表结构变更，云端执行需单独授权，禁止接入启动自动迁移。

`resource_person.status`（VARCHAR(20)，默认 `standby`）可选值按顺序为：`standby` 备用、`active` 活跃、`dormant` 休眠、`blacklisted` 黑名单、`pending_activation` 待激活、`under_observation` 待观察。历史 `inactive` 停用继续兼容读取和保存，但不再提供下拉选项。能力状态 `resource_capability.status` 保持原有取值。使用 `tools/apply_talent_status_migration.py` 在事务内幂等更新 `ck_resource_person_status`；不改历史数据，不接入启动自动迁移。此操作修改已有表约束，云端执行须单独授权。

### 工作报告中午加班（现有 DailyReportItem.display_metadata 扩展）

不增加或改变工作报告表结构，使用现有 JSON 字段：lunch_overtime boolean、lunch_overtime_confirmed boolean、lunch_start / lunch_end HH:mm。选择有后先确认“中午确实加班且未顺延下午上班时间”，再创建独立工作行；沿用项目类型、项目搜索、订单、任务、工作量、单位，行内明显标记中午加班。实际时段限定12:00–13:30，耗时必须等于结束减开始，不同项目午间时段不能重叠，服务端同样校验。

报告编辑及只读快照可按项目/订单多关键词筛选、仅看中午加班；筛选不丢弃保存行，校验先显示全部字段。Excel和邮件保留午间标记与时段，快照保留声明。报告确认后，仅与已完成上下班打卡时段重叠的午间分钟计回考勤加班；草稿不计，跨项目时段合并防重，保留原扣午休、计回及实扣明细。不改变13:30等原定下午上班时间，不因午间工作自动顺延。个人与公司考勤、月累计采用同一计算，每次查询推导，不重复写加班计数。


### 人才身份证号码、视力与分区样音

`resource_person.identity_number` VARCHAR(50) 可空，在姓名与身份区域编辑，沿用受限资料权限及脱敏；保留前导零、字母，不自动推导生日、性别，不作为联系方式查重依据。`resource_person.eyesight` VARCHAR(255) 可空，基本信息区域自由填写裸眼、矫正或左右眼情况。`tools/apply_talent_identity_migration.py` 幂等新增两列，不回填历史；属于已有表变更，尚未执行，继续待单独授权。

口译及标注区域上传样音复用现有 `resource_person_attachment`，新增分类 `interpretation_sample` / `annotation_sample`；原 category 列 VARCHAR(30) 可容纳，无表结构变更。音视频原样保存，每区域最多10个、单个200MB；支持 MP3/WAV/M4A/AAC/FLAC/OGG/OPUS/WMA/AMR/AIFF 等音频与 MP4/MOV/MKV/AVI/WMV/WEBM/MPEG/3GP/FLV/RMVB 等视频。上传后按各自区域展示，提供浏览器播放及下载；不进行转码，浏览器缺少相应解码器时提示下载。新增状态先选择文件，保存主档后逐条上传，显示进度；已成功文件及时出队，失败保留以便重试，沿用附件权限、归档留存和删除清理。

照片细分补充：附件分类新增 `id_photo`（证件照）、`life_photo`（生活照），复用 `resource_person_attachment.category` VARCHAR(30)，无表结构变更；每类最多10张，JPG/JPEG、PNG、WebP，单张10MB。新增及编辑提供独立上传区和已保存列表，详情按分类展示。原 `photo` 数据保留为“未分类照片（历史）”，不猜测或回写旧照片类别；原音频及专业样音分类不变。

### 人才结构化经历、CAT 与多语言简历

`talent_resume_profile` 新表：`person_id` UUID 主键且外键关联 `resource_person.id`（级联删除）；`revision` INTEGER 非空且 >=1，保存时校验版本避免覆盖；`data` JSON 非空；`updated_by` UUID 可空外键关联 `app_user.id`；`updated_at` TIMESTAMP WITH TIME ZONE 非空，由后端生成 UTC+8 时间。主表保存与扩展资料同一事务。

JSON 的 `internships`、`annotation`、`interpretation`、`translation`、`other` 为经历数组（每类最多100条），每条含 UUID `id`、自由文本 `period`（起止年月日/年月，100字）、`organization` / `position`（255字）及 `description`，两行表格编辑。旧自由文本进入首条说明，不推测单位或日期；保存结构化工作经历时同步原主表摘要，以兼容列表和旧导出。`cat_tools` 为最多50项去重工具名，笔译区提供 Trados Studio、memoQ、Phrase TMS、Wordfast Pro、Smartcat、OmegaT 并允许补充。

中文教育经历继续使用原教育子表，增加初中、高中、小学、中专/职高、其他的字符串枚举；已有列无数据库检查约束，无需结构变更。第一行起止年月日、学校、专业、学历，第二行学习说明（原 remarks），旧毕业年份、院校分类、专业分类、辅修、学位保留。时间段通过新表 JSON `education_periods` 按原子表 ID 记录；不增加旧子表字段。

`versions` 以 `en` 或外文语言代码索引独立简历：姓名、称谓、性别、出生日期、国籍、所在地、成长地、职业、学历、身高、视力、语言、证书、技能、CAT、教育、实习及四类工作经历。简历页签提供中文、英文、31种外文（包括阿拉伯语及东南亚语言）；字段标题中文/English，下拉选项按所选语言显示，阿语、波斯语、希伯来语输入方向 RTL。编号、联系方式、档案状态、项目、评价与结算仍为共用业务资料，不复制到语言版本。后端拒绝语言版本中的业务字段，不自动翻译或复制中文内容。

`tools/apply_talent_resume_profile_migration.py` 幂等建表，通过隔离 SQLite 测试后，按 2026-10-25 新表授权，于2026-10-29 在 William 对 `43.132.156.72:15432/xinshi_system` 执行并校验通过；启动自动迁移关闭，无已有表结构或历史数据变更。

人才总库“新增人才”右键打开快速登记；左键保留完整新增。快速登记采用一人一行的可编辑表格，支持逐行或按数量增加（最多100行）、行内删除；列为所选1～2种姓名、1～2种联系方式（邮箱属于可选类型）、守时度及配合度。逐行保存，成功行移除、失败行保留内容和错误提示；每行独立维护幂等请求键，网络失败后重试不会受其他行保存影响。隐藏字段不提交；必填及邮箱格式校验、联系方式权限、核重与评价自动署名均复用已有能力，无数据库变更。完整新增/编辑表单“其他名字”使用直接输入的文本框，多个名字可换行，仍以原数组字段保存，兼容历史多个别名。

标注经历字段补充：`talent_resume_profile.data.annotation[]` 及各语言 `versions[locale].annotation[]` 增加可空 `workload`（最多255字，去除首尾空白），自由输入数量及单位，如“5000条 / 100小时”。界面将原 organization / position 标题改为“甲方/服务单位”/“标注类型”，不改存储键、不重写旧经历；保存中文标注经历时工作量一并进入原主表标注经验摘要，详情及多语言简历同步展示。复用现有 JSON，无表结构迁移。

简历年份：`talent_resume_profile.data.resume_year` 对应中文版本，各外文版本使用 `versions[locale].resume_year`；可空文本，最多50字，去除首尾空白，留空不自动填写年份。新增/编辑窗口的区域折叠按钮栏右侧直接输入，详情同步显示；按版本独立保存，可清空，省略字段不覆盖已有值。复用现有 JSON，无表结构迁移。

### 开拓须知

人才资源导航在“推荐拓展”右侧新增“开拓须知”，页面路径 `/resource-management/development-notices`，API 使用 `/project-notices/development`。复用笔译等须知的三级栏目、分组、卡片逐级进入、富文本正文、搜索、排序、删除及附件组件；内容以独立新表保存，不扩充或修改原项目须知表的 module 约束。已登录用户可查看，持 `talents:write` 或 `translators:write` 者可管理栏目、正文与附件，前后端一致；原笔译、口译、招聘须知仍沿用 projects 权限。

`development_notice_section`：`id` UUID 主键；`module` VARCHAR(20) 非空且固定 development；`section_key` VARCHAR(80) 非空唯一；`title` VARCHAR(100) 非空；`parent_id` UUID 可空，复合外键 `(module,parent_id)` 指向同表 `(module,id)`，RESTRICT；`sort_order` INTEGER 非空；`has_content` / `is_active` BOOLEAN 非空默认 true；`content_json` JSONB 可空；`search_text` TEXT 非空默认空；`updated_by` UUID 可空外键 app_user.id，SET NULL；`updated_at` / `structure_updated_at` TIMESTAMP WITH TIME ZONE 可空，写入及接口明确 UTC+8。唯一约束 `(module,id)`、索引 `(module,parent_id,sort_order)`；沿用事务级结构锁、正文与结构版本校验、软删除。

`development_notice_attachment`：`id` UUID 主键；`section_id` UUID 非空外键栏目表并索引；`original_name` VARCHAR(255)、`storage_name` VARCHAR(80) 唯一、`content_type` VARCHAR(255)、`file_size` INTEGER 非空（0<大小<=20971520）；`uploaded_by` UUID 可空外键 app_user.id，SET NULL；`uploaded_at` TIMESTAMP WITH TIME ZONE 非空，生成和返回 UTC+8。每栏目最多50个、单个20MB；格式与其他须知相同，文件目录为 PROJECT_NOTICE_UPLOAD_DIR/development，默认 data/project_notice_uploads/development。保留路径校验、栏目归属、权限、事务与文件清理行为。

`tools/apply_development_notices_migration.py` 幂等创建两张新表及必要约束索引；隔离测试通过后，按2026-10-25新表授权，于2026-10-29在 William 对 `43.132.156.72:15432/xinshi_system` 执行并校验通过。原表和历史内容未修改，启动自动迁移关闭。


## 迟到折算、补班与调休（2026-10-29）

- `attendance_comp_time_request`：新增调休申请与提交时分配快照表，不改动既有考勤/请假表。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| id | UUID PK | 申请标识 |
| client_id | UUID UNIQUE | 重试幂等标识 |
| user_id | UUID FK app_user.id | 申请人 |
| start_at / end_at | timestamptz | UTC+8 调休时段 |
| minutes | integer | 按应出勤班次计算、向上取整的预留分钟 |
| reason | text | 必填事由 |
| status | varchar(20) | 当前仅可提交 pending；批准流程待开发 |
| allocation_snapshot | JSON | 提交时累计值班、每次请假补班来源及既有调休预留、所选班次快照；不嵌套历史申请快照 |
| created_at | timestamptz | UTC+8 提交时间 |

- 索引 `ix_attendance_comp_time_user_start (user_id, start_at)`。迁移 `tools/apply_attendance_comp_time_migration.py` 幂等只建新表及必要约束索引，关闭启动自动迁移。
- 迟到从原15分钟宽限后统计，扣除已请假/休息，按 `late:<clock UUID>` 派生可追溯请假来源；与 `AttendanceLeave` 主动申请来源区分，不复制生成正式请假或群发通知。报表请假总额=申请请假+迟到折假，保留各次来源及区间，不双扣。
- 自然月按同人加班净额判断：≤600分钟免追责1次，>600且≤1200分钟免3次，>1200分钟免5次；超过的每次迟到在年终奖区域记录打卡来源。当前月暂计并随月净额更新，已过月按现有记录重算，不是锁定结算。年终奖计算/兑现待开发，不自动罚款。
- 自入职月起累计到当前月；入职首月剩余自然日（含入职当天）≤15天免该月1天值班基数，不计平均月份分母。实际累计周末值班天数/计入月份数>1才可申请调休。首月免基数时该月实际值班都作多值班；其余月首个实际值班日作1天基数，后续按日期作多值班。
- 仅已完成打卡、班次快照 `weekend_duty=true` 的周末值班，含居家；扣除休息、请假和已确认无效时间后按实际班次内分钟计算。同日合并；客户居家两段均完成才计1天。公司居家加班 `overtime_only`、未签退、法定节假日、调休工作日不计普通周末额外值班；未知日历年份不生成此额度。
- 申请请假（含已提交的未来请假）及迟到折假按日期FIFO先占多值班分钟，再分配已有待审批/已批准调休；同一来源分钟不重复分配。列表明确每次请假已补、待补以及对应值班日期。历史额度变化导致已申请额度不足时显示缺口，须后续批准流程复核。
- 调休仅本人电脑端提交，用户锁串行化、客户端幂等、校验未来时段/既有请假和调休重叠/应出勤时长/可用额度。pending预留，不生成已批准EmployeeLeave，也不免除打卡。人事公司视图受HR权限保护，个人只看自己。
- 节假日值班区域先展示“100元/天补贴+调休，待开发”；不生成节假日补贴或节假日调休记录。
- 历史值班只据系统实际记录，不推算系统外记录；入职时间缺失不授予调休额度。界面汇总和详情明确规则与来源。

- 补充：无值班的累计月份亦须补足每月1天基数，多值班先抵累计缺额，再抵请假、再预留调休，界面逐项显示基数用途。本人可撤回pending申请，保留原快照及cancelled_at/cancelled_by、释放预留；正式请假也校验与调休申请的时段冲突。


## 请假年假优先抵扣与调整审计（2026-10-29）

- 自然年按请假实际发生日期FIFO优先抵扣已生效年假，含申请请假及迟到折算；按本日完整班次分钟折算一天，不固定假定8小时。未来请假单独预留，不能提前使用周年再过3个月尚未生效的新增额度；跨年申请逐日分别归属，不将整张申请重复扣除。
- 年假不足部分仍待补班；人事可整次改为不扣年假而扣工资，或恢复年假优先。已抵年假/明确扣工资的时间不再补班。工资先记录时长，不推算薪酬金额。调整释放额度会按时间顺序供其他请假重新分配。入职时间或班次缺失不猜测，标为待完善。自动分配源于真实持久化请假/打卡，不复制伪造正式请假单。
- `attendance_leave_settlement`：`source_key varchar(64) PK`（application:请假UUID 或 lateness:打卡UUID）、`user_id UUID FK app_user`（索引）、`mode varchar(20)`（auto/wage）、`revision integer`、`updated_by UUID FK app_user`、`updated_at timestamptz`。仅手工调整建记录，无手调时默认auto。
- `attendance_leave_settlement_audit`：`id UUID PK`、`client_id UUID UNIQUE`（幂等）、`source_key FK attendance_leave_settlement.source_key`、`user_id UUID FK app_user`（索引）、`actor_id UUID FK app_user`、`actor_name varchar(255)`、`before_mode/after_mode varchar(20)`、`revision integer`、`reason text`（必填）、`before_snapshot/after_snapshot JSON`（受影响年度完整分配快照，不嵌套历史审计）、`created_at timestamptz`。索引 `(source_key, created_at)`。历史不可覆盖；列表返回来源相关快照，避免重复传输全年度无关记录。
- 手调仅HR电脑端，可查原方式/新方式、人员、UTC+8时间、原因、来源和前后金额基数（时长）。用户锁串行化、revision防覆盖、client_id防重；个人仅看自己，公司数据须HR权限。来源是一张完整请假（所有日期，含跨年）或本次迟到打卡。
- `tools/apply_attendance_annual_leave_migration.py` 幂等仅创建上述2张新表及索引约束，不修改既有表，启动自动迁移保持关闭。
- 法定假居家/加班独立预留区域，待开发，不自动归入普通居家额度或生成加班和补贴。考勤管理和工作台各区均有对应简要规则，并提供全部规则说明按钮。

## 人事招聘需求（2026-10-29）

- 独立于业务招聘项目；招聘管理位于入职管理左边，访问权限沿用HR行政与财务部。
- 新表 `hr_recruitment_requirement`：id UUID PK；client_id UUID UNIQUE（新增幂等）；demand_no varchar(32) UNIQUE；request_date date；position varchar(200)；reason text；headcount integer（服务端校验1..100000整数）；details text；revision integer；is_deleted boolean；created_by/updated_by UUID FK app_user；created_at/updated_at timestamptz。索引 `(request_date, is_deleted)`。
- 需求编号按需求日期分日生成RT-YYMMDD-NNN，如RT-261029-001。PostgreSQL按日事务锁串行分配；编号不可手填，修改需求日期不改变已有编号。软删除记录继续保留编号，不回收序号。
- 搜索按空白分词AND，可跨编号、日期、岗位、原因、人数、具体需求匹配，%/_等作字面量；列表与总数同条件，400ms防抖、回车、清空立即查询、取消旧请求和防止旧结果覆盖。
- 新增/编辑使用AppForm与公共拖拽弹窗、字段搜索、固定页脚；具体需求占两列/双倍列表宽度，支持展开编辑及Popover查看全文。列表字段可配置、按用户持久化；统一删除管理及批量强确认，逐项记录失败结果、末页回退；revision保护编辑与删除。
- `tools/apply_hr_recruitment_migration.py` 幂等仅创建新表和必要索引约束，不改动原招聘项目或入职表。


### 项目客户经理调整记录（project_client_manager_change）

笔译、口译、招聘项目新增时默认由当前填写人担任客户经理，手工新增及咨询确认建项使用同一规则。标注项目复用 annotation_manager_change_log；子订单沿用既有继承机制。修改客户经理必须提供非空原因，项目与记录在同一事务内保存。客户档案经理不随项目调整而变化；不回填历史项目。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 调整记录主键 |
| project_type | varchar(30) | translation / interpretation / recruitment |
| project_id | uuid | 项目标识，项目删除后保留记录 |
| revision | integer | 每个项目递增版本；类型、项目、版本唯一 |
| previous_manager_id / new_manager_id | uuid | 调整前后账号，可空 |
| previous_manager_name / new_manager_name | varchar(255) | 调整时姓名快照 |
| actor_user_id / actor_name | uuid / varchar(255) | 操作人及姓名快照 |
| reason | varchar(500) | 必填调整原因，创建时自动记录默认分配说明 |
| changed_at | timestamptz | UTC+8 生成与接口输出 |

笔译、口译取最高 revision 的记录作为项目级客户经理；没有记录的历史项目继续显示原客户档案经理。招聘保持原生 client_manager_id 字段并同步留痕。查询、列表、详情及导出沿用同一客户经理来源。GET /project-client-managers/{project_type}/{project_id}/history 要求 projects:read，分页返回调整前后人员、原因、操作人、时间；标注类型适配既有日志。创建脚本 tools/apply_project_client_manager_migration.py 只创建新表及必要唯一约束、索引，不修改任何已有业务表或记录。


## 办公室管理与人员城市（2026-10-29）

- 组织架构增加办公室管理，第一分区为办公室人数设置；默认配置广州办公室、深圳南山办公室、上海办公室，城市分别为广州/深圳/上海。允许新增其他城市、办公室名称与工位数设置。工位数初始NULL表示待设置，可明确填0，不推算现有工位数。
- `organization_office_site`：id UUID PK；city varchar(100)；city_key varchar(100) UNIQUE（trim/casefold）；name varchar(200)；seats integer NULL（0..100000）；revision integer；created_at/updated_at timestamptz。默认城市采用稳定UUID，迁移重复执行不重置工位或已修改名称。
- `employee_office_city`：user_id UUID PK/FK app_user.id；office_city_id UUID FK organization_office_site.id（索引）；updated_at timestamptz。不修改既有app_user结构；未填城市不创建关联，清空删除关联，PATCH/PUT未提供城市时保留原关联。城市更名通过ID关联实时显示新名称，不批量改写人员。
- `organization_office_remote_worker`：id UUID 主键，user_id UUID 唯一外键关联 app_user.id（物理删除人员时删除登记），city VARCHAR(100) 登记城市，revision INTEGER 并发版本。每人一条登记，城市可选择办公室城市或独立填写，人员从全体未删除人员中选择，停用人员标记显示。登记用于办公室管理名册。
- 实际人数按人员管理is_active=true且is_deleted=false统计，跨部门不重复；请假不减少人数。另显示未删除登记人员数（含停用）及未设置城市的在用人数。点击实际人数打开人员管理同城市且在用的筛选列表，列表和总数复用同条件，可清除办公室筛选。
- 人员新增/编辑姓名后增加城市下拉，只能选办公室管理的城市；列表、详情、创建/修改响应同步城市。用户新建/修改和城市保存共用事务，服务端验证城市ID，无效城市不写人员变更。城市字典姓名/工位变更不修改已有人员其他属性。
- 办公室查看受system:users:read/write保护，编辑受system:users:write保护；仅城市名称选项供已登录人员使用，不含人数。工位/城市修改revision防覆盖、城市唯一约束防重复；UTC+8时间。
- 迁移tools/apply_office_management_migration.py只创建上述两张新表及必要约束索引，并在新表初始化三座默认办公室；不推断分配现有人员城市、不变更既有人事数据，启动自动迁移保持关闭。

## 招聘城市（2026-10-29）

- 招聘需求新增招聘城市，表单顺序为需求日期→招聘城市→招聘岗位，列表和详情同步展示，关键词搜索覆盖招聘城市。可选择办公室城市，也可输入其他招聘城市；输入招聘城市不自动创建办公室，不自动变更人员城市。
- 新表`hr_recruitment_requirement_city`：requirement_id UUID PK/FK hr_recruitment_requirement.id；city varchar(100)。可为空未填写（不建关联）；旧记录不猜测城市，旧客户端未提供字段时保留原值。需求编号仍按需求日期生成，城市修改不改变需求编号。
- tools/apply_hr_recruitment_city_migration.py幂等仅创建关联新表，不ALTER原招聘需求表。城市保存与需求新增/修改同一事务；列表按主表批量带出城市，关联唯一，筛选/总数不重复计数。


## 人事招聘过程（2026-10-29）

- 招聘管理划分招聘需求、招聘过程两个可折叠区域；不复用业务招聘项目的候选人表。招聘过程关联需求ID，城市、岗位在读取时从原需求及其城市关联同步，禁止独立填写，不复制易失效文本。需求更新后界面刷新显示新值；原需求删除不级联删除候选过程，标记原需求已删除，保留原关联可继续补面试，但不能向已删需求新增过程。
- 新表 `hr_recruitment_candidate`，模型HrRecruitmentCandidate（避免与业务RecruitmentCandidate混淆）：id UUID PK，client_id UUID UNIQUE（新增幂等），requirement_id UUID FK hr_recruitment_requirement.id；applicant_name varchar(200)；first_interview_at/second_interview_at timestamptz NULL；first_interview_done/second_interview_done boolean；first_result/second_result text；willingness varchar(30)（空=待确认、candidate_withdrew=候选人放弃、company_declined=信实放弃、yes=是）；willingness_reason text；onboarding_date date NULL；actual_onboarded boolean NULL（仅预留，不开放写入）；revision integer，is_deleted boolean；created_by/updated_by UUID FK app_user；created_at/updated_at timestamptz。索引 `(requirement_id,is_deleted)`。
- 应聘人点击弹窗编辑姓名和两轮面试。任一轮选是必须填对应时间及结果；选否不保存该轮结果（可保留安排时间）。时间输入须带时区，接口归一UTC+8。二面不强制先有一面，未另设用户未定义的流程限制。
- 入职意愿选候选人放弃/信实放弃必须弹窗填原因；选是必须弹窗填入职日期，自动带入主表入职时间；不自动认定是否已入职，不创建人员档案。待确认不填放弃原因或入职日期。是否入职为只读预留，API拒绝写入预留字段及伪造城市/岗位。
- HR权限沿用行政与财务部，面试弹窗通过公共AppForm动态必填规则、公共拖拽弹窗及字段定位，固定头尾和中部滚动；候选人姓名可点击直接编辑面试。主表字段设置、详情小窗、关键词AND搜索、400ms防抖取消旧请求、分页同条件、删除管理、revision冲突保护和新增client_id幂等。
- tools/apply_hr_recruitment_process_migration.py幂等仅创建新表及必要索引约束，不ALTER原招聘需求、候选人或人员表；自动迁移保持关闭。


### 固定班次类型补充（2026-10-30）

复用 `fixed_shift_config.assignments` JSON 与 `attendance_clock_session`，不新增或修改物理表字段。

- `fixed_early_early`：固定早早班08:30–12:00、13:30–16:00，每天可多组打卡，不限定上下午；`multiple_clock_sessions=true`。每组仍按完整班次08:30–16:00判断加班，仅当天首次打卡判断迟到；续打快照`continuation=true`。已有当日分段记录不改写，新增组使用多组规则。与既有轮班早早班 `early_early`（18:00结束）独立。
- `management`：管理/管培生08:50–12:00、13:30–20:00。
- `flexible`：不设预定时间，工作日/休息日均可主动多组打卡；不判迟到，记录 `work_minutes`，无预定时间不自动将全部时长认定为加班。上一组未签退不得开始下一组。普通组序号0、1、3、4……，既有2仍专用于公司要求居家加班；接口 `next_segment` 决定下次序号，`segment_count=null` 表示不限制组数。
- 上述三类仅在固定配置和本人打卡/考勤呈现，不占每周/月轮班单元格；服务端过滤轮班人员候选及旧公开快照，禁止通过普通排班接口伪造这些班次代码。考勤按生效版本解析，不回写既有打卡快照。
- `home_rotation`：居家轮班资格标记，保留原周早晚班安排，允许调班/复制/转移/互换，不锁定单元格；快照保留 `home_rotation`、`home_office_day`。签退要求居家有效工作声明和可选无效时间说明；签退超过原考勤日18:50同样确认晚餐，有则扣20分钟；不创建普通居家申请或消耗其额度。
- 所有班次多组打卡签退超过原考勤日18:50且本人确认用晚餐时最多扣一次20分钟；后续快照保存 `dinner_already_deducted` 防止重复。固定班次标记不触发晚餐抵扣；公司要求居家加班仍独立。
- 指定人员配置入口 `tools/configure_named_fixed_shifts.py`：默认只读预览；显式执行需同时核对主机、项目、Git、数据库、配置版本及8个账号和真实姓名。仅调整指定人员，保留其余人员，不改组织归属、不生成打卡和通知；已应用时不重复提升版本。


### 行政与财务部组织架构权限（2026-10-30）

不修改角色关联或数据库结构。在服务端按当前有效主部门、跨部门成员及部门别名，向在用行政与财务部人员动态授予 `system:users:read` 与 `system:organization:write`；移出行政与财务部后立即撤销动态授予，原有角色授权独立保留。新增组织架构权限覆盖部门目录、人员归属/职务、人员基础资料增删改、办公室配置和工作报告/任务查看设置。Ethan、Jimmy和超级管理员的既有部门管理权限保留。不会自动授予系统用户管理、角色分配、密码重置、邮件账号管理等额外权限。前端使用会话接口返回的有效权限，服务端每次写入独立校验。行政与财务部编辑报告查看规则时，始终保留赵震锋作为原配置主体，不自动把操作人加入报告查看范围；审计操作者仍记录实际登录人员。


### 招聘需求计划到岗日期与招聘过程自动呈现（2026-10-30）

新表 `hr_recruitment_requirement_schedule`：`requirement_id` UUID主键并外键关联`hr_recruitment_requirement.id`，`planned_onboarding_date` DATE非空。关联记录不存在表示未填写；接口支持填写、清空，更新接口省略该字段时保留原值。沿用需求版本、操作者与更新时间，并支持关键字日期搜索。此日期是招聘需求的计划目标，与候选人的实际意愿入职日期相互独立，不自动改写候选人日期。迁移`tools/apply_hr_recruitment_schedule_migration.py`只幂等创建该新表，不改既有表及业务数据。

招聘过程列表自动包含每个有效需求：没有在用应聘人时返回`is_placeholder=true`、`id=requirement:<UUID>`的只读需求行，并实时关联需求编号、城市、岗位；不落库、不生成空姓名应聘人。点击“添加应聘人”后直接以该需求创建真实应聘人记录；有多位应聘人时各自保留独立面试与入职意愿记录，需求信息实时共享。删除最后一位应聘人后仍显示该需求；删除需求后不再产生空需求行，已有应聘人的历史记录继续保留并显示原需求已删除。需求行不能作为应聘人批量删除；搜索、分页和总数在同一数据库查询中包含自动需求行与真实应聘人，避免列表和总数不一致。


### 办公室区域工位（2026-10-30）

新表`organization_office_area`：`office_id` UUID外键关联`organization_office_site.id`，与整数`position`组成主键；`name` VARCHAR(100)区域名称；`seats` INTEGER非负工位数。区域按position显示，每个办公室区域名称去空格后忽略大小写不得重复，最多100个区域，总数最多100000。

办公室写入接口增加可选`areas:[{name,seats}]`。有分区时`OfficeSite.seats`由各分区自动合计，保存使用原办公室版本锁，保证分区与总数原子更新；省略areas保留原分区，空数组显式清空分区恢复独立总工位设置。统计实际人数仍按人员城市，不推断每人的区域座位。

用户明确指定广州：总经理室1位、财务室2位、管理区6位、大办公区26位，合计35位。`tools/apply_office_area_migration.py`只幂等建新表；`tools/configure_guangzhou_office_areas.py`默认只读预览，显式执行需核对目标、主机、目录、Git和广州办公室版本，仅保存广州指定分区和合计，不更改其他办公室、人员城市或人数。

组织架构页面移至人事管理首个区域`/hr-management/organization`，排班管理位于其后；旧`/users`和`/departments`入口保留查询条件重定向，以兼容办公室人员筛选及原书签。迁移仅改变导航，原有组织架构权限保持，非人事账号不会因此获得排班考勤权限；办公室及人员子区域保持在组织架构内。


### 居家小时申请、补卡确认与跨日顺延（2026-10-30）

本次仅新增三表，不修改既有表结构。迁移入口`tools/apply_attendance_corrections_migration.py`幂等创建：

- `home_office_application_duration`：`application_id` UUID主键并外键关联`home_office_application.id`，`minutes` INTEGER申请分钟数，接口只接受120/240/480。旧申请无关联行时按原一整天480分钟解释，不补写、改写历史数据。
- `attendance_clock_correction`：UUID主键、全局唯一`client_id`，员工外键`user_id`、考勤`day`、`kind`（in/out）、原打卡外键`record_id`（待补首次上班可空）、组号`segment`、申请实际时间`requested_at`（timestamptz）、原因`reason`、可选证据截图引用`evidence`、声明`declarations` JSON、状态`status`（pending/confirmed/cancelled）、原始快照`original` JSON、仅服务端追加的`history` JSON、UTC+8提交及确认时间、确认人外键。待确认不会修改实际打卡，任一在用行政成员可确认；版本/原快照变化拒绝覆盖，可由本人撤回再申请。确认时验证不与其他工作组重叠，记录实际操作者、前后快照，保留全过程。证据复用公共截图编辑框及授权机制，长期保存；本人仅查本人，行政查全体。
- `attendance_start_adjustment`：UUID主键、唯一来源打卡外键`source_clock_id`、员工外键、后续日期`day`、组号`segment`、`next_start`（timestamptz）、原因、仅追加的`history` JSON、创建时间。history记录原上班、签退、后续上班及已存在后续记录的基准变化。相同来源重新确认时撤销其原有基准后再应用，避免多个日期重复豁免。补下班必填实际下班时间、下次/第二天上班时间及原因；行政确认后同步此基准。

居家月额度：每月最多16小时，其中可拆分8小时限2+2+4或4+4（先后顺序不限），2小时最多2次，另外8小时须单次整段申请。每次选2/4/8小时，同一日期不重复申请。季度仍最多4天、半年8天、年度12天及入职当年折算，按480分钟=1天核算；待审批也占额度，原年度补录仍按天换算。公司要求的居家加班不计入。普通居家及资格的审批仍待开发，不因打卡视为获批。

2/4小时申请当日普通打卡最多两组，两组不绑定上下午时间；必须前一组签退后开始后一组，后组不重复记首次迟到。已有超过两组普通记录时不接受当日部分时长申请。不改变班次预定上下班时刻或居家固定轮班属性。

真实签退超过下一次预定上班时刻时，仍可签退，必须填写原因和晚于签退的后续上班时间；保留真实签退时刻，不伪造回填。系统将后续组快照的`late_start_at`设置为此基准，原15分钟宽限保留；迟到折算请假和年终奖追责共用此计算。不把顺延前的空档自动计算为加班。行政与财务部收到记录通知，员工和行政均可查看全程。

新增接口：GET/POST `/attendance/clock-corrections`；POST `/{id}/confirm`（行政）和`/{id}/cancel`（本人待确认）；现有check-out新增`cross_day_reason`、带时区`next_start`。补卡写入、确认仍只支持电脑端，手机继续仅支持请假和延迟上班。通知只发相关人员，确认后刷新本人工作台；行政通知可直达考勤管理的补卡与跨日记录区。所有时间按UTC+8，测试使用隔离SQLite及拦截API，不生成真实申请、打卡或通知。

2026-12-01：补下班接口可传 `check_in_correction_id` 关联本人同日期同组的补上班申请，与 `record_id` 互斥；关联值存入既有 `declarations` JSON，不新增表或列。本人 `clock_records` 可返回 `pending_correction=true`、`correction_id` 的虚拟选项，不能当作正式打卡ID。两项申请独立待确认，行政须先确认上班，再按其确认后快照校验下班，源申请撤回或正式打卡变化均阻止覆盖；只有确认后才写实际打卡和顺延基准，时间继续明确为 `+08:00`。

### 技术开发任务（2026-10-30）

仅新增 `technical_development_task`、`technical_development_progress`、`technical_development_feedback` 三表，由 `tools/apply_technical_development_migration.py` 显式幂等创建，启动不迁移，不改动既有表或业务数据。

- `technical_development_task`：`id` UUID主键；`parent_id` 可空自关联外键及索引；`name` VARCHAR(300)；`content` TEXT具体任务；`arranger_id`、`executor_id` UUID关联app_user；`due_at` TIMESTAMPTZ可空预定完成时间；`progress` INTEGER默认0且约束0—100；`progress_updated_at` TIMESTAMPTZ可空；`adjustment` TEXT反馈后调整；`notes` TEXT备注；`revision` INTEGER乐观版本；`created_by`、`updated_by` UUID关联app_user；`created_at`、`updated_at` TIMESTAMPTZ。三级共用同一结构，每个任务独立维护所有字段。
- `technical_development_progress`：`id` UUID主键；`task_id` UUID外键及索引；`previous_percentage` INTEGER修改前进度；`percentage` INTEGER修改后进度且约束1—100；`content` TEXT具体进度；`reason` TEXT修改原因；`author_id` UUID用户外键、`author_name` VARCHAR(255)姓名快照；`created_at` TIMESTAMPTZ。每次保存追加记录，回退必须填写原因；不提供历史覆盖接口。
- `technical_development_feedback`：`id` UUID主键；`task_id` UUID外键及索引；`content` TEXT非空反馈；`author_id` UUID用户外键、`author_name` VARCHAR(255)姓名快照；`created_at` TIMESTAMPTZ。全体在职用户可追加反馈，作者与时间由登录会话和服务端生成。

登录且在职、未删除的用户可查看及协作维护本模块；安排人目录为在职人员（赵震锋、运坚依次置顶），安排人允许留空并保存为 NULL，不以默认人员或“已离职人员”替代；执行人必填，按共享部门查询能力限定技术部/IT部，并包含跨部门成员。已有历史人员允许原值保留，改选必须满足当前目录。所有写入和移动校验版本；PostgreSQL事务级咨询锁串行树写入，拒绝循环、第四级及带下属整体移动后超三级。进度与历史在同一事务保存，反馈单独追加。时间生成、序列化和展示统一UTC+8。

接口前缀 `/technical-development`：GET `/people`；GET/POST `/tasks`；GET/PUT `/tasks/{id}`；PUT `/tasks/{id}/parent`；POST `/tasks/{id}/progress`、`/tasks/{id}/feedback`。前端 `/technology-management/development` 使用统一字段设置、详情Popover、可拖拽长表单、表单字段定位；拖拽改父级及“调整层级”选择器均由服务端最终校验。

### 技术任务编号、工作报告与部门权限（2026-10-30）

新增 `technical_development_task_number`：`task_id` UUID主键及任务外键；`task_no` VARCHAR(40)唯一编号；`number_date` DATE香港自然日；`sequence` INTEGER正整数；日期与流水号联合唯一。编号格式 `DT-YYMMDD-NNN`，按自然日归零，超过999继续增长而不回绕；与报告07:00归日独立。所有层级使用同一流水池，创建与分号在同一事务、同一树锁内完成。旧任务仅初始化新增映射，按原创建香港日期编号，原任务不更新；编号不随编辑、移层级改变。

新增 `technical_development_report_receipt`：`request_id` UUID主键；`task_id` UUID任务外键；`user_id` UUID账号外键；`report_id` UUID日报外键；`item_key` UUID唯一稳定工作行键；`created_at` TIMESTAMPTZ。仅在用户点击“确认添加”时向本人当前工作报告草稿追加；表单类型、订单号、项目名称和具体任务均可修改，原技术任务不被回写。添加弹窗完整提供工作量、单位（含自定义单位）和耗时，必填并校验后随工作行保存；任务/项目类型支持多选。添加时间在确认时由后端生成带 +08:00 的真实时刻，在报告编辑与快照中显示；弹窗展示报告日期及系统记录时间说明。所有技术任务、子任务、分工及技术需求汇总入口共用该弹窗。历史草稿仍允许在报告补齐，不推算实际工作时间。已确认报告拒绝追加，须先撤回。请求重试返回首次报告，包括跨07:00重试，不重复加行。

报告原表结构不变，`DailyReportItem.display_metadata`保存 `source=technical_development`、`technical_task_id`、`added_at`、`_feedback_key`、`report_types`和可编辑订单号。来源ID稳定，不因用户修改编号/名称丢失关联；刷新汇总和旧编辑窗口保存保留来源。报告编号链接显示任务详情，项目名称链接显示UTC+8按天分组的原始具体进度、前后百分比、原因、人员和时间；两个入口复用同一技术任务引用组件。

技术开发权限已收窄为开发/IT部在职成员（兼容开发部、开发/IT部、技术部、IT部及组织别名/跨部门成员关系），无超级管理员绕过。后端包括人员目录、任务、进度、反馈和报告添加均再次校验；认证用户可读 `/technical-development/access` 获取本人的布尔入口权限。前端菜单、路由按此值控制，定期及部门变更后刷新。明确指定的ethan、thomas仅新增IT部成员关系，保留原主部门和其他职务；脚本 `tools/configure_technical_department_members.py` 默认只读预览、核对部门版本，显式 `--apply` 执行。新表及编号初始化入口为 `tools/apply_technical_development_number_migration.py`，启动自动迁移保持关闭。

### 公司开发反馈与具名意见（2026-10-30）

新增 `development_feedback_sheet`（`task_id` UUID主键/技术任务外键、`created_by` UUID账号外键、`created_at` TIMESTAMPTZ）；同一任务只能生成一张反馈表，重复生成返回原表。每级开发任务均可由开发/IT部生成，首次生成创建一条可填写反馈；不自动复制原任务的反馈意见。

新增 `development_feedback`：`id` UUID主键；`request_id` UUID唯一创建重试凭证；`task_id` UUID关联反馈表并建索引；`feedback_no` VARCHAR(40)唯一，按香港自然日分配 `FB-YYMMDD-NNN`（超过999继续增长）；`submitted_on` DATE自动提交日期；`submitted_by` UUID账号外键、`submitted_name` VARCHAR(255)、`submitted_username` VARCHAR(100)均从登录会话生成；`module` VARCHAR(300)功能模块；`content` TEXT反馈内容；`urgency` VARCHAR(10)低/中/高/紧急，默认中；`attachments` TEXT附件链接与现有受保护截图引用；`status` VARCHAR(20)待处理/处理中/已解决/暂不处理，默认待处理；`assignee_id` UUID可空人员外键，改选限定开发/IT部在职人员；`result` TEXT处理结果；`completed_on` DATE可空完成日期；`notes` TEXT备注；`revision` INTEGER乐观版本；`created_at`、`updated_at` TIMESTAMPTZ。日期编号分配使用独立事务锁，单元格修改使用行锁和版本，前端同一反馈的不同字段保存串行，避免覆盖其他单元格。

新增 `development_feedback_opinion`：`id` UUID主键；`feedback_id` UUID反馈外键/索引；`kind` VARCHAR(20)限定william/development；`content` TEXT；`author_id` UUID账号外键、`author_name` VARCHAR(255)、`author_username` VARCHAR(100)账号快照；`created_at` TIMESTAMPTZ。意见每次保存追加，按`expected_latest_id`防止陈旧编辑覆盖；William意见仅williamzhao可填写，开发部门意见仅开发/IT部成员可填写，均显示姓名、账号和香港时间。全公司在职人员可查看、在已生成任务表中提交反馈；普通字段由反馈人、William、开发/IT部编辑，系统编号及身份字段不可修改。

`/company-management/development-feedback` 为公司管理“开发反馈”子板块，按“（开发）任务名称”折叠，全部业务字段使用直接编辑表格，支持字段设置、自动保存与截图上传。原公司资料入口与栏目查询参数保留。API前缀 `/development-feedback`：GET列表；POST `/tasks/{id}/generate`、`/tasks/{id}/rows`；GET/PATCH `/rows/{id}`；POST `/rows/{id}/opinions`。截图沿用既有上传、授权中间件及业务长期存储，禁止伪造其他人的截图引用。显式建表入口`tools/apply_development_feedback_migration.py`仅创建上述新表。

### 技术完成日期与开发部门奖励（2026-10-30）

新增 `technical_task_completion`：`task_id` UUID任务主键外键；`completed_on` DATE可空实际完成日期；`due_on` DATE香港日历预定日期快照；`executor_id` UUID执行人外键；`on_time` BOOLEAN可空，完成日期不晚于预定日期为是，未填完成日期为待完成；`revision` INTEGER评定版本；`updated_at` TIMESTAMPTZ。

新增 `technical_task_completion_change`：`id` UUID主键、`request_id` UUID唯一重试凭证、`task_id` UUID任务外键/索引；`previous_date`、`completed_on`、`previous_due_on`、`due_on` DATE日期前后值；`previous_executor_id`、`executor_id` UUID人员外键；`on_time` BOOLEAN；`revision` INTEGER评定版本；`reason` TEXT；`author_id` UUID人员外键、`author_name` VARCHAR(255)、`author_username` VARCHAR(100)；`created_at` TIMESTAMPTZ。修改或清空已填写完成日期必须说明原因；预定日期、执行人变化也追加记录并重新评定。无预定完成时间不能填写实际完成日期；仅有日期精度，不推断完成当天的具体时刻。

新增 `technical_task_incentive`：`id` UUID主键；`request_id` UUID唯一提交凭证；`task_id` UUID任务外键/索引；`assessment_revision` INTEGER所属评定版本；`sequence` INTEGER金额修改序号，与任务和评定版本联合唯一；`executor_id` UUID外键、`executor_name` VARCHAR(255)执行人快照；`kind` VARCHAR(20)reward/deduction（按时给予奖励，否则抵消奖金）；`amount` NUMERIC(14,2)非负金额；`completed_on`、`due_on` DATE评定日期快照；`reason` TEXT金额说明/修改原因；`author_id` UUID、`author_name` VARCHAR(255)、`author_username` VARCHAR(100)操作者；`created_at` TIMESTAMPTZ。金额调整保留原记录、必须填写原因，只统计当前日期评定版本的最后一条金额。日期/预定日/执行人调整后旧金额退出当前统计，但历史不可覆盖；未登记金额的评定单独显示待登记。不自动生成奖金金额，不联动实际工资支付。

技术开发主表新增“完成日期”“是否按时完成”，保存日期后按是/否进入奖励/抵消金额窗口，可取消暂不登记；编辑态也可调整日期。KPI原模拟表单已替换为“开发部门奖励”，按执行人汇总奖励、抵消奖金、相互抵消、奖励余额和待抵消余额，并展示任务明细及全程调整记录。按人分别取奖励/抵消最小值，不允许跨人抵消，部门合计为各人余额与抵消之和。技术人员可维护本模块；KPI统计继续遵循既有人事管理权限，窄范围的日期和金额历史只允许开发/IT部或人事管理人员读取。

API：GET/PUT `/technical-development/tasks/{id}/completion`；POST `/{id}/incentive`；GET `/technical-development/incentives`。显式建表入口`tools/apply_technical_incentives_migration.py`仅创建三个新表，原技术任务表不加列、不回填，启动自动迁移关闭。所有实际时刻按UTC+8生成、序列化与展示，纯日期保持DATE语义，金额全程使用Decimal并以两位小数字符串传输。

### 技术需求汇总带入开发任务及报告（2026-10-30）

新增 `technical_requirement_task_link`：`room_id` UUID主键，关联`annotation_technical_room.room_id`；`task_id` UUID唯一任务外键；`base_name` VARCHAR(300)原项目名称快照；`suffix` VARCHAR(80)允许追加的补充文字；`source_revision` INTEGER复制时的需求汇总版本；`created_by`、`updated_by` UUID人员外键；`created_at`、`updated_at` TIMESTAMPTZ。仅增加新关联表，不改原技术需求或任务表。一个技术需求会话对应同一个开发任务，重复进入编辑原任务，不重复创建。

需求汇总“保存汇总”右侧新增“加至开发任务”“加至工作报告”，沿用仅开发/IT部的任务访问权限；来源内容还须满足原技术会话参与人权限。跳转前先保存未保存的汇总，失败则停止；带入项目名称、技术需求汇总和默认本人执行人（可选其他IT部人员）。任务原项目名使用ReadonlyField展示，最多追加80字补充；后端对关联任务的普通编辑接口也限制原项目名不能改写。任务编号只在点击保存任务时自动分配，任务与关联在同一事务保存；需求汇总版本过期、重复创建或任务版本过期均拒绝覆盖。

未保存开发任务时，“加至工作报告”明确提示先编辑保存任务。已保存时使用稳定关联task_id，复用工作报告确认弹窗；编号、名称、具体任务均带入并可在报告中修改，不回写原开发任务，原编号与各天具体进度的链接不因报告文本变化丢失。来源汇总可能较长，技术任务具体任务允许100000字，报告自身10000字限制继续保留。

新API GET/POST `/technical-development/requirements/{room_id}`，POST校验开发部门身份、会话成员、来源版本和任务版本。任务响应增加可空`source`元数据以保持从任务列表进入编辑时的锁名规则。显式建表入口`tools/apply_technical_requirement_task_migration.py`仅创建关联表，启动不迁移。


### weekend_night_duty_plan（周末夜间值班，2026-10-30）

独立于普通居家申请，按月主键保存；只创建新表，不修改既有表。`month` DATE 主键；`assignments` JSON 为行政编辑安排（user_id/date/mode，standalone或continuation）；`published` JSON 为工作台与打卡使用的已同步快照；`revision`、`published_revision` INTEGER 乐观锁及发布版本；`editing` BOOLEAN 发布后锁定；`history` JSON 逐次保存操作者、+08:00时间、前后安排及publication_revision（未同步记录不对公众展示）；`updated_by` UUID、`updated_at` TIMESTAMPTZ。

仅周六周日19:00–23:00，客户/销售人员；400毫秒保存，手动同步发布，修改后需再同步。单独与接续夜间均不折算半天；已完成打卡的有效分钟直接计入多值班，先抵扣待补班请假，不冲抵每月白天1天基数，不计入白天月均天数；接续须先同步同日白天值班，白天18:00结束，夜间第二组独立打卡；接续晚间与白天分开核算并抵扣请假。白天和夜间发布互相校验，不允许单独夜间与同日白天值班冲突，也不能撤销接续依赖的白天值班。夜间居家标记直接进入打卡快照，不写home_office_application、不扣普通居家额度；签退沿用居家真实性声明和无效分钟抵扣。原周末基数、补班优先、节假日待开发规则保留，夜间只按分钟抵扣，所有多值班先抵扣待补班请假，剩余按既有调休条件处理，不得重复抵扣。

### 多执行人与独立分工（2026-10-30）

新增 `technical_task_collaboration`：`task_id` UUID任务主键外键；`created_by` UUID人员外键；`created_at` TIMESTAMPTZ。记录该任务采用按人分工；原任务编号及原三级层级保持。

新增 `technical_task_allocation`：`id` UUID主键；`root_task_id` UUID协作任务外键/索引；`execution_task_id` UUID独立执行记录外键且唯一；`executor_id` UUID人员外键；`active` BOOLEAN是否当前分工；`position` INTEGER顺序；`updated_at` TIMESTAMPTZ。同任务与执行人联合唯一。独立执行记录复用技术任务表，但不作为第四级任务、不进入主任务树；每个人分配独立DT编号、分工文字、预定完成时间、进度历史、完成日期、日期调整历史和金额台账。主任务显示全部执行人，完成日期与奖金入口改为“按分工分别记录/计算”。

任务Create/Update及技术需求带入支持可选`allocations:[{executor_id,content,due_at}]`；分工人员不能重复，第一人与原兼容`executor_id`一致，每人必须填写非空具体分工，人员限定开发/IT部且保留既有历史人员语义。新任务不提交allocations时完全兼容原单人模式。多人选择自动弹出公共可拖拽分工表单，支持按人不同的预定日期；保存主任务时与分工、独立编号原子保存。原分工调整复用执行记录ID，不新建重复编号；只重新评定日期变化人员，其他人的完成与金额不受影响。

协调主任务禁止直接登记完成日期、奖金或追加报告；必须选择个人分工。独立执行记录不能移动到主任务树或作为结构上级，普通编辑须经原任务分工窗口。原任务三级层级及子任务保持不变。分工窗口提供每人进度、日期与金额窗口、调整记录、加至工作报告；报告带入该人独立分工编号和具体任务，原技术汇总入口默认当前人的分工，没有本人分工时提供选择窗口。

KPI仅统计个人执行记录，不重复统计协调主任务。原单人已有完成/金额改成多人时，保留原始记录，并向原执行人的独立分工承接日期和仍适用金额，记录承接来源；原主记录作为历史不重复计入。移出人员的已完成金额与历史继续保留，不因删除当前分工自动抹掉已登记金额，停用分工不能登记新日期/金额；未登记金额的停用分工不计待处理。多人改为一人后仍通过稳定分工记录维护，不丢失历史。

新增表由`tools/apply_technical_allocations_migration.py`显式幂等创建，不调整既有表结构、不回填旧任务，启动自动迁移继续关闭。新增执行记录属于用户保存分工时的正常业务写入。时间沿用UTC+8，金额沿用Decimal及按人抵消规则。


### 技术开发层级编号、互换与删除管理（2026-10-30）

新增 `technical_task_hierarchy_number`：`task_id` UUID 主键、任务外键；`task_no` VARCHAR(40) 非空唯一。母任务使用 DT-日期-流水号，子任务追加 .001，三级任务再追加 .001。初始化只写入新映射表，不修改原任务及原编号表。拖动变更层级时同步更新整个下属编号；互换位置时对节点和父子引用作原子置换，并交换对应位置编号，任务 UUID、名称、内容、进度、反馈、日期及奖励归属不变。所有写操作复用树级事务锁，互换校验双方版本。所有任务展示、分工、反馈和奖励编号读取此映射。

新增 `technical_task_deletion`：`task_id` UUID 主键、任务外键；`deleted_by` UUID 账号外键；`deleted_at` TIMESTAMPTZ，使用 UTC+8。删除后不再进入技术开发列表或作为上级任务，不再允许修改或新增报告；原工作报告、进度、反馈和奖励记录保留，历史任务引用仍可只读查看。多人任务删除时同步标记其分工执行记录。存在未删除子任务的母任务拒绝单独删除；批量选择含母子任务时，前端按三级、子任务、母任务顺序逐条处理，失败项保留选择。编号不因删除而被重新使用。

显式幂等初始化入口为 `tools/apply_technical_task_management_migration.py`；启动自动迁移保持关闭。技术开发主表移除独立详情列，任务编号点击打开详情小窗；页面级删除管理采用公共工具栏和确认流程，树表选择不联动下属任务。


### 技术开发任务会话与部门分组（2026-10-30）

新增 `technical_task_conversation`：`task_id` UUID 主键、技术任务外键；`room_id` UUID 非空唯一、会话分类外键；`created_by` UUID 账号外键；`created_at` TIMESTAMPTZ（UTC+8）。每个技术任务仅关联一个讨论会话，创建/重新打开幂等，持有任务树事务锁。首次创建加入当前开发/IT部在用成员，后续打开补齐新成员；原消息、阅读进度及个人偏好保留。删除任务不删除既有会话和聊天记录。会话展示名称实时读取层级编号及任务名称，编号调整或任务改名后同步展示。

会话分组新增内置虚拟目录“技术/开发项目”（`dcb1f917-6000-4000-8000-000000000012`，ruleKey=technical），仅开发/IT部可见。任务会话作为其下属讨论分类统一归集，复用讨论消息、附件、引用、参与人、未读和置顶功能。目录及讨论列表、直接访问、参与人、邀请、提及、附件和历史检索统一校验部门权限，已有非IT成员关系不能绕过。非IT超级管理员同样不例外。

用户明确要求将现有“技术/开发沟通”原会话移动至新分组并置顶；保留原会话UUID、成员、原消息及阅读记录，为现有IT成员补齐参与关系并设为置顶。分组中该群优先显示。显式脚本 `tools/apply_technical_task_conversation_migration.py` 默认仅创建新表；移动操作必须指定 `--configure-general`、原会话版本和操作账号，执行前核对主机、目录、Git提交、数据库及唯一匹配。启动自动迁移保持关闭。


### 笔译项目简短记录（translation_project_note）

项目表单底部“简短记录”可追加最多200字的纯文本，列表每页10条，时间倒序；只允许追加与读取，不提供修改和删除接口。新增项目需先保存，再添加记录。记录独立保存，不改变或覆盖正在编辑的项目字段、updated_at。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| project_id | uuid | 笔译项目ID；无外键，以保留项目删除后的记录 |
| request_id | uuid | 客户端重试标识；与项目ID组合唯一，防止重复保存 |
| content | varchar(200) | 去除首尾空白后非空的记录内容 |
| actor_user_id | uuid | 后端从登录身份取得的操作人ID |
| actor_name / actor_username | varchar(255) / varchar(100) | 操作时姓名及账号快照，后续改名不影响记录 |
| created_at | timestamptz | UTC+8生成，接口携带+08:00 |

索引 ix_translation_project_note_project_time(project_id,created_at,id)；唯一约束 uq_translation_project_note_request(project_id,request_id)。GET/POST /projects/translation/{project_id}/short-notes 分别要求 projects:read / projects:write，验证项目存在且不是已迁移的标注项目。POST锁定项目行，校验重试身份及内容；客户端不能指定操作人或时间。迁移 tools/apply_translation_project_note_migration.py 可重复执行，仅创建本表和必要约束、索引，启动自动迁移保持关闭。

### `editor_draft`

仅保存尚未正式提交的编辑内容，不触发业务保存、报告确认或发送。账号隔离；本机400毫秒备份，云端3秒合并、最多20份一批、同一客户端单请求执行。乐观版本冲突保留本机内容，不覆盖云端新版。

| 字段 | 类型 | 规则 | 说明 |
| --- | --- | --- | --- |
| user_id | UUID | 复合主键、FK → app_user.id，删除级联 | 当前登录用户，接口不能指定其他人 |
| namespace | varchar(80) | 复合主键 | 模块，例如 work-report、global、form:client |
| draft_key | varchar(220) | 复合主键 | 记录身份；工作报告为报告日期 |
| payload | jsonb | 可空，单份不超过256KB | 不完整草稿；null为已清除的版本标记 |
| revision | integer | 非空 | 每次实际变化递增，防止旧窗口覆盖 |
| updated_at | timestamptz | 非空 | 实际保存时刻，接口转换为UTC+8 |

迁移脚本 `tools/apply_editor_drafts_migration.py` 仅创建此表，不回填、不修改业务表；启动自动迁移保持关闭。工作报告正式保存与草稿清除同事务执行，保留清除版本以拒绝旧请求重新写回。


### 笔译各级订单文件名称约束（2026-10-31）

新建及修改名称使用同一校验：非空、最多255个Unicode字符、单个真实文件名、尾部为已识别扩展名；禁止路径及Windows文件名禁用字符。格式源为 frontend/src/config/translationFileExtensions.json，18类共514个去重后缀，另支持 .r00～.r99、.z00～.z99、.000～.999 分卷后缀。以已识别后缀和文件名分隔边界检查多文件，不直接按普通逗号或空格切开；复合 .tar.gz 与 .docx.zip 都是单个文件。未知后缀提示核对，不能以版本号冒充；不验证实际文件内容或进行解压。

Python translation_file_name_rules.py 与前端 translationFileName.js 共用格式源和样例；母订单source_file_name/project_name同步，子订单sub_project_name、批量子订单、行内改名、稿件安排回写统一校验。读取原文目录时必须恰好一个有效文件，不再拼接多个文件或截断名称。批量导入允许多行，但每行生成独立子订单；按数量生成将序号放在扩展名前。历史记录不自动重写，不改名的局部状态/进度更新仍兼容旧数据。

订单号详情入口复用同一完整项目表单，含基础信息、进度跟踪、子订单、项目文件页签及简短记录。完整详情打开前重新读取项目，查看用户禁用表单编辑并隐藏保存操作；项目文件页签沿用原权限。无数据库结构变更。

### 简单需求、收到回复及各级订单安排（2026-10-31）

既有简短记录保留只读历史入口；新界面使用“简单需求”。项目状态增加 `simple_requirement`（简单需求）、`source_file_simple_requirement`（原文件+简单需求），既有状态字段无需结构调整。

`translation_simple_requirement`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| project_id | uuid | 外键 translation_project.id，删除项目时级联 |
| request_id | uuid | 与 project_id 组合唯一，重试不重复保存或通知 |
| original_text / translated_text | varchar(2000) | 原文非空，译文可空；仅去除首尾空白 |
| chargeable | boolean NOT NULL | 每条必须明确选择收费或不收费；不代替项目金额计算 |
| previous_status / saved_status | varchar(50) | 保存前项目状态与本次选定状态 |
| actor_user_id | uuid | 登录操作人，服务端取得 |
| actor_name / actor_username | varchar(255) / varchar(100) | 操作时姓名和账号快照 |
| created_at | timestamptz | UTC+8生成，接口显式+08:00 |

索引 `ix_translation_simple_requirement_project_time(project_id,created_at,id)`；唯一约束 `uq_translation_simple_requirement_request(project_id,request_id)`。锁定项目后核对原状态及更新时间，需求、状态、接收人及通知在同一事务写入。列表接口按创建时间及ID倒序分页，默认10条。

`translation_simple_requirement_recipient`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| requirement_id | uuid | 外键至简单需求，级联删除 |
| user_id / user_name | uuid / varchar(255) | 接收账号及发送时姓名快照 |
| notification_id | uuid | 本次通知ID；通知清理不删除收到回复记录 |
| received_at | timestamptz NULL | 本人明确回复收到的时间，已读不能替代 |
| reply | varchar(500) NULL | 首次收到回复内容，默认“收到” |

唯一约束 `uq_translation_simple_requirement_recipient(requirement_id,user_id)`；索引 `ix_translation_simple_requirement_recipient_user(user_id,received_at)`。通知人必须为笔译项目部当前有效人员（兼容主部门及跨部门归属），默认唯一匹配账号 shaofei，支持多选。发送人、接收人及有项目查看权限者可查看需求；仅接收人本人可回复，回复幂等且原子追加发送人通知。业务通知类型为 `translation_simple_requirement`、`translation_simple_requirement_receipt`；通知创建时间沿用香港本地无时区字段语义，既有通知 read_at 继续使用 UTC 无时区语义，两种时间的本功能接口均明确转换为+08:00。不改变其他通知历史时间解释。

`translation_arrangement_order_target`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| arrangement_id | uuid | 主键、外键 translation_project_arrangement.id，级联删除 |
| sub_order_id | uuid | 下级订单身份；不设删除级联，保留删除后的快照 |
| order_no / project_name | varchar(60) / varchar(255) | 安排时订单号与文件名称快照 |
| order_level | integer | 子订单为2，编号追加层级为3等 |
| previous_order_status | varchar(50) NULL | 安排前下级订单状态 |

索引 `ix_translation_arrangement_order_target_sub_order_id(sub_order_id)`。母订单安排沿用原表，无附属行；旧请求未指定目标时仍安排母订单。新请求 `target_order_ids` 明确列出目标，不自动包含下级；验证真实 parent_project_id 归属、重复目标及单批最多100项展开后任务。下级层级按母订单号后的数字点分段识别，三级归属其存在的编号上级，缺失上级时仍在母订单下呈现。每个所选订单与每位人员生成独立任务、保留统一执行顺序及修改历史；只更新所选订单的可安排状态。任务列表、执行顺序、历史及完成报告均包含实际订单号、名称和层级，工作报告不替换成母订单编号。下级删除后使用保存时快照并返回 target_deleted。

安排接口向任务本人及按既有工作报告规则授权的查看人返回母项目的 `customer_requirement_professional`、`customer_requirement_special`；项目安排和今日任务共用只读客户要求小窗。部门显示选择只保存在按“项目安排+当前账号”隔离的浏览器配置，不改变组织归属或权限。

迁移 `tools/apply_translation_requirement_migration.py` 仅创建以上三张新表及索引、约束，可重复执行；启动自动迁移保持关闭。组织架构的本次明确人员追加由独立 `tools/ensure_translation_project_department.py` 执行，与结构迁移分开，不覆盖已有部门归属，不在后续迁移时自动补回被人工移出的成员。

### 简单需求客户回稿时间、状态下拉与项目经理安排（2026-11-01）

弹窗复用既有 `translation_project.customer_deadline_time` 字段，保存时间和选择状态分别独立操作，核对项目更新时间防止旧窗口覆盖新数据。状态可选择完整笔译状态目录；保存简单需求沿用当前选定状态，不再限制为两种状态。日期按香港时间编辑、生成带+08:00的接口值，旧项目日期字段继续保存香港本地无时区值。父项目表单只同步本次明确修改的回稿时间及状态，不覆盖其他尚未保存字段。

`translation_requirement_dispatch`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| project_id | uuid | 外键 translation_project.id，删除项目时级联 |
| request_id | uuid | 与项目组合唯一；发送失败重试不重复通知 |
| requirement_id | uuid NULL | 关联的已保存需求；服务端验证同一项目，不级联删除历史快照 |
| requirement_snapshot | json NULL | 发送时关联需求的原文、译文、收费选择等快照 |
| content | varchar(10000) | 安排具体内容，去除首尾空白后非空，项目/安排查看者共同可见 |
| customer_deadline_time | timestamptz NULL | 发送时客户回稿时间，区别于之后修改的当前回稿时间 |
| actor_user_id | uuid | 发送人，登录身份取得 |
| actor_name / actor_username | varchar(255) / varchar(100) | 发送时姓名及账号快照 |
| created_at | timestamptz | 发送时间，接口+08:00 |

唯一约束 `uq_translation_requirement_dispatch_request(project_id,request_id)`；索引 `ix_translation_requirement_dispatch_project_time(project_id,created_at,id)`。发送时锁定项目并核对更新时间、通知人部门、有效账号及关联需求归属；原文/译文未保存的草稿不作为关联内容发送。安排、全部接收人及全部通知同事务保存；创建安排不改变父项目版本和业务状态。

`translation_requirement_dispatch_recipient`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| dispatch_id | uuid | 外键至安排，删除安排时级联 |
| user_id / user_name | uuid / varchar(255) | 所选笔译项目部账号及姓名快照 |
| notification_id | uuid | 本次发送给该接收人的通知ID |

唯一约束 `uq_translation_requirement_dispatch_recipient(dispatch_id,user_id)`；user_id 索引。发送人、有项目查看权限者及安排的接收人可查看共有内容；接收人不必额外拥有项目管理权限即可查看本人安排与回复回执。查看权限不授予其他人代为回复的权限。

`translation_requirement_event`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| project_id | uuid | 外键至项目，删除项目时级联 |
| subject_kind / subject_id | varchar(20) / uuid | project、requirement 或 dispatch 的业务身份 |
| event_kind | varchar(20) | project_update、received 或 completed |
| event_key | varchar(180) UNIQUE | 设置按项目+请求ID去重，回执按类型+业务ID+本人ID+步骤去重 |
| actor_user_id | uuid | 实际登录操作人 |
| actor_name / actor_username | varchar(255) / varchar(100) | 操作时姓名与账号快照 |
| payload | json | 项目设置的提交值、修改前后值与原保存结果；或回执 reply 文本，最多500字 |
| created_at | timestamptz | 实际操作时间，接口+08:00 |

检查约束 `ck_translation_requirement_event_kind` 限制项目事件为 project_update，需求/安排事件为 received/completed；索引 `ix_translation_requirement_event_subject(subject_kind,subject_id,event_kind,actor_user_id)` 及 `ix_translation_requirement_event_project_time(project_id,created_at,id)`。项目设置重试返回首次保存的版本，不让旧表单接受其他人后来修改的版本。只有被发送人本人可以回复，锁定其接收人行后依次记录“收到”“已完成”，重复点击不追加回执或通知。旧简单需求的收到时间沿用既有 recipient 行，新增已完成回执写入事件表，不改旧表结构。完成回执不自动改变整个项目状态。

项目经理安排通知类型 `translation_simple_dispatch`，回执通知类型 `translation_simple_dispatch_receipt`；均通过系统通知打开同一可拖动回执窗口。安排、回执、状态/时间修改列表默认10条分页；原需求记录及历史简短记录继续可见。迁移 `tools/apply_translation_dispatch_migration.py` 只创建上述三张新表及约束索引，不修改原有表，启动自动迁移保持关闭。


### 标注项目今日状态汇报（2026-11-01）

- `annotation_work_day`：本人项目按工作报告日（UTC+8、07:00换日）唯一；保存今日进行中/今日暂不进行、预计还需时间、首次进入进行中时间及乐观锁 revision。次日不沿用昨日安排。
- `annotation_work_submission`：每日项目各时点（11、15、18、21、end_shift）唯一汇报；保存完成进度、当日累计分钟、安排与剩余时间快照、提交时间。累计用时不得下降；重复提交拒绝。
- `annotation_work_reminder`：用户、自然日、时点唯一，记录已弹提醒的时间，避免多窗口重复。按班次区间、请假、考勤下班状态判断，周末按已发布值班安排处理。
- 每次汇报原子写入现有 `annotation_project_status_history` 的 progress 记录及当日 `daily_report_item`；同一用户/项目/工作报告日汇总一项，任务类型为标注项目，用时取最新累计值；`display_metadata.source=annotation_work_status`、`annotation_work_day_id` 和 `_feedback_key` 保持关联，旧编辑窗口与重新汇总不得覆盖或丢失汇报。
- 新字段 submitted_at、updated_at、entered_at、reminded_at 使用 timestamptz，接口显式 +08:00；现有进度与报告无时区字段沿用 UTC+8 本地时间存储。迁移仅创建上述三张新表及必要约束，不修改现有表、不回填业务数据；启动自动迁移关闭。

- `annotation_work_availability`：用户/工作报告日/时点唯一的空闲状态（是/否）、预计空闲时间（未定、30分钟内、30-60分钟、1-2小时、2-5小时）、revision 与 timestamptz 更新时间。选择是必须有预估，选择否清空预估。同步工作报告补充说明，不将预计空闲时间计为实际耗时；本功能实际创建四张新表。


### non_project_task_content（非项目任务具体内容）
仅新增扩展表，既有任务及周期模板表结构保持不变，无历史回填。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID | 主键 |
| task_id | UUID，可空 | 非项目任务外键，唯一，级联删除 |
| recurrence_id | UUID，可空 | 周期模板外键，唯一，级联删除 |
| content | TEXT | 具体任务，接口最多10000字，与备注独立 |

两个外键必须且只能填写一个；周期生成时复制模板内容。更新时间沿用所属任务/模板现有的UTC+8业务时间字段。
迁移入口：`tools/apply_non_project_task_content_migration.py`，仅创建新表及必要约束，支持重复执行。

### 标注今日安排状态持续保留（2026-11-01）

- 安排状态及预计还需时间读取当前用户/项目截至当日最近一次人工选择，跨天保持；未调整的项目默认今日进行中。每日汇报、累计耗时及空闲状态仍按工作报告日单独保存。
- 创建当日记录时沿用最近记录的 revision 再递增，避免跨天覆盖旧窗口。今日安排仅显示有效项目中安排状态为进行中的项目；“今日暂不进行”及“全部项目”入口保留恢复能力，列表与总数复用相同 SQL 条件。
- 项目进度上下文按所点项目 ID 查询并核对本人经理归属；每次打开独立表单实例。此调整无需结构迁移和历史数据回填。


### 标注今日具体操作（2026-11-01）

复用 `personal_daily_task`，无需结构迁移。`report_row.display_metadata.operation_source=annotation_daily_operation` 标识标注操作；`operation_stage` 为 `pending`（待进行）、`in_progress`（进行中）、`performed`（已进行）。每个项目的每个具体操作独立保存一行；关联项目由后端核对本人经理归属和今日安排后带出订单号、项目名称及标注项目类型。

- `estimated_minutes` 保存今日预计花费时间；首次进入已进行阶段时复制到 `actual_minutes`，之后实际用时可独立修改。
- `report_row.display_metadata.quantity/quantity_unit` 保存工作量和单位，加入报告时必填。
- `report_item_id` 非空表示已加入报告；加入前持久状态为 pending/in_progress，加入后状态为 completed，阶段仍为 performed。已加入操作不可再次编辑，报告内容在工作报告编辑。
- 按本人和 UTC+8 每日07:00换日的 `work_date` 隔离，跨日旧窗口拒绝写入；revision 防止并发覆盖。加入日报锁定用户及操作并在同一事务写入，重复点击返回已有结果，不重复追加。日报沿用 personal_daily_task 来源，重新汇总和旧草稿保存时保留已加入行。
- 标注操作从笔译今日任务列表排除，显示在状态汇报窗口下方的三个任务区。无历史数据回填、云端部署或结构迁移。


### 状态汇报任务区多业务入口（2026-11-01）

继续复用 `personal_daily_task`，不创建或修改表结构。`report_row.display_metadata.operation_source=annotation_daily_operation` 兼容历史标注任务区标识，新增口译项目、招聘项目、非项目工作和笔译任务也使用该标识；具体类型以 `report_types` 为准。非项目工作不要求项目 ID、订单号和项目名称。

- 点击笔译项目直接读取本人的未完成 `translation_project_arrangement` 和笔译类型自主任务，不附加日期、项目状态、人员筛选，也不分页截断；保留原任务订单/子订单、项目名称、内容和用时。
- `linked_source` 为 assigned/personal，`linked_task_id` 为原任务 UUID；同一用户、工作报告日及来源任务只加入一次。重复点击另一任务区不会重置已加入任务的阶段或编辑内容。
- 加入报告复用原任务完成事务，原任务、任务区记录和报告行一次提交；原入口已完成时识别已有 report_item_id，不重复追加。完成事务统一先锁本人，再锁项目、任务及报告。
- 任务区仍按工作报告日（UTC+8每日07:00换日）保存；标注项目选择仍只显示今日进行中的项目。口译、招聘复用工作报告项目选择器；非项目任务直接填写具体操作、预计用时。


### 工作台口译“我的任务”范围（2026-11-01）

只影响工作台的本人项目目录及任务区口译项目选择，不调整口译项目管理、通用工作报告项目目录。`kuangjiao`（旷姣）、`zixia`（紫霞）账号显示所有非取消、非已结款项目；其他口译项目部成员只显示本人为当前客户经理的同类项目，项目经理身份不额外扩大范围。客户经理以最新项目交接记录为准；没有交接记录时匹配所选母/子客户档案中的客户经理，不以咨询客服身份代替客户经理。

`cancelled`、`settled` 及其中文历史值排除；已部分取消、已结束但未结款项目继续保留。列表与总数使用同一筛选表达式；任务区口译选择默认不限订单日期，并在新建任务提交时复核范围。复用现有数据，无结构迁移或历史数据改写。


### interpretation_work_day：口译项目今日安排（2026-11-02）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID 主键 | 安排记录 ID |
| user_id | UUID 非空 | app_user 外键，级联删除 |
| project_id | UUID 非空 | interpretation_project 外键，级联删除 |
| work_date | DATE 非空 | 工作报告日，UTC+8每日07:00换日 |
| arrangement_status | VARCHAR(20) 非空 | in_progress 今日进行中 / not_today 今日暂不进行 |
| remaining_time | VARCHAR(20) 可空 | 与标注今日安排相同的六档预计还需时间 |
| entered_at | TIMESTAMPTZ 可空 | 当日首次进行时间，接口明确 +08:00 |
| revision | INTEGER 非空 | 正整数并发版本，跨天创建时沿用最近版本递增 |
| updated_at | TIMESTAMPTZ 非空 | UTC+8实际更新时间 |

唯一约束 `(user_id, project_id, work_date)`；状态、预计还需时间和 revision 含检查约束。读取本人/项目截至工作报告日最近一次记录，跨天不重置；未调整时默认今日进行中。安排独立于口译业务状态，不改写取消、结款等项目枚举。

工作台口译列表右侧使用“今日安排”入口，复用标注弹窗、字段搜索、拖动、固定底栏和校验；权限沿用口译“我的任务”范围。项目总览仍按未取消、未结款显示；任务区口译选择进一步排除本人安排为今日暂不进行的项目。

迁移：`tools/apply_interpretation_work_arrangement_migration.py`，仅创建该新表和必要约束，重复执行安全；不修改既有表或历史数据，服务启动不自动迁移。

### 笔译客户财务计价与小计（2026-11-02）

客户多语种参考价扩展（2026-11-02）：

财务修改记录扩展（2026-11-02）：`translation_customer_finance_event`（UUID主键、母项目ID外键/索引，删除级联、操作人ID及姓名快照、操作时间timestamptz）；`translation_customer_finance_event_item`（事件ID外键+订单ID联合主键、订单ID索引、订单号/项目名快照、修改前后JSON）。订单ID不设对子订单的外键，保留下级订单删除前的审计快照。记录价格、语种/货币/口径、调整后总价、说明、账单月份、继承与汇总变化；无实际变化不追加记录。价格、客户参考价回写及审计同事务，记录失败则全部回滚。查询支持按母项目/下级订单筛选与每页10条分页；查看权限沿用笔译项目查看权限。仅记录功能启用后的修改，不伪造过去记录。创建迁移为`tools/apply_translation_finance_audit_migration.py`，仅创建两张新表及必要约束。

客户财务默认筛选本人作为客户经理的订单，并自动打开客户经理筛选窗口；可切换全部或指定姓名。有项目经理变更记录时按最新记录的用户ID匹配；仅无记录的历史项目精确匹配客户档案经理姓名/用户名，避免同名或已清空经理的项目错误回退。列表、总数、客户小计使用同一条件。

客户经理筛选修正（2026-11-02）：“指定客户经理”改为客户部成员多选，人员来自组织架构的主部门及跨部门归属，兼容部门别名；销售部不并入客户部。包含未删除的停用成员并标识停用，便于查询其历史订单。前端提交重复查询参数`manager_ids`，不再传显示姓名作模糊检索。后端以项目最新客户经理用户ID作OR匹配，只有没有项目经理记录的历史订单才按选中人员的姓名/用户名精确回退；同名其他ID、已清空经理及部分姓名匹配不回退。指定人员条件优先于本人默认值，取消不提交草稿，确认后列表/总数/所有分页客户小计复用相同条件。无需新增或迁移数据表。

计价口径与同月订单同步（2026-11-02）：

- 新表`translation_charge_quantity_basis`：收费项ID主键/FK到`translation_sub_order_charge_item.id`（删除级联）、`mode varchar(40) not null`。保存计价数据来源，不改变旧收费表的metric枚举约束。新单价默认`customer_auto`；自动按客户统计、我司统计依次查找。每组按字符数（不计空格）、字数、中朝、外文字数、份数、页数、分钟、小时取首个已填值，零视为已填。手动指定客户口径记为`customer_auto:指标`。`company_characters_no_spaces`、`company_words`、`company_cjk_chars_korean_words`、`company_foreign_words`、`company_documents`、`company_pages`分别读取我司六种统计（字符数不计空格、字数、中朝、外文、份数、页数）。旧价格无附属行时仍按原客户指标计算，不自动改写。参考价的既有metric字符串字段保存对应模式，客户端与财务页共用选择器。
- 财务表单在调整后总价之前展示计算得出的总价，按草稿单价实时计算；有下级时按执行保存后的继承规则汇总，保留独立改价的下级，避免重复累计各级数量。缺少数量或客户多栏未选择时标记待填写，不计为零。
- 同月同步只以已保存的来源价格及账单月份为准，按同客户ID、同月份、同语种方向预览母/子/三级及更深订单，未独立登记月份的下级沿用最近上级；若整棵订单仅有一个已登记月份，母订单使用该月份。无可确定月份的订单不参与。确认时再次核对来源和全部匹配订单版本，并同事务更新各级单价及审计；保留数量、说明和能保留的手动调价，不能合并调价时整次回滚并提示具体订单。不写客户参考价，不改其他客户、其他月份或其他方向的订单。
- 可重复执行创建脚本：`tools/apply_translation_quantity_basis_migration.py`，仅创建该新表及必要约束；启动自动迁移保持关闭。

- `customer_translation_rate`：UUID主键，客户ID（FK，删除级联）、计价键SHA256、语种方向、单价Numeric(14,4)、货币、统计口径、计价数量Numeric(14,4)、版本、启用状态、操作人、更新时间timestamptz。唯一约束`(client_id,rate_key)`；金额非负、计价数量正数、版本正数。键由规范语种方向、货币、口径、计价数量组成。
- `translation_charge_direction`：收费项ID主键/FK（删除级联）、语种方向、参考价ID（FK，删除置空）、采用的参考价版本。不更改旧收费表；历史收费项未有关联时继续使用订单原方向展示。
- `customer_translation_rate_history`：UUID主键、客户ID（FK，删除级联）及索引、操作人ID/姓名快照、来源（客户资料/项目同步）、变更前后JSON快照、创建时间timestamptz。保留停用参考价的历史；客户参考价下发与项目价格调整均保留审计快照。
- 同步规则（2026-11-02）：客户参考价自动下发至无单价或仍与原客户参考价一致的项目；项目独立调整过的价格保留。项目回写客户必须点击并确认，校验客户及项目版本并具备写入权限；仅合并本次参考价，不删除客户其他方向。客户财务区域显示全部已登记订单的单价差异（不受客户经理筛选影响），可逐订单确认客户→项目或项目→客户。同步不改变项目数量、加班费、独立总价调整及说明；所有价格变更与审计同事务保存。
- 默认采用客户统计（`customer_auto`），只有一栏已填时直接采用，多栏时明确选择；也可选我司统计的字符数不计空格、字数、中朝、外文、份数或页数。多个方向分别计价，各币种小计，下级仅继承匹配方向。
- 可重复执行迁移：`tools/apply_customer_translation_rates_migration.py`，仅创建上述三张表及必要索引约束；常驻服务不自动迁移。

计价金额仍复用 `translation_sub_order_charge_item` 的母/子订单归属、单价、币种、统计口径、计价单位、账单月份、调整金额及说明字段；参考价与语种关联使用上列三张扩展表，不修改旧收费表结构。客户财务入口支持多条按语种方向计价的收费项；固定收费等其他明细不覆盖或删除。

- 默认人民币；“字数”映射客户统计维度 `characters_no_spaces`，默认每一个字符计价；“份数”“页数”分别映射 `documents`、`pages`，默认每份、每页计价。金额使用 Decimal、按分四舍五入；缺少数量不当作零。
- 母订单单价复制到无独立价格或仍与原上级价格一致的下级；单独修改后的下级价格保留。新增下级在同一创建事务中继承最近上级价格及账单月份，不复制调整金额。
- 订单层级沿订单号重建。存在下级的订单按直接下级金额汇总，最低层订单按自身数量计价，避免同时计入母/子/三级订单的数量。不同币种分别汇总。
- 账单月份筛选按母订单号中的年月判断，支持 TP-YYMMDD-NNN 与历史 TP-YYYYMMDD-NNN；同母订单的各级下级金额一并计入，不按收费项的登记月份拆分。客户、客户经理及关键词均支持多关键词包含匹配。分页、总数、客户小计复用相同条件；客户小计覆盖全部匹配母订单，不只统计当前页。
- 保存使用整棵订单树的价格/数量/更新时间版本摘要校验，并锁定母、子订单；过期表单返回 409。更新已有无时区字段时写入香港本地时间。服务启动不执行迁移。


### 口译客户财务及调整历史（2026-11-02）

- `interpretation_customer_finance`：`id`（字符串UUID主键）、`project_id`（口译项目FK，唯一，可空，级联删除）、`client_id`（客户FK，唯一，可空，级联删除）、`revision`（整数乐观锁版本）、`payload`（JSON）。项目与客户归属必须且只能设置一个。
- 项目 `payload.settlement` 可存账单月份、计费税口径、付款方式、收款状态及明细（金额、币种、日期、备注）、报价单/发票需求、客户说明和付款说明。项目 `payload.quotation` 存报价单标题、客户名称、计时明细和报价说明，与收费共用版本及调整记录。旧 JSON 可缺少这两个键，客户参考价记录不保存项目结算或报价单。
- 项目的 `payload.settlement.pricing_mode` 为 `time`（默认）或 `fixed`。固定收费金额按币种保存于 `payload.fixed_totals`，单价和加班费仅在按时长计费时参与合计。结算模式使用 `individual`、`monthly`、`sub_client`、`special`，历史 `statement` 按 `monthly` 处理。
- 项目 `payload.invoice` 存开票状态（`unissued`、`partial`、`issued`）及附件引用和备注（`proofs`）。发票按项目保存，与价格记录共用版本和修改记录。合并结算入口按对应账单月份和结算范围列出项目。
- `payload` 保存按方向组合的 `rates`（金额、货币、单位、数量、每日/半天小时数、含午餐时间）、加班费开关与总加班费、分币种调整后总价及说明。客户参考价同步只传递单价，不把项目数量、加班费或总价调整复制到客户。
- `interpretation_customer_finance_history`：`id`（字符串UUID主键）、`finance_id`（财务记录FK及索引，级联删除）、`revision`、`actor_id`（用户FK，删除置空）、`actor_name`、`before`/`after`（JSON完整快照）、`created_at`（带时区时间，接口UTC+8）。
- 客户参考价自动带入匹配方向的项目；仍沿用原单价的项目在客户改价时自动更新，保留各项目数量、加班费和调整后总价。独立改价的项目在客户财务区域显示差异，需选择同步方向并确认。项目普通保存不回写客户；显式同步须校验客户版本、项目版本及写入权限。
- 迁移入口 `tools/apply_interpretation_customer_finance_migration.py` 只创建这两张新表及必要索引约束，可重复执行；自动启动迁移保持关闭。

### 笔译预统计及交互调整（2026-11-02）

- 新表 `preliminary_word_count_metric`：`id uuid` 主键；`project_id uuid`、`sub_order_id uuid` 分别外键到母订单、子订单（级联删除），必须且只能填写一个；`metric_type varchar(40)` 使用既有六类指标；`count_value bigint` 非负；`updated_by uuid` 外键到用户（删除置空）；`updated_at timestamptz` 保存明确 UTC+8 的业务时间。项目/指标及子订单/指标分别唯一。迁移入口 `tools/apply_preliminary_word_count_migration.py` 仅创建新表及约束，可重复执行，不修改原字数表。
- 项目矩阵新增 `preliminary`，界面位于“客户统计”之后，显示“预统计（不用以计算费用）”。新增、编辑、各级订单、列表、导出及统计展示共用该维度；客户及我司计费口径均不读取预统计。
- 母订单存在子订单时名称可无扩展名，仍不允许包含多个文件名。新建接口可传 `initial_sub_order_names`（最多100个完整文件名），与母订单同事务创建；没有子订单的独立项目仍校验完整扩展名。
- 客户经理筛选使用独立可拖拽窗口，人员下拉不触发外部点击关闭；支持本人、多选指定及不指定人（全部订单，包括未指定经理）。取消不改变原条件，确认后列表、总数及客户小计使用相同条件。
- 新增笔译项目每次直接打开空白表单，不读取或恢复新增草稿，不显示草稿提示。切换前暂停原编辑草稿，项目ID、订单号、版本及客户/统计/时间字段不从旧内容带入；已有编辑草稿逻辑保持原用途。
- 项目同步客户参考价前重新读取客户最新参考价，显示客户名称/编号及同语种方向的价格、货币、统计口径、数量单位与差异，无对应方向明确提示新增。用户最终确认后再写入，继续校验项目和客户参考价版本；取消及关闭比较窗不写业务数据。


### 笔译字数逐级汇总（2026-11-03）

按订单号点号层级识别直接下级：二级子订单汇总到一级子订单，一级子订单汇总到母订单。四个来源（我司统计、客户统计、预统计、译员预估）的六种计量口径分别求和；空白不视为零，全部空白保持空白，显式零参与汇总。有下级时忽略父级原独立值，避免父级和下级重复相加；无下级继续使用自身统计。汇总在读取时批量计算，不回填历史统计、不改变表结构；列表、详情、字数弹窗、稿件安排和财务数据读取共用相同逻辑。汇总单元格只读，独立矩阵修改接口拒绝直接修改汇总值，完整项目表单保存跳过汇总节点的矩阵。预统计仍不参与计费。

### 客户对账单独立编排（2026-11-04）

- `customer_statement_workspace`：`client_id uuid` 主键/FK 到 `client`（级联删除）；一个客户共用一个编排空间。`revision integer` 为乐观锁；`payload json` 保存 `boards`（对账单编号、名称、抬头/账户/印章/月份文案、显示覆盖、税口径标签、画布 x/y）、`tasks`（以订单 UUID 为唯一键，包含唯一的 `board_id`、独立账单月份、收费行及首次导入 `original` 快照）、`roots`（生成汇总所需的订单树快照）。`updated_by uuid` FK 到用户（删除置空），`updated_at timestamptz` 使用 UTC+8。
- `customer_statement_workspace_history`：`id uuid` 主键；`client_id uuid` FK 到编排表（级联删除、索引）；`revision integer`、`actor_id uuid`（用户FK、删除置空）、`actor_name varchar(255)`、`action varchar(100)`、`changes json`（变更字段及前后值）、`before/after json`（完整编排快照）、`created_at timestamptz`（接口明确 `+08:00`）。恢复操作仍新增审计记录，不删除历史。
- 同月分期使用 `payload.boards[].period_month`（YYYY-MM）和 `period_number`（正整数）。首次分期在同一事务中给原账单标为第1期并新增空白第2期，保留原账单 ID 与任务归属；导入按账期 ID 选择目标，任务的月份仍为 YYYY-MM。
- 多月合并导入只添加尚未编排的任务，不覆盖已编辑内容或移动后的归属。任务按订单UUID唯一归属，同一订单的所有语种收费明细一起移动；只修改对账单，不回写项目名称、收费、工作量或原账单月份。修改、移动及恢复必须确认并校验版本；写入时锁定客户及其编排行。
- 行内容可编辑日期、项目名称、翻译方向、数量、计价文案、单价、计价数量、税口径文案、货币、小计和备注，订单号和任务身份不允许修改。抬头、账户、印章、展示月份和画布位置独立保存。调整小计参与导出合计；同时显示父子时汇总参考行不重复计费。不同币种分别合计。
- `tools/apply_customer_statement_workspace_migration.py` 可重复执行，只创建上述新表及索引/外键，不修改已有表；服务启动自动迁移继续关闭。预览、打印和Excel均读取已保存编排；导出检查编排版本，多个对账单输出到同一Excel的不同工作表。


### 客户类型（2026-11-04）

新增 `client_customer_type` 附属表：`id`（UUID 主键）、`client_id`（母客户外键，删除级联）、`sub_client_id`（子客户外键，删除级联）、`customer_type`（必填，限定个人客户／企业客户／行政/事业单位／社会团体／国际组织／NGO）、`updated_at`（带时区，UTC+8）。两个客户外键恰有一个非空，各自唯一。笔译项目客户财务右侧、客户管理基本信息显示同一类型；项目有子客户时读写子客户，否则读写母客户。两边保存共用一份类型记录，读取项目列表批量加载，不复制历史项目。未选择类型保持空白，清空后同步清除；项目保存与类型写入处于同一事务，未传类型的既有接口不清空已存类型。仅创建新表及必要约束，不修改已有表列。


### 项目报价单与单据要求（2026-11-04）

新增 `translation_project_documents`：`project_id`（UUID 主键，引用笔译项目并删除级联）、`statement_required`（可空布尔）、`quotation_data`（报价单 JSON，含标题、客户名称、服务明细、数量、单位、单价、货币及说明）、`quotation_revision`（非空整数，初始 0）、`updated_by`（操作人外键）、`updated_at`（带时区 UTC+8）。报价需求沿用原 `quotation_required` 字段。个人客户默认不需报价单和对账单，其他客户默认不需报价单、需对账单；显式勾选可覆盖默认值。项目表单与财务管理共用报价单弹窗及单份报价内容，新项目报价随主表单事务保存，财务入口直接保存并检查报价修订号；冲突返回 409。对账单勾选直接复用现有 CustomerStatementDialog，新项目需先保存再编排对账单。金额使用十进制定点运算、分币种合计，报价内容独立于项目实际收费。仅创建此新表及外键约束，不修改已有表。

#### 对账单需求确认与客户分组查看（2026-11-04）

- 对账单窗口分为“是否需对账单”“对账单查看”。需求页按母订单编号月份筛选（默认 UTC+8 本月，提供上个月快捷按钮），列表及总数使用同一条件；主表格直接修改 `statement_required`，复用 `translation_project_documents`，不新增重复字段。专用字段更新接口校验旧布尔值和项目更新时间，锁定项目后仅修改该字段并保留操作人/UTC+8更新时间，报价内容不变；项目主表单与列表共用同一值。
- 查看页以客户为入口，支持多关键词搜索、多选客户、按客户展开/收起独立编排区，不再要求选择项目。默认候选客户至少有一个需对账单的笔译项目；关闭该选项后可选择有笔译项目或已有编排记录的客户。显式项目要求优先，未设置时沿用母/子客户类型默认规则；子客户项目归入其母客户，已迁移标注项目排除。
- 编排可直接按 `client_id` 读取及合并导入；按客户导入固定覆盖该客户全部项目，月份仍由用户选择。可勾选“仅导入需对账单项目”，只影响本次新增任务，不移除已有编排。不同客户的任务归属、修改记录、导出和恢复保持隔离。本轮不修改数据库结构。


### 笔译付款情况共用窗口（2026-11-04）

项目表单与财务管理的付款情况复用既有 `finance_record` / `finance_payment`，不新增或修改表结构。新增 `/translation-payments/{project_id}` 查询及保存入口，按项目隔离，读权限为 projects:read 或 finance:read，写权限为 projects:write 或 finance:write。仅替换付款明细，保留原结账方式、发票、总价、备注等财务字段；保留已有付款记录 ID 和未修改记录的确认信息。修改过的明细清除旧确认状态。使用版本摘要防止旧响应覆盖新付款；金额固定为两位小数生成摘要，避免保存前后 Decimal 表示不同引起伪冲突。时间按 UTC+8 传输，既有无时区字段继续保存 UTC+8 业务本地时间。新项目付款草稿通过 payment_draft/payment_version 随项目同事务保存。

## 笔译付款确认与支付凭证（2026-11-04）

收费设置与财务管理付款情况共用母订单付款确认，阶段金额明细继续复用 `finance_record` / `finance_payment`，不自动以确认类型推算金额。

| 表 | 字段 | 含义 |
| --- | --- | --- |
| translation_payment_confirmation | project_id | 母订单 UUID，主键，关联 translation_project |
| translation_payment_confirmation | revision | 乐观锁版本，从 1 递增 |
| translation_payment_confirmation | is_paid | 是否已确认付款，与定金／全款状态对应 |
| translation_payment_confirmation | payment_option | 新界面提供 deposit 已付定金、full 已付全款；兼容历史 once 分次付款。Text 可封装 type、account、full_payment JSON，无需改表 |
| translation_payment_confirmation | proofs | 支付备注及签名截图引用，最多 20000 字符、9 张截图 |
| translation_payment_confirmation | updated_by / updated_at | 修改用户与带时区时间，接口统一 +08:00 |
| translation_payment_confirmation_history | id / project_id / revision | 历史 UUID、母订单与付款确认版本 |
| translation_payment_confirmation_history | actor_id / actor_name | 操作人及姓名快照 |
| translation_payment_confirmation_history | before / after | 修改前后 JSON，包含凭证引用 |
| translation_payment_confirmation_history | created_at | 带时区操作时间，接口统一 +08:00 |
| translation_settlement_number | project_id / payment_key | 笔译母订单与付款身份组成主键，全款为 full，分期为原付款 UUID |
| translation_settlement_number | number / date_code / sequence / installment | 唯一 TS 编号、香港时间日期及流水、可选分期后缀 |
| translation_settlement_number | issued_at | 首次保存实付金额的业务时间，保留历史登记日期 |
| translation_statement_number | board_id / client_id | 对账单 ID 主键及所属客户 |
| translation_statement_number | number / date_code / sequence / child_sequence | 唯一 TB 编号、主单日期及流水，子序号为 0 表示主单 |

截图字节复用 `editor_screenshot_blob`，业务图片保留类型为 business、expires_at 为空，不随聊天图片到期清理；取消勾选保留截图，移除当前引用不移除历史凭证。所有入口保存时校验付款 revision，防止旧窗口覆盖新付款记录。初始化脚本 `tools/apply_translation_payment_confirmation_migration.py` 可重复执行，仅创建上述两表及必要索引，不更改现有表。

付款账户扩展：`payment_option` 的物理类型保持 Text；有付款账户时存储 JSON 文本 `{"type":"deposit","account":"广州公司公账"}`，兼容历史纯类型值 `full/deposit/once`。接口仍分别提供 `payment_option` 与 `payment_account`（最多50字），无需结构迁移。历史 before/after 保存同样的接口快照；付款明细账户仍复用 `finance_payment.payment_method`。预置账户及自定义账户由公共选择器提供，自定义值随付款记录保存；本机选项缓存按用户隔离。

付款匹配订单复用该 JSON。全款选中的订单 UUID 记录于 `full_payment.matched_order_ids`，以所选订单的同币种计费合计作为核对金额，核对键为 `orders:币种`。分期付款按明细 UUID 在 `detail_matches` 独立保存订单 UUID 列表，修改选择随付款明细进入审计历史。

付款联动与全款核对：实际付款明细有正金额时同步为定金／部分付款，不以“已登记的预定金额全部支付”判定整单全款。手工确认全款时保留已有明细，界面无需继续填写明细。`full_payment` 保存已付金额 `amount`、`currency`、选定项目总价 `total_key`、`reference_label`、`reference_amount`、`match_status`（matched／mismatch）和 `mismatch_reason`。接口以 `full_payment_amount`、`full_payment_currency`、`full_payment_total_key`、`full_match_status`、`full_reference_label`、`full_reference_amount`、`mismatch_reason` 分别返回；金额不匹配时原因必填，标签及比对快照纳入原有修改历史。收费总价变更后重新核对并记录标签变化；未登记金额的历史全款返回 unverified，不伪造匹配结果。付款确认和明细在同一事务中保存，并继续校验付款版本及确认 revision。

尾款累计核对：付款确认为定金且明细包含尾款时，使用全部明细的实际金额累计（各次必须填写，零值有效），复用全款总价匹配、差异原因和历史记录机制。`full_payment.source=details` 表示服务器根据明细生成；`manual` 表示直接全款确认。累计金额不得由客户端覆盖。移除尾款后清除累计核对状态，保留其他明细。


### translation_duration_metric（笔译分钟／小时统计）

新建独立附属表；不改变 `word_count_metric` 和收费明细的既有约束。项目、子订单、稿件安排三种归属必须且只能有一种；同一归属及统计维度只保存一个时长单元格。

| 字段 | 含义 |
| --- | --- |
| id | UUID 主键 |
| project_id / sub_order_id / arrangement_id | 项目、子订单或译员安排；外键删除级联 |
| dimension | company、customer、preliminary、translator_estimate，或安排下的 planned、actual |
| metric_type | minutes 或 hours，二选一 |
| count_value | Numeric(14,4)，非负，零为已填写 |
| updated_by | 修改人，外键置空 |
| updated_at | 带时区时间，UTC+8 |

我司统计、客户统计每行的普通数量及时间合计只能填写一项；修改接口合并清空／填写后校验，历史多项数据不批量删除。父级仍汇总下级，混合分钟和小时统一为分钟。财务 `customer_auto` 自动先用客户统计中优先级最高的已填项，无客户统计则按相同顺序取我司统计，均未填时返回补录提示；明确选择我司口径时按所选口径计算。时间计价通过既有 `translation_charge_quantity_basis.mode` 保存真实单位，收费表物理 metric_type 使用兼容占位，不将占位用于计价。


对账单需求默认规则：`translation_project_documents.statement_required` 非空时保留手工选择；未手工指定时，个人客户、一次全款确认、或含尾款明细累计与项目总价匹配的已付清项目默认不需对账单，定金和未付清分期不自动取消。Python 读取、SQL 筛选、对账单客户候选及导入共用同一有效值。主表单与“是否需对账单”页签使用同一修改接口和并发检查；子订单随母订单。
客户参考价采用与同步：完整匹配语种方向、实际计量单位、币种、单价对应数量；客户报价必须明确单位，历史自动口径需编辑明确后选用。项目可保留我司／客户来源选择。跨订单批量同步只更新完整匹配项，不覆盖不同单位或币种的收费项，并在预览中列出跳过项。单／多订单客户筛选先应用当前查询条件，再按母订单计数；多订单按客户整体分页，小计基于全部筛选结果。

财务主表账单月份：可识别的笔译订单号按编号年月自动生成，子订单沿用母订单编号月份；展示、筛选、收费窗口及同月单价同步保持一致。`recorded_billing_month` 只保留收费记录中的原始月份，读取不回写历史数据。新保存收费按订单年月写入，审计记录保留原始月份变化。无法识别的历史编号回退已有收费月份，不再默认采用操作当月；对账单工作区跨月调整仍独立保存。


### 笔译财务父子汇总及客户单据分栏（2026-11-05）

- 字数统计已取消自动汇总：母订单与各级子订单均独立填写、保存和展示本单数据，存在下级不再锁定；修改或删除子订单不影响父订单统计。接口来源使用 `project` 或 `suborder`，不再生成 `suborder_aggregate`。各订单的我司统计、客户统计仍分别限制一种计量口径，零值有效。读取已有本单填报记录，不把旧派生汇总值自动写入父订单。
- 财务父级的 `price_aggregate`、`prices.source_orders`、`calculated_totals_excl_tax`、`calculated_totals_incl_tax` 为接口派生信息，不落库；父级只读显示来源单价与总价，末级改价逐级刷新，避免重复计费。旧父级收费记录保留在 `recorded_*`，不作为额外金额相加。
- 列表取消独立的“调整后总价”列。不含税及含税总价分别显示计算额、调整后金额；调整值复用原有字段，表示替换后的最终金额，清空恢复计算额，零值有效。
- 对账单管理按订单所属账单月份划分客户；任一项目需对账单则归入需对账单栏，否则归入无需栏。跨栏调整仅改该客户所选月份项目的 `translation_project_documents.statement_required`，不删除已有对账单、不改其他月份。使用项目集合及更新时间摘要校验并发，提交时锁定客户和项目。
- 对账单标题客户经理取当前显示项目的实际归属，支持项目经理转交记录、多位客户经理及未分配状态；不读取登录账号代替。以上均复用已有表，无新增表或数据库结构变更。


### 对账单待入账任务（2026-11-05）

对账单有效状态复用 `payload.boards`：`status=active|void`（有效/废除），`activation_order` 为客户工作区内的启用顺序；按客户/子客户、结算范围、月份及期次保证唯一有效，合并月份账单占用其包含的每个月份。子账单使用 `status_period_month/status_period_number` 继承所属账期，保留原有父子编号规则。新建或手动启用优先，其他冲突账单自动废除。历史无状态字段按账单顺序计算兼容结果，读取不回写业务库。

废除或删除时，在既有历史表 `changes.archive` 保存完整对账单展示快照、状态 `void`、归档原因、月份、订单及结算范围。保留原任务和金额内容，主窗口不显示废除账单；历史版本接口按工作区和结算范围读取快照，沿用私有字段脱敏规则。`archived_revision` 防止同一废除状态被反复归档。现有删除记录可从 `before` 快照还原历史展示，不进行历史数据维护或表结构迁移。

“查看历史版本”同时包含原生成快照、删除和废除记录，可逐份调整有效/废除。`active_history_id` 标记当前启用版本；恢复历史单据前先预览同月同期冲突并校验确认摘要，确认后废除冲突单据、保留新历史快照。普通结算项目按 `root_id` 校验不得同时归入多份有效账单，含跨客户工作区；特殊结算显式例外。违反约束时阻止保存并提示在财务主表调整“结款模式”为“特殊结算”，不会自动修改项目模式。客户项目列表返回实际有效账单及期次，并支持已入/未入、已分期/未分期和具体账单筛选；计数与分页使用同一筛选条件。

当前有效对账单的备注默认读取 `translation_finance_note.customer_note`；在对账单内修改备注时，同事务更新对应财务客户说明，并保留财务与工作区审计。历史版本使用归档快照，不随现行说明变化。母订单或中间级子订单保存客户/内部说明时，按子订单号层级前缀同步写入其全部下级对应字段；两类说明独立同步。覆盖下级非空且不同内容前，返回变更清单和校验摘要，前端弹窗确认后以 `X-Finance-Note-Sync-Plans` 重试；摘要含订单、字段和修改前后值，内容发生变化时必须重新确认。取消不提交本次事务。不新增表，不自动迁移或回填历史数据。

复用 `customer_statement_workspace.payload.tasks`，不新增表或修改已有表结构。任务唯一键不变；`pending=true` 时 `board_id=null`，`month` 为目标账单月份，`pending_from` 保存调配前月份和对账单，`pending_actor`、`pending_at` 保存操作人及 UTC+8 时间。可选 `pending_target_board_id` 保存明确选择的目标账期对账单 ID，生成时优先使用该目标，预览和待入账列表回显其期次；重新选择自动匹配、撤销或纳入账单时清除。目标必须属于当前客户/子客户、月份及结算范围；目标已删除时拒绝生成并保留队列。原始项目、收费和订单月份均不修改。

生成月份时在客户锁及工作区版本校验内自动接收目标月份的全部待入账任务；不受原订单月份、当前项目范围或需对账单筛选排除。任务原文及单价等已编辑内容保留。任务字典保证唯一归属，重复生成不重复加入，所有变更与自动纳入清单进入既有历史表的前后快照。删除已接收待入账任务的账单时，这些任务退回待入账，避免重建遗漏；撤销待入账恢复调配前归属，原账单已删除则拒绝撤销并保留队列。

客户月份列表额外包含该月有待入账的客户，即使该月没有原生订单；待入账客户不允许直接移入无需对账单栏。原月份重新导入保留队列状态；多份同月份对账单要求明确目标，失败不消费待入账任务。


### 对账单专门授权及历史重组（2026-11-05）

- `customer_statement_grant`：主键 `(user_id, client_id)`，`edit_content` 控制内容编辑，`cross_client` 控制跨客户调配；`revision` 乐观版本，`granted_by` 授权人，`updated_at` UTC+8 时间。仅已核对账号 `williamzhao`（赵震锋）可以配置或撤销，其他管理员角色不替代该授权。赵震锋保留账单内容与跨客户管理权限。
- `customer_statement_grant_event`：每次授权／撤销保存人员、客户、操作人及姓名、修改前后权限 JSON 与 UTC+8 时间；既有记录不覆盖。
- `customer_statement_task_owner`：`task_id` 主键确保任务跨客户唯一归属，`client_id` 指向当前归属客户；旧账单在用户执行保存动作时登记，不做维护性回填。重新导入跳过其他客户已持有任务，历史恢复也不得制造重复归属。
- 同客户合并、分拆、任务移动及账单重命名不要求内容编辑授权；正文、单价、金额、抬头及恢复原始内容需授权。跨客户需所有来源与目标客户的跨客户授权；迁入任务保留不可由字段编辑修改的 `origin_client_id`、`origin_client_name` 和订单号，正文修改同时校验归属与所有来源客户的内容权限。
- 跨客户操作按客户编号顺序加锁，复核版本与权限，以单一数据库事务保存各客户工作区、任务归属及历史快照；共享 `operation_id` 关联多方记录。失败全量回滚，不允许单独恢复一方跨客户历史，反向调配需走同一跨客户入口。
- 同客户调整复用已有历史表，存储完整 `before/after`；历史接口提供完整快照及逐字段差异。汇总调整无法无损分摊到部分任务、或合并冲突时拒绝处理，不静默丢失或重复金额。


对账单授权支持人员与客户多选，按所选人员×客户组合在同一事务中批量保存；每个组合独立校验 revision 并写入授权调整记录。任一组合版本过期则全部拒绝，不部分提交。混合权限可保留原值，明确选择后才统一变更；无新增表或字段。


财务主表与对账单的客户经理入口复用同一筛选窗口和状态（本人／全部／指定多人）。是否需对账单列表与客户分组复用 `finance_manager_scope.manager_fields`，使用项目最新客户经理身份及历史精确姓名匹配。客户分组待入账按原项目经理筛选，跨客户来源计入归属客户；需求跨栏修改也限定为当前经理与月份范围，版本校验沿用相同范围。仅调整展示与筛选，不修改项目经理归属数据，无结构变更。
### translation_finance_note（笔译财务说明）

按母/子订单保存独立说明，不修改项目名称等原始项目字段。原收费备注作为内部说明读取；存在收费项时内部说明同步其 `remarks`，无收费项时使用本表。客户说明单独保存。新生成对账单只带入客户说明，客户说明为空则备注留空，禁止回退到内部说明或原项目备注。历史对账单快照保持原内容，可通过“更新客户备注”确认同步并保留前后记录。

| 字段 | 含义 |
| --- | --- |
| order_id | 订单 UUID，主键，等于母订单或子订单 ID |
| project_id | 母项目 ID，关联 translation_project，删除级联 |
| sub_order_id | 子订单 ID，可空且唯一，关联 translation_sub_order，删除级联 |
| internal_note | 内部说明，无收费项时的保存位置 |
| customer_note | 客户说明，默认空字符串，作为生成对账单的对外备注 |
| revision | 每次说明修改递增，参与财务版本校验 |
| updated_by | 修改人，关联 app_user，删除置空 |
| updated_at | 修改时间，带时区，业务时间 UTC+8 |

说明修改同时写入既有财务修改记录，保留修改前后内容。初始化脚本：`tools/apply_translation_finance_notes_migration.py`，仅幂等创建新表，不回填旧表。

### customer_statement_company（对账单公司主体）

独立保存公司主体，不修改既有设置表。`key` varchar(30) 主键，当前为 company；`company` varchar(255) 必填，限广州总公司、深圳分公司、上海分公司；`updated_by` UUID 关联 app_user，删除人员时置空；`updated_at` timestamptz，统一 UTC+8。设置修订号沿用 customer_statement_settings.revision，同事务保存。默认广州信实翻译服务有限公司，新生成对账单保存主体快照，历史抬头不回填。

### client_project_confirmation（项目曾确认凭据）

`project_id` UUID 主键并关联 translation_project，删除项目时级联删除；`received_at` timestamptz，可空，记录该项目来稿时间；`confirmed_at` timestamptz 非空，首次确认时间，统一 UTC+8。项目进入已确认、后续正常节点或从已确认回退时，同一业务事务记录凭据并自动更新客户/子客户合作状态。客户列表和详情按相同派生表达式读取历史已确认/正常后续节点，读取不回填业务表；待确认或未确认即取消不自动认定合作。

对账单工作区 JSON 的 fields.issue_date 保存首次生成日期（UTC+8业务日期），读取不随当天改变；旧账单从首次出现的历史版本时间还原展示日期，缺失历史时留空，不回写原数据。

### customer_statement_default（客户对账单默认需求）

client_id UUID 主键关联 client，删除客户级联删除；choice varchar(20)，限 required（默认需）、not_required（默认不需）、unknown（未知）；updated_by UUID 关联 app_user，删除人员置空；updated_at timestamptz 统一 UTC+8。与客户税口径配置共用 customer_statement_preference.revision，同一事务保存。只作为 translation_project_documents.statement_required 为空时的派生默认，明确项目选择优先，已付全款的未设置项目默认不需，未知时沿用客户类型规则，不批量回写项目。

### customer_translation_finance_default（客户笔译财务默认设置）

| 字段 | 类型 | 用途 |
|---|---|---|
| client_id | UUID | 主键，关联 client.id，删除客户时级联删除 |
| payment_method | varchar(20) | individual 逐笔独立结算、monthly 多单合并结算，空值沿用自动判断。历史 statement 按 monthly 读取，独立保留原对账单需求。 |
| quotation_required | boolean | 默认是否需报价单，空值沿用项目原有规则 |
| invoice_required | boolean | 默认是否需发票，空值沿用项目计费口径 |

设置与 `customer_statement_preference.revision` 共用版本，项目的人工设置优先。项目单据 JSON 的 `_quotation_required` 标记已明确设置过报价单需求，`_invoice_required` 保存发票需求的项目覆盖值。

笔译单据默认值与结算模式变更记录复用 `customer_translation_rate_history`，通过 `origin` 区分 `document_defaults_client`（客户管理）和 `document_defaults_project`（价格与付款）。前后快照只存变更的字段，同时保存操作人和 UTC+8 时间。项目单据 JSON 的 `_cleared_price_orders` 记录已主动清空单价的订单 ID，供参考价自动带入时跳过。

笔译订单差异继续复用同一历史表。`order_rates` 和 `order_documents` 的后快照包含 `order_id`、`order_no`、`revision` 和 `values`，按订单和类别分别编号。订单保存自动记录差异，客户管理直接修改的最新设置同步到关联订单，单价按翻译方向、计价单位、计价数量和币种匹配。

### customer_statement_progress（客户月度对账单进度）

client_id UUID 关联 client、billing_month varchar(7) 联合主键；progress varchar(20) 限 not_started（未开始）、partial（部分完成）、completed（全部完成），无记录时按未开始展示；revision integer 乐观版本；updated_by UUID 关联 app_user；updated_at timestamptz，统一 UTC+8。进度按客户及账单月份独立保存，客户经理筛选不改变该客户当月进度。

### customer_statement_progress_event（对账单进度调整记录）

id UUID 主键；client_id UUID 关联 client，billing_month varchar(7)，分别有索引；before/after varchar(20) 保存调整前后进度；actor_id UUID 关联 app_user，actor_name varchar(255) 保存调整人快照；created_at timestamptz 统一 UTC+8。与进度修改同事务写入，重复提交同状态不增加变化记录。


### translation_project_contact（笔译项目客户联系人）

project_id UUID 主键，关联 translation_project.id，删除项目级联删除；contact_name varchar(255) 非空，保存本项目客户联系人姓名，不复用客户档案的 manager_contact 联系方式；updated_by UUID 可空，关联 app_user，删除人员置空；updated_at timestamptz 非空，统一 UTC+8。仅在提交联系人时写入，不回填历史项目。个人客户未独立填写时界面默认客户简称；联系人不进入笔译邮件主题或正文。


### client_contact_person（客户多联系人名录）

id UUID 主键；client_id / sub_client_id UUID 分别关联 client / sub_client、删除级联，CHECK 限且仅限一个归属；contact_name / normalized_name varchar(100) 非空，normalized_name 为去首尾空白并 casefold 的去重键，各归属内唯一；position integer 排序；is_active boolean 选择是否可用，移除联系人仅停用、不删除历史项目中的联系人姓名；updated_at timestamptz 统一 UTC+8。客户接口 contact_names 为完整联系人列表，旧 client_manager 兼容首位联系人。笔译项目保存新联系人时自动加入所属客户／子客户名录，不更改其他客户名录。联系人名录变化会更新客户版本时间，以避免旧编辑窗口覆盖新联系人。


### business_number_lease（业务编号窗口占用）

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| id | UUID PK | 随机占号凭证，只在当前窗口内存保存 |
| owner_id | UUID FK app_user | 占号账号 |
| window_id | UUID | 每次打开新建窗口的随机标识；重试幂等 |
| scope | varchar(180) | 业务类型；下级编号附上级 UUID |
| number | varchar(100) | 服务端分配编号，与 scope 组成唯一约束 |
| state | varchar(20) | active / used / released |
| created_at | timestamptz | UTC+8 占号时间 |
| expires_at | timestamptz | 15 分钟有效期，打开窗口每分钟续期 |

关闭未保存窗口、占用过期和业务记录成功删除后，编号重新进入可分配池，优先复用最小可用编号。每次占用都签发全新 UUID 凭证，旧窗口不能操作复用后的编号。正式保存同一事务确认 used，失败回滚后仍可继续填写。已保存且未删除、仍在有效占用的编号不回收。只恢复业务草稿，不恢复编号或凭证。


### business_number_deletion_history（编号删除历史）

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| id | UUID PK | 每次删除的独立记录，不因编号复用覆盖 |
| scope | varchar(180) | 业务类型及上级记录作用域 |
| number | varchar(100) | 删除前编号 |
| entity_type | varchar(100) | 原业务类型 |
| entity_id | varchar(80) | 原记录ID，不随编号复用改变 |
| entity_name | varchar(500) | 原名称快照 |
| actor_id | UUID FK app_user | 删除人，账号物理删除时置空 |
| actor_name | varchar(255) | 删除人姓名快照 |
| deleted_at | timestamptz | UTC+8删除时间 |
| snapshot | JSON | 删除前业务记录字段快照 |

删除历史独立保留，不外键关联业务主记录。写入快照、删除和编号回池处于同一事务；删除失败一起回滚。软删除的招聘需求原编号移入历史，主记录使用内部删除键释放唯一约束；技术任务保留主体与关联记录，删除编号链接以释放唯一约束。编号复用后每次历史以原记录ID及独立历史ID区分。表单“编号删除记录”支持多关键词搜索与查看。只记录正常删除，不在迁移时批量改写历史业务数据。

笔译列表在“删除管理”中提供“订单删除记录”，笔译母/子订单表单入口同名。查询可包含 `translation` 及 `translation_suborder:*` 全层级历史，订单号、客户名称和删除日期范围按 AND 组合；客户全称及简称分别允许多关键词包含匹配，结束日期包含当天（UTC+8）。新笔译删除快照保存客户全称和简称，后续客户改名不改变该快照；旧子订单优先回溯母订单删除快照，缺少名称时从仍存在的关联客户档案回退，不改写历史记录。无可用历史客户信息时显示空值，不推测客户名称。


### translation_order_folder（笔译文件夹订单元数据）

- `sub_order_id`：主键，关联 `translation_sub_order.id`，订单删除时级联移除。
- `source_kind`：`local`、`unc` 或 `manifest`（复制/文件清单导入，仅解析清单，不枚举实际目录）；`root_path`：所选根目录完整路径。沿用既有 varchar(10)，无需结构迁移。
- `relative_path`：含所选根目录名称的相对目录层级；`files`：该目录直接包含的文件名称 JSON 清单。
- 所选根目录对应既有母订单，下面三层目录分别对应一至三级子订单；文件始终作为所属目录的下一级订单，最深四级子订单。目录名称无须扩展名，文件名称须保留扩展名。
- 本地文件夹由浏览器枚举相对路径，绝对根路径由用户填写；UNC 使用现有白名单与服务桌面会话权限读取。只读取文件清单，不上传正文。


### translation_folder_import_log（目录导入及空文件夹记录）

`id` UUID 主键；`project_id` 关联母订单（删除级联）；`actor_id` 关联操作人（删除置空）；`created_at` 为 UTC+8 带时区业务时间；`source_kind`、`root_path` 记录来源及完整根路径；`empty_folders` 为无任何下层文件的目录相对路径 JSON 清单；`created_count` 记录本次生成子订单数。每次确认导入均记录，空文件夹不占用编号、不生成订单。管理窗口可查看，Excel 的第二张工作表包含记录。

`translation_folder_import_log.empty_detection_complete`：布尔值，标记本次目录枚举是否能完整检测空文件夹；不支持原生目录枚举的浏览器兼容模式记为 false，页面和导出明确标注。


### translation_order_inheritance（笔译订单字段继承）

- 凯琛留学教育的文件子订单在 `overrides.certificate` 中保存 `category`（文件类型二级）与 `review`（需人工核实）。该项仅属于当前订单，不向下继承。原有 `file_type_secondary` 仍为文本类型。母订单继续使用 `project_file.file_type_secondary`。

- `sub_order_id`：UUID 主键及 `translation_sub_order.id` 外键，删除子订单时级联移除。
- `overrides`：非空 JSON，仅保存子订单显式覆盖的字段和值；键缺省表示随直接上级更新，显式 null 表示单独清空。支持 `service_content`、`language_pair`、`customer_deadline_time`、`customer_requirement_professional`、`customer_requirement_special`、`remarks`、`file_type_secondary`、`status`。时间值为明确 +08:00 的 ISO 文本；已有订单时间列继续按既定业务时间语义存储。
- 根项目原字段保持原表；新表不回填历史数据。读时保留旧有手工差异，首次修改时在同一事务固定覆盖项，然后从直接上级逐层更新未覆盖字段。恢复继承使用接口 `inherit_fields`。字数独立使用现有逐级汇总服务，不从父级复制统计量。
- 响应 `inherited_fields` 标记继承项，`child_field_differences` 返回后代差异。相同差异覆盖整棵分支时只展示最上级子单号；翻译方向只提示不同方向。


### translation_project_submission（笔译项目提交方式）

`project_id` 为 UUID 主键及 `translation_project.id` 级联删除外键；`emergency_notice` 表示本次项目按“（紧急）项目预告知”保存，邮件主题和正文均明确标注资料待补；`sub_orders_reviewed` 表示用户已进入子订单管理确认资料。只通过业务保存动作写入，不批量回填历史记录。

正常表单提交须 `submission_mode=normal`、`sub_orders_reviewed=true`，并为每个末级文件订单填写至少一项我司/客户统计（零有效，预统计不算完成）；新建项目的 `initial_sub_order_details` 在同一事务内保存子订单字段和统计后检查。`emergency_notice` 跳过子订单资料检查，正常提交会清除紧急模式。实际邮件发送再次按当前订单资料检查，不只依赖前端按钮。


### 笔译项目会话发送新表

- `translation_chat_config`：单行 `id=1`；`settings` JSON 保存参与人范围、周一至周六默认人员、请假替补、周日值班候选及补充 @ 范围；`revision` 用于并发检查，`updated_by`、`updated_at` 记录操作者及 UTC+8 时间。默认参与人为全体在用账号；默认少妃、Thomas、孟花/李娴按已确认账号匹配，不写入历史数据。
- `translation_project_conversation`：`project_id` + `day` 复合主键；`room_id` 唯一会话目录、`folder_id` 日期目录、`title` 完整名称。目录显示别名保留完整名称，不修改旧分类名称列长度；同一项目同一天复用会话，不同日期归入各自 YYMMDD 目录。
- `translation_chat_dispatch`：UUID `id`、全局唯一 `request_key`、项目/会话/操作人、`message_ids`、完整邮件正文/HTML/提醒对象/警告快照 JSON、UTC+8 `created_at`。重复请求幂等，新的发送操作使用新请求键；计数只统计成功事务。
- `translation_mail_chat_intent`：`mail_id` 主键外键，`audience` 保存邮件成功后需联动会话的意图，`error` 保存独立会话错误。与邮件快照同事务写入，SMTP 成功后才执行会话发送，邮件失败不执行。邮件投递与会话失败分别反馈，失败邮件重试继续沿用原渠道选择。

周日仅匹配已发布月度周末值班（兼容旧发布计划），不读取未发布草稿；请假者不自动 @，未匹配时返回提示，允许本次补充提醒人员。全部成员与真实 DiscussionMention 关系同事务写入，纯正文 @ 不代替通知。正常资料检查同笔译保存流程。


### 项目关键客户信息与联系方式可见范围（2026-11-08）

- 口译、标注、招聘新增/编辑表单的关键区统一展示客户简称、全称、客户联系人、联系人联系方式、联系人说明；说明为选填，联系人必填标记由公共表单规则驱动。联系人详情复用既有 `client_contact_person` 与 `client_contact_person_detail`，本轮不新增数据表或数据库列。
- 项目写入接口增加仅用于同步客户资料的 `client_contact_method`、`client_contact_description`、`client_contact_version`，保存后从项目实体参数中移除。按所选母/子客户及联系人姓名精确更新；不覆盖其他联系人，校验联系人详情版本，过期返回409。
- 客户联系方式明文仅对客户部、销售部（含销售）、行政与财务部成员开放，支持主部门及共享部门成员关系；管理员角色本身不绕过部门限制。`/client-contact-people/access` 返回可见能力，联系人接口返回姓名、说明、联系方式及版本，受限用户不返回联系方式明文。
- 统一响应脱敏覆盖客户、子客户、项目及嵌套联系人JSON；受限用户不返回历史邮件主题中的客户联系方式。项目导出同样移除联系方式与可能包含联系方式的历史邮件主题，项目邮件预览按当前用户部门隐藏联系方式。
- 受限用户仍可编辑联系人说明等普通业务资料；后台保留原联系方式，防止空值表单覆盖隐藏数据。客户/子客户写入、项目写入及旧联系人跟进更新遵循同一规则。
- 已有无时区客户更新时间继续写入香港本地时间，联系人名录更新时间带时区；不改历史时间或已有字段结构。


### 母订单原文件转首个子订单（2026-11-08）

新增表 `translation_mother_split`：project_id UUID 主键并关联 translation_project（删除级联）；first_sub_order_id UUID 唯一关联 translation_sub_order（删除置空）；original_information JSON 非空，保存非客户身份字段、完整统计、收费项、岗位和文件路径快照；needs_review boolean；actor_id、reviewed_by 关联 app_user（删除置空）；created_at、reviewed_at 为 UTC+8 带时区业务时间。迁移只创建此表及必要约束，不改旧表或历史数据。

手工小量、数量批量、文件名导入显式传 preserve_original_file。母订单原名称能通过完整扩展名校验且没有子订单时，在持有母单行锁的同一事务中先保留原文件为 .001，再生成新子订单；原名称无扩展名、已有子订单、已转换时不重复处理。母单名称去掉最后一个扩展名；原文件继承字段固定在子订单，母单后续修改不覆盖原内容。列表与详情返回 mother_split_review；首个子订单额外返回 original_project_information。母订单编辑提交 mother_split_reviewed 时记录复核人及 UTC+8 时间。客户身份及联系人继续由母订单关联，复制过程不新增客户。


### 简单需求统计来源（2026-11-09）

新增表 `translation_simple_requirement_word_count`：`requirement_id` UUID 主键，关联简单需求（删除级联）；`project_id` UUID 非空索引，关联笔译母订单（删除级联）；`matrix` JSON 非空，保留本次登记的统计维度、口径和数量；`created_at` UTC+8 带时区业务时间。迁移只创建此表及必要约束、索引，不修改旧表或历史数据。

保存简单需求可选提交 `word_count_matrix`，与需求、项目状态及通知同事务写入。数量按来源维度、相同口径累加到当前母订单的原统计；有子订单时，母订单显示下级汇总另加本母订单简单需求贡献，避免被下级汇总覆盖。需求请求ID沿用原幂等约束，同一请求重试不重复累加；相同请求ID不同统计返回409。无子订单的我司/客户统计必须与已有口径一致；空白不累计，零保留登记记录，分钟/小时按单位换算。返回 `simple_requirement_word_count_matrix` 标识简单需求来源和累计数量，需求历史返回单次 `word_count_matrix`。

首次把带扩展名母单复制为原文件子单、或按方向拆分时，简单需求仍归母订单，复制统计时扣除此贡献，避免原文件子单与母订单再次重复计数。统计展示与记录保留原数量，不包含未保存窗口内容。

### 笔译订单计费税口径（2026-11-10）

新增 `translation_billing_tax_mode`：`order_id` UUID 主键（母订单或子订单）；`project_id` UUID 非空索引，外键关联 `translation_project.id`，删除级联；`mode` varchar(16)，CHECK 限定 `excl_tax` / `incl_tax`；`updated_by` UUID 非空，保存修改人；`updated_at` 带时区业务时间，统一 UTC+8。迁移 `tools/apply_translation_billing_tax_mode_migration.py` 只创建此表及必要索引、约束，不修改旧表、不回填历史数据，启动自动迁移继续关闭。

含税与不含税原金额独立保留。只有一套金额时自动选唯一有值的口径（0 有效）；两套都有时采用人工选择，未选择沿用客户原税口径默认值。接口增加 `billing_tax_mode`、`effective_billing_tax_mode`、`billing_totals`，父级计费总价按子级实际口径汇总，不重复计数。修改同原收费事务保存，财务审计记录修改前后；新生成对账单和计费总价采用此选择，历史已生成账单不回写。不同口径项目合单时，对外预览与 Excel/PDF 显示按项目区分税口径。


### 每条付款明细的支付截图及备注

`ProjectPayment.proofs` 为最多 20000 字的截图引用及备注文本，随付款明细读写；不修改 `finance_payment` 表结构。独立凭证按付款明细 UUID 保存在 `translation_payment_confirmation.payment_option` 既有 JSON 文本的 `detail_proofs` 对象中。读取确认对象通过 `payment_details_proofs` 返回映射；明细接口为每行返回 `proofs`。历史只有项目级凭证时，首次明细回读将其作为首条明细的凭证展示，保存时保留既有凭证。旧客户端未传 `proofs` 时保留原值，新版显式空字符串表示清除。

每条明细的截图签名均校验并按业务附件永久保留。明细编辑或删除记录修改前后明细快照（含 `proofs`）到既有付款确认历史；清空与切换付款类型仍归档原明细。未改变的付款行保留原确认信息；凭证变化视为该付款行发生修改。凭证明细映射纳入付款版本摘要与确认修订号，避免旧窗口覆盖。


### 口译、标注、招聘项目会话发送与邮件联动（2026-11-10）

- `project_chat_dispatch`：`request_key` UUID 主键，为每次发送的幂等标识；`module` varchar(30) 业务模块；`project_id` UUID 非空索引，按 module 对应项目表（跨模块审计关联，不新增旧表字段）；`room_id` UUID 外键关联 `chat_session_category.id`；`actor_id` UUID 外键关联 `app_user.id`；`mail_id` UUID 可空外键关联 `business_mail.id`，邮件删除时置空；`snapshot` JSON 保存会话标题、归档目录 UUID、业务日期、发送主题、讨论消息 ID 和紧急标记；`created_at` 带时区业务时间，统一 UTC+8。完整正文保存在既有 `chat_discussion_message.content`，不截断。
- `project_mail_chat_intent`：`mail_id` UUID 主键及外键关联 `business_mail.id`，删除级联；`error` Text 可空，保存邮件已发送后会话发送失败的原因。意向与邮件一起落库，SMTP 失败不发送会话；邮件重试成功后继续联动，确定性请求键防止重复会话消息。
- 会话补充提醒名单复用既有 `translation_mail_chat_intent.audience` JSON：该历史表的外键指向通用 `business_mail.id`，口译联动邮件也可保存其提醒快照；按邮件所属项目类型分流，不改变旧表结构。SMTP 失败或会话失败后重试沿用原名单。单独发送会话通过请求 `audience` 传入全体、部门或人员，并与原自动提醒人员合并去重，生成真实提及关系；不改变邮件收件人。
- 标注、招聘页面只保留会话发送及紧急会话预告，不需要邮件配置；口译可选择仅会话、仅邮件或邮件成功后联动会话。团队会话的生成内容不带入客户联系方式，按模块/业务日期/项目归档；每次发送的记录用于幂等和审计，仍保留人工再次发送的能力。
- `tools/apply_project_delivery_migration.py` 仅创建上述两张新表及必要索引与约束，可重复执行，不修改旧表或历史数据；启动自动迁移继续关闭。


### 子客户全称选填（2026-11-10）

笔译母订单/母子订单及客户管理的子客户新增、编辑窗口中，子客户全称均为选填。`SubClientCreate.client_name`、`SubClientUpdate.client_name` 接受省略、空字符串和空白值，标准化为空值。新增仅填简称时，以子客户简称写入既有 `sub_client.client_name`，保持原非空约束；编辑未提供全称时保留已登记全称。通过项目简称匹配已有子客户时仍只关联，不改写该客户档案。母客户全称和子客户简称的必填规则保持原定义；无表结构变更，无历史回填。


### 报价单、对账单、发票说明与共享发票入口

三类说明通过 `document_notes` 返回并提交，子项为 `quotation`、`statement`、`invoice`（各最多 2000 字）。复用 `translation_project_documents.quotation_data` 既有 JSON 的 `_document_notes` 对象，不改表；报价单正文读写会剥离并保留该元数据，说明修改不递增报价单正文修订号。是否需发票由有效计费税口径计算：含税需、不含税无需；父订单含有含税子订单时，含税部分需发票，不提供人工覆盖字段。

三个发票入口共用 `/translation-customer-finance/project/{project_id}/invoice` 查询/保存：订单表单的发票文字按钮、财务操作列及“发票、查账与追账”窗口的发票页签。发票状态复用 `finance_record.invoice_status`（`unissued/partial/issued`），发票截图与备注保存于同一项目单据 JSON 的 `_invoice` 对象（`proofs` 最多 20000 字）。发票状态及附件按母订单保存，子订单入口共用母订单记录；窗口展示所选订单的自动发票需求及计费金额。截图签名校验和长期保留复用统一截图服务，修改前后信息记录到既有财务修改历史。接口版本摘要防止覆盖其他窗口已保存的发票信息。

### 客户营收统计（2026-11-10）

`GET /translation-revenue` 为只读统计接口，不新增表、不改变项目价格或客户计费设置。默认复用 `translation_customer_finance.tree(..., summary_only=True)` 的母订单 `billing_totals`，下级金额只经母订单汇总计入一次。客户可分别选 `billing`（项目有效计费口径）、`excl`（不含税总价）、`incl`（含税总价）；通过 `client_basis` JSON 映射传入，所有客户选定金额按币种相加。同一客户口径同时用于本期、上期、去年同期和趋势，选择按页面及当前用户存于 localStorage，不写业务数据。

日期从 `TP-YYMMDD-…` 或 `TP-YYYYMMDD-…` 母订单号提取；无法识别时回退到客户交稿时间（明确转为 UTC+8），仍无日期的项目不计入并返回数量。周为 ISO 自然周（周一至周日），同比使用上一 ISO 年的相同周数，无对应第53周时返回不可比；月、季度、年使用相应自然周期，同比为去年同周期、环比为前一周期。按完整周期比较，当前周期未结束时返回提示。零基期不生成无穷百分比，分别返回 `new`、`zero`，无对应周期为 `unavailable`。

客户以母客户 ID 归组，子客户合并至母客户；未关联客户的项目分开列示。范围沿用入口的客户经理／客户范围，不沿用主表月份或业务状态筛选。排名先按本期金额降序及客户名称、ID 稳定排序，再按排名区间、金额区间、客户多关键词搜索过滤和分页；区间包含两端，倒序自动归一。总营收、同比环比和最近12周期趋势不受排名及金额区间过滤影响，筛选后另返回客户数量及金额合计。不同币种分别统计，缺失金额返回待补数量，不做汇率折算。
### 标注聊天 AI 分析

`annotation_chat_analysis` 每行对应一个标注订单的一次独立分析。主键 `id` 为 UUID，`project_id` 关联标注订单，`requested_by` 记录手动发起人，`scheduled_on` 为自动分析的业务日期，同项目同日唯一。手动任务的 `period` 为 `day/week/month/all`，定时任务为 `workday`。聊天按 `range_start`（可为空）至 `range_end` 左闭右开筛选。任务时间字段按 UTC+8 本地时间存储，接口附带 `+08:00`。

`state` 为 `queued/running/succeeded/failed`，`created_at` 记录提交时间，`updated_at` 记录处理时间与运行心跳，`error` 记录失败原因。`results` 存分类、摘要、依据消息 ID 与有效时间，不另存原始聊天正文。批次详情实时统计范围内未撤回的用户消息，按结果引用的消息 ID 去重统计已分类数量。来源接口仅返回同会话、同批次范围内当前可查看的原消息。`imports` 保存进度记录 ID、分类、操作人、操作类型与时间。写入复用现有客户进度、项目状态历史中的进度记录和标注员情况表。`auto_apply` 和 `import_error` 保留用于读取旧批次。

初始化入口为 `tools/apply_annotation_chat_ai_migration.py`。数据分析的 `THOUGHTS_AI_ENABLED=true` 启用处理队列，`ANNOTATION_CHAT_AI_SCHEDULE_ENABLED=true` 启用工作日 11:00 入队。算力网关需支持 `annotation_chat` 操作。分析完成后，由具备写权限的参与人勾选条目并提交 `result_ids` 写入进度。
### attendance_field_work

工作台外勤记录。客户管理的「外勤管理」读取同表中 `category = 'customer'` 的记录。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID | 主键，新增重试沿用同一 ID |
| user_id | UUID | 记录归属员工，关联 app_user |
| category、type_path | VARCHAR(24)、JSON | 大类与完整分类路径，招投标包含正式投标和陪标 |
| start_at、end_at | TIMESTAMPTZ | 起止时间，结束晚于开始，接口按 UTC+8 返回 |
| location、notes | VARCHAR(255)、TEXT | 地点与补充说明 |
| companions | JSON | 陪同人的员工 ID、姓名及账号快照 |
| client_id、client_name | UUID、VARCHAR(255) | 可选客户关联及名称快照，关联客户删除后保留名称 |
| photo、photo_type | BYTEA、VARCHAR(32) | 校验后的可选打卡照片与媒体类型，列表不读取照片字节 |
| revision、updated_at | INTEGER、TIMESTAMPTZ | 编辑版本和更新时间 |

按员工与开始时间、按类别与开始时间分别建索引。初始化使用 `tools/apply_field_work_migration.py`。

### 客户要求历史（customer_requirement_history）

| 字段 | 类型 | 用途 |
| --- | --- | --- |
| id | uuid | 历史记录主键 |
| client_id | uuid | 关联客户；客户删除时级联清理 |
| module | varchar(30) | 笔译、口译、标注或招聘 |
| field | varchar(60) | 对应项目表单字段 |
| content | text | 本次新增的要求或说明 |
| added_at | timestamptz | 增加时间，接口按 UTC+8 返回 |
| source_project_id | uuid | 回传来源项目，可空 |
| source_order_no | varchar(100) | 回传时的订单号，可空 |

按客户、项目类型和字段保留历史。空白或与最新内容一致时不新增；不同内容追加。项目表单带入每个字段的最新版本，随项目表单保存。初始化脚本为 `tools/apply_customer_requirement_history_migration.py`。
#### `sub_client_finance_preference`

笔译子客户结算设置，按子客户保存。价格窗口、对账单窗口和客户管理共用。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `sub_client_id` | uuid | 主键，外键关联 `sub_client.id`，删除级联 |
| `quotation_required` | boolean | 子客户报价单需求，空值按订单设置 |
| `statement_required` | boolean | 子客户对账单需求，空值按计费口径判断 |
| `tax_mode` | varchar(16) | `incl_tax` 或 `excl_tax`，空值由现有订单计价规则判断 |
| `revision` | integer | 修改版本，非空 |
| `updated_by` | uuid | 操作人，外键关联 `app_user.id`，删除时置空 |
| `updated_at` | timestamptz | 修改时间，统一 UTC+8 |
### 客户联系人职位（client_contact_person_job_title）

- `person_id UUID` 为主键，引用 `client_contact_person.id`，删除联系人记录时级联删除。
- `job_title VARCHAR(100)` 为职位。接口 `contact_people[].job_title` 可省略；省略时保留原职位，提交空串时清除。
- 使用 `tools/apply_client_contact_job_title_migration.py` 初始化职位表。
### 子客户开票资料（sub_client_invoice_profile）

`sub_client_id UUID` 为主键，引用 `sub_client.id` 并级联删除。其余字段与 `client_invoice_profile` 对应，包括开票主体 `subject_key`、发票种类 `invoice_kind`、开票资料及发票类型 `data`、版本 `revision`、更新人 `updated_by` 和更新时间 `updated_at`。使用 `tools/apply_sub_client_invoice_profile_migration.py` 初始化。

项目开票对象按母项目的子客户关联确定，子订单随母项目。关联子客户时使用其独立开票资料。项目及特殊结算开票记录均可按主客户、全部子客户或指定子客户筛选。
### 笔译子客户参考价归属（sub_client_translation_rate）

`rate_id UUID` 为主键，引用 `customer_translation_rate.id`。`sub_client_id UUID` 引用 `sub_client.id`，并建立索引。两个外键均级联删除关联记录。子客户参考价使用独立键及版本，不进入客户参考价目录。删除子客户后，其原参考价也不会进入客户目录。

参考价保存沿用现有价格与税字段。项目按子客户匹配价优先，缺少匹配时可采用客户参考价。人工录入的不同价格可通过双向同步处理。使用 `tools/apply_sub_client_translation_rate_migration.py` 初始化。

### 客户联系人部门与公司（client_contact_person_affiliation）

- person_id 为联系人主键及外键，删除联系人时级联删除。
- department VARCHAR(100) 为部门，company VARCHAR(200) 为所在公司。
- 接口 contact_people[].department/company 可省略，省略时保留原值，空串清除。适用于客户和子客户。
- 使用 tools/apply_client_contact_affiliation_migration.py 创建新表，启动时不自动迁移。

口译、标注、招聘项目表单通过 `client_contact_job_title`、`client_contact_department`、`client_contact_company` 同步所选联系人的职位、部门与公司，复用上述联系人表，不新增项目表字段。字段省略时保留原值、空串时清除；`client_contact_version` 同时校验联系方式、说明和这三项资料，冲突返回 409。联系方式仍仅客户部、销售部、行政与财务部可查看和维护。


### 特殊结算独立单据与多组开票资料（2026-11-22）

复用现有 JSON，不执行结构迁移。`customer_statement_workspace.payload.boards[].settlement_scope=special` 的单据不分账期，不参与同月有效单唯一约束；`tasks` 使用独立 UUID 实例键，`source_task_id` 指向原订单 UUID，收费行保留原 `task_id/root_id`。同一原订单可出现在不同特殊结算单，单内项目、金额、备注独立保存，不回写原项目；仅明确确认的特殊合并操作改变原项目结款模式并记录财务审计。单据 `invoice` 保存本单的 `status/proofs/subject_key/actor_name/updated_at`（UTC+8）。开票需求快照 `statements` 保留所选单据、金额及版本，发送前校验工作区版本。

`client_invoice_profile.data` 及 `sub_client_invoice_profile.data` 增加 `_subject_keys`（可选开票主体列表）与 `_parties`（多组客户开票资料）。原主体及主开票资料继续作为默认值，原接口兼容；元数据不进入 `InvoiceParty` 字段校验。

查账追账：工作区 JSON `collection_terms` 保存客户付款账期、独立 revision、操作人及 UTC+8 修改时间。结算列表按有效对账单／多单合并／单笔项目生成展示单元，付款差额为各期累计实际付款减实际应付项目金额，按币种分别汇总全部筛选结果。毛利率仅预留展示字段，暂不计算、不存储。

返点记录保存在 `customer_statement_workspace.payload.ledger_rebates`，以结算单元 ID 为键；字段包含 recipient、recipient_contact_id（可空，关联当前客户或其子客户的有效联系人；手工填写时为空）、rate（百分数）、amounts（服务器十进制计算并四舍五入至分）、payment_status、paid_amounts、remaining_amounts（按币种计算应付返点减已支付，未支付/全部支付时分别为应付金额/零）、note、revision、actor_name、updated_at（+08:00）。变更进入既有工作区审计，独立于财务主表价格及客户收款记录；毛利率暂不关联返点计算。

特殊结算对账单 boards[].removed_projects 保存单内移除项目快照：id、task、overrides、related_tasks、actor_name、removed_at（+08:00）。移除不删除源项目，不影响其他账单；restore_special_projects 逐项恢复并清理相应回收记录，拒绝本单已重新纳入的源项目。移除和恢复均写入既有工作区审计，不需要新表或结构迁移。


### 口译、标注、招聘财务扩展（2026-11-23）

- `interpretation_customer_finance.payload.settlement_adjustments`：按币种保存 excl/incl/legacy_discount（1–99，百分数）、excl/incl/legacy_amount（最终金额，允许零）。调整后金额优先于折扣，Decimal 四舍五入至分；项目原报价保留。
- `payload.settlement.period_number`：可空账期 1–999；`payments[].stage_type` 为 deposit/mid/tail/full，历史空值不改写。实付差异按币种累计实付减最终应付计算。
- `project_customer_finance_history.after._ledger`：标注／招聘独立财务快照，含 revision、rates（direction/currency/amount/unit/quantity）、settlement、settlement_adjustments、salary_basis、explanation、invoice。before._ledger 保存前态；序号锁定源项目后递增。原项目报价不被改写；缺少验收量或价格的币种不产生已确定金额。
- `_ledger.quotation`：标注／招聘独立报价快照，字段为 title、client_name、items（description、language_pair 业务计价说明、quantity、unit、unit_price、currency）、notes。标注带入实际类型与工作量；招聘带入职位、月薪／年薪倍数和分组人数或固定金额。单价最多保留八位小数以兼容薪资乘倍数结果；按币种合计，缺价不作零。保存沿用财务修订号与审计，后续财务保存保留报价，不从报价回写项目收费或付款；不新增表或列。
- `interpretation_customer_finance` 客户级行的 `payload._oral_workspace`：共享单据存储，group 按模块、结算模式、客户／子客户／项目隔离；含 revision、boards、pending、history。boards 保存独立 statement、months、period_number、active/void、removed_projects；移除项目可逐项恢复。普通结算校验有效月份／账期及项目有效归属冲突；特殊结算同月可有多份有效单，同一项目仅归入一份有效单。单内修改不回写主表。
- 特殊结算 `boards[].invoice` 保存本单的 `status`（unissued/partial/issued）、`proofs`、`subject_key`、`actor_name`、`updated_at`（+08:00）；可用 `invoice_required` 显式登记本单需求。合并单据时将原发票保存在 `original_invoices`，新单不沿用已开票状态；新增空白单不复制发票或付款。`statement.collection_company_choices=true` 表示可选择公司或个人收款快照，读取、预览和导出沿用相同规则。
- 特殊结算放大编辑以 `line_id` 定位行，数量、单价、小计及文案独立保存；不自动覆盖小计，不回写源项目收费。工作区 `revision` 同时保护整单编辑、发票登记及批量导出。
- `payload._oral_invoice_requests`：口译项目级／标注招聘客户级开票需求快照，以 UUID 为键，含 module、anchor_id、revision、recipients、submission、snapshot、request_receipts、completion_receipts、invoices。幂等发送并校验源财务版本、接收人配置版本；仅发送人与接收人可查看，只有接收人可登记开票及完成。通知 related_project_type 为 business_invoice_request，related_project_id 为空，避免错误关联笔译外键。
- 特殊结算开票需求的 `submission.statement_refs` 保存 `board_id/revision`，`snapshot.mode='special_statement'`；此时 `snapshot.projects[].id` 为账单 ID，并保存 `anchor_id/project_ids`、客户及单据金额快照。回执上传按账单 ID 登记到对应 `boards[].invoice`，不覆盖源项目发票；原单废除或金额变化时拒绝登记并要求重新核对。既有非特殊结算需求仍按项目 ID 处理。
- 工作区及需求变更写入既有口译财务历史；业务时间明确 `+08:00`。上述扩展均使用现有 JSON／审计字段，不新增或修改数据库结构。


### 口译时间段地点与方向分组（2026-11-24）

- 新表 `interpretation_project_schedule_groups`：`project_id UUID` 为主键，引用 `interpretation_project.id` 并级联删除；`groups JSON` 非空，按时间段顺序保存各组的 `locations` 与 `language_directions`（`language_ids`、`source_language_id`、`target_language_id`、`required_count`）。
- 每个时间段默认一个项目地点和一个口译方向，地点不设四项上限。每组独立维护，读取时按时间段顺序回填；未记录分组的历史项目保留原数据。
- 既有项目级地点和方向保留为兼容汇总。地点去重；同一方向跨时间段重复时，项目级需求人数采用该方向各段最大值，各时间段的原始人数分别保留，不把多天需求重复相加。
- 使用 `tools/apply_interpretation_schedule_groups_migration.py` 只创建新表；可重复执行，不启用启动自动迁移。
- 口译“客户要求”继续使用 `interpreter_special_requirements` 及客户要求历史中的 `interpreterSpecialRequirements`，仅变更显示名称，不迁移或改写历史内容。


### 统一项目进度与笔译进度记录

- 新表 `translation_project_progress`：`id UUID` 主键；`project_id UUID` 引用 `translation_project.id` 并级联删除；`request_id UUID` 与项目组成唯一约束，防止重复提交；`from_status`、`to_status` 为状态，`note TEXT` 为进度/说明；`actor_id` 引用用户并在用户删除时置空，`actor_name` 保留姓名快照；`effective_on` 与 `created_at` 均为 timestamptz，接口统一输出 UTC+8。建立 `(project_id,effective_on)` 索引。
- 笔译状态变更继续调用既有项目更新业务，进度记录与状态在同一事务提交，保留版本校验和项目状态继承规则。同状态追加记录不修改项目状态；重试使用 `request_id` 幂等识别。仅创建新表，不改写已有表结构，使用 `tools/apply_translation_project_progress_migration.py` 初始化，不开启启动自动迁移。
- 口译、标注保留既有状态历史；统一“项目状态、节点时间、进度/说明”输入，说明上限统一 10000 字。选择历史流程节点补充进度时不回退当前状态；用户重新选择下拉状态才按新状态保存。
- 招聘复用 `recruitment_project_progress`，状态与说明一次提交，保留当前状态及原历史。新的统一进度入口带项目版本进行并发校验。既有短记录、审计记录保持原用途，不挪用作进度存储。

### 客户名称修改与删除记录（client_name_history）

- id UUID 主键。client_id、parent_client_id、client_code 保存客户/子客户身份快照，无外键以保留删除历史。
- operation 为 rename/delete 时，before_names/after_names JSON 保存中文及英文全称和简称。
- merge 记录档案合并，client_id 指向保留的客户，before_names、after_names 各自保留合并前后的编号与名称。名称记录可以用任一编号查询。
- convert 记录客户转换前后的类型、名称、领域、地址与联系人快照，以及转换方向、选用联系人和原因。联系方式遵循客户档案的部门权限，名称记录列表仅展示名称和类型。
- convert_sync 通过 after_names.conversion_id 关联本次转换，result 留存各业务更新数量、关联会话数和通知的会话 ID。同一客户锁定后检查是否已调整，避免重复通知。
- actor_id、actor_name 保存操作人快照，occurred_at 为 UTC+8 业务时间。
- 与名称修改或删除在同一事务内保存，无变化不记录。仅记录启用后的操作。
- 初始化脚本 tools/apply_client_name_history_migration.py，仅创建新表及索引。

### 客户梳理调整记录（client_consolidation_history）

- 每次确认合并生成一条记录。id 为 UUID 主键。target_id、target_code、target_name 为目标客户标识及合并时的编号与名称。
- source_ids 为来源客户 UUID 字符串数组（PostgreSQL JSONB，GIN 索引）。sources 保存来源编号和名称快照。目标客户和来源客户均可查询同一次操作。
- changes 为 JSON 数组，保存所选资料的来源、修改前后内容及四类项目的订单号和原、新归属。联系人敏感内容单独放在 contact_details，按查询人的部门权限展示。
- actor_id、actor_name 和 occurred_at 记录操作账号及 UTC+8 时间。按目标客户和时间建索引。保留历史快照，不对客户表做级联删除。
- 初始化脚本 tools/apply_client_consolidation_migration.py 只创建该表及索引。


### project_customer_source（项目客户来源）

四类项目共用附表，不修改既有项目表。`module`（varchar(30)，四类项目枚举）与 `project_id`（UUID）为联合主键；`content`（varchar(500)，非空）记录来源，空字符串表示明确清空；`updated_at`（timestamptz，非空）使用 UTC+8 业务时钟。与项目在同一事务中保存；未设置时可展示关联咨询的来源，独立编辑不改写原咨询。


口译地点结构：`interpretation_project_schedule_groups.groups[].location_details` 为可选 JSON 数组；每项含 `country_province`（国家省份，最多200字）、`city`（城市，最多200字）、`address`（详细地址，最多2000字）。同时维护原 `locations` 完整地址字符串用于列表、邮件、会话和名称生成。历史纯文本地址按详细地址回显，不推断国家或城市；无需结构迁移。


### interpretation_demand_release_office（口译需求发布公司轮换）

`request_key`（UUID主键）为编辑草稿/项目的幂等标识；`sequence`（integer，非空唯一）为非深圳/上海地点的轮换序号；`office`（varchar(10)，非空，限上海/深圳）；`created_at`（timestamptz，UTC+8业务时钟）。并发分配使用PostgreSQL事务咨询锁。每四项依次上海、上海、上海、深圳，同一项目重新生成沿用分配，不重复消耗序号；明确深圳/上海地点不消耗序号。文案沿用项目既有 `social_post_request` 字段保存，界面名称为“需求发布”，不自动发送。


资源需求发送类别扩展：`resource_request_dispatch.kind` 与默认接收人配置的 `kind` 新增 `wechat_public`（公众号需求）、`xiaohongshu`（小红书需求），沿用现有 varchar(16)，无需 DDL。`resource_request.request_content.dispatch_notes` 同步增加同名可选说明字段。各类别独立计次、保存发送快照、回执及取消通知；平台执行回执与发帖共用既有执行表。


### interpretation_client_selected_interpreter（口译客户选定译员）

`project_id`（UUID，FK口译项目，删除级联）与 `translator_id`（UUID，FK译员，删除级联）组成联合主键；记录存在表示该项目中该译员为客户选定。`selected_at`（timestamptz，非空）使用UTC+8业务时钟。勾选状态随项目同事务保存、按项目批量回显；兼容未提交标记的旧客户端，未提交不清空原值。取消勾选或移除安排时删除对应标记。无需改动既有安排表。

### 标注财务付款表单与笔译统一（2026-11-26）

标注财务复用 PaymentRegistrationFields。现有 project_customer_finance_history.after._ledger 中增加 payment_registration JSON：confirmation 使用笔译付款确认输入字段；payments 使用笔译分期明细字段并保留 currency；full_payment_received_on 保留历史全款日期。付款金额与日期同步到 settlement.payments，财务总数、对账及追账继续使用同一收款口径。旧数据只在读取时转换，保存才写入；每次保存复用账簿修订号及历史，不新增表、不修改现有表结构、不回填业务数据。旧客户端保存其他财务字段时保留已登记的新付款信息。

### 客户登记来源（client_registration_source）

- client_id UUID 主键及外键，客户删除时级联删除。
- module VARCHAR(30) 保存首次登记入口 clients/consultation/translation/interpretation/annotation/recruitment，后续关联不覆盖。
- ClientResponse.registration_source 返回中文来源名称。历史缺失记录显示“历史数据（未记录）”，不通过后续项目推断。
- 初始化脚本 tools/apply_client_registration_source_migration.py，仅创建新表。


### interpretation_interpreter_requirements（口译译员独立要求）

`project_id`（UUID主键，FK口译项目，删除级联）、`values`（JSON非空）、`updated_at`（timestamptz，UTC+8业务时钟）。JSON键为 bring_vehicle、driving、driving_license、certificates、photos、audio、video、interview、guide_licenses、passport、visa、hong_kong_macau_permit，分别存储带车、开车、驾照、证书、照片、音频、视频、面试、导游证等证件、护照、签证、港澳通行证与签注要求，每项最多5000字。未提交保留原值，显式空串清空，与项目同事务保存。不修改既有项目表；原 interpretation_domain 字段仅显示名改为“领域/行业/产品”。


### interpretation_project_settings（口译共享设置）

`id`（integer主键，仅1）、`mention_user_ids`（JSON非空，默认@人员UUID字符串数组，显式空数组表示不默认@）、`revision`（integer乐观版本）、`updated_by`（UUID，FK用户）、`updated_at`（timestamptz，UTC+8）。表无记录时使用紫霞和旷娇账号，设置影响之后新发送的口译会话；候选人员沿用项目会话参与范围。保存设置使用事务锁及版本校验，不改历史通知。


### 资源需求公众号执行与全体通知（2026-11-26）

复用现有 `resource_request_dispatch`、`resource_request_dispatch_recipient`、`resource_request_execution_reply`、`resource_request_dispatch_default`，不新增或修改表结构。

- 新发出的 `wechat_public` 批次在不可变 `snapshot` 中标记 `public_execution_workflow=true`；历史批次仍沿用原平台执行流程。
- 指定执行人先确认收到，填写公众号执行说明；回执 `platforms=[]`、`content` 保存说明。首次执行后创建内部 `kind=wechat_broadcast` 批次，保留原批次 ID、执行人和说明快照，通知当时所有在用且未删除账号。唯一幂等键 `public-broadcast:<原批次UUID>` 与需求行锁共同避免重复广播。
- 全体通知的逐人收到、已执行时间仍存于原回执表；取消公众号需求同时取消后续广播，保留历史执行与确认记录。
- 新默认名单配置键为 `v2_circle`、`v2_wechat_public`、`v2_xiaohongshu`（均不超过原 `kind` 的16字符），与旧配置隔离。NULL 使用动态初始规则：发圈为全体在用账号，公众号为王露和黄杰，小红书为舒婷；显式空列表表示管理员清空。口译、标注共用，设置入口为资源需求管理的“需求发送设置”。


### chat_saved_source（聊天内容保存后的来源关联）
- id UUID主键；target_kind VARCHAR(40)及target_id UUID为进度记录身份，分别索引；conversation_type VARCHAR(20)、conversation_id UUID、message_id VARCHAR(40)为原会话和消息身份。五个业务身份字段联合唯一，重复关联幂等。
- 支持技术任务进度、标注三类进度、口译三类进度。与进度同事务写入，来源消息须属于保存人当前可访问会话且未撤回。表内不复制聊天正文；查看引用链时按当前会话权限实时读取，后续新引用自动可见。既有无来源身份的历史记录保持原样。
- 幂等创建入口：tools/apply_chat_saved_source_migration.py；不修改既有表，不做历史回填，启动自动迁移关闭。

### meeting_arrangement / meeting_participant（会议安排与回执）
- meeting_arrangement：number INTEGER 自增主键（“第N个会议”）；id UUID 唯一公共标识；client_id UUID 唯一提交幂等键；organizer_id UUID 召开人外键及索引；topic VARCHAR(500)；meeting_type VARCHAR(30)；location VARCHAR(80)；start_at/end_at TIMESTAMPTZ；selection JSON 人员/部门选择快照；association JSON 项目/客户/部门/技术任务关联快照；note TEXT；created_at TIMESTAMPTZ。结束晚于开始约束、开始时间索引。
- meeting_participant：(meeting_id,user_id) UUID 复合主键及外键；name VARCHAR(200) 邀请时姓名；response VARCHAR(20) pending/attending/declined；reason TEXT 不能参加事由；responded_at TIMESTAMPTZ；response_version INTEGER 回执版本；organizer_seen_version INTEGER 召开人已读版本。user_id/response 索引、状态约束。
- 全部业务时间接口以 +08:00 返回。读取仅召开人及参会人；不能参加事由仅召开人及本人可见；创建/回执与通知同事务，提交后推送。部门/全体按发送时快照，不追溯加入后续新成员。
- 倒计时提前量：会议≤30分钟提前10分钟，超过30至60分钟提前15分钟，超过60至120分钟提前20分钟，超过120分钟提前30分钟。召开人及未拒绝的参会人员在线时弹窗并逐秒计时。
- location沿用VARCHAR(80)，新增总经理办公室、广州公司财务室及自定义地点；“其他会议”的自定义名称沿用topic。reason沿用TEXT，同时保存可以参加时的可选说明与不能参加时的必填事由，访问范围仍为召开人及本人。
- 创建脚本：tools/apply_meeting_migration.py，仅创建新表及必要约束/索引，无启动自动迁移、无历史回填。

#### 会议议程、实际确认及任务安排补充
- meeting_arrangement.association.projects 复用现有 JSON，保存最多50个去重的项目身份快照（id、project_type、order_no、project_name、client_name、client_short_name）；project 保留首项以兼容既有单项目会议。新增会议请求 projects 接受四类项目的类型与 ID，不接收客户端伪造的名称、订单或客户快照。无新增表、字段或历史回填。
- 会议报告每人仍仅追加一条，关联多项目时 display_metadata.linked_projects 保存完整快照，order_no、selected_project_name、client_name 按同一项目顺序逐行展示；task_name 兼容现有255字上限，完整名称保留在 selected_project_name。未关联项目时 selected_project_name 使用会议主题，不用开发任务名称；会议耗时不随项目数量重复计算，已确认会议不重新生成历史报告。
- meeting_arrangement.agendas JSON：多项议程的content、same_people、user_ids快照；实际确认actual_start_at/actual_end_at TIMESTAMPTZ、actual_user_ids JSON、confirmed_at TIMESTAMPTZ，单次原子写入报告，重复确认不重新插入。报告项source_type=manual，可删除；来源metadata.source=meeting。
- association.actual_agenda_allocations复用JSON保存逐议程agenda_index、user_ids、统一minutes及个人user_minutes。实际人员自动包含召开人，每人须有议程且合计不超过实际时长；每人一条报告，duration_minutes为个人议程分钟数之和，display_metadata.meeting_agenda_minutes保留议程内容及分钟数。旧客户端不传分配时兼容原有整场时长。无需表结构迁移。
- meeting_arrangement.record_content TEXT（最多30000字）、record_version INTEGER 并发版本：支持纯记录，或同事务创建多人任务。召开人及受邀人可填写。association.record_history 按版本追加 version、editor_id、editor_name、saved_at（UTC+8 ISO）、content_changed、task_count（新增任务人次），仅会议详情返回，不回填旧版本。
- meeting_action_task：id UUID主键；client_id UUID请求键；meeting_id/assignee_id/arranger_id UUID外键；category project/non_project；content TEXT；project JSON项目身份快照；due_at/assigned_at/completed_at TIMESTAMPTZ；status pending/in_progress/completed；revision INTEGER。client_id+assignee_id唯一，会议和执行人索引。每人独立任务、仅本人修改状态；召开人读取本会议全部任务，受邀人读取本人安排或执行的任务。
- 工作报告分类目录改为共享展示所有用户已保存的分类和二级内容；不公开创建人的报告正文，不共享个人排版固定任务，项目分类新增仍仅超级管理员。无需修改既有表结构或历史行。

- 会议编号：接口 meeting_no，格式 MT-YYMMDD-NNN，按 UTC+8 创建日每日递增（超过999继续扩展位数）；新建时事务级日期锁分配并保存于 meeting_arrangement.association.meeting_no。既有记录按创建日与 number 顺序只读计算兼容编号，不修改历史数据。列表支持所有召开人的日/周/月/年范围，按会议时间与范围重叠筛选；详细回执、任务记录及写操作继续校验原有参与权限。无新增表或字段迁移。

- 会议状态沿用 association.lifecycle JSON：status（pending/in_progress/ended/cancelled）、version（并发版本）、started_at/updated_at（UTC+8 ISO时间）。默认待开始，召开人手动变更；切换进行中记录服务器起点并按计划时长倒计时，结束与取消停表。地点冲突按同地点、时间严格重叠查询，排除已取消会议，仅提醒。无既有表结构变更。


### 口译付款登记与笔译表单统一（2026-11-26）

不新增或修改物理表结构。`interpretation_customer_finance.payload.payment_registration` 复用笔译付款确认及付款明细输入契约；原 `settlement.payments/payment_status/payment_note` 同步保留，列表、账单和营收继续使用同一收款口径。

- `confirmation`：已付定金/已付全款、付款账户、支付截图备注、全款币种及金额、匹配金额及不匹配原因；全款确认人/时间由行政确认接口生成。
- `payments`：服务端分配的 UUID、定金/中期款/尾款、期次、预定和实际金额、币种、UTC+8付款时间、付款方式、逐笔截图备注及行政确认人/时间。修改明细后使原确认失效；未修改的确认保留，客户端不能伪造确认。
- `full_payment_received_on`：兼容旧全款收款日期。旧账簿在读取时转换，不批量改写历史；旧客户端缺少新字段时不能清空已登记的新付款资料。
- 沿用财务 `revision` 乐观锁及历史表，付款变更/清除/确认均保留前后快照。新增付款历史和行政确认接口分别为 `/interpretation-customer-finance/project/{id}/payment-history` 和 `/confirm-payment`；不访问笔译付款记录。
- 独立“结算金额”展示区域移除；既有 `settlement_adjustments` 的折扣和调整金额在“总价与说明”编辑，计费、付款核对与账单仍按同一税口径和币种计算。


### 口译客户/子客户结算设置与账期（2026-11-26）

复用 `interpretation_customer_finance` 与历史表，无新增表或已有表结构修改。客户行 JSON 的受保护键 `_oral_settlement_settings` 保存口译独立设置：`customer`、`sub_clients`（按子客户 UUID）、`parties`（键为子客户UUID:月份:期次，0为整月）。各设置对象使用独立 `revision` 乐观锁；普通收费/参考价提交不能覆盖此键。

客户/子客户设置包含报价单、对账单、发票要求、各单据说明、对账单主体、税口径；客户另有默认结算模式和 `collection_terms` 自由文本付款账期。设置变更写入原历史表并同步对应口译项目；特殊结算保留独立单据设置，所有口译设置与笔译子客户表隔离。项目单据要求改动回写对应客户/子客户设置，同事务同步其他适用项目；单价仍按原确认同步流程处理。

项目 `settlement` JSON 增加 `statement_required`、`invoice_requirement_override`、`document_notes`、`statement_subject_key`；沿用 `billing_month`、`period_number`。同期项目、对账单和发票按同一月份/期次筛选，结算对象决定采用客户或子客户名称和资料。账期设置走财务版本校验，修改后重新读取当前上下文。

口译对账单工作区 `_oral_workspace.boards[].payment_registration` 保存单据独立付款（与项目 payment_registration 相同契约），使用工作区 revision 乐观锁和既有客户财务历史；按单内实际总价核对，行政确认元数据由服务端生成。新增期次不复制付款，查账追账对有效独立单据使用单据金额与付款，避免与源项目重复累计。未新建数据表。

## 工作报告沟通接收记录（2026-11-27）

`work_report_feedback_recipient`：`id` UUID 主键；`feedback_id` 外键关联 `work_report_feedback.id`（级联删除）；`user_id` 外键关联 `app_user.id`（级联删除）；`grants_access` 布尔值，显式选择接收范围时允许访问对应工作项沟通；`created_at` 为带时区的 UTC+8 接收记录时间。`feedback_id,user_id` 唯一，`user_id,feedback_id` 建查询索引。迁移入口：`tools/apply_work_report_feedback_recipients_migration.py`，幂等创建新表，启动自动迁移保持关闭。

反馈的 `item_snapshot.feedback_recipients` 留存接收人 ID/姓名快照，`feedback_recipient_mode` 留存 default/all/departments/people 模式。全员、部门按发送时启用账号解析并去重，部门兼容主部门、跨部门及旧别名；报告作者始终同步收到。默认参与人不产生额外访问授权，规则撤回仍生效。显式接收人只可读取、回复对应工作项沟通，不因此获得报告正文、打卡、修订历史或其他工作项权限。接收记录与 `app_notification` 的 work_report_feedback 系统通知同事务保存，提交后推送，点击通知打开报告沟通。

### chat_discussion_message_format（讨论消息文字格式）

- `message_id`：主键，外键关联 `chat_discussion_message.id`，消息删除时级联删除。
- `content_json`：JSONB，正文对应的白名单格式文档，仅允许文字颜色、高亮、加粗和指定颜色下划线；正文保持原表纯文本，查询与提及规则沿用。
- 无创建/更新时间字段；附加格式随消息原发送事务原子写入，撤回后接口不返回格式。
- 初始化：`tools/apply_chat_message_format_migration.py`，可重复执行，仅创建新表及必要主键/外键；常驻服务不自动迁移。

口译人选状态复用 interpretation_project.project_status 字符串：candidates_provided（已提供人选）、client_selected（客户已定人选）、client_changed（客户改变人选）。译员安排与状态、既有状态历史在同一事务保存；assigned_interpreter_count 为接口计算属性，不新增列。项目会话续发按已有项目关联选择最早有效会话，日期只用于首次归档；复用既有发送记录与会话关联表，不新增表或修改历史数据。

口译保存响应 status_change_id 为本次事务生成的既有状态历史ID，只在状态变化的响应中返回，普通读取不返回历史通知标记。状态会话与邮件预览引用该项目历史记录生成“项目状态+变更原因”，不包含原项目详情；status_change_reason 为写入态临时参数，存入既有历史 change_note，不新增字段或数据表。

### 开发笔记（development_note_*）

仅指定账号赵震锋（williamzhao）与黄运坚（yunjian）可读，使用账号ID和用户名双重匹配；各自只能编辑本人的区域。管理员角色不扩大此权限。所有保存时间使用带时区的UTC+8，API携带+08:00。

- `development_note_block`：`id` UUID主键；`owner_id` 外键app_user并建索引；`title` varchar(200)；`document` 富文本JSON；`attachment_ids` 附件UUID字符串数组；`revision` 整数版本；`created_at`、`saved_at` 带时区时间。新增编辑框版本为0，保存正文后递增。
- `development_note_revision`：`request_id` UUID主键及保存幂等标识；`block_id` 外键及索引；`revision` 与block_id唯一；`snapshot` 保存当次标题、正文、附件引用；`saved_by` 外键app_user；`saved_at` 带时区时间。每次成功保存追加历史，不覆盖旧版本。
- `development_note_file`：`id` UUID主键；`block_id` 外键及索引；`filename` varchar(255)；`content_type` varchar(80)；`size` 字节数；`data` BYTEA文件内容（查询默认延迟读取）；`uploaded_at` 带时区时间。单文件20MB，图片经内容识别后可内嵌；其他文件强制下载。所有下载均校验两人访问范围，不使用公开静态目录。
- 初始化脚本：`tools/apply_development_notes_migration.py`。只幂等创建以上三张新表及索引、约束；不变更已有表、账号或记录，服务启动不自动迁移。

### 消息收藏共享标签（2026-11-27）
- `chat_favorite_tag`：`id` UUID 主键；`name` 显示名称（60 字）；`name_key` NFKC、空白归一化及 casefold 后的唯一键；`color` 预设色板中的十六进制色；`created_by` 创建账号；`created_at` UTC+8 带时区时间。
- `chat_favorite_message_tag`：联合主键 `user_id, conversation_kind, conversation_id, message_id, tag_id`；`created_at` UTC+8；`user_id,tag_id` 组合索引。目录共享，消息标签归属当前账号，写入前核对参与权限及消息收藏状态。标签筛选、分页和总数使用相同条件；撤回和不可访问消息不返回。


### interpretation_project_lifecycle（口译合同、译员方向/单价与日期自动化）

- `project_id`：主键，外键 interpretation_project.id，项目删除时级联删除。
- `assignment_data`：JSON，按既有 translator UUID 保存 contract_path、language_ids、rates；与项目安排在同一事务保存，方向限于当前项目方向，rates 复用口译组合单价契约。
- `date_automation_enabled`：布尔索引；新功能启用后保存且结束时间尚未过去的项目启用。历史订单不批量回填或重算。
- `activated_at`：带时区的 UTC+8 启用时间。
- `notice_keys`：JSON，按业务日期、上午/下午/傍晚和项目时段去重提醒。
- `pending_status_ids`：JSON，保存待发送会话的既有状态历史 UUID；会话使用稳定幂等标识，发送失败后重试，沿用原订单会话。
- 新表初始化脚本：`tools/apply_interpretation_lifecycle_migration.py`，可重复执行，仅创建新表、主键、外键和必要索引，常驻服务不自动迁移。
- 既有客户合同路径仍使用 interpretation_project.contract_path。新增合同/客户人选状态复用 project_status 字符串，不修改既有表结构。
- 付款 confirmation 的 receipt_proofs 和 payment_details_receipts 复用既有 payment_option JSON 文本；付款明细和口译/其他项目财务载荷使用现有 JSON 保存，不新增付款列。
- 口译加班费载荷增加 pricing_mode（total/multiplier/rates）、base_rate_index、multiplier、quantity 和 rates；前后端与报价计算使用同一规则，不新增价格列。


### interpretation_cancellation_classification（口译取消原因分类）
- id：分类记录 UUID；project_id：口译母订单；status_event_id：对应状态历史，可空（无历史的旧项目）。
- project_status：已取消/已部分取消；original_note：原始说明全文，历史分类不修改原状态记录。
- details：分级 reason_paths、explanations、translator_issues、截图说明 note；自动分类额外记录 needs_review 与 classifier_version。
- source：manual/auto；created_at：UTC+8 分类时间。

### client_cohort_override（客户新老手动设置）
- client_id：客户 UUID 主键；cohort：new/old/空（自动）；reason：调整原因。
- updated_by、updated_at：操作人及 UTC+8 时间；history：每次调整前后值及原因、操作人和时间。
- 日常按全部项目母订单至少2单或首单满3个月判断老客户；日期筛选忽略手动设置，临时按范围首单及跨业务订单数判断。


### chat_personal_folders（个人会话文件夹）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| user_id | UUID 主键、外键 app_user.id | 所属账号；接口只读取当前账号 |
| revision | INTEGER | 乐观并发版本，防止跨窗口覆盖 |
| nodes | JSON | 文件夹及会话引用；文件夹最多5级，引用须校验本人参与权限 |

删除个人目录只移除归档引用，不删除会话或消息。


## 工作报告未完成任务扩展（2026-11-29）

新增表 `daily_report_unfinished`，仅通过显式、可重复迁移创建，不修改已有表或回填历史。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| report_id | UUID 主键，外键 daily_report.id，级联删除 | 所属工作报告；读写沿用报告本人及既有查看权限 |
| tasks | JSONB 非空 | 有序未完成任务数组，含任务类型、订单／项目身份、客户、具体任务及 estimated_duration 档位；不保存工作量、单位、实际耗时或午间／父子级标记 |

`estimated_duration` 仅允许 10分钟内、10-30分钟、30-60分钟、1-1.5小时、1.5-2小时、2-3小时、3-5小时、5-7小时、7-10小时、10-20小时、20小时以上。接口 `unfinished_tasks` 与实际明细 `items` 分开；省略保留既有数据，显式空数组清空。保存、确认、一次修订及修订快照保持同事务，草稿本机／云端同时保留。未完成任务不进入实际工作量、用时或任务类型累计，报告详情折叠显示，Excel 单独工作表导出。


## 工作报告晚餐记录（2026-11-29）

新增表 `daily_report_dinner`；通过 `tools/apply_work_report_dinner_migration.py` 显式创建，不修改既有表或回填历史。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| report_id | UUID 主键／外键 daily_report.id，级联删除 | 每份报告最多1条晚餐记录；随报告确认及一次修订同事务保存 |
| eaten | BOOLEAN 非空 | 是否用晚餐；无记录代表历史未填写，不等于 false |
| start / end | VARCHAR(5) | 所选报告日期内的 HH:mm 起止时间；eaten=true 时结束晚于开始，false 时清空 |
| minutes | INTEGER 非空，0≤值<1440 | 后端由起止时间计算，未用晚餐为0；不接收客户端自报分钟数 |

接口 `dinner` 为 `{eaten,start,end,minutes}`；保存请求仅使用前三字段，省略保持既有记录。草稿可恢复，正式统计仅包含已确认报告。行政与财务部接口 `GET /daily-reports/dinner-statistics` 按每周（周一至周日）、自然月汇总人员的实际晚餐分钟数、用晚餐次数及每日明细；支持人员／部门／多关键词筛选和10/20/50分页。统计无记录报告数，不回填历史。实际晚餐时间不重复抵扣加班；既有打卡固定20分钟抵扣及补班、调休等余额规则保持不变。


## 工作报告三级分类（2026-11-29）

新增 `work_report_tertiary_category`，通过 `tools/apply_work_report_tertiary_migration.py` 显式创建，不改变原 `work_report_category` 表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | UUID 主键 | 应用生成 |
| parent | VARCHAR(20)，非空 | 已有一级分类 |
| secondary | VARCHAR(80)，非空 | 该一级下已有二级分类 |
| name | VARCHAR(80)，非空 | 自定义三级名称 |

`(parent,secondary,name)` 唯一约束避免重复创建；分类共享供有报告填写权限的人员使用。目录 `work_categories` 继续保留原一级→二级数组，同时增加 `一级::二级`→三级数组；明细 metadata.report_types 以 `一级::二级::三级` 保存完整路径。旧一／二级数据不回填或改写。三级继承原四类项目的关联及必填规则，不扩大新增项目二级类型权限。统计分别按三级聚合，同一任务的上级计时不重复；导出显示完整路径。

## 工作报告个人分类与常用类型（2026-11-30）

预设目录统一来自 `frontend/src/data/workReportPresets.json`，依据分类对照表 E、F 列及 G 列意见配置；不重写历史报告。旧共享三级表保留原数据，新分类改写入以下个人表，旧共享类型不再向其他账号扩散。

| 表／字段 | 类型与约束 | 说明 |
| --- | --- | --- |
| work_report_custom_category.id | UUID 主键 | 应用生成 |
| user_id | UUID 非空，外键 app_user.id，索引 | 分类创建者，仅本人可选用 |
| path_key | VARCHAR(300) 非空，与 user_id 联合唯一 | 一级::二级::三级::四级；一级只能预设，二级必填，三级／四级可选 |
| created_at | TIMESTAMPTZ 非空，索引 | 新增实际时刻，接口明确输出 +08:00 |
| work_report_type_preference.user_id | UUID 主键／外键 app_user.id | 每账号独立常用类型 |
| paths | JSONB 非空 | 完整类型路径数组；只允许该用户可选目录中的路径 |

迁移 `tools/apply_work_report_private_categories_migration.py` 只创建以上两表及必要索引、约束，可重复执行。旧个人分类按原 scope 识别所有者；没有创建日期的记录不伪造时间，日期筛选时排除。原共享三级表未保存创建者，不回填归属。赵震锋专用 `GET /daily-reports/category-audit` 可按创建人、UTC+8日期范围及多关键词查询并分页。新分类接口 `POST /daily-reports/custom-categories`；常用类型 `PUT /daily-reports/common-types`。分类完整路径保留至工作报告、未完成任务、草稿、复制、导出及四级统计，不修改历史报告。


工作报告平台目录补充（2026-11-30）：资源与渠道／人才资源开拓／招聘平台／平台分类／具体平台为五级预设路径。第四级标签与资源开拓共用 `frontend/src/data/resourcePlatformCategories.json`，第五级实时读取 `resource_development_option(kind=platform)` 的名称和 category，不写回平台表。未分类历史平台显示为“未分类平台”。五级路径保存在既有 JSONB 明细与常见类型中，不新增或修改表结构；普通自定义表单仍仅支持二至四级。旧三级平台路径按本人历史报告保留，未执行数据迁移。


### consultation_follow_up：新咨询逐次跟进记录

- `id`：UUID 主键；`consultation_id`：关联 consultation，删除咨询时级联删除，建查询索引。
- `request_id`：UUID 唯一请求标识，重复提交去重；相同请求标识但不同内容拒绝复用。
- `occurred_at`：实际跟进时间；`created_at`：记录时间，带时区，业务接口统一 `+08:00`。
- `status`、`remarks`：本次跟进状态和备注；`person_id`：跟进人；`actor_id`：记录人，均关联 app_user，删除账号时置空。
- `legacy_snapshot`：首次追加前的既有跟进汇总 JSON；后续条目为空。不补造历史逐次明细。
- 新增同时在同一事务更新 consultation 既有跟进汇总字段，累计次数加一，供旧查询及筛选继续使用；不修改既有表结构。
- 初始化脚本：`tools/apply_consultation_follow_up_migration.py`，仅创建新表及必要索引／约束，禁止启动自动迁移。

### interpretation_project_lifecycle.assignment_data：译员费用扩展

每位译员既有 JSON 增加 `has_overtime` 与 `overtime`。后者沿用口译财务 Overtime 契约，支持直接金额、基准单价倍数及独立组合单价。独立单价方向须属于译员选定的项目方向；基准索引须有效。关闭加班费时清空 overtime；旧客户端未传字段时保留原值。无需新增或修改物理列。


## recruitment_candidate_salary（候选人薪资附加记录）

独立于既有候选人表；空值表示未登记，不自动从月薪推算年薪。金额与货币随候选人保存，修订号用于防止覆盖他人更新。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| candidate_id | UUID，主键/外键 | recruitment_candidate.id；删除候选人时级联删除 |
| monthly_salary | Numeric(16,2)，可空 | 月薪，非负 |
| annual_salary | Numeric(16,2)，可空 | 年薪，非负 |
| currency | String(3)，必填 | ISO 货币代码，默认 CNY |
| revision | Integer，必填 | 乐观锁版本，从 0 开始 |
| updated_by | UUID，外键，可空 | 最近保存人；关联 app_user |
| updated_at | DateTime(timezone=True) | 保存时刻，接口统一 +08:00 |
| history | JSON，必填 | 修改前后值、记录人和 +08:00 时间 |

初始化脚本：`tools/apply_recruitment_salary_migration.py`。仅创建本表，不修改已有表。招聘财务的薪资基数、周期及倍数复用已有财务账簿 JSON，不新增现有表字段。


### 简历处理与工作流扩展（2026-11-30）
- `resume_processing`：id UUID 主键；person_id UUID 人才外键；full_name VARCHAR(255)；contacts JSON（仅存已填写的联系方式）；resume_path TEXT；source_kind VARCHAR(40)、source_other VARCHAR(255)、source_id UUID，来源及来源记录联合唯一；processed BOOLEAN；revision INTEGER；created_at/updated_at TIMESTAMPTZ（UTC+8接口）；updated_by UUID 用户外键。候选人和口译项目新建人才按来源幂等同步。受限账号沿用人才联系方式权限。
- `resume_processing_action`：id UUID 主键；resume_id UUID 外键及索引；name VARCHAR(255)、resume_path TEXT、notes TEXT；filled_by/processed_by UUID 用户外键；filled_at/processed_at TIMESTAMPTZ；processed BOOLEAN；revision INTEGER。填写身份和时间仅由服务器生成；处理状态从否变是时写入处理身份和时间，取消处理则清空处理身份与时间；原填写身份时间保留。
- `resource_development_work_projects`：work_id UUID 主键和 resource_development_work 外键；projects JSON，四类项目的ID、类型、订单号、名称及客户快照；仅开拓工作报告允许单行关联多个项目。保存时服务器重新解析所选项目，拒绝伪造快照。
- `technical_task_attachment`：id UUID 主键；task_id UUID 任务外键及索引；file_name VARCHAR(255)、storage_name VARCHAR(80) 唯一；size INTEGER；uploaded_by UUID 用户外键；uploaded_at TIMESTAMPTZ。文件以随机名存入受控附件目录，接口沿用技术开发权限，每个文件25MB、每项任务20个；下载不暴露实际存储路径。
- 迁移入口 `tools/apply_workflow_extensions_migration.py`：仅 create(checkfirst=True)，不自动修改或删除既有表；常驻启动自动迁移保持关闭。


### 工作报告与考勤规则扩展（2026-11-30，跨日完成）
- `resource_development_work_completion`：work_id UUID 主键及开拓工作外键，级联删除；status VARCHAR(20)，unset/partial/complete/no 对应未填写/部分完成/全部完成/否。旧 completed 布尔字段保留兼容，新表保存详细状态。
- `attendance_rule_audit`：id UUID；entity_id UUID 索引；entity_type VARCHAR(40)；actor_id UUID 用户外键；reason VARCHAR(500)；before/after JSON；created_at TIMESTAMPTZ。记录班次、请假快照及早餐规则调整，不改原始打卡时刻。
- `file_office_preview_session`：id VARCHAR(32) 主键；user_id UUID 外键；name VARCHAR(255)；content BYTEA；expires_at TIMESTAMPTZ 索引。签名会话20分钟有效，单文件25MB、有效副本总容量100MB；创建时清理过期副本，下载限定签名用途和会话ID，跨进程共享。只读查看不覆盖原附件。
- 初始化：`tools/apply_attendance_report_rules_migration.py`，仅幂等创建新表。employee_identity 独立保存人员身份，不复用权限角色，也不由共用 management 班次代码推断。
- attendance_clock_session.confirmations 复用 JSON 保存 breakfast_revision 和 breakfast_adjustments（前后值、调整人、+08:00时间、原因）；旧打卡时刻保留。班次 JSON 的 effective_periods 保存顺延后的完整时间区间，保留申请来源和原上下班时间。延迟后提前下班派生请假，不复制真实请假单，并扣除与正式请假的重叠。
- 维护脚本 `tools/repair_attendance_november_2026.py` 默认事务回滚预览；--apply 处理已授权11月范围。晚餐恢复须额外提供用户确认的 --dinner-users 账号，空值不处理晚餐，禁止从共用班次推断身份。

- `employee_identity`：user_id UUID 主键和 app_user 外键，级联删除；is_management_trainee BOOLEAN 默认 false；updated_by UUID 用户外键；updated_at TIMESTAMPTZ。人员新增/编辑复用原事务写入并保存身份变更审计。用户列表返回身份字段；考勤批量查询身份后生成 dinner_exempt 快照。身份与角色独立；历史生效区间由 employee_identity_period 记录，当前勾选与过去考勤分开处理。
## 咨询笔译临时订单（2026-12-01）

- 复用 `consultation.project_intake` JSONB 的 `translation_draft`，不新增表，不在咨询阶段写入 `translation_project`。
- `version=1`；`mode=single|folder`；`source_path` 原文路径；`source_file_name` 真实文件名或根目录名；`extracted` 已提取标记；`folder_import` 复用笔译 `FolderDraft`；`sub_order_details` 以层级后缀为键保存工作量和差异字段；`customer_type`、`statement_required`、`statement_explicit`、`quotation_draft`、`remarks` 保存客户类型、对账单、报价及补充说明。根工作量继续使用 `project_intake.word_count_matrix`。
- 临时母订单号由咨询编号派生，例如 `EQ-261201-001` 对应 `EQ/TP-261201-001`，子订单追加 `.001` 等层级后缀；不占用笔译正式编号池。
- `conversion` 仅服务器可写，包含 `project_id`、`order_no`、`converted_at`（明确 `+08:00`）、`orders`（每项 `temporary_order_no`、正式 `order_no`、`project_name`）。正式建项及子订单、文件路径、客户类型、对账单和报价在同一事务保存；已转换的临时资料保留为只读快照，后续编辑不得覆盖转换映射。

## 单日临时调班、身份时段与统一修改记录（2026-12-01）

- `attendance_temporary_shift`：id UUID主键；user_id 用户外键、day DATE联合唯一；shift_code目标班次，空字符串表示恢复正式排班；original_shift JSON首次调班前快照；revision UUID请求标识兼并发版本；history JSON记录每次原班、新班、原因、操作者、时间；updated_at TIMESTAMPTZ。本人仅可调整今天或未来日期，保留原始打卡，复用考勤和请假重算；不兼容既有多组时整体拒绝。
- `employee_identity_period`：id UUID主键；user_id用户外键、start_date DATE含起日、end_date DATE不含结束日、is_management_trainee BOOLEAN；同人同起止范围唯一；created_by、created_at。按考勤日优先取有效时段，否则沿用当前身份。可保留历史身份的起止区间，当前身份变化不覆盖过去月份。管培生已安排周末值班采用09:20–12:00、13:30–19:00；不改他人时段。
- `system_change_audit`：id UUID主键；resource表／模块、record_key业务主键、operation=create/update/delete、actor_id及actor_name快照、before／after JSON、changed_fields JSON、occurred_at TIMESTAMPTZ；模块时间和人员时间复合索引。应用SQLAlchemy ORM、批量和Core DML统一在原事务捕获前后数据；回滚同步撤销审计。后台任务单独标识，密码令牌密钥隐藏原值；附件只记引用和元信息；普通账号只查本人，系统管理员可查询全系统，联系方式仍按权限处理。既有专门审计继续保留，不补造启用前历史。启动自动迁移关闭；仅通过幂等脚本显式创建上述新表。
- 补卡沿用既有表：declarations新增关联申请、重新提交来源；状态增加returned／rejected／resubmitted，history记录处理原因、操作者、时间及前后状态。新申请必须有签名有效、已存在且未过期的图片截图；只写文字或PDF不通过。真实重叠保留拦截；缺上班时以关联下班申请的实际终点校验；班次真正变化须行政核对当前快照后二次确认。
- 灵活班次同一考勤日有效工时合并：工作日超过480分钟、周末超过420分钟的部分计加班，各组只分摊新增超额，避免重复门槛；扣除午休、请假及适用声明抵扣，已确认午间报告只计一次。灵活请假按所选区间扣午休，单日上限分别480／420分钟。导出复用报表权限、筛选及计量，含汇总和逐组明细两张表。


### interpretation_demand_release_settings（口译需求发布格式共享设置）

仅新增表，不修改口译设置既有表。通过 `tools/apply_interpretation_release_format_migration.py` 幂等创建；启动不自动迁移。保存与口译设置共用 revision 乐观锁，在同一事务提交。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | integer PK | 固定为 1，单例约束 |
| lines | JSON NOT NULL | 配置对象：lines 为有序行数组、notice 为生成前提示（text 文字、image 默认产品截图路径或带签名的长期截图引用）；兼容旧的顶层行数组。行结构：label 行名称、content 文案及白名单占位符、enabled 是否发布、blank_after 行后空行数（0～5）；空数组表示不生成内容 |
| updated_by | UUID FK app_user.id | 最后保存人 |
| updated_at | timestamptz NOT NULL | 最后保存时间，业务时钟 UTC+8 |

生成时读取当前设置；未保存或未初始化时使用原默认格式。单方向与多方向人数行按项目数据自动省略无内容行；保存设置不改写项目已有 social_post_request。

### 标注／招聘双税价与标注母子单汇总（2026-12-03）

复用 `project_customer_finance_history.after._ledger` JSON，不新增表或修改列，不需数据库迁移。`rates[].tax_prices` 保存独立的 `unit_price_excl_tax`、`unit_price_incl_tax`（最多六位小数）及 `total_excl_tax`、`total_incl_tax`（两位小数）；空值表示未确认，零表示已确认零价；独立总价优先于单价乘工作量，不按税率反推另一口径。`settlement.tax_basis` 决定计费口径，`settlement_adjustments` 分别保留两个口径的调整。

标注沿用 `annotation_project.parent_project_id` 层级，同客户及子客户的子订单默认向母订单汇总；`aggregate_children=false` 保留独立计费。母单原收费明细仍保存在自身账簿中，汇总时不再叠加母单原金额。读取派生 `children`、`billing_root_id`、`billed_by_parent`、`effective_settlement_mode`、`aggregate_version`；汇总版本覆盖后代账簿修订及有效价格，保存母单时校验子单是否变化。项目状态直接读取项目管理，不另存财务状态。

对账单行的 `root_id` 为结算母单，`source_project_id` 为实际收费来源；母单展示行设置 `counted_in_total=false` 和 `ordinary_parent_reference=true`，仅子单明细及结算调整计入合计。内部说明从管理窗口的项目记录读取，不写入客户对账单快照或导出；客户说明保存为单据备注。发票范围跳过随母单计费的子单，防止重复开票。

### 招聘开票需求处理与通知分离（2026-12-03）

招聘开票需求继续复用 `_oral_invoice_requests` JSON，不新增表或字段迁移。欧阳账号 `jinglin` 在启用、未删除且拥有 `projects:write` 时，可查看并处理接收人名单中含启用的熊旺账号 `xiongwang` 的招聘需求；其他项目类型和其他接收范围不扩大。接口派生 `can_process` 控制处理入口，`is_recipient` 仍只表示实际接收人。处理过程沿用原修订锁、本人收到回执、附件与完成校验，并保留实际操作人及 UTC+8 时间。不得为此修改 `recipients`、开票接收人设置或历史需求名单；通知继续仅按原接收名单发送，不因代处理资格新增欧阳通知。

### 三类项目统一财务工作区（2026-12-03）

口译、标注、招聘发票列表统一提供客户经理、月份、客户及子客户、对账单客户分类、发票需求和状态筛选；选中项目通过开票需求的可选 `project_ids` 明确限定本次范围，最多500项，逐项校验需开票标记、版本、抬头及含税金额。批次可含多个客户，需求仍只保存一份，在各来源项目的历史中可查；接收人名单、通知及幂等规则保持原语义。批次内特殊结算项目不触发普通客户主体同步。

对账单／特殊结算工作区从现有 `_oral_workspace` 读取有效账单的客户、月份、项目归属和生成进度。对账单需求批量调整使用逐项目修订号校验并保留原字段和审计，不新增数据表。对账单付款登记扩展至标注和招聘，保存于各自命名空间内既有账单 `payment_registration`，不覆盖源项目旧付款；查账追账按有效账单统计并排除已覆盖的源项目，避免重复金额。招聘项目付款也复用既有 `_ledger.payment_registration` JSON，与标注采用同一付款确认、分期和附件格式。价格与付款窗口的调整记录读取原账簿历史，时间明确为 UTC+8。无需结构迁移或历史数据回填。
# 营收收款筛选（2026-12-03）

`GET /translation-revenue` 的 `payment_status` 可为 `all`（默认）、`paid`（含部分收款）、`full`（仅全款）、`unpaid`。四类项目统一采用已保存的项目付款或对应结算账单付款状态，预定金额不作为实际收款；多个有效账单全部付清才算全款。筛选作用于排名、汇总、趋势及订单明细，金额仍使用所选计费／含税／不含税口径，所属周期仍按原营收日期规则。此变更不新增表或字段。

### 对账单Logo与多账期显示（2026-12-03）

新表 `customer_statement_branding` 按公司主体独立保存Logo。幂等脚本为 `tools/apply_statement_branding_migration.py`，只创建新表及必要主键、外键，不修改已有表；已按新表授权在 `43.132.156.72:15432/xinshi_system` 创建，启动自动迁移仍关闭。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| subject_key | varchar(30)，主键 | 对应既有公司主体键 |
| logo_image | text，可空 | 经校验、缩放的PNG Data URL；空值表示不展示 |
| revision | integer，非空 | 乐观锁修订号 |
| updated_by | uuid，可空 | app_user.id，删除用户时置空 |
| updated_at | timestamptz，非空 | 业务时钟生成，按UTC+8解释与展示 |

设置接口通过 `logo_revision` 校验并发；旧客户端未提交 `logo_image` 时保留原Logo。印章与Logo独立。Logo随对账单快照保存，并在预览、Excel、PDF右上角展示。

既有工作区JSON扩展 `billing_periods: [{month, period_number}]` 与 `periods_merged`，无已有表结构变更。跨账期合并保留实际月份／期次配对，合并单及其每个项目关联原单账期的去重并集；项目金额不因多账期关联重复计算。子客户边界和已有付款保护继续生效。

单据显示字段 `client_name_mode` 为full／short，默认full；`sub_client_display` 为hidden／header／column，默认header。输出保留原始名称副本，隐藏仅影响可见单据，不回写客户或项目。column模式在备注前加子客户名称列。`amount_decimals` 为0至6，默认2，导出按ROUND_HALF_UP显示单价、金额与合计，不改原始数值。四类项目显示位数按账号保存在浏览器偏好中，财务设置及客户管理对账单入口复用同一偏好；不新增金额字段或回填历史数据。

### 单据来稿日期调整与工作量显示（2026-12-03）

金额展示进一步拆分为 `unit_price_decimals`（单价，默认3）、`subtotal_decimals`（小计，默认2）、`total_decimals`（总价及其他金额，默认2），均允许0至6位并使用ROUND_HALF_UP；各项目类型分别保存浏览器偏好。旧数字型偏好迁移为小计和总价位数，单价取3；旧 `amount_decimals` 参数继续作为小计／总价的兼容默认。单据快照及Excel／PDF接口支持独立位数，保留原始单价、数量及金额，不回写业务计费数据；无需结构迁移。

四类普通对账单及特殊结算沿用既有单据JSON：行字段 `received_date` 可局部调整，修改日期必须提供非空 `received_date_reason`（最多500字）。调整事由随日期显示在单据、Excel和PDF中；原项目信息不回写。直接编辑与单行编辑均在服务端验证日期、事由，并沿用原修订锁及修改前后审计记录。已保存的事由不能清空而失去调整依据。

单据级 `workload_display` 为all（默认，数字及统计方式）、quantity（仅数字）、basis（仅统计方式）、hidden（均不显示）。笔译保存于board.fields，其他三类保存在board.statement；预览、打印、Excel和PDF统一使用该值，仅控制工作量单元格显示，不改变数量、计价方式、单价、小计或合计。无需结构迁移。

### 项目日期调整（2026-12-03）

2026-12-05 扩展订单流水号调整：仍复用 `project_operation_audit`，不新增表或列。`operation_source=project_number_adjustment`，`operation_type=order_no_change`；仅调整母订单编号日期后的正整数流水号，项目前缀、日期及子订单层级后缀保持不变。前后编号、必填原因、服务器操作人和 UTC+8 时间沿用现有字段。新增前指定流水号通过现有 `business_number_lease` 原子换号占用，原凭据立即失效；调整记录随首次项目创建事务入库，`project_snapshot.order_no_at_adjustment` 记录当次目标编号。已有项目改号后保护原编号，并同步子订单编号和当前邮件主题预览；历史邮件、消息正文不重写。

复用 `project_operation_audit`，不新增表或列。`operation_type=order_no_change`、`operation_source=project_date_adjustment`；`previous_order_no`、`order_no` 保存前后订单号，`change_reason` 保存必填原因，操作人快照由登录账号带入，`occurred_at` 由服务端按 UTC+8 生成。`project_snapshot` 增加 `previous_project_date`、`project_date`（YYYY-MM-DD）、`root_project_id`，母订单调整时记录 `renamed_children` 的 ID 及前后编号；新增前调整使用 `adjusted_before_create=true`，随创建事务入库。项目日期取订单号日期，不改写实际 `created_at`。旧母订单号通过现有编号占用表保留，防止被后续项目重复使用。

### AI设计附件支持（2026-12-03）

复用现有附件与编辑引用表，不新增表或列。`editor_screenshot_blob.content_type` 支持 `application/postscript` 保存 `.ai` 文件原始字节，最大20MB；AI附件不按位图解码、压缩或生成缩略图。PDF兼容AI采用包含MIME类型的去重键，避免与PDF发票混淆。编辑区继续使用原有签名引用与访问授权；AI内容以下载附件显示。会话、栏目、交接和开发笔记的AI附件沿用各自原有归属及访问权限。


### 项目双账期与生成互斥（2026-12-04）

不新增数据表或列。笔译复用 `translation_project_documents.quotation_data._billing_period.billing_periods`；口译复用项目财务 `payload._billing_periods`；标注、招聘复用项目财务审计 `after._ledger._billing_periods`。统一结构为 `{first:{month,number,locked},second:{month,number}|null}`。第一月份取订单号月份，首个保存的期次固定；第二组仅在流程赋予后出现，后续覆盖第二组并由原财务审计记录前后内容、操作人与UTC+8时间。客户端传入的元数据不作为修改第一组的依据。旧记录可按现有审计回溯最早已保存期次，只读展示不执行批量数据更新。

对账单生成按第一月份／账期选项目，多月份生成单份单据，`first_period_selection=true` 标识该生成规则；`billing_label` 为可编辑的对外月份文字，不改项目账期。重新生成包含已有有效单据项目的新单时，原单整体 `status=void`，历史记录保存原单完整快照；四类项目与特殊结算共用互斥规则。历史列表 `active_board_ids` 为当前有效单据的只读定位信息，废除版本不提供返回当前单据操作。


## finance_collection_followup（财务追款跟进）

四类项目按客户追加跟进记录；已付款与未付款客户均可记录，不覆盖历史。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| request_id | uuid unique | 幂等提交标识，避免重试重复计数 |
| module | varchar(24) | translation/interpretation/annotation/recruitment |
| client_id | uuid | 客户，关联 client.id |
| person_id / person_name | uuid / varchar(255) | 跟进人及当时姓名快照 |
| occurred_at | timestamptz | 跟进时间，接口明确 +08:00 |
| content | text | 跟进情况，最多10000字 |
| actor_id / actor_name | uuid / varchar(255) | 实际录入人与姓名快照 |
| created_at | timestamptz | 录入时间，UTC+8 |

索引：module/client_id/occurred_at；module/person_id。迁移仅创建本表及其必要索引、约束。

## finance_delegated_invoice（代开发票项目）

仅客户专员、销售专员及行政与财务部可读写；四类项目按 module 隔离，不并入普通项目发票金额。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 客户端新增标识兼主键，重复提交不重复新增 |
| module | varchar(24) | translation/interpretation/annotation/recruitment |
| buyer | json | 对方抬头、税号、地址、电话、银行、账号、收票邮箱 |
| amount / currency | numeric(18,2) / varchar(3) | 开票金额及币种 |
| service | varchar(500) | 服务项目 |
| invoice_notes / delegation_notes | text | 开票说明、代开说明，各最多10000字 |
| revision | integer | 乐观锁版本，防止覆盖并发编辑 |
| actor_id / actor_name | uuid / varchar(255) | 最近操作人及姓名快照，后端自动记录 |
| created_at / updated_at | timestamptz | 创建／操作时间，接口统一 UTC+8 |
| history | json | 历次保存内容、操作人及带 +08:00 的时间快照 |

索引：module/updated_at。迁移只创建本表及必要索引，不改变现有表。

## business_option（共用业务选项）

收款账户／付款方式和咨询未成交原因统一保存在数据库。四类项目共用账户选项，不按账号或浏览器拆分；停用不改动历史付款记录的名称。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| kind | varchar(40) | payment_account 或 consultation_failure_reason |
| name / normalized_name | varchar(100) / varchar(400) | 显示名称及 NFKC、空白合并、大小写归一去重键；账户名称限50字 |
| active / builtin | boolean | 是否启用／系统预置 |
| revision | integer | 乐观锁版本，防止覆盖其他人的状态修改 |
| created_by / creator_name | uuid / varchar(255) | 创建账号及姓名快照；系统预置无账号 |
| created_at / updated_at | timestamptz | 创建／更新时间，接口明确 +08:00 |

唯一约束：kind/normalized_name；索引：kind/active。账户按项目／财务权限读取和新增，finance:write 可停用或启用；未成交原因按咨询／客户资料权限维护。无删除、改名接口。旧浏览器选项仅由对应已登录账号导入，收到成功响应后才清理本机旧名单；失败保留，已停用项不自动启用。

## business_option_event（共用业务选项操作记录）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id / option_id | uuid | 主键／对应业务选项，option_id 建索引 |
| action | varchar(20) | create/import/enable/disable |
| actor_id / actor_name | uuid / varchar(255) | 实际操作账号及姓名快照 |
| operated_at | timestamptz | 操作时间，接口明确 +08:00 |

创建脚本：tools/apply_business_options_migration.py。只建上述两表及必要约束、索引，并初始化新字典的预置项，不调整旧业务表。

### 2026-12-04 浏览器持久化核查

- 已修复：收款账户、未成交原因自定义名单原本仅存在浏览器；现在以 business_option 为准，本机旧名单仅用于一次性导入。
- 已补齐：聊天及业务邮件未发送草稿通过现有 editor_draft（chat/mail 命名空间、当前账号隔离）同步数据库；本机保留断网恢复备份，冲突不自动覆盖另一设备。草稿不自动发送。
- 已有服务端保存：工作报告、业务表单草稿、排班与周末值班；本机缓存用于恢复，不作为唯一正式记录。
- 保留本机：列显隐、缩放、折叠、窗口布局等显示偏好；身份信息缓存不替代后端鉴权。聊天待发重试队列和已撤回内容的个人恢复区保持设备语义，不复制为正式业务数据。

## finance_payment_account_profile（个人收款账户资料，2026-12-04）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| option_id | uuid PK/FK | 关联 business_option.id，删除受限，沿用统一账户名称及启停状态 |
| account_type | varchar(10) | bank（银行）或 wallet（微信／支付宝），确定后不可更改 |
| bank_name / account_name / account_number | varchar(255) / varchar(255) / varchar(100) | 个人银行开户资料，钱包形式保持空值 |
| notes | text | 内部账户备注，最多5000字，不进入对账单 |
| attachments | json | 名称与Base64内容；每账户最多9件、合计8MB；钱包首张有效PNG/JPEG/WebP图片作为收款截图 |
| revision | integer | 账户资料独立版本，防止并发覆盖 |
| updated_by / updated_at | uuid FK / timestamptz | 最近修改账号及UTC+8时间 |

幂等创建入口 tools/apply_finance_account_profiles_migration.py；仅创建本表及主键、外键，不搬移或清空公司资料。公司开户信息与备注附件继续分别存于 customer_statement_settings、finance_collection_account_materials，按原主体键读取，印章和Logo仍使用原绑定。

### 单据个人收款快照

不含税单据不显示公司账户，含税单据继续使用原主体资料。客户财务工作区现有JSON的 fields（笔译）或 statement（口译/标注/招聘）新增 collection_account_choice（账户UUID字符串或 cash）及 personal_collection_account（服务端生成的单内快照）。银行快照仅含名称、开户行、账户名、账号；钱包快照仅含名称及首张有效收款图片；现金为 kind=cash。内部备注及其余附件不进入单据。前端不能提交任意账户快照，必须由有单据修改权限的操作根据有效账户选择，由后端校验并写入修改历史。停用账户不可重新选择，已有快照保留，后续资料修改不追改历史单据。

### 单据显示偏好

client_name_mode 支持 full/short/hidden，默认full；hidden_columns 兼容原8项明细列及 statement_number/billing_month/tax_label/issue_date/account_information 五项信息开关。仅投影预览、PDF、Excel及打印，隐藏不删除原始数据、金额或单内收款快照。收款规则依据实际税口径，隐藏税口径文案不会切换账户。


### 2026-12-05 整理与排版计费（沿用现有 JSON，不新增数据表）

- `sorting/layout.quantity_mode`：`auto`（默认，兼容历史数据）或 `manual`；`quantity_override`：可空、非负、最多四位小数，仅人工模式参与计费。人工数量为空时标记数量待补；0是有效数量。切回自动模式重新采用当前订单工作量。均沿用现有 JSON，无迁移。
- 笔译：项目单据 `quotation_data._additional_service_fees` 按订单 ID 保存 `sorting`、`layout`；读取时订单节点返回 `additional_fees`、`additional_fee_lines`、`additional_fee_pending`。
- 口译、标注、招聘：现有财务记录的 `payload.additional_fees` 保存同样结构；`payload.workload_counts.pages/documents` 保存本订单工作量；整理／排版可分别保存独立的人工计费数量，不回写工作量。
- 每项包含 `amount`（非负，最多6位小数）、`unit`（`pages`/`documents`，默认 `pages`）、`currency`（默认 `CNY`）、`tax_basis` 与 `tax_prices.unit_price_excl_tax/unit_price_incl_tax`。两个税口径各自计费，不推算税率。
- 数量依次使用本订单客户统计、我司统计、订单工作量或相同单位的已有计费工作量；零数量有效，缺失数量不当作零。按币种取两位小数；子单费用随原层级汇总，原最终金额调整保持有效。
- 保存沿用现有财务版本校验、权限和审计，不执行结构迁移或维护性数据修改。

### 2026-12-06 客户／子客户主负责客户经理

新增 `client_primary_manager_change`，每次调整、恢复自动或交接追加一条记录，禁止覆盖旧版本。`owner_type` 为 client/sub_client，`owner_id` 为客户或子客户 UUID；`revision` 为正整数，三者唯一并建索引。对象删除后保留历史快照，因此 owner_id、人员ID不设级联外键。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| id | uuid PK | 历史ID |
| owner_type / owner_id / revision | varchar(20) / uuid / integer | 对象及乐观锁版本 |
| action | varchar(20) | adjust / handover / auto |
| previous_manager_key / previous_manager_name | varchar(300) / varchar(255) | 本次交接的原人员快照 |
| previous_managers / new_managers | JSON | 调整前有效负责人名单及保存后的直属负责人名单，元素含key/id/name |
| new_manager_id / new_manager_name | uuid / varchar(255) | 首位新负责人ID及名称快照；以new_managers为完整名单 |
| actor_id / actor_name / reason | uuid / varchar(255) / varchar(500) | 操作人及必填原因 |
| projects | JSON | 本次勾选转交的项目快照，含module/id/order_no/project_name/status/manager_key/manager_name |
| changed_at | timestamptz | UTC+8操作时间 |

默认按四类母项目当前登记客户经理计数；笔译已迁移标注项目及标注下级子订单不重复计数，历史未绑定ID的姓名仅在唯一匹配账号时归并。并列最多人员共同列为默认主负责人。子客户独立统计，其有效负责人自动汇入母客户；母客户的手动名单只控制直属部分，不覆盖子客户名单。

财务经理筛选按有效主负责关系查客户或子客户范围，母客户任一负责人可查该母客户全部项目，项目自身登记经理保持原样。主负责人调整不改项目；交接只转交明确勾选、仍未结束且原登记经理匹配的项目，与主负责人历史在一个事务保存。项目变更沿用各模块既有经理历史。新表幂等创建脚本 `tools/apply_client_primary_manager_migration.py`，启动仍不自动迁移。

四类财务主表接口附加只读 `client_primary_manager_names`（有效客户主负责人姓名列表，含子客户负责人汇入）和 `manager_roles`（带角色说明的文本）。原 `client_manager`／`client_manager_name` 仍表示项目登记经理，不改写其值；主表以“客户经理/项目登记经理”列分角色展示，同一人兼任可合并显示。姓名按请求内客户集合批量读取并缓存，不新增表或列。

### 全局人民币汇率（2026-12-06）

`currency_rate_settings`：id（integer，固定1）、rates（JSON，ISO货币代码对应name/rate/reference_date/source/manual；rate为十进制字符串，含义为1单位外币兑人民币）、revision（integer，全局乐观锁版本）、updated_at（timestamptz）、updated_by（uuid，可空系统初始化）、updated_by_name（varchar255，操作人快照）。

`currency_rate_audit`：id（uuid主键）、revision（integer唯一）、changes（JSON，逐币种currency/before/after完整快照）、reason（varchar500，修改原因）、actor_id（uuid，可空系统初始化）、actor_name（varchar255）、created_at（timestamptz，带时间索引）。不覆盖历史记录；汇率与审计同事务保存，版本冲突拒绝覆盖，人民币固定为1，无变更不新增记录。

初始化脚本 `tools/apply_currency_rates_migration.py` 仅创建上述两张新表及首次参考值，不覆盖已有设置；启动自动迁移保持关闭。初值来源为2026-12-04国家外汇管理局中间价、BRL/IDR为2026-12-06中国银行中行折算价，均已换算成1单位外币。四类母项目统计读取同一版本汇率，用Decimal逐单折合人民币，再换算用户选定币种；混合币种同一母订单只计一单，单均排除计价不完整订单；缺失汇率时明确标记，不能静默遗漏该币种金额。原币单据、价格和历史记录不改写。


### 2026-12-06 对账单生成后的当前展示（沿用现有 JSON）

- 四类项目生成接口返回 `generated_board_ids`，明确本次新生成且有效的对账单；前端直接定位这些单据，不沿用原单焦点。原单状态废除并保留完整历史快照。
- `customer_statement_workspace_history.changes.generation.sub_client_id` 保存生成范围的子客户ID（可空）。生成状态按客户／子客户、账单月份、账期及普通／特殊结算判断，忽略项目勾选和预览方式；成功一次后按钮为“再次生成对账单”。兼容既有历史，不执行迁移。


### 模型与Agent任务（2026-12-06）

2026-12-09 技术进度测试快照：新增 `technical_progress_test_details`，`progress_id` UUID主键及外键指向 `technical_development_progress.id`，`rows` JSON非空数组。每项保存 `model_name`（300字）、`vendor`（300字）、`parameters`（10000字）、`description`（30000字）、`test_project`（1000字）和 `performance`（受控Tiptap富文本JSON，可空）。每次更新最多100项、总计1MB；复用原进度记录的作者和UTC+8时间。测试情况与进度同一事务追加保存，历史读取快照，不随模型资料调整而改变。沿用原技术任务权限；附件及截图复用已有任务附件和统一编辑器存储。幂等创建脚本：`tools/apply_technical_progress_tests_migration.py`，只创建新表及必要约束，不更改已有表；启动自动迁移继续关闭。

2026-12-09：`info.task_type`（300字）记录所属的六种模型／Agent任务类型，子任务、三级任务的 `name` 可自定义，`parent_id` 及编号继续表示真实层级；自定义子任务继承类型，以免名称改为“笔译”等后误判模型或Agent。名称级联的一级是模型／Agent研究类型，二级保存在 `info.subtask`，三级在新增子任务时作为该记录的 `name` 保存；子任务同时保留一级 `task_type` 和二级 `subtask`。名称分类与 `parent_id` 表示的实际任务树层级独立，仍需保存才创建实际任务，不因下拉输入自动创建记录。旧记录按原任务名称或上级类型兼容解析。沿用JSON，无需结构迁移。

2026-12-09：`info.models` 可空数组，每项包含 `vendor`（300字）、`subject_name`（300字）、`parameters`（10000字）、`description`（30000字），最多100项；未提供/null保留历史单模型语义，空数组明确表示移除全部模型。保存数组时将第一项同步到原四个字段，供原列表、会话与详情兼容展示；Agent数组的参数清空。沿用既有JSON字段，无需结构迁移。任务名称一级仍为原六项，二级选择及自定义值保存到原 `info.subtask`，不创建层级任务；层级任务仍由“添加子任务”的 `parent_id` 建立。

新增 `technical_research_task`：`task_id` UUID 主键，外键指向 `technical_development_task.id`；`info` JSON 非空，保存 `vendor`（厂商，300字）、`subject_name`（模型/Agent名称，300字）、`parameters`（模型参数，10000字）及 `description`（简要说明，30000字）。任务名称限定为“模型研究与测试、模型研究、模型测试、Agent研究与测试、Agent研究、Agent测试”；Agent类别不保留模型参数。创建与编辑仍沿用原任务权限、树锁、版本和审计字段。附加资料与任务在同一事务保存。

原任务表和原编号表不做结构修改。新任务使用 TT-YYMMDD-NNN；子任务/三级任务在母编号后追加 .001；多人分工执行记录继承 TT 编号类型和附加资料。DT 和 TT 各自列表通过 `scope=development|research` 隔离（`all`用于聊天跨任务选择），禁止跨模块拖动或互换层级。原编号表的 `number_date/sequence` 用作两类任务共同的插入序号，TT、DT业务流水分别分配，避免编号回收导致唯一约束冲突。

文件、多人分工、完成日期、按时判定、奖励、反馈表、会话、工作报告及删除管理复用技术开发。技术管理页面和聊天快捷弹窗均提供独立“模型与Agent”选项卡；两类任务的列设置和筛选会话范围分开。两类任务统一“具体任务与进度”列，点击后在同一弹窗上方查看任务内容、下方填写进度并查看修改记录。

幂等建表脚本：`tools/apply_technical_research_migration.py`。仅创建新表及其必要约束，不修改既有数据，启动自动迁移关闭。

模型与Agent具体任务附加字段：technical_research_task.info 增加 subtask（子任务，300字，预设或自定义）、test_environment（测试环境，30000字）、test_notes（测试说明，30000字），均为空字符串默认值；复用现有 JSON 存储，无需结构迁移。仅模型与Agent窗口提供编辑，保存保留其他模型资料及进度。

研究任务选项卡：technical_research_task.info.category 为 research（默认，模型与Agent）或 other（其他研究与测试）。原记录未含category时视为research。other允许任意非空任务名称，复用TT编号及研究资料；所属选项卡不可在编辑时更改，移动与互换均校验相同category。列表scope支持all/development/research/other。任务详情返回file_count（有效附件数量）以供进度弹窗及外部列表显示，无需结构迁移。

### 结算模式切换提示（2026-12-06）

笔译对账单响应新增 `settlement_mode_notices`，由既有 `translation_customer_finance_event` / `translation_customer_finance_event_item` 的结算模式变更审计与单据生成时间实时派生。提示包含订单号、变更前后模式、操作者及 UTC+8 变更时间。有效、废除、历史快照与导出均适用；不修改既有单据快照或新增数据库字段。模式保存响应的 `settlement_mode_notice` 列出仍含该项目的有效对账单，供保存后提示重新生成。

口译财务 JSON 的 `_settlement_mode_explicit` 标识主动选择的结算模式；即使底层旧值与所选模式相同，主表主动选择仍保存显式标记，避免客户默认设置再次覆盖。项目价格窗口主动改为另一生效模式时同步标记；同模式的继承读取保持继承。

### 招聘薪资组合计价与开票通知（2026-12-08）

招聘财务既有 JSON `rates[]` 增加 `salary_group`（默认 false，兼容项目级旧设置）、`salary_period`（monthly/annual）、`salary_basis`（非负薪资金额，2位小数）、`salary_multiplier`（非负倍数，6位小数）。`salary_group=true` 时每组独立取值，单价为薪资×倍数，再乘该组人数；按货币分别汇总，按所选含税/不含税口径计费。未填写的组不回退到旧全局薪资，零值有效。客户参考价仅保存类型和倍数，不保存实际薪资。使用现有 JSON 存储，无结构迁移。

业务开票需求通知按关联需求的 module（interpretation/annotation/recruitment）生成口译/标注/招聘标题。旧通知列表读取时根据关联需求修正展示，不回写历史记录。

### 招聘候选人薪资与收费关联（2026-12-08）

招聘财务 `rates[].salary_candidate_ids` 为所计费候选人的 UUID 列表，复用现有财务 JSON。仅已填实际入职日期或 stage=onboarded 的候选人参与计费；每位候选人只选择 monthly 或 annual 一次，薪资及货币从既有 `recruitment_candidate_salary` 读取；按类型、金额、货币与倍数组合派生分组及人数。相同候选人重复绑定拒绝保存，未填薪资保持待补，零值有效。旧无候选人关联的记录保留兼容读取；有候选人时自动建立引用，删除全部关联候选人后移除派生收费行。客户参考价不保存候选人标识或实际薪资。财务响应 `candidate_salaries` 提供姓名、onboarded入职判定及已填薪资供分组展示、个人计费类型选择和跟进弹窗使用。不新增数据表或修改既有表结构。

招聘对账单使用“需求日期”“职位名称”“入职人数／计价方式”列名，职位名称引用项目position_title，按薪资类型分行，计价方式显示月薪或年薪倍数；预览、Excel与PDF一致，沿用既有received_date/quantity字段。


### 财务主表计价方式（2026-12-08）

口译、标注、招聘复用财务快照 `settlement.pricing_mode`：`time` 为工作量，`fixed` 为固定收费。标注存在子订单时，`aggregate_children=true` 且非固定收费表示子订单汇总；固定收费不汇总下级，不以单价乘数量，使用对应税价总额／结算调整金额。切换继续使用既有版本锁与财务调整记录，不新增数据库字段或表。招聘工作量以“人”展示，候选人分组按已入职口径展示。


### 标注初步报价与带语种的客户参考价（2026-12-08）

标注项目原 `price_items` 继续使用既有 `project_type/source_language_id/target_language_id`：每条初步报价关联上方已登记的一组项目子类型与语种，币种和单位独立。财务收费 JSON `rates[]` 增加同名语种 UUID 字段，匹配键为项目子类型、源语种、目标语种、币种、单位。

客户带语种参考价复用 `interpretation_customer_finance.payload._annotation_scoped_reference_rates`，以参考价 UUID 为键，记录项目子类型、语种 UUID、币种、单位、税价、revision、updated_by 及明确 +08:00 的 updated_at；deleted=true 为该条覆盖的删除标记。旧 `customer_annotation_rate` 未限定语种的历史记录继续读取，不自动复制到各语种。旧参考价被明确编辑为带语种时保留原 UUID，以 JSON 覆盖旧表展示，不直接迁移或删除原表数据。新旧记录一起参与版本校验及匹配，客户 JSON 写入使用客户锁及财务行锁、既有财务审计记录。不新增表、字段或启动迁移。


### 单价关联信息附表 `pricing_scope_metadata`

仅新增本附表，不变更已有业务表。由 `tools/apply_pricing_scope_metadata_migration.py` 显式初始化，启动不自动迁移。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| kind | varchar(40)，联合主键 | `translation_reference` 客户笔译参考价、`translation_charge` 笔译订单收费项、`recruitment_project` 招聘项目 |
| entity_id | UUID，联合主键 | 对应业务对象 ID |
| payload | JSON | `project_subtype`：笔译项目子类型名称，或招聘 `全职外派` / `兼职猎头` / `全职猎头`；空值保留历史未关联语义 |
| updated_at | timestamptz | UTC+8 业务时间 |

笔译参考价完整匹配键增加项目子类型；原未关联参考价保留旧键。口译在原财务 JSON 的 `rates[].project_subtype` 存项目子类型代码，匹配键增加此字段。招聘原财务 JSON 与客户参考价 JSON 的单价明细增加 `project_subtype`，按职位、项目子类型、币种、单位及薪资计价口径匹配。候选人薪资和人数不写回客户参考价。招聘新增/编辑/列表接口公开 `project_subtype`，旧客户端省略该字段时不清空既有值。


## 2026-12-08：结算单元发票与多主体开票快照（既有 JSON 扩展，无新表）

`customer_statement_workspace.payload._financial_invoice_units` 以“项目大类＋结算单元 ID 的 SHA-256”定位发票；值包括 `unit_id`、`project_ids`、`label`、分币种 `amounts`、`invoice_status`、`proofs`、`customer_sent`、`actor_name`、带 `+08:00` 的 `updated_at`。原单据 `boards/tasks/roots` 保持原结构。发票保存递增工作区修订并写入既有工作区历史，操作为 `save_settlement_invoice`。版本校验同时覆盖单元 ID、成员、金额与原发票内容；不同拆分单据独立保存。

既有笔译需求快照及口译/标注/招聘需求 JSON 增加 `issuer_mode`（`one`/`multiple`）、`buyer_issuers` 和每个项目的 `issuer`：记录各客户对应的 `subject_key`、`invoice_type`、`tax_rate`、`note`、主体资料快照和接收设置修订。多主体配置必须完整覆盖所选买方，不接受外来买方；接收人按主体验证并去重。省略新增字段的旧请求保持单主体行为。

按结算单元发送的需求在原项目快照中增加 `settlement_unit`：项目大类、客户、单元 ID、原项目 ID 清单及金额。需求金额、通知查看和附件登记均核对该范围；原单据范围或金额发生变化时拒绝沿用旧需求登记。以上字段仅扩展既有 JSON，不要求结构迁移。

批量请求的 `unit_refs` 最多 100 个，兼容原 `unit_ref`。每个结算单元在需求快照中使用由项目大类和单元 ID 派生的稳定 UUID，`anchor_id` 保留原项目 ID；同一原项目拆到不同单据时不复用发票身份，接收与附件登记按独立单元进行。

### 客户跟进（client_follow_up）

- id UUID 主键，同时用作单次新增重试标识；client_id 外键关联客户，删除客户时级联删除。
- content TEXT 保存跟进情况，最多10000字；followed_on DATE 保存仅年月日的业务日期；followed_by VARCHAR(100) 保存可修正的跟进人姓名。
- 日期默认UTC+8当天，跟进人默认当前登录人。created_by/created_by_name/created_at 保存真实录入人和带时区的系统时间，与业务跟进人独立。
- 索引 ix_client_follow_up_client_date 按客户、跟进日期及录入时间查询。接口 /clients/{client_id}/follow-ups 支持分页与新增，权限分别为clients:read和clients:write。
- 初始化脚本 tools/apply_client_followups_migration.py，仅创建新表及必要索引外键，启动不自动迁移。

### 客户跟进行动

- client_follow_up_action 保存行动id、action_date（默认UTC+8当天）、登记人快照和created_at。
- client_follow_up_action_item 保存行动内客户唯一关联、客户情况说明customer_description、跟进说明content、可修正的followed_on日期及followed_by姓名、revision版本。follow_up_id关联客户档案跟进记录，首次保存非空跟进说明时创建，后续修改保持同步。
- client_follow_up_action_history 保存每次加入/修改的before/after JSON、实际actor_id/actor_name及UTC+8时间created_at。跟进日期/人员的业务修正不改变实际修改人和时间。
- action_id+client_id唯一约束防止重复加入；行更新使用锁与revision，旧版本冲突返回409；重复保存相同内容不产生额外历史。
- 客户管理主页面的客户跟进页调用 /clients/follow-up-actions，初始化脚本 tools/apply_client_followup_actions_migration.py仅创建上述三张表和必要约束、索引。

- 行动主负责人字段 responsible_id/responsible_name 默认当前登录人，可从公司全员名单修正；revision用于负责人变更的并发控制。
- 客户行动行 planned_contact_id/planned_contact_name 保存“预定联系人”的人员ID和姓名快照，支持选取全公司未删除人员、清空与留痕。
- client_follow_up_action_history.action_id 关联行动自身的新增/负责人变更，item_id关联客户行的修改，两种历史独立查询。
- 客户档案「客户跟进」直接联合查询该客户的行动名单及独立登记记录：加入行动即展示（允许尚未填写说明），行动日期、负责人、预定联系人、客户情况和跟进情况读取原行动数据。已有 follow_up_id 同步副本从独立登记列表排除，避免重复；联合结果统一排序、分页和计数，不新增冗余关联或回填历史数据。

### 客户跟进行动分配（client_follow_up_action_plan）

- action_id UUID 主键/外键关联 client_follow_up_action，删除行动时级联删除；每行动最多一条分配配置。
- nodes JSON 为负责人节点列表：id UUID、user_id（公司人员）、name姓名快照、parent_id（一级为空，二级指向一级）。只允许两级，同一父级下同一人员不可重复。
- assignments JSON 为行动客户行ID到负责人节点ID的映射，每个客户只能分配至一处；未出现在映射中的客户属于待分配区。服务端核验客户行归属及负责人归属，移除负责人时将客户返回待分配区，不删除跟进记录。
- revision INTEGER 用于并发控制，保存时锁定行动，旧版本返回409；相同请求重试不重复记录。历史写入 client_follow_up_action_history（kind=plan），保存负责人、分配前后值、客户名称快照及真实操作人和UTC+8时间。
- PUT /clients/follow-up-actions/{action_id}/plan 保存层级及分配；新增行动可携带leaders一次创建层级。POST .../{action_id}/match 只做连续子串包含匹配（忽略大小写、保留内部空格、通配符按字面量），一次1至200行，匹配客户全称/简称并返回所有候选，不自动加入；每行由人工选定一个并调用已有加入客户接口确认。
- 初始化脚本 tools/apply_client_followup_action_plan_migration.py，仅创建本新表；不修改既有表，不自动迁移。

### 客户跟进行动删除记录（client_follow_up_action_deletion）

- action_id UUID 主键，表示行动已删除；不设级联外键，防止后续清理业务记录影响审计留存。既有行动、明细、负责人分配和修改历史保留，正常列表/详情/修改接口排除已删除行动，客户档案跟进列表同时排除对应行动及其同步副本。
- action_date DATE、responsible_name VARCHAR(255)、client_count INTEGER 保存删除时的概要。snapshot JSON 保存行动登记人/时间、客户名单及说明、人员与跟进日期、负责人层级及分配、完整修改历史；客户后续改名不改变快照。
- deleted_by UUID、deleted_by_name VARCHAR(255)、deleted_at TIMESTAMPTZ 保存真实删除人及UTC+8时间；deleted_at索引支持分页查询。
- DELETE /clients/follow-up-actions/{action_id} 在行动行锁内创建删除记录，重复删除返回原记录；clients:write权限。创建/修改/加入客户/分配均校验删除状态，同一行动使用行锁防止删除后继续写入。
- GET /clients/follow-up-actions/deleted 分页列出删除记录；GET .../deleted/{action_id} 按需读取不可变快照，均要求clients:read。初始化脚本 tools/apply_client_followup_action_deletion_migration.py仅创建此新表及必要索引，不修改已有表、不回填或删除历史数据。

### 客户跟进行动填写与列表展示

- 行动列表接口增加first_level_names、second_level_names，按行动的负责人层级汇总姓名。界面默认显示行动、客户数、行动主负责人、一级负责人、二级负责人；登记人/登记时间由按模块及用户隔离的字段设置选配。
- 新建行动默认主负责人为第一位一级负责人，显式设置层级时保留人工配置，主负责人已在一级中则排在首位；历史未配置层级的行动在读取时给出稳定的默认负责人节点，不回填业务数据。
- 「添加客户与编辑」仅维护人员、客户加入及分配，不再放置跟进明细表。「填写跟进情况」复用行动详情和客户行更新接口，按10/20/50条分页填写客户情况及跟进说明，不增加操作列；负责人、客户及说明列均支持筛选和排序。筛选/排序作用于全名单，分页不清除草稿，保存遍历全部已修改行（包括筛选隐藏或其他页的行），失败保留尚未保存内容，实际修改仍进入既有历史及客户档案同步链路。

### 客户跟进行动资料与时间扩展

- 新表 client_follow_up_action_details：action_id UUID 主键及级联外键；action_name VARCHAR(255) 可留空；action_description TEXT 在新建时必填（拒绝空白），并在编辑时校验。旧行动无扩展记录时读取空值，不维护性回填。资料更新复用行动revision及行锁，名称/说明前后值进入既有修改历史及删除快照。
- 新表 client_follow_up_item_time：item_id UUID 主键及级联外键；followed_at TIMESTAMPTZ 保存带时区的跟进时刻。加入客户时默认UTC+8当前时间，接口输出+08:00；历史仅有日期时按该日期00:00显示，不维护性回填。填写表仅显示年月日，审计保留完整UTC+8时间。
- 实际新增或修改跟进说明content（包括附件引用）时，后端在行锁及revision校验下，将followed_by设置为认证账号姓名、followed_at设置为业务当前时间、followed_on设置为相应业务日期，不采纳客户端预选人员或时间。已有非空说明未变化时保留原人员和时间，防止只改客户情况或其他字段改写说明归属；尚无说明时仍可预选人员和日期。before/after保留变更，实际操作人和时间独立保存；相同内容重试不改时间、不额外生成历史。更新响应带回最终人员、日期和完整时刻，客户档案和主表同步回显。
- 初始化脚本 tools/apply_client_followup_details_migration.py仅创建上述两张新表，不改动既有表及自动迁移开关。
- 分配板按四区展示：待分配客户均分至1/4区，按一级及其二级顺序展开的负责人均分至2/3区。分区仅为显示布局，不改变持久分配含义；任意客户区可拖至任意负责人区，也可返回待分配区。卡片「客户情况」及填写表客户名直接打开嵌套客户管理编辑窗口（基本信息），不依赖外层列表事件。
- 「我的跟进客户」筛选按当前跟进人姓名，或分配到当前人员/其一级负责人节点的客户判断；与各列筛选AND组合，排序和分页仍作用于全名单，保留全部草稿。
- 按区域清空客户复用既有表，不新增结构。清空端点校验plan_revision、按当前完整区域计算的客户行ID及revision，锁定行动及客户行；不采用搜索后的可见子集。删除行动客户行及其专用跟进镜像前，将原行历史转为该行动历史（item_id置空、action_id保留），并写入kind=clear_clients事件，before保存区域、客户身份、两类说明、版本、人员和时间快照。清理对应assignments并递增分配版本，负责人节点、客户档案、独立跟进记录保留。清空后再次加入生成新客户行，历史不丢失。

- 客户档案跟进列表返回关联行动的名称、说明、主负责人，以及客户行revision、planned_contact_id、followed_at和两类说明原文。档案与主页面均调用同一客户行更新接口，保留附件引用，并通过同页事件刷新另一入口的已保存内容；未保存行保留原输入与revision，避免无提示覆盖。跨页草稿也参与档案「保存客户跟进」。
- 行动详情与主负责人结构小窗按需读取当前行动，不缓存成另一份档案资料。客户档案结构以主负责人为第一层，下两层展示为二级/三级；沿用行动内既有一级/二级节点，不新建不同归属。截图及文件复用公共上传、授权、预览与下载机制，保存前等待正在进行的上传完成。


### 发票作废、红冲与重开流程（2026-12-11）

复用现有表与 JSON，无新增数据库表或列。`finance_invoice_settings` 保留原配置语义；新增内部保留键 `ir-sequence:YYMMDD`、`iv-sequence:YYMMDD`、`ri-sequence:YYMMDD`，以 `revision` 作为按 UTC+8 日期独立递增的计数器。编号行键为 `IR/IV/RI-YYMMDD-NNN`，`revision=1` 表示当前操作人预留，`revision=2` 表示发送已消费；`updated_by` 为预留人，`user_ids` 保存预留人及发送后需求 ID。行锁与唯一键保护并发，取消预留可产生空号。

客户对账工作区 `_financial_invoice_units[module:sha256(unit_id)]` 的发票 JSON 保存 `request_number`、`pending_issue_request`、`pending_adjustment`、`issuer_snapshot`、`recipient_ids`、`issued_at`、`issued_by`、`cycles[]` 和 `events[]`。`cycles` 按轮保存原票 `proofs`、红冲票 `red_proofs`、来源 `origin`、开票需求编号、作废/红冲编号及执行信息。原票与对应红冲票在同轮，重开新建下一轮，不覆盖旧票。`events` 追加需求发送、文件上传、备注调整、开票、作废、红冲事件，包含 ID、操作人 ID/姓名及带 `+08:00` 的时间。仅编辑备注不改写开票人或历史开票日期。

锚点客户工作区 `_invoice_adjustment_requests` 保存 IV/RI 需求、结算引用及版本、冻结的主体/买方/金额/票种/税率/原说明快照、接收人、回执、分单完成信息和版本。接收人仅有本人分配单元的读写权限，发送人可查看全批；执行前必须已回执。多客户按客户 ID 顺序加锁，修改时校验版本和当前轮。历史无开票时间不推定，跨月或未知时间的作废请求要求二次确认。

状态增加 `voided`、`red_credited`、`reissued_void`、`reissued_red`；重复重开保存 `reissued_void:N` 或 `reissued_red:N`（N≥2），筛选忽略后缀。`closed_mixed` 仅用于同一母项目多个结算单元均已关闭但作废/红冲不同的派生展示。终态与重开状态由流程生成，不接受普通发票编辑直接伪造。单元状态同步至对应项目已有财务存储；混合活跃状态派生为 partial。

旧项目发票入口只在一项目一单元时同步该单元；多项目合并或一项目多单元时只在 `_invoice_project_events[module:root_id]` 记录项目操作，防止一项目开票误改其他项目。记录读取时合入单元时间线。需求编号 IR 在主表展示；IV、RI 仅在对应需求窗口和发票状态流程记录显示。


历史需求编号补齐：`tools/backfill_invoice_request_numbers.py` 默认只读检查，显式 `--apply` 才执行。覆盖 `finance_invoice_request.snapshot`、`interpretation_customer_finance.payload._oral_invoice_requests.*.snapshot` 及已有作废红冲需求，按原发送时间转换 UTC+8 后分日、按时间/ID排序分配；既有编号不重排，沿用并推进同日计数器，避免与当前预留编号冲突。仅补空编号，保留提交幂等原文、发送日期、接收人、回执、状态和附件；JSON宿主版本递增，工作流本身的需求版本不改。全事务执行，可重复检查与回滚，不在启动或读取接口中写入历史数据。执行前核对主机、目录、解释器、Git、数据库与自动迁移关闭状态，编号映射回执保存在忽略的本机日志目录，不入库。

### 非中英项目研究（2026-12-12）

- 新表 `translation_project_research`：`project_id UUID` 主键，对应笔译母订单；`rating INTEGER NOT NULL` 为1—10分（数据库约束）；`analysis TEXT NOT NULL` 为情况分析；`revision INTEGER NOT NULL` 为乐观并发版本；`updated_by UUID NOT NULL` 为最后修改人；`updated_at TIMESTAMPTZ NOT NULL` 为UTC+8操作时刻。情况分析与原项目业务字段分别保存，不修改原项目表结构。
- `GET/PUT /projects/translation/{project_id}/research` 复用项目读写权限；保存必传当前版本，版本冲突返回409，禁止旧编辑内容覆盖他人修改。正文上限50000字，评分只接受1—10整数。
- 子订单入口：`GET/PUT /projects/translation/sub-orders/{order_id}/research`。沿用同表的 `project_id` UUID 主键作为订单实体ID（兼容字段名），母订单与每个子订单分别保存，不复制或覆盖上级分析；无结构变更。子订单读写均核验其存在且母订单未迁出笔译，写入锁定当前子订单并校验版本。列表展开区有独立序号与情况分析列，子订单管理页读写同一份记录。
- 列表、总数和导出通过 `field_filters.non_zh_en_research={op:"eq",value:true}` 采用同一服务端条件：母订单或其子订单任一有效方向为非中英互译即纳入；中英各地区变体、双向互译均排除，空方向及历史校对标记不纳入。混合方向项目保留全部原始方向供研究，不截断分页后再过滤。
- `tools/apply_translation_research_migration.py` 仅创建本新表和评分约束，可重复执行；不修改旧表、历史数据或启用启动自动迁移。

### 客户业务来源（2026-12-11）

- 新表 `client_acquisition_source`：`client_id UUID` 主键、外键到 `client.id` 级联删除；`manual_source VARCHAR(500)` 非空；`updated_by UUID` 保存人工录入账号；`updated_at TIMESTAMPTZ` 保存 UTC+8 操作时刻。只存新咨询未提供来源时的人工补充，不修改或回填既有客户表、咨询表。
- `ClientCreate`、`ClientUpdate` 接受 `client_source`（最多500字），与客户创建/更新在同一事务保存；详情响应返回 `client_source`、`client_source_origin`（consultation/manual）、`client_source_consultation_code`。优先读取首次登记操作记录关联且属于本客户的新咨询非空来源，其次读取本客户按咨询时间、创建时间、ID排序的最早非空咨询来源；无咨询来源时回退人工值。咨询来源始终实时读取，修改咨询无需批量回填客户。
- 客户已有咨询来源时，后端不允许人工值覆盖不同的咨询来源；页面显示灰底自动字段，并防止旧草稿将来源切回人工状态。没有咨询来源时显示白底输入框，保存到新表。此字段表示客户如何获知或联系公司，与登记模块、首次操作人来源分别保留。
- 原客户来源统计选项卡从客户编辑窗口移除；仅保留基本信息最下方的单一业务来源。子客户管理为基本信息右侧的独立选项卡。母客户/子客户地域区域默认折叠、重新开窗复位，折叠不改变地址数据，字段搜索沿用公共导航自动展开。
- 初始化入口 `tools/apply_client_acquisition_source_migration.py` 只创建上述新表并可重复执行，核对主机、目录、虚拟环境、Git提交和目标数据库；常驻服务自动迁移保持关闭。


### 工作报告工作时间请假（2026-12-12）

- 新表 `daily_report_time_leave`：`id UUID` 主键，使用报告ID及编辑行key稳定派生；`report_id UUID` 外键到 `daily_report.id`（级联删除）并建立索引；`entry_key UUID` 保存同一报告内的时段标识；`leave_id UUID` 唯一、外键到 `employee_leave.id`；`start_at/end_at TIMESTAMPTZ` 为所选报告日 UTC+8 实际时段；`reason VARCHAR(500)` 必填；`minutes FLOAT` 保存按有效班次扣除休息后的请假分钟。
- 请求/响应新增 `work_time_leave`（enabled、entries；每段key、HH:mm起止时间、理由，响应增加有效分钟）。草稿仅进入原编辑草稿，不创建考勤请假；正式确认/修订与报告在同一事务同步 `employee_leave`、`attendance_leave` 及关联表，沿用既有月度请假、年假及补班核算来源，每段只计一次。
- 最多20个时段，结束晚于开始，时段之间、与已登记请假/调休不重叠，不含有效工作时段时拒绝。修订替换同一来源，移除时删除本报告拥有的请假记录；已由行政处理的来源不得通过报告修订绕过。1.2—1.5小时为界面说明，不是硬性最小时长。
- 正式确认报告的 dinner 必填；历史未记录仍保留未记录，不修改历史。工作报告界面、统计与导出统一使用“休息时间”；数据库字段/API的idle_minutes等技术键保持兼容。
- `tools/apply_work_report_time_leave_migration.py` 为可重复执行的新表初始化入口，只创建上述新表、索引及约束；启动自动结构迁移继续关闭。

### 客户列表开始合作时间的显示口径（2026-12-12）

- 字段名和接口键 `cooperation_start_date` 保留。`_auto_cooperation_start_date` 改为跨四类项目最早的有效客户来稿／需求时间：笔译 `customer_reception_time`，口译、标注、招聘 `customer_consultation_time`。母客户包含直属及其子客户项目，子客户仅取自身。标注子订单及已迁移为标注的笔译源记录不重复纳入。
- 时间读取不以确认状态为前提；客户合作状态仍沿用原确认逻辑，两者独立。无有效项目时间返回空，不使用客户登记时间、订单号日期、项目创建时间或历史人工默认值代替。列表、详情、子客户及日期筛选共用相同计算表达式，业务时区 UTC+8。
- 编辑窗口显示为自动只读字段，不回写其派生值；无首次时间不阻断新增子客户保存。该改动仅修改查询及显示逻辑，不进行既有数据迁移或维护性回填。

### 母客户汇入负责人排除设置（2026-12-12）

- 新表 `client_primary_manager_rollup_override`：`client_id UUID` 主键及级联外键到 `client.id`；`excluded_keys JSON` 非空数组，保存母客户不再汇入的负责人key；`updated_by UUID`、`updated_at TIMESTAMPTZ` 保存操作账号与UTC+8时间。只创建新表，既有人工名单及历史记录不维护性回填。
- 母客户「调整主负责人」预选全部有效人员，包括子客户汇入者；提交 `expected_primary_keys` 校验用户打开时有效名单是否已变化，沿用母客户revision行锁。保存人工名单时，将子客户主负责人中未选中的key写入排除设置；手工重新选回时移除排除key。排除仅阻止母客户汇入，不更改子客户直属名单或项目登记经理；相同人从其他子客户再次汇入仍被该母客户排除。
- 此前排除保留，新增的其他子客户负责人仍按默认规则汇入。母客户恢复自动统计时清除排除设置并恢复默认统计、子客户自动汇入；在原主负责人变更历史中保留调整前后名单、原因、账号与时间。子客户本身的交接仍需在子客户办理。
- 初始化脚本 `tools/apply_client_primary_manager_rollup_migration.py` 只幂等创建新表，校验主机/路径/虚拟环境/Git/数据库目标，服务自动迁移保持关闭。

### 笔译文件按页拆单（2026-12-13）

`translation_page_split` 每个正在拆页的原文件一行。由 `tools/apply_translation_page_split_migration.py` 单独创建，既有订单表结构不变。

| 列 | 类型 | 含义 |
| --- | --- | --- |
| source_id | UUID 主键 | 原文件所属母订单或子订单的 ID |
| project_id | UUID 外键、索引 | 所属笔译母订单，随母订单删除 |
| revision | UUID | 拆页版本，配合原单字段校验并发提交 |
| file_name | VARCHAR(255) | 原始完整文件名，全部拆页后仍可定位 |
| page_counts | JSON | 以 1 起算的页码、字数、不计空格字符数、中朝统计和外文字数，不保存正文 |
| batches | JSON | 依次记录生成批次、操作者、带 +08:00 的时间、子单 ID 和页码、拆前后计量、原名称、计价恢复记录及变更校验值 |

同一页在有效批次中只能分配一次。撤销按批次倒序执行，最后一批撤销后移除对应拆页记录。业务订单仍使用原工作量表、单价表及流程表。原文件剩余部分与拆页子单分别计价，向上汇总时各计一次。


### 开发须知（2026-12-14）

- `technical_notice_section`：开发须知独立栏目表，`module` 固定 `technical`；`id`、`section_key`、`title`、`parent_id`、`sort_order`、`has_content`、`is_active`、`content_json`、`search_text`、`updated_by`、`updated_at`、`structure_updated_at`。三级栏目、富文本、内容与结构版本控制沿用其他须知；展示时间统一 UTC+8。
- `technical_notice_attachment`：`id`、`section_id`、`original_name`、`storage_name`、`content_type`、`file_size`、`uploaded_by`、`uploaded_at`，附件上限20MB，存储目录按 `technical` 隔离。
- API：`/project-notices/technical`；所有读取、搜索、正文编辑、栏目操作和附件接口均要求当前账号具备技术开发部门权限。与开拓须知 `development_notice_*` 及其他项目须知数据隔离。
- 初始化：`tools/apply_technical_notices_migration.py`，可重复执行，只创建上述新表及必要约束；服务启动保持自动迁移关闭。

### 销售/营销须知

- `sales_notice_section` 保存三级栏目与富文本。字段为 `id`、`module`（固定为 sales）、`section_key`、`title`、`parent_id`、`sort_order`、`has_content`、`is_active`、`content_json`、`search_text`、`updated_by`、`updated_at`、`structure_updated_at`。
- `sales_notice_attachment` 按栏目保存附件。字段为 `id`、`section_id`、`original_name`、`storage_name`、`content_type`、`file_size`、`uploaded_by`、`uploaded_at`。单个附件上限 20 MB，目录按 sales 隔离。
- 通过 `tools/apply_sales_notices_migration.py` 显式建表。接口 `/project-notices/sales` 沿用项目读写权限及 UTC+8 时间规范。

### 招投标资料

- `bid_material_section` 字段与 `sales_notice_section` 相同，`module` 固定为 bids。顶层为类别，子层为招投标项目，分别用 `content_json` 保存说明。
- `bid_material_attachment` 字段与 `sales_notice_attachment` 相同，`section_id` 关联类别或项目，每项最多 50 个文件，单个 20 MB。接口 `/project-notices/bids` 沿用项目权限，建表脚本为 `tools/apply_sales_notices_migration.py`。

### 招投标所需资质

- `bid_qualification` 的 `id` 为 UUID 主键，`name` 是资质名称，`scenario` 为翻译、翻译技术、通用技术、AI技术或其他，选择其他时须填写 `custom_scenario`。
- `arranger_id`（安排人）、`implementer_id`（实施人）、`creator_id`（填写人）关联 app_user.id。前两项可空。首次保存时自动记录填写人和香港日期 `filled_on`，编辑不改变。
- `planned_on` 和 `completed_on` 为可空的预定、实际完成日期，三个日期均按 DATE 传输 YYYY-MM-DD。`version` 为编辑并发版本，从 1 递增。
- 接口 `/bid-qualifications` 沿用项目读写权限。建表脚本 `tools/apply_bid_qualification_migration.py`。


### 所需资质详情与多选实施人（2026-12-15）

- `bid_qualification_detail`：`qualification_id` 为主键并关联原资质，`details` 为详情正文（最多100000字）；详情保存与主记录共用 `bid_qualification.version` 乐观锁。
- `bid_qualification_implementer`：`qualification_id`、`user_id` 联合主键，分别关联资质与公司账号；`sort_order` 保存选择顺序。原 `implementer_id` 继续保存首位人员，历史单人记录无需回填即可展示。
- 列表返回 `details`、`implementer_ids`、`implementers`，实施人显示全体所选姓名；关键词搜索覆盖所有已选实施人。新增或编辑使用 `implementer_ids` 数组，去重并校验新增人员在职状态；旧客户端回传未改变的首位实施人时保留其他成员。
- `PUT /bid-qualifications/{id}/details` 接收 `details`、`version`，独立保存详情并递增原记录版本；沿用资质模块读写权限。
- 初始化脚本 `tools/apply_bid_qualification_details_migration.py` 仅创建上述新表及必要约束，不修改原资质表结构或历史记录。业务填写日期继续使用 UTC+8。


### 2026-12-16 联系人所在微信与客户须知

- `client_contact_person_company_wechat`：每位联系人一条所在微信记录；`person_id UUID` 主键，外键关联 `client_contact_person.id`，级联删除；`company_wechat VARCHAR(200) NOT NULL`，记录「所在微信（即公司手机）」。母客户、子客户共用，联系人停用保留记录。接口 `contact_people[].company_wechat` 可选；未传保留，空字符串清空；联系方式受限账号不可读取、不可覆盖。创建入口：`tools/apply_client_contact_company_wechat_migration.py`。
- `customer_notice_section`：客户须知独立栏目。字段沿用须知公共结构：`id UUID` 主键、`module VARCHAR(20)` 固定 `customer`，`section_key VARCHAR(80)` 唯一，`title VARCHAR(100)`，`parent_id UUID` 同模块自关联，`sort_order INTEGER`，`has_content/is_active BOOLEAN`，`content_json JSONB`，`search_text TEXT`，`updated_by UUID` 用户关联，`updated_at/structure_updated_at TIMESTAMPTZ`。同模块父子外键、模块及ID组合唯一约束、父级排序索引。所有业务时间由现有须知服务按UTC+8生成和展示。
- `customer_notice_attachment`：附件 `id UUID` 主键、`section_id UUID` 栏目外键及索引、`original_name VARCHAR(255)`、`storage_name VARCHAR(80)` 唯一、`content_type VARCHAR(255)`、`file_size INTEGER`（1～20MiB）、`uploaded_by UUID`、`uploaded_at TIMESTAMPTZ`。沿用须知附件目录隔离、权限及清理。创建入口：`tools/apply_customer_notices_migration.py`，重复执行仅检查并创建新表，不修改既有表。
- `/project-notices/customer/*`：复用须知的栏目树、正文、全文检索、结构整理及附件接口；读取使用客户管理查看/编辑权限，写入使用 `clients:write`；与项目须知的数据表及权限相互独立。启动自动结构迁移保持关闭。

### finance_payment_screenshot（四类项目共用的付款截图）
id UUID 主键，account 收款账户代码，draft_key 在编时等于账户代码且唯一，确认后为空。content 长期业务截图引用与备注，results 按截图 UUID 保存 PaddleOCR 文本，revision 防止覆盖其他人的编辑。created_by、created_at 为创建人 UUID 和创建时间，confirmed_by、confirmed_name、confirmed_at 为确认人 UUID、姓名快照和确认时间。时间为带时区时间，接口按 UTC+8。按 account、confirmed_at 索引查询历史。

内部财务群子会话使用 `finance_payment_screenshot.results._incoming_threads`，按凭证、图片及流水标识保存交易快照、群消息关联、参与人和子会话回复。群成员权限按讨论服务校验，财务凭证接口不返回讨论内容。群内 @ 沿用讨论提及，铃铛通知 `incoming_thread` 按群首条消息的客户端 UUID 定位。子会话回复中的 `notice_ids` 按接收人 ID 保存各自的通知 ID，接口只返回当前用户的 `notice_id`，供点击通知时定位具体回复。未保存此映射的历史通知仍定位到原子会话。流水 `delivery.thread_ref`、`thread_owners` 关联讨论及参与的客户主负责人，`delivery.final` 记录最终负责人、实际填写人、说明与 +08:00 时间。确认负责不生成收款。

进账核对通知沿用 `results._incoming[].delivery` 保存分派记录。`client` 为唯一命中的客户或子客户 ID，`fingerprint` 关联原流水，`managers` 按客户经理账号 ID 保存姓名，`sent_at` 为首次发送时间，`notes` 记录行政与财务部说明，`events` 记录查看、回执、进入匹配、结果及实际操作人和对应客户经理。业务时间使用带 +08:00 的 ISO 字符串。只向当前仍有归属的接收人、赵震锋和 Ethan 开放待核明细。行政与财务部在原核对列表查看处理进度。

“客户无项目”和“未匹配结算单元”按截图和主负责人合并通知，分派时的类别记录在 `delivery.status`。核实为新系统以前的项目后，`results._incoming[].legacy_project` 保存必填说明，`reviewer_id`、`reviewer`、`reviewed_at` 记录实际核实人及时间，不生成付款关联。

`app_notification.notification_type=incoming_review` 进入会话铃铛。`related_entity_id` 为截图 UUID，通知主键按截图、客户经理和接收人生成，赵震锋接收每位经理的副本。同图补充说明更新原通知、重新提醒，查看与回执分别记录，不代替人工匹配。

### 2026-12-17 财务须知

- 笔译、口译、标注、招聘在财务管理中共用一套栏目。接口 `/project-notices/finance/*` 要求 `projects:read`，维护栏目、正文和附件还需 `projects:write`。
- `finance_notice_section` 的 `id UUID` 为主键，`module VARCHAR(20)` 固定为 `finance`，`section_key VARCHAR(80)` 唯一。`title VARCHAR(100)` 为栏目名称，`parent_id UUID` 通过同模块自关联外键限制父级，`sort_order INTEGER` 为同级顺序。按模块、父级和顺序建立索引。`has_content BOOLEAN`、`is_active BOOLEAN` 表示是否有正文、是否启用。`content_json JSONB` 保存正文，`search_text TEXT` 用于检索。`updated_by UUID` 关联用户，`updated_at TIMESTAMPTZ` 和 `structure_updated_at TIMESTAMPTZ` 分别记录正文与结构变更时间。
- `finance_notice_attachment` 的 `id UUID` 为主键，`section_id UUID` 为带索引的栏目外键。`original_name VARCHAR(255)`、`storage_name VARCHAR(80)`、`content_type VARCHAR(255)`、`file_size INTEGER` 分别记录原文件名、唯一存储名、文件类型及字节数。单件须大于零且不超过 20 MiB。`uploaded_by UUID` 关联用户，`uploaded_at TIMESTAMPTZ` 记录上传时间。附件存入须知目录下的独立 `finance` 子目录。
- `tools/apply_finance_notices_migration.py` 只检查和创建以上两张表，支持重复执行。接口按 UTC+8 返回时间，启动时不执行迁移。

### recruitment_dispatch_payment（全职外派子订单付款请求）

id 为 UUID 主键。project_id、candidate_id 关联招聘子订单及独立人选，candidate_id 与 month（YYYY-MM）唯一。order_no、project_name、candidate_name、currency、amount 为申请时快照，due 是付款期限。requester_id、requester、requested_at 记录申请账号、姓名及时间。paid_by、payer、paid_at 记录付款登记账号、姓名和时间，paid_at 为空表示未付。proof 为付款截图引用，revision 用于并发控制，history 保留修改前快照。时间使用带时区时间戳，业务显示为 UTC+8。
客户薪资在 project_customer_finance_history.after._ledger.rates[].dispatch_salary，人选月薪公式在 recruitment_candidate_salary.history[].after.dispatch_salary，包含 mode、rate、quantity、overtime，月薪含加班费写入 monthly_salary。

### client_account_manager（客户档案已核实的历史客户经理）

保存经核实的客户或子客户与员工账号关联。客户列表按员工账号合并新咨询、项目和本表的经理信息。登记本表不会改写咨询经理、项目登记经理或人工指定的主负责人。系统不根据联系人姓名或旧字段实时推测员工身份。

主负责人沿用人工指定、项目统计和子客户汇入规则。仍为空时，取最早一条关联了启用且未删除员工账号的新咨询的 customer_service_id，按咨询时间（空时取创建时间）、创建时间和咨询 ID 排序。仍为空才取本表中有效的员工账号。子客户只用自身关联的咨询和已核实经理，在母客户计算前完成汇入。以上自动归属不生成项目登记记录和人工调整记录。

| 字段 | 类型及约束 | 含义 |
| --- | --- | --- |
| id | UUID 主键 | 关联记录编号 |
| client_id | UUID，可空，外键 client.id | 母客户编号 |
| sub_client_id | UUID，可空，外键 sub_client.id | 子客户编号 |
| manager_id | UUID，必填，外键 app_user.id | 已核实的客户经理账号，建有独立索引 |
| source | VARCHAR(20)，必填 | legacy_name 表示档案旧姓名，contact 表示原联系人记录 |
| source_name | VARCHAR(255)，非空白 | 核实时的原始姓名 |
| source_contact_id | UUID，可空 | 原联系人编号，保留核对依据，不设外键 |
| reason | VARCHAR(500)，非空白 | 确认关联的依据 |
| created_at | TIMESTAMPTZ，必填 | 关联创建时间，由业务时钟生成，按 UTC+8 展示 |

client_id 与 sub_client_id 必须且只能填写一项。每个档案与同一员工只关联一次，由 (client_id, manager_id) 和 (sub_client_id, manager_id) 两个唯一约束保证。删除档案时级联清理该档案的关联。单独执行 tools/apply_client_account_manager_migration.py 可重复创建此表及其约束和索引，脚本不导入业务数据。


### interpretation_project_lifecycle.assignment_data：译员安排备注

每位译员 JSON 增加 `assignment_note`（可空文本，最多 10000 字），用于译员安排中的独立“备注”。与既有 `interpretation_project_interpreter.evaluation_note`（客户评价/备注）分开保存；随项目事务提交，旧客户端未传时保留，显式传空时清除。不新增或修改物理列。


### finance_payment_proof_read 客户支付水单识别

每张业务截图保留最近一次成功识别的结果。image_id（UUID 主键，外键 editor_screenshot.id，随截图删除），blob_sha256（64 位文件摘要），document（JSON，Qwen 原文和逐笔复核路径），read_at（最近一次提取结束时间，UTC+8），read_by（最近一次提取人 UUID，外键 app_user.id）。字段均不可空。document._extraction 记录最近一次提取结束时间 at、服务端识别耗时 duration_ms、错误 error，重试失败时用 previous_at 标记保留结果的时间。首次失败仅保存元信息，不作为水单参与匹配。仅后端写入，付款关联以已保存的截图引用为准。

## development_project_member（开发/AI项目多人分工）

由 tools/apply_development_project_migration.py 创建。每个角色首位人员保留在 development_project 原外键中，其余人员按选择顺序记录。联合主键为 project_id、role、user_id。同一人员可兼任两个角色。

|字段|类型与约束|含义|
|---|---|---|
|project_id|UUID 外键 development_project，级联删除|所属项目|
|role|varchar(20)，限 project_manager、assignee|项目经理或任务承担人|
|user_id|UUID 外键 app_user，有索引|所选人员|
|position|integer 非空，至少 2|该角色内的顺序|

## development_project（开发/AI项目）

由 tools/apply_development_project_migration.py 单独初始化。业务标识 development，项目权限沿用 projects:read、projects:write。

|字段|类型与约束|含义|
|---|---|---|
|id、order_no|UUID 主键、varchar(30) 非空唯一|订单按香港建项日生成 DP-YYMMDD-NNN，序号为列表分页行号|
|client_id、sub_client_id、consultation_id|UUID 外键，后两项可空|客户、子客户及关联咨询|
|client_manager_id、project_manager_id、assignee_id、created_by|UUID 非空外键 app_user|客户经理、首位项目经理、首位任务承担人、创建人|
|project_name、project_subtype、project_status|varchar(255)、varchar(50)、varchar(30)，非空|项目名称、八选一子类型、项目状态|
|customer_consultation_time、delivery_time|timestamptz 非空|需求时间与交付时间|
|progress|JSON 非空，初始空数组|按时间追加 task、percentage、content、reason、actor_id、actor、assignee_id、at。同名任务回退需说明原因|
|remarks、revision|text 可空、integer 非空|需求说明、编辑与删除时检查的版本号，初始 1|
|created_at、updated_at|timestamptz 非空|创建及更新时间，接口及进度时间按 UTC+8 输出|

客户经理变化沿用 project_client_manager_change。财务沿用 project_customer_finance_history 的 development 模块和项目 UUID，账簿按合同独立计费，不同步招聘或标注参考价。对账、开票与收款共用现有财务记录。

## development_contract（开发/AI合同）

同一迁移脚本创建，沿用客户合同附件校验、路径校验和版本检查。id 为 UUID 主键，module 为 varchar(20) 且固定为 development。client_id 与 development_id 分别为客户和开发项目 UUID 外键，均唯一且恰有一项非空，随所属记录级联删除。path 为可空文本，files 为非空 JSON 附件引用列表，revision 为从 1 开始的非空整数，updated_at 为非空 timestamptz，接口以 UTC+8 展示。
