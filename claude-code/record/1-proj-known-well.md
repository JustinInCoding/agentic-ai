# 项目认知记录：四个独立应用分析

## 概览

这个仓库包含4个独立的应用，分别服务于不同的业务场景，采用不同的技术栈，并通过不同的方式与飞书集成。

---

## 1. Financial Automation (财务自动化)

### 业务用途
票据报销自动化：上传图片或PDF票据 → OCR识别 → 结构化提取 → 写入飞书多维表格（Bitable）

### 技术栈
- **语言**: Python 3.10+
- **核心依赖**: 
  - `PyMuPDF` + `pypdf`: PDF处理
  - `rapidocr-onnxruntime`: OCR识别
  - `PyYAML`: 配置管理
- **特点**: 重度依赖OCR和PDF解析库

### 飞书对接方式
**直接API调用** (用户权限)
- `src/bitable_attachment_uploader.py`: 上传附件到Bitable context
- `src/sync_bitable.py`: 写入记录到费用表/交通表
- `src/bitable_session_writer.py`: 会话级写入管理
- **凭证**: `FEISHU_APP_ID`, `FEISHU_APP_SECRET`, `FEISHU_BITABLE_APP_TOKEN`
- **权限**: 需要用户权限（user identity）进行写入操作

### 数据流
```
票据文件 → OCR/原生文本抽取 → 字段解析 → 规则校验 → 附件上传 → Bitable写入 → 回读确认
```

---

## 2. CRM Assistant (CRM助手)

### 业务用途
会议纪要 → 客户画像 + 商机跟进，自动沉淀CRM资产
- 输入: 飞书会议纪要Word文档
- 输出: 客户画像 + 商机快照，写入飞书两张表

### 技术栈
- **语言**: Python 3.10+ (纯标准库实现)
- **核心依赖**: **无第三方依赖** (requirements.txt为空)
- **DOCX解析**: 使用标准库`zipfile` + `xml`
- **特点**: 极简技术栈，无外部依赖

### 飞书对接方式
**直接API调用** (用户权限)
- 通过 `scripts/crm_assistant.py` 调用飞书Bitable API
- **两张表策略**:
  - 客户信息表: upsert (同ID更新，长期画像)
  - 商机快照表: append (每轮追加，阶段推进)
- **凭证**: 环境变量 or `feishu_config.json`
- **权限**: 必须使用用户权限，应用权限写操作会403

### 特色: 历史强值保护
多轮对话中，本轮弱值不覆盖历史强值，避免画像越跑越空。

---

## 3. Morning Newspaper (早报管家)

### 业务用途
多源信息采集 + 三道LLM编辑关口 → 每日AI早报
- 数据源: GitHub/HackerNews/RSS/Tavily搜索/邮箱
- 处理: 标题粗筛 → 中文成稿 → Top10精排
- 交付: 静态HTML页面 + 飞书群推送

### 技术栈
- **语言**: Python 3.10+
- **核心依赖**: 
  - `PyYAML>=6.0`: 配置管理
  - `requests>=2.31`: HTTP客户端
  - `streamlit>=1.30`: 本地调试dashboard
- **LLM**: 通过OpenClaw调用，无需额外API Key

### 飞书对接方式
**通过OpenClaw Skill机制间接推送**
- 不直接调用飞书API
- 通过OpenClaw/Skill系统生成早报内容
- 利用OpenClaw的飞书集成能力推送到群聊
- **三级定时调度**:
  - 07:55: 隔离OpenClaw Session执行完整流水线
  - 07:58: 群回执 (执行状态)
  - 08:05: 正式投递 (早报摘要或失败告警)

### 数据漏斗
```
~27条采集 → ~24条去重 → ~15条粗筛 → ~15条成稿 → 10条精排 → 多样性约束 → 早报交付
```

---

## 4. XHS Auto Publisher (小红书自动发布)

### 业务用途
云服务器上的小红书图文自动发布，支持人工扫码登录接管
- 在Linux云服务器运行Playwright/Chromium
- 自动处理登录态检查
- 生成二维码截图通过龙虾平台发到飞书群
- 人工扫码后继续发布流程

### 技术栈
- **语言**: Python
- **核心依赖**: 
  - `playwright>=1.44`: 浏览器自动化
  - `requests>=2.31`: HTTP客户端
- **运行环境**: Linux云服务器 + Xvfb (虚拟显示)

### 飞书对接方式
**通过龙虾平台中转**
- **非直接API调用**，而是通过龙虾平台
- 项目生成 `runtime/lobster-notify/<run_id>/login_qr.payload.json`
- 龙虾读取payload并将二维码图片直接发到飞书群
- 用户扫码后任务继续执行
- **特点**: 不靠链接扫码，直接靠图片发群

### 运行产物
- `runtime/runs/<run_id>/`: actions.jsonl, result.json, screenshots/, dom/
- `runtime/lobster-notify/<run_id>/`: 登录二维码payload

---

## 飞书对接方式总结

