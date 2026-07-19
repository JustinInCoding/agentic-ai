"""共享的飞书 API 客户端，为 financial-automation 和 CRM-Assistant 提供统一的接口。"""

from __future__ import annotations

import json
import mimetypes
import os
import uuid
from pathlib import Path
from typing import Any
from urllib import error, parse, request


class FeishuClientError(RuntimeError):
    """飞书 API 调用失败时抛出的异常。"""


class FeishuClient:
    """共享的飞书 API 客户端。

    提供 tenant_access_token 获取和 API 调用能力。
    """

    def __init__(
        self,
        *,
        app_id: str | None = None,
        app_secret: str | None = None,
        endpoint: str = "https://open.feishu.cn",
    ):
        """初始化飞书客户端。

        Args:
            app_id: 飞书应用的 App ID，如果为 None 则从环境变量 FEISHU_APP_ID 读取
            app_secret: 飞书应用的 App Secret，如果为 None 则从环境变量 FEISHU_APP_SECRET 读取
            endpoint: 飞书 API 的基础 URL，默认为 https://open.feishu.cn
        """
        self.app_id = app_id or os.getenv("FEISHU_APP_ID", "")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET", "")
        self.endpoint = endpoint.rstrip("/")
        self._cached_token: str | None = None

    def get_tenant_access_token(self, *, force_refresh: bool = False) -> str:
        """获取 tenant_access_token。

        如果已经获取过且 force_refresh 为 False，则返回缓存的 token。

        Args:
            force_refresh: 是否强制刷新 token

        Returns:
            tenant_access_token 字符串

        Raises:
            FeishuClientError: 获取 token 失败
        """
        if self._cached_token and not force_refresh:
            return self._cached_token

        if not self.app_id or not self.app_secret:
            raise FeishuClientError(
                "Missing FEISHU_APP_ID or FEISHU_APP_SECRET. "
                "Provide them explicitly or set environment variables."
            )

        response = self._post_json(
            f"{self.endpoint}/open-apis/auth/v3/tenant_access_token/internal",
            {
                "app_id": self.app_id,
                "app_secret": self.app_secret,
            },
        )
        token = str(response.get("tenant_access_token") or "")
        if not token:
            raise FeishuClientError("Failed to obtain tenant_access_token from Feishu.")

        self._cached_token = token
        return token

    def api_request(
        self,
        path: str,
        method: str = "GET",
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        use_tenant_token: bool = True,
    ) -> dict[str, Any]:
        """调用飞书 API。

        Args:
            path: API 路径，如 /open-apis/bitable/v1/apps/xxx/tables/yyy/records
            method: HTTP 方法，GET 或 POST
            query: URL 查询参数
            body: 请求体（JSON 格式）
            use_tenant_token: 是否使用 tenant_access_token

        Returns:
            API 响应的 JSON 数据

        Raises:
            FeishuClientError: API 调用失败
        """
        url = f"{self.endpoint}{path}"
        headers = {}
        if use_tenant_token:
            token = self.get_tenant_access_token()
            headers["Authorization"] = f"Bearer {token}"

        if method == "GET":
            if query:
                url = f"{url}?{parse.urlencode(query)}"
            req = request.Request(url, headers=headers or None, method="GET")
        elif method == "POST":
            data = json.dumps(body).encode("utf-8") if body else None
            headers["Content-Type"] = "application/json; charset=utf-8"
            req = request.Request(url, data=data, headers=headers, method="POST")
        else:
            raise FeishuClientError(f"Unsupported HTTP method: {method}")

        return self._read_json_response(req)

    # ==================== Bitable 操作 ====================

    def list_tables(self, app_token: str, page_size: int = 100) -> list[dict[str, Any]]:
        """列出多维表格所有表格（自动分页）。

        Args:
            app_token: 多维表格的 app_token
            page_size: 每页大小，默认 100

        Returns:
            所有表格的列表
        """
        all_tables: list[dict[str, Any]] = []
        page_token = ""

        while True:
            query = {"page_size": page_size}
            if page_token:
                query["page_token"] = page_token

            response = self.api_request(
                f"/open-apis/bitable/v1/apps/{app_token}/tables",
                method="GET",
                query=query,
            )

            data = response.get("data", {})
            items = data.get("items", []) if isinstance(data, dict) else []
            all_tables.extend(items)

            has_more = data.get("has_more", False) if isinstance(data, dict) else False
            if not has_more:
                break
            page_token = data.get("page_token", "") if isinstance(data, dict) else ""

        return all_tables

    def list_fields(
        self, app_token: str, table_id: str, page_size: int = 500
    ) -> list[dict[str, Any]]:
        """列出表格所有字段（自动分页）。

        Args:
            app_token: 多维表格的 app_token
            table_id: 表格 ID
            page_size: 每页大小，默认 500

        Returns:
            所有字段的列表
        """
        all_fields: list[dict[str, Any]] = []
        page_token = ""

        while True:
            query = {"page_size": page_size}
            if page_token:
                query["page_token"] = page_token

            response = self.api_request(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/fields",
                method="GET",
                query=query,
            )

            data = response.get("data", {})
            items = data.get("items", []) if isinstance(data, dict) else []
            all_fields.extend(items)

            has_more = data.get("has_more", False) if isinstance(data, dict) else False
            if not has_more:
                break
            page_token = data.get("page_token", "") if isinstance(data, dict) else ""

        return all_fields

    def list_records(
        self,
        app_token: str,
        table_id: str,
        page_size: int = 500,
        filter_conditions: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """列出表格所有记录（自动分页，可选筛选）。

        Args:
            app_token: 多维表格的 app_token
            table_id: 表格 ID
            page_size: 每页大小，默认 500
            filter_conditions: 筛选条件

        Returns:
            所有记录的列表
        """
        all_records: list[dict[str, Any]] = []
        page_token = ""

        while True:
            query = {"page_size": page_size}
            if page_token:
                query["page_token"] = page_token
            if filter_conditions:
                query["filter"] = filter_conditions

            response = self.api_request(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records",
                method="GET",
                query=query,
            )

            data = response.get("data", {})
            items = data.get("items", []) if isinstance(data, dict) else []
            all_records.extend(items)

            has_more = data.get("has_more", False) if isinstance(data, dict) else False
            if not has_more:
                break
            page_token = data.get("page_token", "") if isinstance(data, dict) else ""

        return all_records

    def batch_create_records(
        self,
        app_token: str,
        table_id: str,
        records: list[dict[str, Any]],
        batch_size: int = 200,
    ) -> dict[str, Any]:
        """批量创建记录（自动分批）。

        Args:
            app_token: 多维表格的 app_token
            table_id: 表格 ID
            records: 要创建的记录列表
            batch_size: 每批数量，默认 200

        Returns:
            创建结果摘要，包含成功创建的记录数量
        """
        total_created = 0
        all_created_records: list[dict[str, Any]] = []

        for chunk in self._chunk_records(records, batch_size):
            response = self.api_request(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
                method="POST",
                body={"records": chunk},
            )

            data = response.get("data", {})
            created_items = data.get("records", []) if isinstance(data, dict) else []
            all_created_records.extend(created_items)
            total_created += len(created_items) if created_items else len(chunk)

        return {
            "total_created": total_created,
            "records": all_created_records,
        }

    def batch_update_records(
        self,
        app_token: str,
        table_id: str,
        records: list[dict[str, Any]],
        batch_size: int = 200,
    ) -> dict[str, Any]:
        """批量更新记录（自动分批）。

        Args:
            app_token: 多维表格的 app_token
            table_id: 表格 ID
            records: 要更新的记录列表（每条记录必须包含 record_id）
            batch_size: 每批数量，默认 200

        Returns:
            更新结果摘要，包含成功更新的记录数量
        """
        total_updated = 0
        all_updated_records: list[dict[str, Any]] = []

        for chunk in self._chunk_records(records, batch_size):
            response = self.api_request(
                f"/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_update",
                method="POST",
                body={"records": chunk},
            )

            data = response.get("data", {})
            updated_items = data.get("records", []) if isinstance(data, dict) else []
            all_updated_records.extend(updated_items)
            total_updated += len(updated_items) if updated_items else len(chunk)

        return {
            "total_updated": total_updated,
            "records": all_updated_records,
        }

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

        Raises:
            FeishuClientError: 发送失败

        示例：
            # 发送文本消息
            client.send_group_message(
                group_id="oc_xxxxxxxxxxxxx",
                msg_type="text",
                content={"text": "Hello, World!"}
            )

            # 发送富文本消息
            client.send_group_message(
                group_id="oc_xxxxxxxxxxxxx",
                msg_type="post",
                content={
                    "post": {
                        "zh_cn": {
                            "title": "标题",
                            "content": [
                                [{"tag": "text", "text": "文本内容"}]
                            ]
                        }
                    }
                }
            )
        """
        response = self.api_request(
            f"/open-apis/im/v1/messages/oi{group_id}",
            method="POST",
            body={
                "msg_type": msg_type,
                "content": json.dumps(content, ensure_ascii=False),
            },
        )

        data = response.get("data", {})
        message_id = str(data.get("message_id") or "")
        if not message_id:
            raise FeishuClientError(f"Failed to send message to group {group_id}")

        return {
            "message_id": message_id,
            "group_id": group_id,
            "msg_type": msg_type,
        }

    def send_group_image_message(
        self,
        group_id: str,
        image_key: str,
    ) -> dict[str, Any]:
        """发送图片消息到飞书群。

        Args:
            group_id: 飞书群的 open_chat_id
            image_key: 图片的 image_key（需要先通过 upload_image 上传）

        Returns:
            发送结果，包含 message_id

        Raises:
            FeishuClientError: 发送失败
        """
        return self.send_group_message(
            group_id=group_id,
            msg_type="image",
            content={"image_key": image_key},
        )

    def upload_image(self, image_path: str | Path) -> str:
        """上传图片到飞书，获取 image_key。

        Args:
            image_path: 图片文件路径

        Returns:
            image_key 字符串

        Raises:
            FeishuClientError: 上传失败
        """
        path = Path(image_path)
        if not path.exists():
            raise FeishuClientError(f"Image file does not exist: {path}")

        mime_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        response = self._post_multipart(
            f"{self.endpoint}/open-apis/im/v1/images",
            fields={
                "image_type": "message",
                "image": path.name,
            },
            file_field_name="image",
            file_name=path.name,
            file_bytes=path.read_bytes(),
            content_type=mime_type,
        )

        data = response.get("data", {})
        image_key = str(data.get("image_key") or "")
        if not image_key:
            raise FeishuClientError(f"Failed to upload image: {path.name}")

        return image_key

    # ==================== 附件操作 ====================

    def upload_attachment(
        self,
        file_path: str | Path,
        app_token: str,
        parent_type: str = "bitable_file",
    ) -> dict[str, Any]:
        """上传附件到 Bitable 上下文。

        Args:
            file_path: 文件路径
            app_token: 多维表格的 app_token
            parent_type: 父节点类型，默认 "bitable_file"，图片可用 "bitable_image"

        Returns:
            上传结果，包含 file_token, name, type, size
        """
        path = Path(file_path)
        if not path.exists():
            raise FeishuClientError(f"Attachment file does not exist: {path}")

        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        response = self._post_multipart(
            f"{self.endpoint}/open-apis/drive/v1/medias/upload_all",
            fields={
                "file_name": path.name,
                "parent_type": parent_type,
                "parent_node": app_token,
                "size": str(path.stat().st_size),
            },
            file_field_name="file",
            file_name=path.name,
            file_bytes=path.read_bytes(),
            content_type=mime_type,
        )

        data = response.get("data", {})
        file_token = str(data.get("file_token") or "")
        if not file_token:
            raise FeishuClientError(f"Feishu did not return file_token for {path.name}.")

        return {
            "file_token": file_token,
            "name": path.name,
            "type": mime_type,
            "size": path.stat().st_size,
        }

    # ==================== 工具方法 ====================

    def _chunk_records(
        self, records: list[dict[str, Any]], size: int
    ) -> list[list[dict[str, Any]]]:
        """将记录列表分块。"""
        return [records[index: index + size] for index in range(0, len(records), size)]

    def _post_multipart(
        self,
        url: str,
        *,
        fields: dict[str, str],
        file_field_name: str,
        file_name: str,
        file_bytes: bytes,
        content_type: str,
    ) -> dict[str, Any]:
        """发送 multipart POST 请求（用于文件上传）。"""
        boundary = f"----OpenClawBoundary{uuid.uuid4().hex}"
        body = bytearray()

        for key, value in fields.items():
            body.extend(f"--{boundary}\r\n".encode("utf-8"))
            body.extend(
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8")
            )
            body.extend(str(value).encode("utf-8"))
            body.extend(b"\r\n")

        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            (
                f'Content-Disposition: form-data; name="{file_field_name}"; '
                f'filename="{file_name}"\r\n'
            ).encode("utf-8")
        )
        body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
        body.extend(file_bytes)
        body.extend(b"\r\n")
        body.extend(f"--{boundary}--\r\n".encode("utf-8"))

        token = self.get_tenant_access_token()
        headers = {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {token}",
        }

        req = request.Request(url, data=bytes(body), headers=headers, method="POST")
        return self._read_json_response(req)

    def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        """发送 JSON POST 请求。"""
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        req = request.Request(url, data=body, headers=headers, method="POST")
        return self._read_json_response(req)

    def _read_json_response(self, req: request.Request) -> dict[str, Any]:
        """读取 JSON 响应。"""
        try:
            with request.urlopen(req, timeout=60) as response:
                raw_body = response.read().decode("utf-8")
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise FeishuClientError(f"Feishu API error {exc.code}: {body}") from exc
        except error.URLError as exc:
            raise FeishuClientError(f"Failed to reach Feishu API: {exc}") from exc

        payload = json.loads(raw_body or "{}")
        code = int(payload.get("code", 0) or 0)
        if code != 0:
            message = payload.get("msg") or payload.get("message") or "unknown error"
            raise FeishuClientError(f"Feishu API returned code {code}: {message}")
        return payload


# 兼容性：提供旧的函数式接口，逐步迁移后可以移除


def get_feishu_tenant_access_token(
    app_id: str | None = None,
    app_secret: str | None = None,
    endpoint: str = "https://open.feishu.cn",
) -> str:
    """获取飞书 tenant_access_token（兼容性函数）。

    Args:
        app_id: 飞书应用的 App ID
        app_secret: 飞书应用的 App Secret
        endpoint: 飞书 API 的基础 URL

    Returns:
        tenant_access_token 字符串

    Raises:
        RuntimeError: 获取 token 失败
    """
    try:
        client = FeishuClient(app_id=app_id, app_secret=app_secret, endpoint=endpoint)
        return client.get_tenant_access_token()
    except FeishuClientError as e:
        raise RuntimeError(str(e)) from e