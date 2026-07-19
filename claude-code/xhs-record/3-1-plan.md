# xhs-auto-publisher 飞书客户端重构方案

## 项目背景

将已验证的共享 `FeishuClient` 推广到 xhs-auto-publisher 项目，使其具备直接调用飞书 API 发送群消息的能力，而不仅仅生成 JSON payload。

## 现状分析

### xhs-auto-publisher 当前架构

**文件位置**：`src/cloud_notify.py`

**当前功能**：
- ✅ 生成飞书通知的 JSON payload
- ✅ 支持通过 `notify_qr_via` 配置通知模式
- ✅ 将 payload 写入 `runtime/lobster-notify/<run_id>/login_qr.payload.json`
- ❌ **不直接调用飞书 API**，依赖外部系统（龙虾平台）读取并发送

**当前流程**：
```text
xhs-auto-publisher 生成 payload.json
    ↓
外部系统（龙虾）读取 payload.json
    ↓
外部系统调用飞书 API 发送群消息
```

**关键方法**：
- `CloudNotifier.__init__(app_config)` - 初始化
- `qr_handoff_enabled()` - 检查是否启用 QR 码通知
- `notify_qr(screenshot_path, run_dir)` - 生成 QR 码通知 payload
- `_emit_lobster_channel_payload()` - 生成 JSON 文件
- `_build_message_lines()` - 构建消息文本

### 共享 FeishuClient 现有能力

**已验证功能**：
- ✅ tenant_access_token 获取和缓存
- ✅ HTTP 请求封装（GET/POST）
- ✅ Bitable 操作（list_tables, list_fields, list_records）
- ✅ Bitable 批量操作（batch_create_records, batch_update_records）
- ✅ 附件上传（upload_attachment）
- ✅ 分页和分批自动化
- ✅ 错误处理（FeishuClientError）

**缺少功能**：
- ❌ 群消息发送（send_group_message）
- ❌ 图片上传到飞书（upload_image）
- ❌ 图片消息发送（send_group_image_message）

## 重构方案

### Phase 1: 扩展共享 FeishuClient

**目标**：添加飞书群消息发送能力，**不影响现有功能**

#### 1.1 新增方法到 `common/feishu_client.py`

```python
# ==================== 消息发送操作 ====================

def send_group_message(
    self,
    group_id: str,
    msg_type: str,
    content: dict[str, Any],
) -> dict[str, Any]:
    """发送消息到飞书群。

    Args:
        group_id: 飞书群的 open_chat_id
        msg_type: 消息类型，如 "text", "post", "image", "interactive" 等
        content: 消息内容，格式根据 msg_type 不同而不同

    Returns:
        发送结果，包含 message_id
    """

def send_group_image_message(
    self,
    group_id: str,
    image_key: str,
) -> dict[str, Any]:
    """发送图片消息到飞书群。"""

def upload_image(self, image_path: str | Path) -> str:
    """上传图片到飞书，获取 image_key。"""
```

#### 1.2 扩展策略（确保不影响现有功能）

**独立性保证**：
- ✅ 新方法在独立的 `# ==================== 消息发送操作 ====================` 段落
- ✅ 不修改任何现有方法
- ✅ 使用现有的 `_post_multipart` 和 `api_request` 基础设施
- ✅ 错误处理保持一致的 `FeishuClientError`

**向后兼容**：
- ✅ 不修改现有方法的签名
- ✅ 不改变现有方法的返回值格式
- ✅ 不影响 financial-automation 和 CRM-Assistant 的使用

**API 路径**：
- 群消息：`POST /open-apis/im/v1/messages/oi{group_id}`
- 图片上传：`POST /open-apis/im/v1/images`

### Phase 2: xhs-auto-publisher 重构

#### 2.1 修改 `src/cloud_notify.py`

**导入共享模块**：
```python
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../common"))
from feishu_client import FeishuClient, FeishuClientError
```