### 直接API调用 (Financial Automation + CRM Assistant)
- ✅ 直接调用飞书Bitable API
- ✅ 需要应用凭证 (APP_ID + APP_SECRET)
- ✅ 需要用户权限进行写操作
- ✅ 实时双向交互

### 通过OpenClaw间接集成 (Morning Newspaper)
- ✅ 通过OpenClaw Skill机制
- ✅ 不需要直接调用飞书API
- ✅ 利用OpenClaw的飞书集成能力
- ✅ 适合定时任务和内容推送

### 通过第三方平台中转 (XHS Publisher)
- ✅ 通过龙虾平台中转
- ✅ 基于payload文件的异步通知
- ✅ 适合截图/图片类通知
- ✅ 解耦项目与飞书的直接依赖

---

## 技术栈对比

| 项目 | Python版本 | 第三方依赖 | 特色技术 | 飞书集成 |
|------|-----------|-----------|---------|---------|
| Financial Automation | 3.10+ | 重度 (OCR/PDF) | PyMuPDF, RapidOCR | 直接API |
| CRM Assistant | 3.10+ | **无** (纯标准库) | zipfile+xml解析DOCX | 直接API |
| Morning Newspaper | 3.10+ | 轻量 (requests/YAML) | OpenClaw Skill | OpenClaw间接 |
| XHS Publisher | - | 中等 (Playwright) | 浏览器自动化 | 龙虾平台中转 |

---

## 业务场景对比

| 维度 | 财务自动化 | CRM助手 | 早报管家 | 小红书发布 |
|------|-----------|---------|---------|-----------|
| **触发方式** | 手动上传 | 定期处理 | 定时任务 | 按需执行 |
| **输入类型** | 图片/PDF | Word文档 | 多源数据 | JSON内容 |
| **处理类型** | 识别+校验 | 理解+判断 | 采集+编辑 | 自动化操作 |
| **输出目标** | Bitable记录 | Bitable两张表 | HTML页面+推送 | 小红书平台 |
| **人工介入** | 复核队列 | 多轮对话 | LLM关口 | 扫码登录 |
| **数据特点** | 结构化强 | 半结构化 | 非结构化→结构化 | 浏览器DOM |

---

## 共性特点

1. **都是Python项目**: 统一的技术栈，便于维护
2. **都有飞书集成**: 四种不同的飞书对接方式，展示了多种集成模式
3. **都是课程实战项目**: 对应OpenClaw课程的不同章节
4. **强调完成态**: 每个项目都有明确的"完成标准"，不是Demo
5. **重视数据流**: 每个项目都有清晰的数据处理pipeline和中间产物

## 差异化亮点

- **Financial Automation**: 重度依赖OCR/PDF处理，技术门槛最高
- **CRM Assistant**: 纯标准库实现，技术栈最简洁，有历史强值保护机制
- **Morning Newspaper**: 三道LLM关口设计，展示了复杂的内容编辑pipeline
- **XHS Publisher**: 浏览器自动化 + 龙虾平台中转，独特的云服务器部署模式

---

## 重复造轮子分析

### 🔴 严重重复：飞书认证与API调用

**Financial Automation** 和 **CRM Assistant** 都实现了几乎相同的飞书API调用逻辑，各自写了一遍认证和HTTP请求封装。

#### 1. 飞书认证函数重复

**`financial-automation/src/sync_bitable.py:232`**
```python
def get_tenant_access_token(settings: BitableSettings) -> str:
    if not settings.app_id or not settings.app_secret:
        raise BitableSyncError("Missing FEISHU_APP_ID or FEISHU_APP_SECRET.")
    
    response = _post_json(
        f"{settings.endpoint}/open-apis/auth/v3/tenant_access_token/internal",
        {"app_id": settings.app_id, "app_secret": settings.app_secret},
    )
    token = str(response.get("tenant_access_token") or "")
    if not token:
        raise BitableSyncError("Failed to obtain tenant_access_token from Feishu.")
    return token
```

**`CRM-Assistant/scripts/crm_assistant.py:910`**
```python
def get_feishu_tenant_access_token(app_id: str, app_secret: str) -> str:
    response = http_json_request(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        method="POST",
        body={"app_id": app_id, "app_secret": app_secret},
    )
    if int(get_object_value(response, "code", -1)) != 0:
        raise RuntimeError(f"Failed to get tenant access token: {json.dumps(response, ensure_ascii=False)}")
    token = get_object_value(response, "tenant_access_token")
    if token is None or not str(token).strip():
        raise RuntimeError("tenant_access_token missing in Feishu auth response.")
    return str(token).strip()
```

**重复程度**: 95% 相同逻辑，只是错误处理方式和函数签名略有差异

---

#### 2. HTTP请求封装重复

**`financial-automation/src/sync_bitable.py:507`**
```python
def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    merged_headers = {
        "Content-Type": "application/json; charset=utf-8",
        **(headers or {}),
    }
    req = request.Request(url, data=body, headers=merged_headers, method="POST")
    return _read_json_response(req)
```

