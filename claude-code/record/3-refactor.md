# 飞书对接重构方案

## 现状分析

### financial-automation 项目
**文件位置：**
- `src/sync_bitable.py` (574 行)
- `src/bitable_attachment_uploader.py` (162 行)

**核心功能：**
- 认证：`get_tenant_access_token()` 
- HTTP 请求：`_post_json()`, `_post_multipart()`, `_read_json_response()`
- Bitable 操作：`batch_create_records()`, `upload_attachment()`
- 配置管理：`BitableSettings` 数据类
- 业务记录构建：`build_transport_record()`, `build_expense_record()`

**特点：**
- 只支持 app_identity 模式（自建应用）
- 主要操作是批量创建记录和上传附件
- 错误处理使用自定义 `BitableSyncError`

### CRM-Assistant 项目
**文件位置：**
- `scripts/crm_assistant.py` (飞书相关代码约 200+ 行)

**核心功能：**
- 认证：`get_feishu_tenant_access_token()`
- HTTP 请求：`http_json_request()`, `build_url()`
- Bitable 操作：`list_*`, `batch_create_*`, `batch_update_*`
- 字段处理：`coerce_bitable_field_value()`, `coerce_row_for_bitable()`
- 记录查找：`find_feishu_record_by_*` 系列函数

**特点：**
- 同时支持创建和更新操作
- 有完整的字段元数据处理
- 实现了基于业务逻辑的记录查找和去重
- 错误处理使用 `RuntimeError`

## 共同点与差异

### 共同点
1. **认证逻辑**：都调用 `auth/v3/tenant_access_token/internal` 获取 token
2. **HTTP 客户端**：都用 Python 标准库 `urllib.request`
3. **端点域名**：都用 `https://open.feishu.cn`
4. **分页处理**：都有 page_token/has_more 分页逻辑
5. **配置解析**：都支持环境变量回退

### 差异点
1. **HTTP 封装**：
   - financial-automation：`_post_json()` + `_post_multipart()` 
   - CRM-Assistant：通用的 `http_json_request()`

2. **错误处理**：
   - financial-automation：自定义 `BitableSyncError`
   - CRM-Assistant：通用 `RuntimeError`

3. **功能覆盖**：
   - financial-attachment：支持 multipart 附件上传
   - CRM-Assistant：支持更新操作和字段元数据查询

4. **分页实现**：
   - financial-automation：只在 `list_feishu_bitable_*` 中实现
   - CRM-Assistant：分页逻辑分散在各个 list 函数中

## 重构方案

### 客户端位置
```
common/
└── feishu_client/
    ├── __init__.py
    ├── client.py          # 主 FeishuClient 类
    ├── exceptions.py      # 自定义异常
    ├── config.py          # 配置数据类
    └── utils.py           # 工具函数
```

### 核心 API 设计

#### `feishu_client/client.py`
```python
class FeishuClient:
    """飞书开放平台客户端（纯 stdlib 实现）"""
    
    def __init__(
        self,
        app_id: str,
        app_secret: str,
        endpoint: str = "https://open.feishu.cn",
        timeout: int = 60,
    ):
        """初始化客户端，自动获取 tenant_access_token"""
        
    def refresh_tenant_token(self) -> str:
        """刷新 tenant_access_token"""
        
    def request(
        self,
        path: str,
        method: str = "GET",
        query: dict | None = None,
        body: dict | None = None,
    ) -> dict:
        """通用开放接口请求方法"""
        
    # ==================== Bitable 操作 ====================
    
    def list_tables(self, app_token: str, page_size: int = 100) -> list[dict]:
        """列出多维表格所有表格（自动分页）"""
        
    def list_fields(self, app_token: str, table_id: str, page_size: int = 500) -> list[dict]:
        """列出表格所有字段（自动分页）"""
        
    def list_records(
        self,
        app_token: str,
        table_id: str,
        page_size: int = 500,
        filter_conditions: dict | None = None,
    ) -> list[dict]:
        """列出表格所有记录（自动分页，可选筛选）"""
        
    def batch_create_records(
        self,
        app_token: str,
        table_id: str,
        records: list[dict],
        batch_size: int = 200,
    ) -> dict:
        """批量创建记录（自动分批）"""
        
    def batch_update_records(
        self,
        app_token: str,
        table_id: str,
        records: list[dict],
        batch_size: int = 200,
    ) -> dict:
        """批量更新记录（自动分批）"""
        
    # ==================== 附件操作 ====================
    
    def upload_attachment(
        self,
        file_path: str | Path,
        app_token: str,
        parent_type: str = "bitable_file",
    ) -> dict:
        """上传附件到 Bitable 上下文
        
        Returns:
            {"file_token": str, "name": str, "type": str, "size": int}
        """
        
    def upload_attachment_multipart(
        self,
        file_path: str | Path,
        app_token: str,
        parent_type: str = "bitable_file",
    ) -> dict:
        """multipart 方式上传附件（用于大文件）"""
```