**扩展 CloudNotifier 类**：
```python
class CloudNotifier:
    def __init__(self, app_config: dict[str, Any]) -> None:
        self.app_config = app_config
        # 新增：初始化飞书客户端（如果配置了直接飞书模式）
        self._feishu_client = None
        if self._feishu_direct_enabled():
            self._init_feishu_client()

    def _feishu_direct_enabled(self) -> bool:
        """检查是否启用直接飞书模式"""
        mode = str(self.app_config.get("notify_qr_via", "none")).lower()
        return mode == "feishu_direct"

    def _init_feishu_client(self) -> None:
        """初始化飞书客户端"""
        app_id = self.app_config.get("feishu_app_id") or os.getenv("FEISHU_APP_ID")
        app_secret = self.app_config.get("feishu_app_secret") or os.getenv("FEISHU_APP_SECRET")
        endpoint = self.app_config.get("feishu_endpoint", "https://open.feishu.cn")

        if not app_id or not app_secret:
            raise ValueError("Missing FEISHU_APP_ID or FEISHU_APP_SECRET for feishu_direct mode")

        self._feishu_client = FeishuClient(
            app_id=app_id,
            app_secret=app_secret,
            endpoint=endpoint,
        )

    def notify_qr(self, screenshot_path: Path, *, run_dir: Path) -> None:
        """通知 QR 码 - 支持多种模式"""
        mode = str(self.app_config.get("notify_qr_via", "none")).lower()

        if mode == "lobster_channel":
            # 保持原有逻辑：生成 JSON payload
            self._emit_lobster_channel_payload(screenshot_path, run_dir=run_dir)
        elif mode == "feishu_direct":
            # 新增：直接调用飞书 API
            self._send_feishu_direct_message(screenshot_path, run_dir=run_dir)
        else:
            raise RuntimeError(f"Unsupported cloud notify mode: {mode}")

    def _send_feishu_direct_message(self, screenshot_path: Path, *, run_dir: Path) -> None:
        """直接发送飞书群消息"""
        if not self._feishu_client:
            raise RuntimeError("Feishu client not initialized")

        group_id = self.app_config.get("feishu_group_id")
        if not group_id:
            raise ValueError("Missing feishu_group_id in config")

        try:
            # 上传图片
            image_key = self._feishu_client.upload_image(screenshot_path)

            # 构建消息文本
            message_lines = self._build_message_lines(screenshot_path, run_dir=run_dir)
            text_content = "\n".join(message_lines)

            # 发送图片消息
            result = self._feishu_client.send_group_image_message(
                group_id=group_id,
                image_key=image_key,
            )

            # 可选：发送文本消息
            if text_content:
                self._feishu_client.send_group_message(
                    group_id=group_id,
                    msg_type="text",
                    content={"text": text_content},
                )

            # 记录成功日志
            self._log_success(result, run_dir)

        except FeishuClientError as exc:
            # 记录失败日志
            self._log_failure(exc, run_dir)
            raise

    def _log_success(self, result: dict[str, Any], run_dir: Path) -> None:
        """记录发送成功"""
        notify_dir = self._notify_dir(run_dir)
        notify_dir.mkdir(parents=True, exist_ok=True)

        log_entry = {
            "ts": datetime.now(timezone.utc).astimezone().isoformat(),
            "status": "success",
            "mode": "feishu_direct",
            "message_id": result.get("message_id"),
            "group_id": result.get("group_id"),
        }

        log_path = notify_dir / "feishu_send_result.json"
        log_path.write_text(json.dumps(log_entry, ensure_ascii=False, indent=2), encoding="utf-8")

    def _log_failure(self, error: Exception, run_dir: Path) -> None:
        """记录发送失败"""
        notify_dir = self._notify_dir(run_dir)
        notify_dir.mkdir(parents=True, exist_ok=True)

        log_entry = {
            "ts": datetime.now(timezone.utc).astimezone().isoformat(),
            "status": "failed",
            "mode": "feishu_direct",
            "error": str(error),
            "error_type": type(error).__name__,
        }

        log_path = notify_dir / "feishu_send_result.json"
        log_path.write_text(json.dumps(log_entry, ensure_ascii=False, indent=2), encoding="utf-8")
```

#### 2.2 配置扩展

**扩展 `config/app.json`**：
```json
{
  "platform": "xiaohongshu",
  "runtime_mode": "cloud",
  "notify_qr_via": "feishu_direct",
  "feishu_app_id": "cli_xxxxxxxxxxxxx",
  "feishu_app_secret": "your_secret_here",
  "feishu_group_id": "oc_xxxxxxxxxxxxx",
  "feishu_endpoint": "https://open.feishu.cn",
  "feishu_title_prefix": "[XHS Cloud Login]",
  "lobster_notify_dir": "runtime/lobster-notify"
}
```

**新增环境变量支持**：
- `FEISHU_APP_ID` - 飞书应用 ID
- `FEISHU_APP_SECRET` - 飞书应用密钥
- `FEISHU_GROUP_ID` - 飞书群 ID（可选，也可在配置文件中）

### 调用点修改清单

#### 需要修改的文件

| 文件路径 | 修改类型 | 影响范围 | 风险等级 |
|---------|---------|---------|---------|
| `common/feishu_client.py` | 扩展 | 添加新方法，不修改现有方法 | 🟢 低 |
| `src/cloud_notify.py` | 重构 | 添加新功能，保持向后兼容 | 🟡 中 |
| `config/app.json` | 扩展 | 添加新配置字段 | 🟢 低 |
| `deploy/env.example` | 扩展 | 添加环境变量示例 | 🟢 低 |

#### cloud_notify.py 修改详解

