"""xhs-auto-publisher 云通知模块的单元测试"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# 添加 src 目录到 Python 路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))
from cloud_notify import CloudNotifier


class TestCloudNotifier(unittest.TestCase):
    """CloudNotifier 类的测试"""

    def setUp(self):
        """设置测试环境"""
        self.temp_dir = tempfile.mkdtemp()
        self.run_dir = Path(self.temp_dir) / "test_run"
        self.run_dir.mkdir(parents=True, exist_ok=True)

        # 基本配置
        self.basic_config = {
            "platform": "xiaohongshu",
            "notify_qr_via": "lobster_channel",
            "feishu_title_prefix": "[XHS Test]",
            "lobster_notify_dir": "runtime/lobster-notify",
        }

    def tearDown(self):
        """清理测试环境"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def test_init_basic(self):
        """测试基本初始化"""
        notifier = CloudNotifier(self.basic_config)
        self.assertIsNotNone(notifier)
        self.assertEqual(notifier.app_config, self.basic_config)

    def test_qr_handoff_enabled_lobster_channel(self):
        """测试 lobster_channel 模式的启用状态"""
        config = self.basic_config.copy()
        config["notify_qr_via"] = "lobster_channel"
        notifier = CloudNotifier(config)
        self.assertTrue(notifier.qr_handoff_enabled())

    def test_qr_handoff_enabled_none(self):
        """测试 none 模式的启用状态"""
        config = self.basic_config.copy()
        config["notify_qr_via"] = "none"
        notifier = CloudNotifier(config)
        self.assertFalse(notifier.qr_handoff_enabled())

    def test_notify_qr_lobster_channel(self):
        """测试 lobster_channel 模式的通知生成"""
        # 创建测试截图
        screenshot_path = Path(self.temp_dir) / "test_qr.png"
        screenshot_path.write_text("fake screenshot content")

        config = self.basic_config.copy()
        notifier = CloudNotifier(config)

        # 调用通知方法
        notifier.notify_qr(screenshot_path, run_dir=self.run_dir)

        # 验证生成的 payload 文件 (实际路径：run_dir.parent.parent / "lobster-notify" / run_dir.name / "login_qr.payload.json")
        # 但根据 _notify_dir 的逻辑，是 run_dir.parent.parent / base.name / run_dir.name
        # 其中 base.name 是 "lobster-notify"
        expected_notify_dir = Path(self.temp_dir).parent / "lobster-notify" / "test_run"
        payload_path = expected_notify_dir / "login_qr.payload.json"

        self.assertTrue(payload_path.exists(), f"Payload 文件应该被创建在: {payload_path}")

        # 验证 payload 内容
        with open(payload_path, 'r', encoding='utf-8') as f:
            payload = json.load(f)

        self.assertEqual(payload["channel"], "lobster_channel")
        self.assertEqual(payload["kind"], "login_qr")
        self.assertEqual(payload["platform"], "xiaohongshu")
        self.assertEqual(payload["run_id"], "test_run")
        self.assertIn("XHS", payload["title"])
        self.assertEqual(payload["action"], "send_image_to_feishu_group")

    def test_notify_qr_unsupported_mode(self):
        """测试不支持的模式"""
        screenshot_path = Path(self.temp_dir) / "test_qr.png"
        screenshot_path.write_text("fake screenshot")

        config = self.basic_config.copy()
        config["notify_qr_via"] = "unsupported_mode"
        notifier = CloudNotifier(config)

        # 应该抛出 RuntimeError
        with self.assertRaises(RuntimeError) as context:
            notifier.notify_qr(screenshot_path, run_dir=self.run_dir)

        self.assertIn("Unsupported cloud notify mode", str(context.exception))

    def test_build_message_lines(self):
        """测试消息行构建"""
        screenshot_path = Path(self.temp_dir) / "test_qr.png"
        screenshot_path.write_text("fake screenshot")

        config = self.basic_config.copy()
        notifier = CloudNotifier(config)

        message_lines = notifier._build_message_lines(screenshot_path, run_dir=self.run_dir)

        self.assertIsInstance(message_lines, list)
        self.assertGreater(len(message_lines), 0)
        self.assertIn("XHS", " ".join(message_lines))
        self.assertIn("test_run", " ".join(message_lines))

    def test_title_prefix(self):
        """测试标题前缀"""
        config = self.basic_config.copy()
        config["feishu_title_prefix"] = "[Custom Prefix]"
        notifier = CloudNotifier(config)

        prefix = notifier._title_prefix()
        self.assertEqual(prefix, "[Custom Prefix]")

    def test_notify_dir_relative_path(self):
        """测试相对路径的通知目录"""
        config = self.basic_config.copy()
        config["lobster_notify_dir"] = "runtime/lobster-notify"
        notifier = CloudNotifier(config)

        notify_dir = notifier._notify_dir(self.run_dir)

        # 验证路径构建 (实际逻辑：run_dir.parent.parent / base.name / run_dir.name)
        self.assertIn("lobster-notify", str(notify_dir))
        self.assertIn("test_run", str(notify_dir))

    def test_payload_structure_complete(self):
        """测试生成的 payload 结构完整性"""
        screenshot_path = Path(self.temp_dir) / "test_qr.png"
        screenshot_path.write_text("fake screenshot")

        config = self.basic_config.copy()
        notifier = CloudNotifier(config)

        notifier.notify_qr(screenshot_path, run_dir=self.run_dir)

        # 修复路径以匹配实际的 _notify_dir 逻辑
        # 实际路径：run_dir.parent.parent / "lobster-notify" / run_dir.name
        payload_path = Path(self.temp_dir).parent / "lobster-notify" / "test_run" / "login_qr.payload.json"

        # 确保文件存在
        self.assertTrue(payload_path.exists(), f"Payload 文件应该存在于: {payload_path}")

        with open(payload_path, 'r', encoding='utf-8') as f:
            payload = json.load(f)

        # 验证必需字段
        required_fields = ["ts", "channel", "kind", "platform", "title", "run_id", "screenshot_path", "message_lines", "action", "delivery"]
        for field in required_fields:
            self.assertIn(field, payload, f"Payload 应该包含 {field} 字段")

        # 验证 delivery 结构
        self.assertIn("type", payload["delivery"])
        self.assertEqual(payload["delivery"]["type"], "image_file")
        self.assertIn("path", payload["delivery"])
        self.assertIn("caption_lines", payload["delivery"])


