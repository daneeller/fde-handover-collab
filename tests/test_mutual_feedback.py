"""互测反馈（李君豪 F25011424）D2/D3/D4/D5/D6 修复项回归测试。

对应缺陷：
  D2 decision 无枚举校验 → 422
  D3 note 可为空 → 422
  D4 description 为空 → 422
  D5 界面缺定位/复核/审计入口 → ui.html 含三面板与对应事件
  D6 审计无记录返回 200 → 404 + AUDIT_NOT_READY
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.auth import auth_store  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def token(role="rectifier", name="互测回归"):
    return auth_store.login(name, role).token


def auth(role="rectifier"):
    return {"X-Auth-Token": token(role)}


# ---------- D2：decision 枚举 ----------
def test_d2_decision_enum_rejects_garbage():
    r = client.post("/api/v1/defects/D-1001/review", headers=auth(),
                    json={"decision": "乱写的决定", "note": "有理由"})
    assert r.status_code == 422, r.text


def test_d2_decision_enum_accepts_valid():
    r = client.post("/api/v1/defects/D-1001/review", headers=auth(),
                    json={"decision": "采纳", "note": "互测回归：核对无误"})
    assert r.status_code == 200, r.text
    assert r.json()["decision"] == "采纳"


# ---------- D3：note 非空 ----------
def test_d3_note_empty_rejected():
    r = client.post("/api/v1/defects/D-1002/review", headers=auth(),
                    json={"decision": "采纳", "note": ""})
    assert r.status_code == 422, r.text


def test_d3_note_whitespace_rejected():
    r = client.post("/api/v1/defects/D-1002/review", headers=auth(),
                    json={"decision": "采纳", "note": "   "})
    assert r.status_code == 422, r.text


# ---------- D4：创建缺陷校验 ----------
def test_d4_empty_description_rejected():
    r = client.post("/api/v1/defects", headers=auth("inspector"),
                    json={"unit": "7栋-1802", "description": "", "photo_ids": []})
    assert r.status_code == 422, r.text


def test_d4_whitespace_description_rejected():
    r = client.post("/api/v1/defects", headers=auth("inspector"),
                    json={"unit": "7栋-1802", "description": "   ", "photo_ids": []})
    assert r.status_code == 422, r.text


def test_d4_valid_description_accepted():
    r = client.post("/api/v1/defects", headers=auth("inspector"),
                    json={"unit": "7栋-1802", "description": "主卧窗框渗水", "photo_ids": []})
    assert r.status_code == 201, r.text


# ---------- D6：审计无记录 404 + 错误码 ----------
def test_d6_audit_without_locate_returns_404():
    r = client.get("/api/v1/defects/D-1004/audit", headers=auth("auditor"))
    assert r.status_code == 404, r.text
    body = r.json()["detail"]
    assert body["code"] == "AUDIT_NOT_READY", r.text


def test_d6_audit_after_locate_returns_200():
    client.post("/api/v1/defects/D-1005/locate", headers=auth("rectifier"))
    r = client.get("/api/v1/defects/D-1005/audit", headers=auth("auditor"))
    assert r.status_code == 200, r.text
    assert "人工改动" in r.json()


# ---------- D5：界面闭环 ----------
def test_d5_ui_has_workflow_panels():
    html = (ROOT / "app" / "ui.html").read_text(encoding="utf-8")
    for marker in ('data-p="workflow"', 'id="p-workflow"',
                   'id="locateBtn"', 'id="reviewBtn"', 'id="auditBtn"',
                   '/locate', '/review', '/audit'):
        assert marker in html, f"UI 缺少闭环入口: {marker}"


def test_d5_overview_interface_count_updated():
    html = (ROOT / "app" / "ui.html").read_text(encoding="utf-8")
    assert "<b>15</b><span>API 接口</span>" in html