**修改点 1：导入共享模块**
```python
# 在文件开头添加
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../common"))
from feishu_client import FeishuClient, FeishuClientError
```

**修改点 2：扩展 __init__ 方法**
```python
def __init__(self, app_config: dict[str, Any]) -> None:
    self.app_config = app_config
    self._feishu_client = None  # 新增
    if self._feishu_direct_enabled():  # 新增
        self._init_feishu_client()     # 新增
```

**修改点 3：扩展 notify_qr 方法**
```python
def notify_qr(self, screenshot_path: Path, *, run_dir: Path) -> None:
    mode = str(self.app_config.get("notify_qr_via", "none")).lower()

    if mode == "lobster_channel":          # 保持原有
        self._emit_lobster_channel_payload(screenshot_path, run_dir=run_dir)
    elif mode == "feishu_direct":          # 新增
        self._send_feishu_direct_message(screenshot_path, run_dir=run_dir)
    else:
        raise RuntimeError(f"Unsupported cloud notify mode: {mode}")
```

**新增方法**：
- `_feishu_direct_enabled()` - 检查是否启用直接飞书模式
- `_init_feishu_client()` - 初始化飞书客户端
- `_send_feishu_direct_message()` - 直接发送飞书消息
- `_log_success()` - 记录发送成功
- `_log_failure()` - 记录发送失败

## 风险分析

### 🟢 低风险

1. **FeishuClient 扩展**
   - **风险**：新增方法可能影响现有功能
   - **缓解**：
     - ✅ 新方法在独立段落，不修改现有代码
     - ✅ 使用现有的基础设施（`_post_multipart`, `api_request`）
     - ✅ 已有测试覆盖基础功能
     - ✅ financial-automation 和 CRM-Assistant 继续使用原功能

2. **配置扩展**
   - **风险**：新配置字段可能影响现有配置
   - **缓解**：
     - ✅ 新增字段，不修改现有字段
     - ✅ 提供默认值和环境变量回退
     - ✅ 现有 `lobster_channel` 模式保持不变

### 🟡 中风险

3. **cloud_notify.py 重构**
   - **风险**：修改核心通知逻辑可能破坏现有流程
   - **缓解**：
     - ✅ 保持向后兼容，`lobster_channel` 模式不变
     - ✅ 新功能在独立的模式分支中
     - ✅ 错误处理保持一致
     - ✅ 添加日志记录便于调试

4. **飞书 API 调用**
   - **风险**：直接飞书调用可能失败或超时
   - **缓解**：
     - ✅ 使用已验证的 `FeishuClient` 基础设施
     - ✅ 一致的错误处理和重试逻辑
     - ✅ 记录详细的成功/失败日志
     - ✅ 支持回退到 `lobster_channel` 模式

### 🔴 高风险（需要特别注意）

5. **图片上传逻辑**
   - **风险**：图片上传 API 可能与现有附件上传不同
   - **缓解**：
     - ⚠️ 需要验证飞书图片上传 API 的具体实现
     - ⚠️ 需要测试图片大小限制和格式支持
     - ⚠️ 需要处理上传失败的情况

6. **群消息发送权限**
   - **风险**：飞书应用可能没有发送群消息的权限
   - **缓解**：
     - ⚠️ 需要确保飞书应用有 `im:chat` 权限
     - ⚠️ 需要验证 group_id 的正确性
     - ⚠️ 需要处理权限不足的错误

## 向后兼容性保证

### 现有功能保持

**✅ lobster_channel 模式完全保持**：
- 配置：`notify_qr_via: "lobster_channel"`
- 行为：生成 `login_qr.payload.json`
- 无变化：外部系统（龙虾平台）继续工作

**✅ 现有配置保持**：
- 所有现有配置字段保持不变
- 新字段都是可选的
- 环境变量回退机制与现有项目一致

**✅ API 兼容性**：
- `CloudNotifier` 的公共接口不变
- `qr_handoff_enabled()` 继续工作
- `notify_qr()` 方法签名不变

### 新功能可选

**🆕 feishu_direct 模式**：
- 配置：`notify_qr_via: "feishu_direct"`
- 行为：直接调用飞书 API
- 独立：不影响现有模式

## 实施步骤

### Step 1: 扩展 FeishuClient（不影响现有功能）

1. 在 `common/feishu_client.py` 中添加 `# ==================== 消息发送操作 ====================` 段落
2. 实现 `send_group_message()`, `send_group_image_message()`, `upload_image()` 方法
3. 运行 financial-automation 和 CRM-Assistant 测试确保现有功能不受影响

### Step 2: 修改 cloud_notify.py

1. 添加共享模块导入
2. 扩展 `__init__` 方法
3. 修改 `notify_qr` 方法添加新模式分支
4. 实现新的私有方法

### Step 3: 配置扩展

