"""可选 LLM 通道：本地 Ollama 调用 + 规则检索降级。

设计约束（与课程边界一致）：
- 默认关闭：未设置 FDE_OLLAMA_MODEL 时只走规则检索，零密钥、零网络。
- 真实调用：设置模型后通过 urllib 调用本机 Ollama /api/chat，不引入第三方依赖。
- 自动降级：模型未启动、超时、返回异常一律退回 RAG 检索，不阻断业务。
- 全程留痕：每次调用（含降级）写入 llm_calls.jsonl，记录后端、耗时、错误原因。
- 输出仍需人工确认，不写回业务系统（f05/f15/f32/f40）。

环境变量：
    FDE_OLLAMA_MODEL   模型名，例如 qwen3.5:0.8b；未设置则纯规则模式
    FDE_OLLAMA_HOST    Ollama 地址，默认 http://127.0.0.1:11434
    FDE_OLLAMA_TIMEOUT 超时秒数，默认 20
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = ROOT / "docs" / "llm_calls.jsonl"


def configured_model() -> Optional[str]:
    """返回配置的模型名；空字符串/未设置均视为未启用。"""
    return (os.environ.get("FDE_OLLAMA_MODEL") or "").strip() or None


def _log(record: Dict[str, Any]) -> None:
    """追加一条调用记录。日志失败不影响业务。"""
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _log_label() -> str:
    """日志路径展示名；测试会把它指向仓库外的临时文件，需容忍。"""
    try:
        return str(LOG_PATH.relative_to(ROOT))
    except ValueError:
        return str(LOG_PATH)


def status() -> Dict[str, Any]:
    """返回当前通道配置状态，不含任何敏感信息。"""
    model = configured_model()
    return {
        "enabled": model is not None,
        "model": model,
        "host": os.environ.get("FDE_OLLAMA_HOST", "http://127.0.0.1:11434"),
        "timeout": _timeout(),
        "log_path": _log_label(),
        "note": "未设置 FDE_OLLAMA_MODEL 时为纯规则模式，不发起任何网络请求。",
    }


def _timeout() -> float:
    try:
        return float(os.environ.get("FDE_OLLAMA_TIMEOUT", "20"))
    except ValueError:
        return 20.0


def _build_prompt(question: str, contexts: list) -> str:
    """构造有依据的提示词：只允许基于给定事实作答，并要求标注事实编号。"""
    snippets = []
    for c in contexts:
        tag = c.get("fact_id") or c.get("section") or c.get("source", "")
        snippets.append("[%s] %s（来源：%s）" % (tag, c.get("text", ""), c.get("source", "")))
    evidence = "\n".join(snippets) or "（无检索命中）"
    return (
        "你是交房缺陷整改协同的辅助助手。严格依据下面的事实片段回答，"
        "不得编造；每个结论后标注方括号中的事实编号。若证据不足，明确说“证据不足，需人工确认”。\n\n"
        "事实片段：\n%s\n\n问题：%s\n\n回答：" % (evidence, question)
    )


def _call_ollama(question: str, contexts: list) -> Dict[str, Any]:
    model = configured_model()
    host = os.environ.get("FDE_OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": _build_prompt(question, contexts)}],
        "stream": False,
        "options": {"temperature": 0.2},
    }).encode("utf-8")
    req = urllib.request.Request(
        host + "/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=_timeout()) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    answer = (body.get("message") or {}).get("content", "").strip()
    if not answer:
        raise ValueError("模型返回空内容")
    return {
        "backend": "ollama",
        "model": model,
        "answer": answer,
        "grounded": True,
        "note": "基于 RAG 检索片段生成，仍需人工确认后方可进入整改流程。",
    }


def answer(question: str, knowledge_base: Any, top_k: int = 5) -> Dict[str, Any]:
    """优先真实模型调用；任何异常都降级为 RAG 检索结果，并留下日志。"""
    started = time.monotonic()
    retrieval = knowledge_base.search(question, top_k)
    model = configured_model()
    record: Dict[str, Any] = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "question": question,
        "model": model,
        "top_k": top_k,
        "corpus_size": retrieval.get("corpus_size"),
        "total_hits": retrieval.get("total_hits"),
    }

    if not model:
        result = {
            "backend": "rules",
            "answer": "（规则模式）未设置 FDE_OLLAMA_MODEL；以下为检索片段，请人工归纳确认。",
            "contexts": retrieval["results"],
            "grounded": True,
            "note": retrieval.get("note", ""),
        }
        record.update(backend="rules", outcome="skipped", reason="model_not_configured")
    else:
        try:
            result = _call_ollama(question, retrieval["results"])
            result["contexts"] = retrieval["results"]
            record.update(backend="ollama", outcome="ok")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            result = {
                "backend": "rules",
                "answer": "（自动降级）模型调用失败；以下为检索片段，请人工归纳确认。",
                "contexts": retrieval["results"],
                "grounded": True,
                "note": "模型不可用，已退回本地 RAG 检索，业务未中断。",
            }
            record.update(backend="rules", outcome="fallback", reason="%s: %s" % (type(exc).__name__, exc))

    record["elapsed_ms"] = round((time.monotonic() - started) * 1000, 2)
    record["answer_backend"] = result["backend"]
    _log(record)
    result["elapsed_ms"] = record["elapsed_ms"]
    result["log_path"] = _log_label()
    return result
