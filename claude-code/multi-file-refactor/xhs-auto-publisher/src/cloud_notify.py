from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# 添加 common 目录到 Python 路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../common"))
from feishu_client import FeishuClient, FeishuClientError


class CloudNotifier:
    def __init__(self, app_config: dict[str, Any]) -> None:
        self.app_config = app_config
        # 新增：初始化飞书客户端（如果配置了直接飞书模式）
        self._feishu_client = None
        if self._feishu_direct_enabled():
            self._init_feishu_client()

    def qr_handoff_enabled(self) -> bool:
        mode = str(self.app_config.get("notify_qr_via", "none")).lower()
        return mode == "lobster_channel"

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
        mode = str(self.app_config.get("notify_qr_via", "none")).lower()

        if mode == "lobster_channel":
            # 保持原有逻辑：生成 JSON payload
            self._emit_lobster_channel_payload(screenshot_path, run_dir=run_dir)
        elif mode == "feishu_direct":
            # 新增：直接调用飞书 API
            self._send_feishu_direct_message(screenshot_path, run_dir=run_dir)
        else:
            raise RuntimeError(f"Unsupported cloud notify mode: {mode}")

    def _emit_lobster_channel_payload(self, screenshot_path: Path, *, run_dir: Path) -> None:
        notify_dir = self._notify_dir(run_dir)
        notify_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "ts": datetime.now(timezone.utc).astimezone().isoformat(),
            "channel": "lobster_channel",
            "kind": "login_qr",
            "platform": str(self.app_config.get("platform", "xiaohongshu")),
            "title": f"{self._title_prefix()} 小红书登录二维码",
            "run_id": run_dir.name,
            "screenshot_path": str(screenshot_path),
            "message_lines": self._build_message_lines(screenshot_path, run_dir=run_dir),
            "action": "send_image_to_feishu_group",
            "delivery": {
                "type": "image_file",
                "path": str(screenshot_path),
                "caption_lines": self._build_message_lines(screenshot_path, run_dir=run_dir),
            },
        }
        path = notify_dir / "login_qr.payload.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _notify_dir(self, run_dir: Path) -> Path:
        configured = str(self.app_config.get("lobster_notify_dir", "runtime/lobster-notify")).strip()
        base = Path(configured)
        if not base.is_absolute():
            base = run_dir.parent.parent / base.name
        return base / run_dir.name

    def _title_prefix(self) -> str:
        return str(self.app_config.get("feishu_title_prefix", "[XHS Cloud Login]")).strip() or "[XHS Cloud Login]"

    def _build_message_lines(self, screenshot_path: Path, *, run_dir: Path) -> list[str]:
        return [
            f"{self._title_prefix()} 小红书登录二维码",
            f"Run ID: {run_dir.name}",
            f"图片路径: {screenshot_path}",
            "请把这张二维码图片直接发到飞书群，用户扫码后等待任务继续。",
        ]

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