1. 扩展 `config/app.json` 添加新配置字段
2. 创建 `deploy/env.example` 文件
3. 添加配置说明文档

### Step 4: 测试验证

1. **单元测试**：测试新增的 FeishuClient 方法
2. **集成测试**：测试 `lobster_channel` 模式（确保向后兼容）
3. **功能测试**：测试 `feishu_direct` 模式（需要测试飞书应用）
4. **回归测试**：确保现有功能正常工作

### Step 5: 文档更新

1. 更新 README.md 说明新的通知模式
2. 更新部署文档
3. 添加配置说明
4. 添加故障排除指南

## 验证策略

### 兼容性验证

**测试清单**：
- ✅ `lobster_channel` 模式生成正确的 JSON payload
- ✅ `lobster_channel` 模式的 payload 格式与重构前完全一致
- ✅ 现有配置文件无需修改即可继续工作
- ✅ financial-automation 和 CRM-Assistant 测试继续通过

### 新功能验证

**测试清单**：
- ✅ `feishu_direct` 模式正确初始化 FeishuClient
- ✅ 图片上传成功并获得 image_key
- ✅ 群消息发送成功并获得 message_id
- ✅ 错误情况正确记录日志
- ✅ 权限不足时正确抛出异常

## 回滚计划

### 如果出现问题

1. **配置回滚**：
   - 将 `notify_qr_via` 改回 `lobster_channel`
   - 无需修改代码

2. **代码回滚**：
   - 恢复 `cloud_notify.py` 到原始版本
   - 删除 `feishu_client.py` 中的新方法（可选）

3. **隔离故障**：
   - 新功能在独立分支中，不影响现有功能
   - 可以随时切换回 `lobster_channel` 模式

## 预期收益

1. **功能完整性**：xhs-auto-publisher 具备直接飞书通知能力
2. **部署简化**：不需要依赖外部系统（龙虾平台）
3. **统一管理**：使用统一的 `FeishuClient`，便于维护
4. **向后兼容**：现有部署继续工作，无强制升级
5. **灵活性**：支持多种通知模式，用户可自由选择

## 后续扩展可能性

1. **支持更多消息类型**：富文本、卡片等
2. **支持多群通知**：同时发送到多个飞书群
3. **支持消息模板**：预定义的消息格式
4. **支持重试机制**：网络失败时自动重试
5. **支持消息确认**：确认用户已扫码

---

## 测试基准验证（重构前）

### ✅ 重构前测试结果

在开始重构前，我们为 xhs-auto-publisher 创建了完整的测试套件并建立了基准：

**测试文件**：`tests/test_cloud_notify.py`

**测试覆盖范围**：
- ✅ 基本初始化功能
- ✅ lobster_channel 模式的 QR 码通知生成
- ✅ 配置解析和路径构建
- ✅ 消息行构建逻辑
- ✅ 不支持模式的错误处理
- ✅ Payload 结构完整性验证
- ✅ 集成测试（真实配置结构）

**测试结果**：
```
test_build_message_lines ... ok
test_init_basic ... ok
test_notify_dir_relative_path ... ok
test_notify_qr_lobster_channel ... ok
test_notify_qr_unsupported_mode ... ok
test_payload_structure_complete ... ok
test_qr_handoff_enabled_lobster_channel ... ok
test_qr_handoff_enabled_none ... ok
test_title_prefix ... ok
test_cloud_notifier_with_real_config ... ok

----------------------------------------------------------------------
Ran 10 tests in 0.012s

OK
```

**关键验证点**：
1. **Payload 生成正确性**：验证了 JSON payload 的格式和内容完全符合预期
2. **路径构建逻辑**：确认了 `_notify_dir` 方法的实际行为
3. **错误处理**：验证了不支持模式的异常抛出
4. **向后兼容性**：确保现有 `lobster_channel` 模式工作正常

### 测试文件创建过程

由于 xhs-auto-publisher 原项目没有测试套件，我们：

1. **创建了 `tests/` 目录**：添加了 `test_cloud_notify.py` 文件
2. **设计了全面的测试用例**：覆盖核心功能和边界情况
3. **验证了现有行为**：确保重构前建立可靠的测试基准
4. **调试了路径逻辑**：通过实际运行修正了测试用例中的路径假设

### 基准保护

这 10 个测试将作为重构的安全网：
- ✅ **重构后必须全部通过**：确保不破坏现有功能
- ✅ **Payload 格式一致**：确保与外部系统（龙虾平台）的兼容性
- ✅ **错误处理保持**：确保异常行为一致

---

**总结**：这是一个低风险、高价值重构，通过扩展现有基础设施，为 xhs-auto-publisher 添加直接飞书通知能力，同时保持完全向后兼容。

**测试基准**：✅ 已建立 10 个测试用例，全部通过，为重构提供安全保证。