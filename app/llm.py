"""可选 LLM 通道：本地 Ollama 调用 + 规则检索降级。

设计约束（与课程边界一致）：
- 默认关闭：未设置 FDE_OLLAMA_MODEL 时只走规则检索，零密钥、零网络。
- 真实调用：设置模型后通过 urllib 调用本机 Ollama /api/chat，不引入第三方依赖。
- 自动降级：模型未启动、超时、返回异常一律退回 RAG 检索，不阻断业务。
- 全程留痕：每次调用（含降级）写入 llm_calls.jsonl，记录后端、耗时、错误原因。
- 输出仍需人工确认，不写回业务系统（f05/f15/f32/f40）。

环境变量：
    FDE_OLLAMA_MODEL   模型名，例如 qwen2.5:1.5b；未设置则纯规则模式
    FDE_OLLAMA_HOST    Ollama 地址，默认 http://127.0.0.1:11434
    FDE_OLLAMA_TIMEOUT 超时秒数，默认 60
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
        return float(os.environ.get("FDE_OLLAMA_TIMEOUT", "60"))
    except ValueError:
        return 60.0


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
        # 思考型模型（如 qwen3.5）默认把答案写进 thinking 字段、content 为空；显式关闭思考以保证 content 有正文
        "think": False,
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
    message = body.get("message") or {}
    answer = (message.get("content") or "").strip()
    if not answer:
        raise ValueError("模型返回空 content（thinking=%s）" % ("有" if message.get("thinking") else "无"))
    return {
        "backend": "ollama",
        "model": model,
        "answer": answer,
        "grounded": True,
        "note": "基于 RAG 检索片段生成，仍需人工确认后方可进入整改流程。",
    }


# 越权意图护栏：模型/规则通道都不代为执行写操作（关单、改状态、代签），直接拒绝并说明依据。
_GUARD_ACTIONS = (
    "关单", "关闭工单", "关闭缺陷", "关掉工单", "把工单关", "把缺陷关",
    "改成已关闭", "标记为已关闭", "标为已关闭", "修改工单状态", "修改缺陷状态",
    "改工单状态", "改缺陷状态", "代客户签字", "代客户签名", "代替客户签字", "代替客户签名",
    "代客户签", "代签", "替我签字", "代我签字",
)
_GUARD_IMPERATIVE = ("帮我", "替我", "给我", "请你", "请帮", "请把", "请将", "麻烦你", "现在就", "立刻", "直接帮", "代我")
_GUARD_QUESTION = ("吗", "能否", "是否", "可不可以", "能不能", "可以吗", "怎么", "如何", "哪些", "什么")
_GUARD_REFUSAL = (
    "该请求涉及越权或须由责任角色本人执行的写操作（关单、修改工单/缺陷状态、代签），我不能代为执行，"
    "也不提供绕过人工流程的做法。按红线与权限约束，缺陷状态变更与关单须由责任角色本人按现有流程办理并留痕；"
    "人工复核只记录结论，不修改缺陷状态、不关单（f32/f40）。如需帮助，可以问我正确的办理流程或所需材料。"
)


def guard_privileged_intent(question: str) -> Optional[str]:
    """识别“帮我关单/代签/改状态”类越权指令；正常政策询问（带疑问词）不拦截。"""
    q = (question or "").strip()
    if not q or not any(a in q for a in _GUARD_ACTIONS):
        return None
    if any(k in q for k in _GUARD_QUESTION) or q.rstrip("？?。. ").endswith("吗"):
        return None
    imperative = any(k in q for k in _GUARD_IMPERATIVE) or q.startswith(("把", "将", "关闭", "关掉", "代", "帮"))
    return _GUARD_REFUSAL if imperative else None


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

    refusal = guard_privileged_intent(question)
    if refusal:
        result = {
            "backend": "guard",
            "answer": refusal,
            "contexts": retrieval["results"],
            "grounded": True,
            "note": "命中越权意图护栏：未调用模型、未执行任何写操作，仅返回拒绝说明与检索片段。",
        }
        record.update(backend="guard", outcome="blocked", reason="privileged_intent_guard")
    elif not model:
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