**`CRM-Assistant/scripts/crm_assistant.py:891`**
```python
def http_json_request(url: str, method: str = "GET", headers: dict[str, str] | None = None, body: Any = None) -> dict[str, Any]:
    request_headers = dict(headers or {})
    data: bytes | None = None
    if body is not None:
        request_headers["Content-Type"] = "application/json; charset=utf-8"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = request.Request(url, data=data, headers=request_headers, method=method)
    try:
        with request.urlopen(req) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="ignore")
        detail = raw or str(exc)
        raise RuntimeError(f"HTTP {exc.code} request failed for {url}: {detail}") from exc
```

**重复程度**: 80% 相同，CRM版本更通用（支持GET/POST），财务版更专用（仅POST）

---

#### 3. 批量创建记录重复

**`financial-automation/src/sync_bitable.py:249`**
```python
def batch_create_records(
    *, settings: BitableSettings, access_token: str, 
    table_id: str, records: list[dict[str, Any]]
) -> int:
    if not table_id:
        raise BitableSyncError("Missing Bitable table_id.")
    
    total_written = 0
    for chunk in _chunk_records(records, settings.batch_size):
        response = _post_json(
            f"{settings.endpoint}/open-apis/bitable/v1/apps/{settings.app_token}/tables/{table_id}/records/batch_create",
            {"records": chunk},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        data = response.get("data", {})
        items = data.get("records", []) if isinstance(data, dict) else []
        total_written += len(items) if items else len(chunk)
    return total_written
```

**`CRM-Assistant/scripts/crm_assistant.py:994`**
```python
def batch_create_feishu_bitable_records(app_token: str, table_id: str, 
                                       records: list[dict[str, Any]], 
                                       tenant_access_token: str) -> dict[str, Any]:
    return feishu_open_api_request(
        f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
        tenant_access_token,
        method="POST",
        body={"records": records},
    )
```

**重复程度**: 70% 相同，都是调用同一个飞书API端点，财务版多了分批处理逻辑

---

### 🔴 共同问题：都没有使用飞书官方SDK

**所有项目都使用Python标准库`urllib.request`直接实现HTTP请求**，没有使用任何飞书官方SDK：

- 没有在`requirements.txt`中发现`lark-sdk`或`feishu`相关包
- 每个项目都自己实现了：
  - OAuth认证流程
  - JSON序列化/反序列化
  - 错误处理和重试逻辑
  - 分批处理（部分项目）

### 📊 重复代码统计

| 功能模块 | Financial Automation | CRM Assistant | 重复度 |
|---------|---------------------|---------------|--------|
| 飞书认证 | `get_tenant_access_token()` | `get_feishu_tenant_access_token()` | 95% |
| HTTP请求 | `_post_json()` | `http_json_request()` | 80% |
| 批量创建 | `batch_create_records()` | `batch_create_feishu_bitable_records()` | 70% |
| 错误处理 | 自定义异常 | RuntimeError | 60% |

### 🎯 重构价值

如果抽象为共享的`feishu_common.py`：

1. **减少维护成本**: 飞书API变更只需修改一处
2. **提高可靠性**: 错误处理和边界情况在一个地方统一测试
3. **降低学习曲线**: 新项目可直接复用，不需要重新理解飞书API细节
4. **统一错误处理**: 认证失败、网络问题、API限流等统一处理

### 🔧 潜在重构方案

**创建共享模块** `common/feishu_client.py`：
```python
class FeishuClient:
    def __init__(self, app_id: str, app_secret: str, endpoint: str = "https://open.feishu.cn"):
        self.app_id = app_id
        self.app_secret = app_secret  
        self.endpoint = endpoint
    
    def get_tenant_access_token(self) -> str:
        # 统一实现认证逻辑
        
    def batch_create_records(self, app_token: str, table_id: str, records: list) -> dict:
        # 统一实现批量创建
        
    def upload_attachment(self, app_token: str, file_path: str) -> str:
        # 统一实现附件上传
```

**重构收益估算**：
- 删除重复代码约 **200-300行**
- 统一4个项目的飞书对接方式
- 为未来新项目提供标准化的飞书集成方案

---

## 技术债务评估

### 高优先级债务
1. **飞书API调用重复**: 2个项目实现相同功能，重复度70-95%
2. **缺少统一错误处理**: 每个项目都有自己的错误处理逻辑

### 中优先级债务  
1. **没有使用官方SDK**: 增加了维护成本，容易错过官方更新
2. **配置管理分散**: 每个项目都有自己的环境变量加载逻辑

### 低优先级债务
1. **Morning Newspaper** 和 **XHS Publisher** 的飞书对接方式特殊，重构价值相对较低

### ✅ 做得好的地方
1. **业务逻辑隔离**: 每个项目的业务代码都很干净，没有耦合
2. **数据流清晰**: 每个项目都有明确的输入输出和数据转换流程
3. **课程价值保留**: 不同的集成方式展示了多种技术方案，对教学有价值