class TestCloudNotifierIntegration(unittest.TestCase):
    """CloudNotifier 集成测试"""

    def setUp(self):
        """设置集成测试环境"""
        self.temp_dir = tempfile.mkdtemp()
        self.example_content = {
            "platform": "xiaohongshu",
            "title": "测试标题",
            "content": "测试内容",
            "images": ["image1.jpg", "image2.jpg"],
            "tags": ["测试", "自动化"],
        }

        # 创建示例内容文件
        self.content_path = Path(self.temp_dir) / "test_content.json"
        self.content_path.write_text(json.dumps(self.example_content, ensure_ascii=False), encoding='utf-8')

    def tearDown(self):
        """清理集成测试环境"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def test_cloud_notifier_with_real_config(self):
        """测试使用真实配置结构的通知器"""
        # 模拟真实的 app.json 配置
        real_config = {
            "platform": "xiaohongshu",
            "runtime_mode": "cloud",
            "notify_qr_via": "lobster_channel",
            "feishu_title_prefix": "[XHS Cloud Login]",
            "lobster_notify_dir": "runtime/lobster-notify",
        }

        notifier = CloudNotifier(real_config)

        # 验证配置正确加载
        self.assertEqual(notifier.app_config["platform"], "xiaohongshu")
        self.assertTrue(notifier.qr_handoff_enabled())


if __name__ == "__main__":
    unittest.main()