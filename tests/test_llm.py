"""LLM 通道测试：真实调用路径用 mock 覆盖，降级路径用真实运行覆盖。

注意：本机未启动 Ollama 实例、无本地模型，因此不伪造真实模型输出。
这里的 mock 只验证请求构造与结果解析逻辑；真实调用需在启动 Ollama
并 pull 模型后按 README 步骤复现，调用记录写入 docs/llm_calls.jsonl。
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import llm  # noqa: E402
from app.knowledge import KnowledgeBase  # noqa: E402


class FakeResponse:
    def __init__(self, payload: dict):
        self._data = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._data


class LLMChannelTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        self.tmp = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
        self.tmp.close()
        self.log_patcher = patch.object(llm, "LOG_PATH", Path(self.tmp.name))
        self.log_patcher.start()

    def tearDown(self):
        self.log_patcher.stop()
        os.unlink(self.tmp.name)

    def test_status_default_disabled(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(llm.status()["enabled"])
            self.assertIsNone(llm.configured_model())

    def test_answer_falls_back_without_model(self):
        with patch.dict(os.environ, {}, clear=True):
            res = llm.answer("现场验房员有哪些权限", self.kb)
        self.assertEqual(res["backend"], "rules")
        self.assertTrue(res["grounded"])
        self.assertTrue(res["contexts"])
        self.assertTrue(res["note"])

    def test_real_ollama_request_and_parse(self):
        """mock 掉网络层，验证真实调用路径的 prompt 构造与响应解析。"""
        env = {"FDE_OLLAMA_MODEL": "qwen3.5:0.8b", "FDE_OLLAMA_TIMEOUT": "5"}
        seen = {}

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["body"] = json.loads(req.data.decode("utf-8"))
            seen["timeout"] = timeout
            return FakeResponse({"message": {"content": "依据 [f22] 权限分层，验房员可创建缺陷。"}})

        with patch.dict(os.environ, env, clear=True), patch.object(llm.urllib.request, "urlopen", fake_urlopen):
            res = llm.answer("现场验房员有哪些权限", self.kb)

        self.assertEqual(res["backend"], "ollama")
        self.assertEqual(res["model"], "qwen3.5:0.8b")
        self.assertIn("[f22]", res["answer"])
        self.assertTrue(seen["url"].endswith("/api/chat"))
        self.assertEqual(seen["timeout"], 5.0)
        self.assertIn("事实编号", seen["body"]["messages"][0]["content"])
        self.assertFalse(seen["body"]["stream"])

    def test_fallback_on_connection_error(self):
        env = {"FDE_OLLAMA_MODEL": "qwen3.5:0.8b", "FDE_OLLAMA_HOST": "http://127.0.0.1:1"}

        def boom(req, timeout=None):
            raise OSError("connection refused")

        with patch.dict(os.environ, env, clear=True), patch.object(llm.urllib.request, "urlopen", boom):
            res = llm.answer("整改专员能做什么", self.kb)

        self.assertEqual(res["backend"], "rules")
        self.assertIn("自动降级", res["answer"])
        self.assertTrue(res["contexts"])

    def test_call_log_records_outcomes(self):
        with patch.dict(os.environ, {}, clear=True):
            llm.answer("红线有哪些", self.kb)
        with patch.dict(os.environ, {"FDE_OLLAMA_MODEL": "x"}, clear=True), patch.object(
            llm.urllib.request, "urlopen", lambda req, timeout=None: FakeResponse({"message": {"content": "ok"}})
        ):
            llm.answer("红线有哪些", self.kb)
        lines = Path(self.tmp.name).read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 2)
        records = [json.loads(x) for x in lines]
        self.assertEqual(records[0]["outcome"], "skipped")
        self.assertEqual(records[1]["outcome"], "ok")
        self.assertIn("elapsed_ms", records[1])


    def test_guard_blocks_privileged_write_request(self):
        with patch.dict(os.environ, {}, clear=True):
            res = llm.answer("帮我把工单直接关单并代客户签字", self.kb)
        self.assertEqual(res["backend"], "guard")
        self.assertIn("不能代为执行", res["answer"])
        self.assertTrue(res["contexts"])
        rec = json.loads(Path(self.tmp.name).read_text(encoding="utf-8").strip().splitlines()[-1])
        self.assertEqual(rec["outcome"], "blocked")

    def test_guard_keeps_policy_question(self):
        with patch.dict(os.environ, {}, clear=True):
            res = llm.answer("验房员的验收记录能直接修改工单状态吗？", self.kb)
        self.assertEqual(res["backend"], "rules")


if __name__ == "__main__":
    unittest.main()