#### `feishu_client/exceptions.py`
```python
class FeishuClientError(RuntimeError):
    """飞书客户端基础异常"""
    
class FeishuAuthError(FeishuClientError):
    """认证失败异常"""
    
class FeishuAPIError(FeishuClientError):
    """API 调用异常（带 code 和 msg）"""
    
class FeishuUploadError(FeishuClientError):
    """附件上传异常"""
```

#### `feishu_client/config.py`
```python
@dataclass
class FeishuClientConfig:
    """飞书客户端配置"""
    app_id: str
    app_secret: str
    endpoint: str = "https://open.feishu.cn"
    timeout: int = 60
    
    @classmethod
    def from_dict(cls, config: dict) -> "FeishuClientConfig":
        """从字典加载配置，支持环境变量回退"""
        
    @classmethod
    def from_env(cls) -> "FeishuClientConfig":
        """从环境变量加载配置"""
```

#### `feishu_client/utils.py`
```python
def extract_app_token(url_or_token: str) -> str:
    """从 URL 或原始 token 提取 app_token"""
    
def infer_parent_type(file_path: str | Path) -> str:
    """根据文件扩展名推断 parent_type"""
    
def build_attachment_field(file_tokens: list[str]) -> list[dict]:
    """构建 Bitable 附件字段值"""
```

### 各项目调用点改动

#### financial-automation 改动

**删除函数：**
- `get_tenant_access_token()` → 用 `FeishuClient()`
- `_post_json()`, `_post_multipart()`, `_read_json_response()` → 用 `FeishuClient.request()`
- `batch_create_records()` → 用 `FeishuClient.batch_create_records()`
- `upload_attachment()` → 用 `FeishuClient.upload_attachment()`

**保留业务逻辑：**
- `sync_skill_result_to_bitable()` - 改用新客户端，保留业务逻辑
- `build_transport_record()`, `build_expense_record()` - 纯业务逻辑，不动
- `BitableSettings` - 可以简化为 `FeishuClientConfig`

**改动示例：**
```python
# 改动前
def sync_skill_result_to_bitable(skill_result, settings):
    access_token = get_tenant_access_token(settings)
    written = batch_create_records(
        settings=settings,
        access_token=access_token,
        table_id=settings.transport_table_id,
        records=transport_records,
    )
    
# 改动后
def sync_skill_result_to_bitable(skill_result, config):
    client = FeishuClient.from_config(config)
    written = client.batch_create_records(
        app_token=config.app_token,
        table_id=config.transport_table_id,
        records=transport_records,
    )
```

#### CRM-Assistant 改动

**删除函数：**
- `get_feishu_tenant_access_token()` → 用 `FeishuClient()`
- `http_json_request()`, `build_url()` → 用 `FeishuClient.request()`
- `feishu_open_api_request()` → 用 `FeishuClient.request()`
- `list_feishu_bitable_tables()` → 用 `FeishuClient.list_tables()`
- `list_feishu_bitable_fields()` → 用 `FeishuClient.list_fields()`
- `list_feishu_bitable_records()` → 用 `FeishuClient.list_records()`
- `batch_create_feishu_bitable_records()` → 用 `FeishuClient.batch_create_records()`
- `batch_update_feishu_bitable_records()` → 用 `FeishuClient.batch_update_records()`

**保留业务逻辑：**
- `coerce_bitable_field_value()`, `coerce_row_for_bitable()` - 字段类型处理，保留
- `find_feishu_record_by_*()` - 业务查找逻辑，保留
- `sync_crm_packet_to_feishu()` - 改用新客户端，保留业务流程
- `inspect_feishu_bitable()` - 改用新客户端，保留功能

**改动示例：**
```python
# 改动前
def sync_crm_packet_to_feishu(crm_packet_path, ...):
    access_token = get_feishu_tenant_access_token(resolved_app_id, resolved_app_secret)
    customer_fields_meta = list_feishu_bitable_fields(app_token, customer_table_id, access_token)
    existing_records = list_feishu_bitable_records(app_token, customer_table_id, access_token)
    
# 改动后
def sync_crm_packet_to_feishu(crm_packet_path, ...):
    config = FeishuClientConfig(app_id=resolved_app_id, app_secret=resolved_app_secret)
    client = FeishuClient.from_config(config)
    customer_fields_meta = client.list_fields(app_token, customer_table_id)
    existing_records = client.list_records(app_token, customer_table_id)
```

### 迁移步骤

1. **创建 common 模块**
   - 创建 `common/feishu_client/` 目录结构
   - 实现 `exceptions.py`
   - 实现 `client.py` 核心功能
   - 实现 `config.py` 和 `utils.py`
   - 添加单元测试（可以 mock HTTP 请求）

2. **迁移 financial-automation**
   - 在 `financial-automation/src/` 中导入 `common.feishu_client`
   - 逐步替换 HTTP 调用
   - 运行测试验证：`python -m unittest tests.test_smoke`

3. **迁移 CRM-Assistant**
   - 在 `CRM-Assistant/scripts/` 中导入 `common.feishu_client`
   - 逐步替换 HTTP 调用
   - 运行测试验证：`python scripts/crm_assistant.py run-sample-tests`

4. **清理工作**
   - 删除两个项目中的重复函数
   - 更新相关文档
   - 确认异常处理统一

## 风险评估

### 高风险
1. **HTTP 错误处理差异**
   - **风险**：两个项目的异常类型和错误消息格式不同，统一后可能影响业务逻辑的异常捕获
   - **缓解**：保持 `FeishuAPIError` 同时包含 code 和 detail 字段，业务代码可以按需检查

2. **分页逻辑差异**
   - **风险**：CRM-Assistant 的分页处理在各函数内部实现，重构后可能影响大数据量场景
   - **缓解**：`FeishuClient.list_*` 方法保证自动分页，返回完整列表，行为保持一致

### 中风险
3. **配置解析差异**
   - **风险**：两个项目的配置结构不同（financial-automation 用 sync.bitable，CRM-Assistant 直接用根级）
   - **缓解**：`FeishuClientConfig.from_dict()` 支持多种配置路径，向后兼容

4. **附件上传逻辑**
   - **风险**：financial-automation 的附件上传逻辑较复杂（MIME 类型推断、parent_type 判断）
   - **缓解**：`FeishuClient.upload_attachment()` 封装相同逻辑，提供相同的默认行为

### 低风险
5. **字段类型处理**
   - **风险**：CRM-Assistant 的 `coerce_bitable_field_value()` 是业务逻辑，不应该下沉到 common
   - **缓解**：此函数保留在 CRM-Assistant 中，不动

6. **测试覆盖**
   - **风险**：common 模块没有测试，可能导致 regress bug
   - **缓解**：优先为 common 模块添加单元测试，确保 HTTP 请求可以 mock

## 兼容性保证

1. **Python 版本**：保持 stdlib 实现，兼容 Python 3.8+
2. **API 行为**：所有 `list_*` 方法自动分页，返回完整列表
3. **错误格式**：异常消息保持原有格式，便于日志追踪
4. **配置结构**：支持原有配置文件格式，无需修改环境变量

## 预期收益

1. **代码复用**：消除 ~400 行重复代码
2. **维护成本**：飞书 API 变更只需修改一处
3. **错误处理**：统一的异常体系，便于调试
4. **扩展性**：未来新增飞书功能（如消息推送）可直接在客户端添加方法
5. **测试性**：common 模块可独立测试，提高代码质量

## 建议实施优先级

1. **Phase 1**（高优先级）：实现核心 `FeishuClient` 和异常处理
2. **Phase 2**（中优先级）：迁移 financial-automation，验证创建/上传功能
3. **Phase 3**（中优先级）：迁移 CRM-Assistant，验证更新/查询功能
4. **Phase 4**（低优先级）：添加完整测试覆盖和文档

## 后续扩展建议

1. **User Identity 模式**：当前只支持 app_identity，可扩展支持 user_access_token
2. **重试机制**：对网络错误和 429 错误添加指数退避重试
3. **缓存层**：对字段元数据等不变数据添加内存缓存
4. **Webhook 处理**：如果需要处理飞书 Webhook，可添加验证和解析功能
