"""
HKDSE 數學自適應刷題系統 — 測試用例

執行方式:
    cd backend
    python -m pytest test_system.py -v
或
    python test_system.py
"""

import json
import uuid
import sys
import os
import tempfile
from datetime import datetime, timedelta, timezone

# Ensure backend is on path
sys.path.insert(0, os.path.dirname(__file__))

# 必須在 import app 之前指定測試庫：app 在 import 時就會連上 DATABASE_URL 並執行遷移，
# 之後再改 SQLALCHEMY_DATABASE_URI 不會生效，drop_all() 會落到真實的 dse_math.db 上。
_TEST_DB_PATH = os.path.join(tempfile.mkdtemp(prefix="dse_test_"), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(_TEST_DB_PATH), "uploads")

from app import app, db, _generate_token
from config import Config

assert Config.SQLALCHEMY_DATABASE_URI.endswith(_TEST_DB_PATH), "測試未使用臨時數據庫，拒絕執行"
assert Config.UPLOAD_FOLDER == os.environ["UPLOAD_FOLDER"], "測試未使用臨時上傳目錄，拒絕執行"
from models import KnowledgeGraph, StudentKnowledgeState, PracticeSession, SessionQuestion, LLMSettings, User, UserQuestion
from adaptive_engine import DSEAdaptiveEngine
from knowledge_graph import KNOWLEDGE_GRAPH, get_topic_by_code, get_unlock_order, can_unlock
from question_bank import get_questions
from werkzeug.security import generate_password_hash


# ════════════════════════════════════════════════════════════════════════
# Fixtures
# ════════════════════════════════════════════════════════════════════════

_TEST_TOKENS = {}  # role -> token

def get_test_client():
    """Create a Flask test client backed by the temporary SQLite database."""
    app.config["TESTING"] = True
    # clear token store
    _TEST_TOKENS.clear()
    with app.app_context():
        db.drop_all()
        db.create_all()
        # Seed knowledge graph
        for topic in KNOWLEDGE_GRAPH:
            db.session.add(KnowledgeGraph(
                code=topic["code"],
                name=topic["name"],
                module=topic["module"],
                parent_code=",".join(topic["parent_codes"]),
            ))
        # Seed users: student id=1 and teacher id=2
        student = User(
            id=1,
            username="test_student",
            password_hash=generate_password_hash("123456"),
            role="student",
            display_name="測試學生",
            is_active=True,
        )
        teacher = User(
            id=2,
            username="test_teacher",
            password_hash=generate_password_hash("123456"),
            role="teacher",
            display_name="測試老師",
            is_active=True,
        )
        db.session.add(student)
        db.session.add(teacher)
        db.session.flush()
        # Generate tokens
        _TEST_TOKENS["student"] = _generate_token(1)
        _TEST_TOKENS["teacher"] = _generate_token(2)
        # Seed default student states (id=1) with ALL topics unlocked
        for topic in KNOWLEDGE_GRAPH:
            db.session.add(StudentKnowledgeState(
                student_id=1, knowledge_code=topic["code"],
                is_unlocked=True, theta_ability=0.0
            ))
        # Also seed teacher states (not strictly needed)
        for topic in KNOWLEDGE_GRAPH:
            db.session.add(StudentKnowledgeState(
                student_id=2, knowledge_code=topic["code"],
                is_unlocked=True, theta_ability=0.0
            ))
        # Seed LLM settings (empty key → uses question bank)
        db.session.add(LLMSettings(
            api_url="https://api.deepseek.com/chat/completions",
            api_key="",
            model_name="deepseek-chat",
        ))
        db.session.commit()
    client = app.test_client()
    # store tokens on client for convenience
    client._student_token = _TEST_TOKENS["student"]
    client._teacher_token = _TEST_TOKENS["teacher"]
    return client

def _auth_headers(role="student"):
    token = _TEST_TOKENS.get(role, "")
    return {"Authorization": f"Bearer {token}"}


def _correct_answer(question_id):
    """正確答案不再隨題目下發，測試直接從數據庫讀取。"""
    with app.app_context():
        sq = db.session.get(SessionQuestion, uuid.UUID(question_id))
        return json.loads(sq.raw_ai_json)["correct_answer"]


def _wrong_answer(question_id):
    return next(iter(sorted({"A", "B", "C", "D"} - {_correct_answer(question_id)})))


def _start(client, code="A-01", count=5, **extra):
    resp = client.post("/api/sessions", json={"knowledge_code": code, "count": count, **extra},
                       headers=_auth_headers("student"))
    assert resp.status_code == 200, resp.get_json()
    sid = resp.get_json()["session_id"]
    qs = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student")).get_json()["questions"]
    return sid, qs


def _answer(client, qid, answer):
    return client.post(f"/api/questions/{qid}/answer", json={"answer": answer},
                       headers=_auth_headers("student")).get_json()


def _current(client, sid):
    """题目逐题下发：返回当前待答题，会话已出完则返回 None。"""
    qs = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student")).get_json()["questions"]
    return next((q for q in qs if q["student_answer"] is None), None)


def _play(client, sid, pick=lambda i, qid: _correct_answer(qid)):
    """逐题作答直到出完；pick(第几题, 题目 id) 返回所选答案。返回按顺序出过的题。"""
    played = []
    while (q := _current(client, sid)) is not None:
        _answer(client, q["id"], pick(len(played), q["id"]))
        played.append(q)
    return played


def _theta(code, student_id=1):
    with app.app_context():
        return StudentKnowledgeState.query.filter_by(student_id=student_id, knowledge_code=code).first().theta_ability


# ════════════════════════════════════════════════════════════════════════
# 测试用例 1: 知识图谱 API 返回正确结构
# ════════════════════════════════════════════════════════════════════════

def test_01_knowledge_graph_returns_correct_structure():
    """验证 /api/knowledge-graph 返回完整知识图谱；新学生只有无前置的知识点处于已解锁。"""
    client = get_test_client()
    resp = client.get("/api/knowledge-graph?student_id=1", headers=_auth_headers("student"))
    assert resp.status_code == 200
    data = resp.get_json()

    # 22 高中知识点（V-01 已隐藏）、16 个初中专项和 35 个教材章节。
    assert len(data) == 73
    assert "V-01" not in {topic["code"] for topic in data}
    consolidation = [topic for topic in data if topic["stage"] == "consolidation"]
    assert len(consolidation) == 35
    assert list(dict.fromkeys(topic["volume"] for topic in consolidation)) == [
        "1A", "1B", "2A", "2B", "3A", "3B",
    ]

    # 每个知识点应有必需字段
    required_fields = {"code", "name", "name_en", "module", "parent_codes",
                       "core_points", "dse_weight", "is_unlocked", "is_passed", "missing_prereqs", "theta"}
    for topic in data:
        missing = required_fields - set(topic.keys())
        assert not missing, f"知识点 {topic.get('code')} 缺少字段: {missing}"

    # 解锁 = 前置全部通过；新学生尚未通过任何知识点
    for topic in data:
        assert topic["is_passed"] is False
        assert topic["is_unlocked"] is (not topic["parent_codes"]), f"{topic['code']} 解锁状态错误"
        assert topic["missing_prereqs"] == topic["parent_codes"]
        assert topic["theta"] == 0.0, f"{topic['code']} 初始 θ 应为 0.0"
        assert topic["confidence"] == "low"

    print("[PASS] 测试1 通过: 知识图谱 API 返回正确结构，解锁状态由前置通过情况决定")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 2: 任意知识点均可自由练习（解锁只作推荐，不硬拦）
# ════════════════════════════════════════════════════════════════════════

def test_02_any_topic_can_create_session():
    """验证任意知识点均可自由创建练习。"""
    client = get_test_client()
    # 尝试创建不同知识点的练习，均应成功
    for code in ["A-01", "A-02", "G-02", "P-01"]:
        resp = client.post("/api/sessions", json={
            "student_id": 1,
            "knowledge_code": code,
            "count": 3,
        }, headers=_auth_headers("student"))
        assert resp.status_code == 200, f"{code} 创建练习应成功，实际 {resp.status_code}"
        data = resp.get_json()
        assert "session_id" in data

    print("[PASS] 测试2 通过: 任意知识点均可自由创建练习")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 3: 创建练习会话并获取题目 (降级到预置题库)
# ════════════════════════════════════════════════════════════════════════

def test_03_create_session_and_get_questions():
    """验证已解锁知识点可创建会话，且返回预置题库题目。"""
    client = get_test_client()

    # 创建会话
    resp = client.post("/api/sessions", json={
        "student_id": 1,
        "knowledge_code": "A-01",
        "count": 5,
    }, headers=_auth_headers("student"))
    assert resp.status_code == 200
    session_data = resp.get_json()
    assert "session_id" in session_data
    assert session_data["status"] == "ACTIVE"
    assert session_data["total_questions"] >= 1

    # 获取题目
    sid = session_data["session_id"]
    resp = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student"))
    assert resp.status_code == 200
    qdata = resp.get_json()
    questions = qdata["questions"]
    assert len(questions) == 1, "题目逐题下发，开始时只出第 1 题"
    assert qdata["total_questions"] == session_data["total_questions"]

    # 每道题应有完整结构，作答前不下发答案、陷阱与解析
    for q in questions:
        assert "question" in q and len(q["question"]) > 0
        assert set(q["options"].keys()) == {"A", "B", "C", "D"}
        assert "correct_answer" not in q
        assert "hkdse_trap" not in q
        assert "solution" not in q
        assert q["student_answer"] is None
        assert q["is_correct"] is None

    # 作答后才返回答案与解析
    _answer(client, questions[0]["id"], _correct_answer(questions[0]["id"]))
    served = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student")).get_json()["questions"]
    q0 = served[0]
    assert q0["correct_answer"] in {"A", "B", "C", "D"}
    assert len(q0["hkdse_trap"]) > 0 and len(q0["solution"]) > 0
    # 答完才出下一题，且下一题同样遮蔽答案
    assert len(served) == 2 and "correct_answer" not in served[1]

    print(f"[PASS] 测试3 通过: 创建会话成功，获得 {len(questions)} 道题")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 4: 答对题目 — IRT θ 值上升
# ════════════════════════════════════════════════════════════════════════

def test_04_correct_answer_increases_theta():
    """验证答对题目后 θ 值增加。"""
    client = get_test_client()

    # 创建会话
    resp = client.post("/api/sessions", json={
        "student_id": 1, "knowledge_code": "A-01", "count": 5,
    }, headers=_auth_headers("student"))
    sid = resp.get_json()["session_id"]

    # 获取题目
    resp = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student"))
    questions = resp.get_json()["questions"]
    q = questions[0]

    # 用正确答案作答
    resp = client.post(f"/api/questions/{q['id']}/answer", json={
        "answer": _correct_answer(q["id"]),
    }, headers=_auth_headers("student"))
    assert resp.status_code == 200
    result = resp.get_json()
    assert result["is_correct"] is True
    assert result["new_theta"] > 0.0, f"答对后 θ 应 > 0，实际: {result['new_theta']}"

    print(f"[PASS] 测试4 通过: 答对后 θ = {result['new_theta']}")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 5: 答错题目 — IRT θ 值下降
# ════════════════════════════════════════════════════════════════════════

def test_05_wrong_answer_decreases_theta():
    """验证答错题目后 θ 值下降。"""
    client = get_test_client()

    # 先通过答对把 θ 提高
    resp = client.post("/api/sessions", json={
        "student_id": 1, "knowledge_code": "A-01", "count": 5,
    }, headers=_auth_headers("student"))
    sid = resp.get_json()["session_id"]
    resp = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student"))
    questions = resp.get_json()["questions"]

    # 答对第一题
    q0 = questions[0]
    client.post(f"/api/questions/{q0['id']}/answer", json={
        "answer": _correct_answer(q0["id"]),
    }, headers=_auth_headers("student"))

    # 答错第二题（答完第一题后才下发）
    q1 = _current(client, sid)
    wrong_answer = _wrong_answer(q1["id"])
    resp = client.post(f"/api/questions/{q1['id']}/answer", json={
        "answer": wrong_answer,
    }, headers=_auth_headers("student"))
    result = resp.get_json()
    assert result["is_correct"] is False
    # θ 应该比答对后的值低
    assert result["new_theta"] < 0.2, f"答错后 θ 应下降，实际: {result['new_theta']}"

    print(f"[PASS] 测试5 通过: 答错后 θ = {result['new_theta']}")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 6: IRT 自适应引擎边界值
# ════════════════════════════════════════════════════════════════════════

def test_06_irt_engine_boundary_values():
    """验证 IRT 引擎的 θ 值被限制在 [-3, +3]。"""
    engine = DSEAdaptiveEngine()

    # 极端情况：连续答对最难的题，θ 不应超过 3.0
    est = engine.estimate_theta_eap([True] * 60, [3.0] * 60, guessings=[0.0] * 60)
    assert 2.5 < est["theta"] <= 3.0, f"θ 不应超过 3.0，实际: {est['theta']}"

    # 极端情况：连续答错最简单的题，θ 不应低于 -3.0
    est = engine.estimate_theta_eap([False] * 60, [-3.0] * 60, guessings=[0.0] * 60)
    assert -3.0 <= est["theta"] < -2.5, f"θ 不应低于 -3.0，实际: {est['theta']}"

    # 没有作答时就是先验
    empty = engine.estimate_theta_eap([], [])
    assert empty["theta"] == 0.0 and empty["se"] == 1.0
    assert abs(sum(empty["density"]) - 1.0) < 1e-9

    # 预期概率应在 (0, 1)
    p = engine.get_expected_score(0.0, 0.0)
    assert 0.4 < p < 0.6, f"θ=b 时 P 应 ≈ 0.5，实际: {p}"

    print(f"[PASS] 测试6 通过: IRT 边界值正确 (θ ∈ [-3, 3])")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 7: 全对评级 EXCELLENT；过关看本章累积的证据（后验把握）
# ════════════════════════════════════════════════════════════════════════

_PASSABLE_BANK = ["moderate"] * 4 + ["demanding"] * 4 + ["very_demanding"] * 4


def test_07_perfect_score_returns_excellent():
    """全部答对返回 EXCELLENT；5 题证据不够不判过关，再答对 5 题才通过并解锁。"""
    client = get_test_client()
    _seed_bank("A-01", _PASSABLE_BANK)

    sid, _ = _start(client, "A-01", 5)
    questions = _play(client, sid)
    resp = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    assert resp.status_code == 200
    result = resp.get_json()
    assert result["action"] == "EXCELLENT"
    assert result["accuracy"] == 100.0
    assert result["correct_count"] == len(questions) == 5
    assert result["passed"] is False and result["pass_blocked_reason"] == "too_few_scored"
    assert result["topic_scored_count"] == 5 and result["min_scored_for_pass"] == 8
    assert 0.5 < result["pass_probability"] < 1.0 and result["pass_required"] == 0.8
    assert "unlocked_next" not in result

    # 证据跨节累积：再答对 5 题 → 本章通过，并解锁前置已满足的子节点（A-02、A-04 只依赖 A-01）
    sid, _ = _start(client, "A-01", 5)
    _play(client, sid)
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert result["topic_scored_count"] == 10
    assert result["passed"] is True and result["pass_probability"] >= 0.8
    assert set(result["unlocked_next"]) == {"A-02", "A-04"}

    print(f"[PASS] 测试7 通过: 全对評級 EXCELLENT；通過把握 {result['pass_probability']}")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 8: 正确率低 → NEEDS_PRACTICE，不过关
# ════════════════════════════════════════════════════════════════════════

def test_08_below_threshold_needs_practice():
    """验证正确率低时返回 NEEDS_PRACTICE，且不过关。"""
    client = get_test_client()

    # 创建会话
    resp = client.post("/api/sessions", json={
        "student_id": 1, "knowledge_code": "A-01", "count": 5,
    }, headers=_auth_headers("student"))
    sid = resp.get_json()["session_id"]

    # 逐题作答，只答对 2/5 = 40%
    _play(client, sid, lambda i, qid: _correct_answer(qid) if i < 2 else _wrong_answer(qid))

    # 完成会话
    resp = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    result = resp.get_json()
    assert result["action"] == "NEEDS_PRACTICE"
    assert result["accuracy"] == 40.0
    assert result["passed"] is False

    print(f"[PASS] 测试8 通过: {result['accuracy']}% 正确率，評級 NEEDS_PRACTICE")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 9: LLM 设置 API (读取 + 更新)
# ════════════════════════════════════════════════════════════════════════

def test_09_llm_settings_crud():
    """验证 LLM 设置的读取与更新。"""
    client = get_test_client()

    # 读取默认设置
    resp = client.get("/api/settings/llm", headers=_auth_headers("teacher"))
    assert resp.status_code == 200
    settings = resp.get_json()
    assert settings["model_name"] == "deepseek-chat"
    assert settings["has_key"] is False

    # 更新设置
    resp = client.post("/api/settings/llm", json={
        "api_url": "https://api.openai.com/v1/chat/completions",
        "api_key": "sk-test-key-12345",
        "model_name": "gpt-4o",
    }, headers=_auth_headers("teacher"))
    assert resp.status_code == 200
    assert resp.get_json()["message"] == "設置已更新"

    # 验证更新
    resp = client.get("/api/settings/llm", headers=_auth_headers("teacher"))
    settings = resp.get_json()
    assert settings["model_name"] == "gpt-4o"
    assert settings["has_key"] is True
    assert "****" in settings["api_key"], "API Key 应被遮蔽显示"

    print("[PASS] 测试9 通过: LLM 设置读取与更新正常")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 10: 知识图谱 DAG 拓扑排序与依赖检查
# ════════════════════════════════════════════════════════════════════════

def test_10_knowledge_graph_dag_integrity():
    """验证知识图谱 DAG 完整性：拓扑排序、依赖检查。"""
    # 拓扑排序应涵盖所有已登记的节点
    order = get_unlock_order()
    assert set(order) == {topic["code"] for topic in KNOWLEDGE_GRAPH}
    # 新节点的前置：线性规划依赖一次不等式与直线，圆的基本性质依赖三角形
    assert order.index("A-06") < order.index("A-07") and order.index("G-01") < order.index("A-07")
    assert order.index("G-05") < order.index("G-06") and order.index("A-02") < order.index("A-09")

    # A-01 (无前置) 应排在 A-02 (前置 A-01) 之前
    assert order.index("A-01") < order.index("A-02"), "A-01 应在 A-02 之前"

    # G-02 (前置 G-01, A-02) 应排在两者之后
    assert order.index("G-01") < order.index("G-02"), "G-01 应在 G-02 之前"
    assert order.index("A-02") < order.index("G-02"), "A-02 应在 G-02 之前"

    # S-03 应在 S-02 之后
    assert order.index("S-02") < order.index("S-03"), "S-02 应在 S-03 之前"

    # can_unlock 检查
    assert can_unlock("A-01", set()) is True, "A-01 无前置，应可直接解锁"
    assert can_unlock("A-02", {"A-01"}) is True, "A-01 已解锁时 A-02 应可解锁"
    assert can_unlock("A-02", set()) is False, "A-01 未解锁时 A-02 不应解锁"
    assert can_unlock("G-02", {"G-01"}) is False, "A-02 未解锁时 G-02 不应解锁"
    assert can_unlock("G-02", {"G-01", "A-02"}) is True, "G-01+A-02 已解锁时 G-02 应可解锁"

    print(f"[PASS] 测试10 通过: DAG 拓扑排序 = {order}")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 11: 错题重练只作练习 —— 不更新 θ、不判定过关
# ════════════════════════════════════════════════════════════════════════

def test_11_retry_session_is_practice_only():
    client = get_test_client()
    sid, qs = _start(client, "A-01", 5)
    _play(client, sid, lambda i, qid: _wrong_answer(qid))
    client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    theta_before = _theta("A-01")

    resp = client.post(f"/api/sessions/{sid}/retry-wrong", headers=_auth_headers("student"))
    retry = resp.get_json()
    assert retry["session_type"] == "retry"
    while (q := _current(client, retry["session_id"])) is not None:
        assert q["scored"] is False
        r = _answer(client, q["id"], _correct_answer(q["id"]))
        assert r["scored"] is False and r["theta_gain"] == 0.0
    result = client.post(f"/api/sessions/{retry['session_id']}/complete", headers=_auth_headers("student")).get_json()

    assert result["accuracy"] == 100.0
    assert result["passed"] is False and result["pass_blocked_reason"] == "retry"
    assert "unlocked_next" not in result
    assert _theta("A-01") == theta_before
    with app.app_context():
        assert StudentKnowledgeState.query.filter_by(student_id=1, knowledge_code="A-01").first().is_passed is False
    print("[PASS] 测试11 通过: 错题重练不更新 θ、不解锁")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 12: 重复提交不重复计 θ；已结束会话拒绝作答
# ════════════════════════════════════════════════════════════════════════

def test_12_duplicate_submit_and_completed_session():
    client = get_test_client()
    sid, qs = _start(client, "A-01", 5)
    q = qs[0]
    first = _answer(client, q["id"], _correct_answer(q["id"]))
    theta_after_first = _theta("A-01")
    again = _answer(client, q["id"], _correct_answer(q["id"]))
    switched = _answer(client, q["id"], _wrong_answer(q["id"]))
    assert again["already_answered"] is True and switched["already_answered"] is True
    assert switched["is_correct"] is True, "首次作答结果不应被覆盖"
    assert _theta("A-01") == theta_after_first
    assert first["new_theta"] == round(theta_after_first, 2)

    # 未下发的题（已预存的补位题）不能越过当前题提前作答
    nxt = _current(client, sid)
    with app.app_context():
        later = SessionQuestion.query.filter(
            SessionQuestion.session_id == uuid.UUID(sid),
            SessionQuestion.order_index > nxt["order_index"],
        ).first()
        later_id = str(later.id)
    resp = client.post(f"/api/questions/{later_id}/answer", json={"answer": "A"}, headers=_auth_headers("student"))
    assert resp.status_code == 409

    client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    resp = client.post(f"/api/questions/{nxt['id']}/answer", json={"answer": "A"}, headers=_auth_headers("student"))
    assert resp.status_code == 409
    print("[PASS] 测试12 通过: 重复提交与已结束会话均被拦截")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 13: total_questions = 实际下发题数；计分题不足不判定过关
# ════════════════════════════════════════════════════════════════════════

def test_13_total_questions_matches_served():
    client = get_test_client()
    sid, qs = _start(client, "A-03", 5)   # 预置题库 A-03 只有 3 题
    qs = _play(client, sid)
    assert len(qs) == 3
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert result["total_questions"] == 3
    # 3 题全对：正确率 100%，但证据不足，不判过关
    assert result["accuracy"] == 100.0 and result["passed"] is False
    assert result["pass_blocked_reason"] == "too_few_scored" and result["topic_scored_count"] == 3

    # 提前结束：只计已出的题，未出的补位题不算错
    sid, qs = _start(client, "A-03", 3)
    _answer(client, qs[0]["id"], _correct_answer(qs[0]["id"]))
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert result["total_questions"] == 2 and len(result["answers"]) == 2

    sid, qs = _start(client, "A-03", 2)
    _play(client, sid)
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert result["passed"] is False and result["pass_blocked_reason"] == "too_few_scored"
    assert result["topic_scored_count"] == 3, "同样的 3 道题反复做，证据不会叠加"
    print("[PASS] 测试13 通过: 正确率按实际题数计算；重做不叠加证据")


def _seed_bank(code, levels, question_type="真題"):
    """Seed approved bank questions; returns {question text: level}."""
    seeded = {}
    with app.app_context():
        for i, lvl in enumerate(levels):
            text_ = f"{code} {lvl} #{i}"
            db.session.add(UserQuestion(
                student_id=2, knowledge_code=code, is_approved=True, question_type=question_type,
                raw_ai_json=json.dumps({
                    "question": text_, "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                    "correct_answer": "A", "hkdse_trap": "t", "solution": "s", "difficulty": lvl,
                }, ensure_ascii=False),
            ))
            seeded[text_] = lvl
        db.session.commit()
    return seeded


# ════════════════════════════════════════════════════════════════════════
# 测试用例 14: 题库按 b* 选题（θ=0 → b*≈-0.31 → 优先 moderate）
# ════════════════════════════════════════════════════════════════════════

def test_14_bank_selection_follows_target_difficulty():
    client = get_test_client()
    seeded = _seed_bank("G-01", ["very_demanding"] * 4 + ["easy"] * 4 + ["moderate"] * 3 + ["demanding"] * 3)
    with app.app_context():   # 难题被做错最多次 —— 旧逻辑会优先选它们
        for uq in UserQuestion.query.filter_by(knowledge_code="G-01").all():
            if "very_demanding" in uq.raw_ai_json:
                uq.times_wrong = 50
        db.session.commit()

    # 每题按当时的 θ 选：首题 θ=0 → moderate；答错 θ 下降，下一题不会是做错最多次的难题
    sid, qs = _start(client, "G-01", 3)
    assert [seeded[q["question"]] for q in qs] == ["moderate"]
    levels = [seeded[q["question"]] for q in _play(client, sid, lambda i, qid: _wrong_answer(qid))]
    assert len(levels) == 3 and "very_demanding" not in levels, levels
    sid, qs = _start(client, "G-01", 6)
    assert seeded[qs[0]["question"]] in ("moderate", "easy")
    assert len(_play(client, sid)) == 6
    print("[PASS] 测试14 通过: 按难度接近 b* 选题")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 15: AI 题进入待审队列、只作练习不计分
# ════════════════════════════════════════════════════════════════════════

def test_15_ai_questions_are_unscored_and_queued():
    import app as app_module
    client = get_test_client()
    with app.app_context():
        LLMSettings.query.first().api_key = "test-key"
        db.session.commit()

    def fake_generate(self, code, name, points, difficulty, count, lang="zh-HK", examples=None):
        return [{"question": f"AI {i}", "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                 "correct_answer": "B", "hkdse_trap": "t", "solution": "s"} for i in range(count)]

    original = app_module.LLMService.generate_questions
    app_module.LLMService.generate_questions = fake_generate
    try:
        sid, _ = _start(client, "M-01", 6)   # 预置题库 4 题 + AI 2 题（建会话时生成）
    finally:
        app_module.LLMService.generate_questions = original

    qs = []
    while (q := _current(client, sid)) is not None:
        theta0 = _theta("M-01")
        if q["question"].startswith("AI "):
            r = _answer(client, q["id"], "B")
            assert r["is_correct"] is True and r["scored"] is False
            assert _theta("M-01") == theta0
        else:
            _answer(client, q["id"], _correct_answer(q["id"]))
        qs.append(q)

    ai = [q for q in qs if q["question"].startswith("AI ")]
    assert len(qs) == 6 and len(ai) == 2
    assert all(q["scored"] is False for q in ai)
    assert all(q["scored"] is True for q in qs if q not in ai)

    with app.app_context():
        pending = UserQuestion.query.filter_by(knowledge_code="M-01", is_approved=False).all()
        assert len(pending) == 2
        assert all(p.student_id == 2 for p in pending), "待审题应归属教师，才会出现在题库管理"
        assert all("unreviewed" not in p.raw_ai_json for p in pending)

    teacher_list = client.get("/api/user-questions?is_approved=false", headers=_auth_headers("teacher")).get_json()
    assert teacher_list["total"] == 2
    assert {i["knowledge_code"] for i in teacher_list["items"]} == {"M-01"}
    print("[PASS] 测试15 通过: AI 题不计分且进入待审队列")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 16: θ 的后验估计无偏、能跟踪进步、报告的 SE 可信
# ════════════════════════════════════════════════════════════════════════

def test_16_theta_update_is_unbiased():
    import random
    engine = DSEAdaptiveEngine()
    anchors = (-1.3, -0.3, 0.6, 1.6)
    for true in (1.0, -1.0):
        finals = []
        for seed in range(40):
            rng = random.Random(seed)
            bs = [rng.choice(anchors) for _ in range(150)]
            xs = [rng.random() < engine.get_expected_score(true, b, 1.0, 0.25) for b in bs]
            finals.append(engine.estimate_theta_eap(xs, bs, guessings=[0.25] * 150)["theta"])
        mean = sum(finals) / len(finals)
        assert abs(mean - true) < 0.15, f"真实 θ={true} 时估计均值 {mean:.3f} 偏差过大"

    # 能力提高后：近期加权的估计跟得上，不加权的估计被旧作答拖住
    rng = random.Random(7)
    bs = [rng.choice(anchors) for _ in range(160)]
    xs = [rng.random() < engine.get_expected_score(-1.0 if i < 100 else 1.5, b, 1.0, 0.25) for i, b in enumerate(bs)]
    flat = engine.estimate_theta_eap(xs, bs, guessings=[0.25] * 160)["theta"]
    recent = engine.estimate_theta_eap(xs, bs, guessings=[0.25] * 160, recency=0.98)["theta"]
    assert recent > flat + 0.3, (flat, recent)

    # 报告的 SE 要和实际误差相符：|误差| < 1 SE 的比例应接近 68%
    rng = random.Random(1)
    inside = 0
    for _ in range(300):
        true = rng.gauss(0, 1)
        bs = [rng.choice(anchors) for _ in range(20)]
        xs = [rng.random() < engine.get_expected_score(true, b, 1.0, 0.25) for b in bs]
        est = engine.estimate_theta_eap(xs, bs, guessings=[0.25] * 20)
        inside += abs(est["theta"] - true) < est["se"]
    assert 0.60 < inside / 300 < 0.76, inside / 300
    print("[PASS] 测试16 通过: θ 估计无偏、能跟踪进步、SE 可信")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 17: 解锁要求所有前置都「已通过」
# ════════════════════════════════════════════════════════════════════════

def _pass_topic(client, code):
    """题库够用时，一节连续答对 10 题即可通过。"""
    _seed_bank(code, _PASSABLE_BANK)
    sid, _ = _start(client, code, 10)
    _play(client, sid)
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert result["passed"] is True, result
    return result


def test_17_unlock_requires_all_parents_passed():
    client = get_test_client()
    kg = lambda: {t["code"]: t for t in client.get("/api/knowledge-graph", headers=_auth_headers("student")).get_json()}

    result = _pass_topic(client, "G-01")
    assert "G-02" not in result["unlocked_next"], "G-02 还需要 A-02 通过"
    assert kg()["G-02"]["is_unlocked"] is False
    assert kg()["G-02"]["missing_prereqs"] == ["A-02"]

    _pass_topic(client, "A-01")
    result = _pass_topic(client, "A-02")
    assert "G-02" in result["unlocked_next"]
    topics = kg()
    assert topics["G-02"]["is_unlocked"] is True and topics["A-02"]["is_passed"] is True
    assert topics["A-02"]["answered_count"] == 10 and topics["A-02"]["se"] < 1.0
    assert topics["A-04"]["mastery"] == 0.0, "刚解锁、未作答的章节不应显示掌握度"
    dash = client.get("/api/dashboard", headers=_auth_headers("student")).get_json()
    with app.app_context():
        expected = [s.theta_ability for s in StudentKnowledgeState.query.filter_by(student_id=1).all()
                    if s.knowledge_code in ("G-01", "A-01", "A-02")]
    assert dash["avg_theta"] == round(sum(expected) / 3, 2), "平均 θ 只应计入有作答的章节"
    print("[PASS] 测试17 通过: 前置全部通过才解锁")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 18: 题目 b 的 MAP 校准随作答数增加从锚点收敛到真实值
# ════════════════════════════════════════════════════════════════════════

def test_18_item_calibration_converges_to_true_b():
    import random
    engine = DSEAdaptiveEngine()
    for anchor, true_b in ((-0.3, 1.0), (0.6, -1.0)):   # 标签低估 / 高估各一例
        errors = []
        for n in (30, 100, 300):
            errs = []
            for seed in range(30):
                rng = random.Random(seed)
                thetas = [rng.uniform(true_b - 1, true_b + 1) for _ in range(n)]
                xs = [rng.random() < engine.get_expected_score(t, true_b, 1.0, 0.25) for t in thetas]
                est = engine.estimate_b_map(xs, thetas, prior_mean=anchor, prior_sd=0.5)
                errs.append(abs(est["b"] - true_b))
            errors.append(sum(errs) / len(errs))
        assert errors[0] < abs(anchor - true_b), f"锚点 {anchor} → 真值 {true_b}：校准没有离开锚点 {errors}"
        assert errors[0] > errors[1] > errors[2], f"误差应随作答数递减 {errors}"
        assert errors[2] < 0.25, f"300 次作答后误差 {errors[2]:.3f} 过大"
    # 没有作答时就是锚点
    assert engine.estimate_b_map([], [], prior_mean=0.6)["b"] == 0.6
    print("[PASS] 测试18 通过: b 校准从锚点向真实值收敛")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 19: 题库校准 —— 计分作答够阈值才写回，标签不变，选题/作答用校准 b
# ════════════════════════════════════════════════════════════════════════

def _seed_answers(uq_text, code, student_ids, correct, theta=0.5, session_type="normal", unreviewed=False):
    """Record one answered session per student on the bank question whose stem is uq_text."""
    with app.app_context():
        uq = next(u for u in UserQuestion.query.filter_by(knowledge_code=code).all()
                  if json.loads(u.raw_ai_json)["question"] == uq_text)
        qd = dict(json.loads(uq.raw_ai_json), user_question_id=str(uq.id))
        if unreviewed:
            qd["unreviewed"] = True
        for i, sid in enumerate(student_ids):
            ps = PracticeSession(student_id=sid, knowledge_code=code, initial_theta=theta,
                                 status="COMPLETED", session_type=session_type, total_questions=1)
            db.session.add(ps)
            db.session.flush()
            db.session.add(SessionQuestion(
                session_id=ps.session_id, order_index=1, question_difficulty=uq.difficulty_b,
                raw_ai_json=json.dumps(qd, ensure_ascii=False), student_answer="A",
                is_correct=correct(i), theta_before=theta, answered_at=datetime.now(timezone.utc),
            ))
        db.session.commit()
        return str(uq.id)


def test_19_bank_calibration_writes_back_and_is_used():
    import app as app_module
    client = get_test_client()
    code = "G-01"
    _seed_bank(code, ["moderate", "moderate"])
    _seed_bank("A-01", ["moderate"])
    with app.app_context():   # 未审核的题不参与校准
        UserQuestion.query.filter_by(knowledge_code="A-01").first().is_approved = False
        db.session.commit()

    students = list(range(100, 130))
    guessing = lambda i: i % 4 == 0          # θ=0.5 的学生只有 ~25% 答对 → 这题远比 moderate 难
    hard_id = _seed_answers(f"{code} moderate #0", code, students, guessing)
    _seed_answers(f"{code} moderate #0", code, students[:5], lambda i: True)          # 同一学生再做：不计
    _seed_answers(f"{code} moderate #0", code, range(200, 240), lambda i: True, session_type="retry")
    _seed_answers(f"{code} moderate #0", code, range(300, 340), lambda i: True, unreviewed=True)
    _seed_answers(f"{code} moderate #0", code, [2] * 1, lambda i: True)              # 教师作答：不计
    few_id = _seed_answers(f"{code} moderate #1", code, range(400, 409), lambda i: False)  # 9 人 < 阈值
    _seed_answers("A-01 moderate #0", "A-01", range(500, 530), lambda i: False)

    assert client.post("/api/user-questions/calibrate", headers=_auth_headers("student")).status_code == 403
    resp = client.post("/api/user-questions/calibrate", json={}, headers=_auth_headers("teacher"))
    assert resp.status_code == 200
    summary = resp.get_json()
    assert summary["total"] == 2 and summary["calibrated"] == 1 and summary["insufficient"] == 1

    with app.app_context():
        hard = db.session.get(UserQuestion, uuid.UUID(hard_id))
        few = db.session.get(UserQuestion, uuid.UUID(few_id))
        unapproved = UserQuestion.query.filter_by(knowledge_code="A-01").first()
        assert hard.calibration_n == 30, "重练、未审核、教师、重复作答都不应计入"
        assert hard.difficulty_b_calibrated > -0.3 + 0.8, hard.difficulty_b_calibrated
        assert hard.difficulty_level == "moderate" and hard.difficulty_b == -0.3, "标签与锚点 b 不变"
        assert few.calibration_n == 9 and few.difficulty_b_calibrated is None, "样本不足不写回"
        assert unapproved.difficulty_b_calibrated is None and not unapproved.calibration_n
        hard_b = hard.difficulty_b_calibrated

    # 重复校准结果不变（每次都从锚点先验重算，不累积漂移）
    with app.app_context():
        app_module.calibrate_question_difficulty()
        assert db.session.get(UserQuestion, uuid.UUID(hard_id)).difficulty_b_calibrated == hard_b

    items = {i["id"]: i for i in client.get(f"/api/user-questions?knowledge_code={code}",
                                            headers=_auth_headers("teacher")).get_json()["items"]}
    assert items[hard_id]["difficulty_b_calibrated"] == hard_b and items[hard_id]["calibration_n"] == 30
    assert items[few_id]["difficulty_b_calibrated"] is None and items[few_id]["calibration_n"] == 9

    # θ=0 → b*≈-0.31：两题标签相同，但校准后难题排到后面，且作答时用校准 b
    sid, _ = _start(client, code, 2)
    qs = _play(client, sid)
    assert [q["question"] for q in qs] == [f"{code} moderate #1", f"{code} moderate #0"]
    assert qs[0]["question_difficulty"] == -0.3 and qs[1]["question_difficulty"] == hard_b
    print("[PASS] 测试19 通过: 校准写回、阈值与排除规则、选题使用校准 b")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 20: 作答时记录答题前的 θ（供校准使用）
# ════════════════════════════════════════════════════════════════════════

def test_20_answer_records_theta_before():
    client = get_test_client()
    sid, qs = _start(client, "A-01", 2)
    r1 = _answer(client, qs[0]["id"], _correct_answer(qs[0]["id"]))
    qs.append(_current(client, sid))   # 第二题答完第一题才下发
    _answer(client, qs[1]["id"], _wrong_answer(qs[1]["id"]))
    with app.app_context():
        t1 = db.session.get(SessionQuestion, uuid.UUID(qs[0]["id"])).theta_before
        t2 = db.session.get(SessionQuestion, uuid.UUID(qs[1]["id"])).theta_before
    assert t1 == 0.0
    assert t2 > 0.0 and round(t2, 2) == r1["new_theta"], "第二题应记录第一题更新后的 θ"
    print("[PASS] 测试20 通过: 作答记录答题前 θ")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 21: 逐题自适应 —— 连续答对下一题变难，连续答错下一题变易
# ════════════════════════════════════════════════════════════════════════

def _seed_bank_b(code):
    """细粒度 b 的已审核题：-2.0…2.0 每 0.02 一题，比 θ 每步的变化（≈0.08 起）更细。
    跳过 0：b=0 会被当作未设置而回落到档位锚点。"""
    with app.app_context():
        for k in range(-100, 101):
            if k == 0:
                continue
            b = round(k * 0.02, 2)
            db.session.add(UserQuestion(
                student_id=2, knowledge_code=code, is_approved=True, question_type="真題",
                raw_ai_json=json.dumps({
                    "question": f"{code} b={b}", "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                    "correct_answer": "A", "hkdse_trap": "t", "solution": "s", "difficulty_b": b,
                }),
            ))
        db.session.commit()


def test_21_next_question_follows_updated_theta():
    client = get_test_client()
    count = 6
    for code, pick, rising in (("A-02", _correct_answer, True), ("A-04", _wrong_answer, False)):
        _seed_bank_b(code)
        sid, first = _start(client, code, count)
        assert len(first) == 1
        played = _play(client, sid, lambda i, qid: pick(qid))
        bs = [q["question_difficulty"] for q in played]
        assert len(bs) == count, bs
        steps = list(zip(bs, bs[1:]))
        if rising:
            assert all(b2 > b1 for b1, b2 in steps), f"连续答对时 b 应逐题上升: {bs}"
        else:
            assert all(b2 < b1 for b1, b2 in steps), f"连续答错时 b 应逐题下降: {bs}"
        result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
        assert result["total_questions"] == count
    print("[PASS] 测试21 通过: 下一题难度随更新后的 θ 变化")


# ════════════════════════════════════════════════════════════════════════
# 主入口
# ════════════════════════════════════════════════════════════════════════

# ════════════════════════════════════════════════════════════════════════
# 测试用例 22–25: 导入 DSE 统一题库（LaTeX 源，中英两版）
# ════════════════════════════════════════════════════════════════════════

_UNIFIED_ITEMS = r"""
\begin{enumerate}[label=\Alph*.]
  \item $1$ .
  \item $2$ .
  \item $3$ .
  \item $4$ .
\end{enumerate}"""


def _unified_fixture():
    """最小化的外部题库目录：一题中英两版（含 I/II/III 列表、题号前缀、配图、TikZ），外加一条 CE 题。"""
    root = tempfile.mkdtemp(prefix="dseu_src_")
    os.makedirs(os.path.join(root, "attachments", "DSE-2015-P2-Q07"))
    with open(os.path.join(root, "attachments", "DSE-2015-P2-Q07", "q7_fig_en.png"), "wb") as f:
        f.write(b"\x89PNG fake")
    base = {
        "paperType": "卷二", "difficultyBasis": "答对率分档(≥75/55–74/35–54/<35)", "correctAnswer": "C",
        "difficulty": "2b", "knowledgePoints": ["因式分解", "多项式运算与展开"], "solutionText": "答案：\\textbf{C}",
        "tags": ["2015", "答对率:41%"],
    }
    roman = "\\begin{enumerate}[label=\\Roman*., itemsep=2pt]\n  \\item $x>0$\n  \\item $y>0$\n\\end{enumerate}\n"
    records = [
        dict(base, id="DSE-2015-P2-Q07", language="eng",
             questionText="7. \\quad Which of the following are true?\n\n" + roman
             + "\\includegraphics[width=0.8\\linewidth]{DSE-2015-P2-Q07/q7_fig_en.png}\n\n"
             + "\\begin{tikzpicture}\\draw (0,0)--(1,1);\\end{tikzpicture}\n" + _UNIFIED_ITEMS),
        dict(base, id="DSE-2015-P2-Q07-TC", language="chi",
             questionText="下列哪些正確？\n\n" + roman + _UNIFIED_ITEMS),
        dict(base, id="CE-1990-P2-Q01", language="eng", difficultyBasis="CE 无全港答对率数据，暂未定级",
             questionText="CE" + _UNIFIED_ITEMS),
    ]
    with open(os.path.join(root, "questions.json"), "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False)
    return root


def _fake_tikz(source, svg_path):
    with open(svg_path, "w") as f:
        f.write("<svg xmlns='http://www.w3.org/2000/svg' width='200pt' height='100pt'></svg>")
    return None


def test_22_import_unified_bank():
    import import_unified_bank as imp
    client = get_test_client()
    src = _unified_fixture()

    report = imp.run(src, dry_run=True, compile_fn=_fake_tikz)
    assert "可導入：2" in report
    with app.app_context():
        assert UserQuestion.query.count() == 0, "预演不应写库"

    report = imp.run(src, compile_fn=_fake_tikz)
    assert "新增：2；更新：0" in report
    with app.app_context():
        rows = {uq.language: uq for uq in UserQuestion.query.filter_by(source_label=imp.SOURCE_LABEL).all()}
        assert set(rows) == {"zh-HK", "en"}
        en, zh = rows["en"], rows["zh-HK"]
        assert en.pair_key == zh.pair_key == "DSE-2015-P2-Q07"
        assert en.knowledge_code == "A-01" and en.question_type == "真題" and en.is_approved
        assert en.exam_year == "2015" and en.question_number == "Q7" and en.student_id == 2
        # 档位标签不变；b 由全港答对率 41% 换算，比偏难档的锚点 0.6 更难
        rate_b = round(DSEAdaptiveEngine().b_from_correct_rate(0.41), 2)
        assert en.difficulty_level == "demanding" and en.difficulty_b == zh.difficulty_b == rate_b
        assert 1.0 < rate_b < 1.8
        d = json.loads(en.raw_ai_json)
        assert d["difficulty_b"] == rate_b and d["difficulty"] == "demanding"
        assert d["format"] == "latex" and d["correct_answer"] == "C" and d["hk_correct_rate"] == 41
        assert d["options"] == {"A": "$1$ .", "B": "$2$ .", "C": "$3$ .", "D": "$4$ ."}
        assert d["question"].startswith("Which of the following"), "题号前缀应去掉"
        assert "\\Roman*." in d["question"], "I/II/III 列表留在题干"
        assert "tikzpicture" not in d["question"]
        files = json.loads(en.image_filenames)
        assert len(files) == 2 and any(f.endswith(".svg") for f in files)
        for name in files:
            assert "{" + name + "}" in d["question"]
            assert os.path.exists(os.path.join(Config.UPLOAD_FOLDER, name))
        assert d["source_knowledge_points"] == ["因式分解", "多项式运算与展开"]

    report = imp.run(src, compile_fn=_fake_tikz)
    assert "新增：0；更新：2" in report, "重复导入只更新不新增"
    with app.app_context():
        assert UserQuestion.query.filter_by(source_label=imp.SOURCE_LABEL).count() == 2

    # 题目接口带上 format，供前端选 MathJax 渲染
    sid, qs = _start(client, "A-01", 1, lang="en")
    assert qs[0]["format"] == "latex"
    print("[PASS] 测试22 通过: 统一题库导入（拆选项、配图、TikZ、幂等）")


def test_23_session_language_filter():
    import import_unified_bank as imp
    client = get_test_client()
    imp.run(_unified_fixture(), compile_fn=_fake_tikz)
    _seed_bank("A-01", ["moderate"])   # 旧题不分语言，两种界面都可以出

    for lang, expected in (("en", "Which of the following are true?"), ("zh-HK", "下列哪些正確？")):
        sid, _ = _start(client, "A-01", 2, lang=lang)   # 题库 2 题（导入题 + 旧题）
        stems = [q["question"] for q in _play(client, sid)]
        assert len(stems) == 2, stems
        assert any(s_.startswith(expected) for s_ in stems)
        assert "A-01 moderate #0" in stems
        assert not any(s_.startswith("Which" if lang == "zh-HK" else "下列") for s_ in stems), "不出另一种语言版本"
    print("[PASS] 测试23 通过: 按界面语言出题")


def test_24_pair_counts_as_seen_across_languages():
    import import_unified_bank as imp
    import app as app_module
    get_test_client()
    imp.run(_unified_fixture(), compile_fn=_fake_tikz)
    with app.app_context():
        rows = {uq.language: uq for uq in UserQuestion.query.filter_by(source_label=imp.SOURCE_LABEL).all()}
        seen = app_module._question_keys(app_module._bank_question_dict(rows["zh-HK"]))
        assert app_module._is_seen(rows["en"], seen), "做过中文版，英文版也算做过"
        assert not app_module._is_seen(rows["en"], {"some-other-id"})
    print("[PASS] 测试24 通过: 中英两版互认已做")


def test_25_calibration_pools_language_versions():
    import import_unified_bank as imp
    import app as app_module
    get_test_client()
    imp.run(_unified_fixture(), compile_fn=_fake_tikz)
    with app.app_context():
        rows = {uq.language: uq for uq in UserQuestion.query.filter_by(source_label=imp.SOURCE_LABEL).all()}
        stems = {lang: json.loads(uq.raw_ai_json)["question"] for lang, uq in rows.items()}
    _seed_answers(stems["en"], "A-01", range(100, 106), lambda i: False)
    _seed_answers(stems["zh-HK"], "A-01", range(200, 206), lambda i: False)
    with app.app_context():
        summary = app_module.calibrate_question_difficulty(min_n=10)
        assert summary["calibrated"] == 2, "两版各 6 人，合并后 12 人达到阈值"
        en = UserQuestion.query.filter_by(language="en").first()
        zh = UserQuestion.query.filter_by(language="zh-HK").first()
        assert en.calibration_n == zh.calibration_n == 12
        assert en.difficulty_b_calibrated == zh.difficulty_b_calibrated > 0.6
    print("[PASS] 测试25 通过: 中英两版合并校准")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 26–31: 账号安全（令牌入库、锁定、改密码、删除学生、导出确认）
# ════════════════════════════════════════════════════════════════════════

def _login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_26_tokens_persist_expire_and_logout():
    from models import AuthToken
    client = get_test_client()
    r = _login(client, "test_student", "123456")
    assert r.status_code == 200
    tok = r.get_json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    with app.app_context():
        assert AuthToken.query.count() == 3, "令牌存数据库（重启不丢、多进程共享）"
        assert all(len(t.token_hash) == 64 and t.token_hash != tok for t in AuthToken.query.all()), "只存哈希"
    assert client.get("/api/auth/profile", headers=h).status_code == 200

    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/profile", headers=h).status_code == 401, "注销后令牌失效"

    tok = _login(client, "test_student", "123456").get_json()["token"]
    with app.app_context():
        import app as app_module
        row = db.session.get(AuthToken, app_module._hash_token(tok))
        row.expires_at = app_module._utcnow() - timedelta(minutes=1)
        db.session.commit()
    r = client.get("/api/auth/profile", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 401 and r.get_json()["code"] == "AUTH_REQUIRED", "过期令牌失效"
    print("[PASS] 测试26 通过: 令牌入库、过期与注销")


def test_27_login_lockout():
    client = get_test_client()
    for _ in range(5):
        assert _login(client, "test_student", "wrong-pass1").status_code == 401
    r = _login(client, "test_student", "123456")
    assert r.status_code == 429, "连续失败 5 次后锁定，正确密码也不行"
    assert _login(client, "nobody", "x").status_code == 401, "不存在的用户名同样只回 401"
    with app.app_context():
        u = User.query.filter_by(username="test_student").first()
        u.locked_until = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
        db.session.commit()
    assert _login(client, "test_student", "123456").status_code == 200, "锁定到期后可登录"
    print("[PASS] 测试27 通过: 登录失败锁定")


def test_28_change_password_and_forced_change():
    client = get_test_client()
    with app.app_context():
        User.query.filter_by(username="test_teacher").first().must_change_password = True
        db.session.commit()
    tok_a = _login(client, "test_teacher", "123456").get_json()
    assert tok_a["user"]["must_change_password"] is True
    ha = {"Authorization": f"Bearer {tok_a['token']}"}
    tok_b = _login(client, "test_teacher", "123456").get_json()["token"]
    hb = {"Authorization": f"Bearer {tok_b}"}

    r = client.get("/api/auth/students", headers=ha)
    assert r.status_code == 403 and r.get_json()["code"] == "MUST_CHANGE_PASSWORD"
    assert client.get("/api/auth/profile", headers=ha).status_code == 200

    bad = [("wrong", "abcd1234"), ("123456", "short1"), ("123456", "allletters"), ("123456", "12345678")]
    for old, new in bad:
        assert client.post("/api/auth/password", json={"old_password": old, "new_password": new},
                           headers=ha).status_code == 400, (old, new)
    r = client.post("/api/auth/password", json={"old_password": "123456", "new_password": "newpass88"}, headers=ha)
    assert r.status_code == 200 and r.get_json()["user"]["must_change_password"] is False
    assert client.get("/api/auth/students", headers=ha).status_code == 200
    assert client.get("/api/auth/profile", headers=hb).status_code == 401, "改密码后其他设备下线"
    assert _login(client, "test_teacher", "newpass88").status_code == 200
    print("[PASS] 测试28 通过: 修改密码、强制改初始密码")


def test_29_delete_student_purges_progress():
    client = get_test_client()
    tok = _login(client, "test_student", "123456").get_json()["token"]
    sid, qs = _start(client, "A-01", 3)
    _play(client, sid)
    assert client.delete("/api/auth/students/1", headers=_auth_headers("teacher")).status_code == 200
    with app.app_context():
        assert PracticeSession.query.filter_by(student_id=1).count() == 0
        assert StudentKnowledgeState.query.filter_by(student_id=1).count() == 0
        assert SessionQuestion.query.count() == 0
    assert client.get("/api/auth/profile", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    print("[PASS] 测试29 通过: 删除学生同时清理进度与令牌")


def test_30_student_passwords_policy_reset_export():
    client = get_test_client()
    h = _auth_headers("teacher")
    assert client.post("/api/auth/students", json={"username": "s2", "password": "123"}, headers=h).status_code == 400
    assert client.post("/api/auth/students", json={"username": "s2", "password": "pass1234"}, headers=h).status_code == 201

    stok = _login(client, "test_student", "123456").get_json()["token"]
    r = client.put("/api/auth/students/1/password", json={}, headers=h)
    pw = r.get_json()["password"]
    assert r.status_code == 200 and len(pw) == 8
    assert client.get("/api/auth/profile", headers={"Authorization": f"Bearer {stok}"}).status_code == 401
    assert _login(client, "test_student", pw).status_code == 200

    assert client.post("/api/auth/students/export", json={}, headers=h).status_code == 400, "未确认不重置"
    assert _login(client, "test_student", pw).status_code == 200
    r = client.post("/api/auth/students/export", json={"confirm": True}, headers=h)
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert _login(client, "test_student", pw).status_code == 401, "确认导出后旧密码失效"
    print("[PASS] 测试30 通过: 密码强度、重置生成密码、导出需确认")


def test_31_wechat_signup_is_closed_by_default():
    import app as app_module
    client = get_test_client()
    app.config["WX_APPID"], app.config["WX_SECRET"] = "wx-test", "secret"

    class FakeResp:
        def json(self):
            return {"openid": "o-new-user-123"}

    import requests
    original = requests.get
    requests.get = lambda *a, **kw: FakeResp()
    try:
        app.config["WX_AUTO_REGISTER"] = False
        r = client.post("/api/auth/wx-login", json={"code": "c"})
        assert r.status_code == 403
        with app.app_context():
            assert User.query.filter_by(wx_openid="o-new-user-123").count() == 0
        app.config["WX_AUTO_REGISTER"] = True
        assert client.post("/api/auth/wx-login", json={"code": "c"}).status_code == 200
    finally:
        requests.get = original
        app.config["WX_AUTO_REGISTER"] = False
        app.config["WX_APPID"] = app.config["WX_SECRET"] = ""
    print("[PASS] 测试31 通过: 微信登录默认不开放注册")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 33–38: 后验估计、跨知识点先验、答对率换算 b、过关规则
# ════════════════════════════════════════════════════════════════════════

def test_33_engine_prior_and_rate_conversion():
    engine = DSEAdaptiveEngine()

    # 过关把握：没有作答时就是先验 N(0,1) 高于 0.3 的概率 ≈ 0.38
    prior = engine.estimate_theta_eap([], [])
    assert abs(engine.probability_at_least(prior, 0.3) - 0.382) < 0.01
    assert abs(engine.probability_at_least(prior, -4.5) - 1.0) < 1e-9
    strong = engine.estimate_theta_eap([True] * 10, [0.6] * 10, guessings=[0.25] * 10)
    assert engine.probability_at_least(strong, 0.3) > 0.9

    # 跨知识点先验：没有其他知识点 → N(0,1)；其他知识点强 → 均值为正、更确定，但不照搬
    assert engine.cross_topic_prior([]) == (0.0, 1.0)
    assert engine.cross_topic_prior([(0.0, 1.0)]) == (0.0, 1.0), "没测过的知识点不提供信息"
    one_mean, one_sd = engine.cross_topic_prior([(1.2, 0.5)])
    three_mean, three_sd = engine.cross_topic_prior([(1.2, 0.5)] * 3)
    assert 0 < one_mean < three_mean < 1.2 / (1 - 0.25)
    assert 1.0 > one_sd > three_sd > (1 - 0.6) ** 0.5
    weak_mean, _ = engine.cross_topic_prior([(-1.2, 0.5)] * 3)
    assert abs(weak_mean + three_mean) < 1e-9

    # 答对率 → b：答对率越高 b 越小；换算回去就是原答对率；猜对率以下封顶
    bs = [engine.b_from_correct_rate(r / 100) for r in (90, 75, 55, 35, 28)]
    assert bs == sorted(bs) and bs[0] < -1.5 and bs[-1] > 2.0
    for rate in (0.82, 0.64, 0.45, 0.36):
        b = engine.b_from_correct_rate(rate)
        assert abs(engine._population_correct_rate(b, 0.25) - rate) < 1e-4
    assert engine.b_from_correct_rate(0.20) == 3.0 and engine.b_from_correct_rate(0.999) == -3.0
    # 偏难两档的旧锚点（0.6 / 1.6）低估了难度
    assert engine.b_from_correct_rate(0.45) > 0.6 + 0.4 and engine.b_from_correct_rate(0.29) > 1.6 + 0.8
    print("[PASS] 测试33 通过: 过关把握、跨知识点先验、答对率换算 b")


def test_34_short_sessions_cannot_farm_a_pass():
    """只会做浅题的学生：碰巧一节 3 题全对不过关，之后刷多少节也不过关。"""
    client = get_test_client()
    seeded = _seed_bank("G-01", ["easy"] * 8 + ["moderate"] * 10 + ["demanding"] * 8 + ["very_demanding"] * 4)
    reasons = []
    for session_no in range(6):
        sid, _ = _start(client, "G-01", 3)
        while (q := _current(client, sid)) is not None:
            knows = session_no == 0 or seeded[q["question"]] == "easy"
            _answer(client, q["id"], _correct_answer(q["id"]) if knows else _wrong_answer(q["id"]))
        result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
        assert result["passed"] is False, (session_no, result["pass_probability"])
        reasons.append(result["pass_blocked_reason"])
        if session_no == 0:
            assert result["accuracy"] == 100.0, "旧规则下这一节就过关了"
    assert reasons[:2] == ["too_few_scored"] * 2 and reasons[-1] == "below_threshold", reasons
    assert result["topic_scored_count"] == 18 and result["pass_probability"] < 0.3
    with app.app_context():
        assert StudentKnowledgeState.query.filter_by(student_id=1, knowledge_code="G-01").first().is_passed is False
    print("[PASS] 测试34 通过: 短会话刷不过关")


def test_35_redone_question_keeps_latest_answer_only():
    client = get_test_client()
    kg = lambda: {t["code"]: t for t in client.get("/api/knowledge-graph", headers=_auth_headers("student")).get_json()}
    sid, _ = _start(client, "A-03", 3)   # 预置题库 A-03 只有 3 题
    _play(client, sid, lambda i, qid: _wrong_answer(qid))
    client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    low = _theta("A-03")
    assert low < 0 and kg()["A-03"]["answered_count"] == 3

    sid, _ = _start(client, "A-03", 3)   # 学会之后重做同样 3 题，全对
    _play(client, sid)
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    topic = kg()["A-03"]
    assert result["topic_scored_count"] == topic["answered_count"] == 3, "重做不增加题数"
    assert _theta("A-03") > 0 > low, "旧的错误记录被最近一次作答取代"
    assert topic["se"] < 1.0 and topic["theta"] == round(_theta("A-03"), 2)
    print("[PASS] 测试35 通过: 同一题只计最近一次作答")


def test_36_open_questions_have_no_guessing():
    import app as app_module
    client = get_test_client()
    assert app_module._question_params({"question_kind": "open"}) == (1.0, 0.0)
    assert app_module._question_params({"question": "mcq"}) == (1.0, 0.25)
    with app.app_context():
        for b in (-0.3, 0.02):
            db.session.add(UserQuestion(
                student_id=2, knowledge_code="G-01", is_approved=True, question_type="真題",
                raw_ai_json=json.dumps({
                    "question": f"open b={b}", "question_kind": "open", "correct_answer": "✓",
                    "reference_answer": "r", "solution": "s", "difficulty_b": b,
                }, ensure_ascii=False),
            ))
        db.session.commit()
    # θ=0：自评题没有猜对率，信息最大的难度是 b*=θ=0（选择题才是 θ−0.31）
    sid, qs = _start(client, "G-01", 2)
    assert qs[0]["question"] == "open b=0.02" and qs[0]["question_kind"] == "open"
    r = _answer(client, qs[0]["id"], "✓")
    # 自评答对没有「猜中」的可能：θ 的升幅按 c=0 计算，比四选一答对更大
    engine = DSEAdaptiveEngine()
    expected = engine.estimate_theta_eap([True], [0.02], guessings=[0.0])["theta"]
    assert abs(_theta("G-01") - expected) < 1e-9 and r["new_theta"] == round(expected, 2)
    assert expected > engine.estimate_theta_eap([True], [0.02], guessings=[0.25])["theta"] > 0
    print("[PASS] 测试36 通过: 自评题按 c=0 选题与计分")


def test_37_new_topic_starts_from_other_topics():
    client = get_test_client()
    for code in ("A-01", "A-02"):
        _pass_topic(client, code)
    seeded = _seed_bank("G-01", ["easy"] * 3 + ["moderate"] * 3 + ["demanding"] * 3 + ["very_demanding"] * 3)

    # 另外两章都很强 → 新的一章不从 θ=0 起步，第一题也不再是 moderate
    sid, qs = _start(client, "G-01", 3)
    start_theta = _theta("G-01")
    assert 0.3 < start_theta < min(_theta("A-01"), _theta("A-02"))
    assert seeded[qs[0]["question"]] in ("demanding", "very_demanding")
    with app.app_context():
        g01 = StudentKnowledgeState.query.filter_by(student_id=1, knowledge_code="G-01").first()
        assert g01.theta_se < 1.0 and g01.own_theta is None and g01.own_se is None

    # 但过关只看本章自己的证据：一题未答，把握就是先验的 0.38
    result = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert result["passed"] is False and result["pass_blocked_reason"] == "too_few_scored"
    assert result["topic_scored_count"] == 0 and abs(result["pass_probability"] - 0.382) < 0.01

    # 没有其他章节数据的学生仍从 0 起步
    client = get_test_client()
    _seed_bank("G-01", ["moderate"] * 3)
    _start(client, "G-01", 3)
    assert _theta("G-01") == 0.0
    print("[PASS] 测试37 通过: 新知识点的先验来自其他知识点，过关仍看本章")


def test_38_rescale_b_from_correct_rate():
    import import_unified_bank as imp
    import app as app_module
    client = get_test_client()
    imp.run(_unified_fixture(), compile_fn=_fake_tikz)   # 全港答对率 41% → demanding
    rate_b = round(DSEAdaptiveEngine().b_from_correct_rate(0.41), 2)
    with app.app_context():
        ids = {uq.language: str(uq.id) for uq in UserQuestion.query.all()}
        assert all(uq.difficulty_b == rate_b for uq in UserQuestion.query.all())
        # 重复执行结果不变
        assert app_module.rescale_b_from_correct_rate() == {"with_rate": 2, "updated": 0, "relabelled": 0}

    # 老师保存其他修改、档位没变：b 保留；老师改了档位：用新档位的锚点，之后也不再被换算覆盖
    h = _auth_headers("teacher")
    assert client.put(f"/api/user-questions/{ids['zh-HK']}", json={"difficulty_level": "demanding", "solution": "改過的解"},
                      headers=h).status_code == 200
    assert client.put(f"/api/user-questions/{ids['en']}", json={"difficulty_level": "easy"}, headers=h).status_code == 200
    with app.app_context():
        assert app_module.rescale_b_from_correct_rate() == {"with_rate": 2, "updated": 0, "relabelled": 1}
        zh, en = (db.session.get(UserQuestion, uuid.UUID(ids[k])) for k in ("zh-HK", "en"))
        assert zh.difficulty_b == rate_b and json.loads(zh.raw_ai_json)["solution"] == "改過的解"
        assert en.difficulty_level == "easy" and en.difficulty_b == -1.3

    # 出题和计分用换算后的 b
    sid, qs = _start(client, "A-01", 1, lang="zh-HK")
    assert qs[0]["question_difficulty"] == rate_b
    print("[PASS] 测试38 通过: 答对率换算 b（幂等、尊重老师改档）")


if __name__ == "__main__":
    tests = [
        test_01_knowledge_graph_returns_correct_structure,
        test_02_any_topic_can_create_session,
        test_03_create_session_and_get_questions,
        test_04_correct_answer_increases_theta,
        test_05_wrong_answer_decreases_theta,
        test_06_irt_engine_boundary_values,
        test_07_perfect_score_returns_excellent,
        test_08_below_threshold_needs_practice,
        test_09_llm_settings_crud,
        test_10_knowledge_graph_dag_integrity,
        test_11_retry_session_is_practice_only,
        test_12_duplicate_submit_and_completed_session,
        test_13_total_questions_matches_served,
        test_14_bank_selection_follows_target_difficulty,
        test_15_ai_questions_are_unscored_and_queued,
        test_16_theta_update_is_unbiased,
        test_17_unlock_requires_all_parents_passed,
        test_18_item_calibration_converges_to_true_b,
        test_19_bank_calibration_writes_back_and_is_used,
        test_20_answer_records_theta_before,
        test_21_next_question_follows_updated_theta,
        test_22_import_unified_bank,
        test_23_session_language_filter,
        test_24_pair_counts_as_seen_across_languages,
        test_25_calibration_pools_language_versions,
        test_26_tokens_persist_expire_and_logout,
        test_27_login_lockout,
        test_28_change_password_and_forced_change,
        test_29_delete_student_purges_progress,
        test_30_student_passwords_policy_reset_export,
        test_31_wechat_signup_is_closed_by_default,
        test_33_engine_prior_and_rate_conversion,
        test_34_short_sessions_cannot_farm_a_pass,
        test_35_redone_question_keeps_latest_answer_only,
        test_36_open_questions_have_no_guessing,
        test_37_new_topic_starts_from_other_topics,
        test_38_rescale_b_from_correct_rate,
        test_39_pass_progress_and_mastery_range,
        test_40_spaced_review_of_wrong_answers,
        test_41_warmup_pace_picks_easier_questions,
        test_42_exhausted_bank_is_flagged,
        test_43_mock_paper,
        test_44_position_and_weak_points,
        test_45_dev_login_is_local_and_opt_in,
    ]

    print("=" * 60)
    print(f"  HKDSE 數學自適應刷題系統 — 測試套件 ({len(tests)} 個用例)")
    print("=" * 60)
    print()

    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"[FAIL] {test.__name__} 失敗: {e}")

    print()
    print("=" * 60)
    print(f"  結果: {passed} 通過, {failed} 失敗, 共 {len(tests)} 個")
    print("=" * 60)
    sys.exit(0 if failed == 0 else 1)


def test_32_knowledge_graph_bank_counts():
    import import_unified_bank as imp
    client = get_test_client()
    imp.run(_unified_fixture(), compile_fn=_fake_tikz)
    _seed_bank("A-01", ["moderate"])
    kg = lambda lang: {t["code"]: t for t in client.get(
        f"/api/knowledge-graph?lang={lang}", headers=_auth_headers("student")).get_json()}
    a01 = kg("zh-HK")["A-01"]
    assert (a01["bank_total"], a01["bank_practiced"]) == (2, 0), a01   # 中英一对只算一题
    sid, _ = _start(client, "A-01", 2, lang="zh-HK")
    _play(client, sid)
    a01 = kg("en")["A-01"]
    assert (a01["bank_total"], a01["bank_practiced"]) == (2, 2), a01   # 做过中文版，英文界面也算已练
    print("[PASS] 测试32 通过: 知识图谱返回题目总数与已练数")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 39–44: 学生端改进（过关进度、错题复习、热身、题库做完、模拟卷、全港位置）
# ════════════════════════════════════════════════════════════════════════

from app import MIN_SCORED_FOR_PASS, PASS_CONFIDENCE, engine as app_engine  # noqa: E402


def _kg(client, lang="zh-HK"):
    return {t["code"]: t for t in client.get(
        f"/api/knowledge-graph?lang={lang}", headers=_auth_headers("student")).get_json()}


def test_39_pass_progress_and_mastery_range():
    client = get_test_client()
    _seed_bank("A-01", _PASSABLE_BANK)
    a01 = _kg(client)["A-01"]
    assert a01["scored_count"] == 0 and a01["answers_to_pass"] == MIN_SCORED_FOR_PASS, a01
    sid, qs = _start(client, "A-01", 4)
    _play(client, sid)
    a01 = _kg(client)["A-01"]
    assert a01["scored_count"] == 4 and 0 < a01["pass_probability"] < PASS_CONFIDENCE, a01
    assert 0 < a01["answers_to_pass"] <= MIN_SCORED_FOR_PASS, a01
    assert a01["mastery_low"] < a01["mastery"] < a01["mastery_high"], a01
    # 作答接口同步返回进度；按提示的题数全部答对就能过关
    need = a01["answers_to_pass"]
    sid, qs = _start(client, "A-01", need)
    q = _current(client, sid)
    res = _answer(client, q["id"], _correct_answer(q["id"]))
    assert res["answers_to_pass"] == need - 1 and res["scored_count"] == 5, res
    _play(client, sid)
    done = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student")).get_json()
    assert done["passed"], done
    assert _kg(client)["A-01"]["answers_to_pass"] is None
    print("[PASS] 测试39 通过: 过关进度与掌握度区间")


def test_40_spaced_review_of_wrong_answers():
    from datetime import timedelta
    client = get_test_client()
    _seed_bank("A-01", ["moderate"] * 6)
    sid, _ = _start(client, "A-01", 3)
    _play(client, sid, lambda i, qid: _wrong_answer(qid) if i == 0 else _correct_answer(qid))
    client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    assert _kg(client)["A-01"]["review_due"] == 0          # 当天不到期
    resp = client.post("/api/sessions", json={"knowledge_code": "A-01", "mode": "review"},
                       headers=_auth_headers("student"))
    assert resp.status_code == 400 and resp.get_json()["code"] == "no_review_due"

    def age(days):
        with app.app_context():
            for sq in SessionQuestion.query.all():
                if sq.answered_at:
                    sq.answered_at = sq.answered_at - timedelta(days=days)
            db.session.commit()

    age(2)
    assert _kg(client)["A-01"]["review_due"] == 1
    theta_before = _theta("A-01")
    sid, qs = _start(client, "A-01", 5, mode="review")
    assert len(qs) == 1 and qs[0]["scored"]
    _play(client, sid)
    assert _theta("A-01") > theta_before                   # 计分：答对改写了旧的错误记录
    assert _kg(client)["A-01"]["review_due"] == 0          # 下一次间隔 3 天
    age(2)
    assert _kg(client)["A-01"]["review_due"] == 0
    age(2)
    assert _kg(client)["A-01"]["review_due"] == 1
    sid, _ = _start(client, "A-01", 5, mode="review")
    _play(client, sid)
    age(8)
    sid, _ = _start(client, "A-01", 5, mode="review")
    _play(client, sid)
    age(30)
    assert _kg(client)["A-01"]["review_due"] == 0          # 连续答对 3 次后毕业
    dash = client.get("/api/dashboard", headers=_auth_headers("student")).get_json()
    assert dash["review_due"] == 0
    print("[PASS] 测试40 通过: 错题按 1/3/7 天间隔复习并计分")


def test_41_warmup_pace_picks_easier_questions():
    client = get_test_client()
    seeded = _seed_bank("G-01", ["easy"] * 3 + ["moderate"] * 3 + ["demanding"] * 3)
    sid, qs = _start(client, "G-01", 1)
    assert seeded[qs[0]["question"]] == "moderate"
    sid, qs = _start(client, "G-01", 1, mode="easy")
    assert seeded[qs[0]["question"]] == "easy"
    meta = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student")).get_json()
    assert meta["target_success"] == 0.8
    assert app_engine.difficulty_for_success(0.0, 0.8, 1.0, 0.25) == -1.01
    q = qs[0]
    assert _answer(client, q["id"], _correct_answer(q["id"]))["scored"]   # 热身题照常计分
    print("[PASS] 测试41 通过: 热身档按 80% 预期答对率选题")


def test_42_exhausted_bank_is_flagged():
    client = get_test_client()
    _seed_bank("G-01", ["moderate"] * 2)
    sid, qs = _start(client, "G-01", 2)
    assert not any(q["repeat"] for q in _play(client, sid))
    kg = _kg(client)["G-01"]
    assert kg["bank_practiced"] == kg["bank_total"] == 2
    sid, qs = _start(client, "G-01", 1)
    assert qs[0]["repeat"]
    print("[PASS] 测试42 通过: 题库做完后标记为复习旧题")


def _seed_paper(year="2018", codes=("A-01", "G-01", "A-02"), n=45):
    with app.app_context():
        for i in range(n):
            lvl = ["easy", "moderate", "demanding", "very_demanding"][i * 4 // n]
            db.session.add(UserQuestion(
                student_id=2, knowledge_code=codes[i % len(codes)], is_approved=True, question_type="真題",
                exam_year=year, source_label="DSE統一題庫", language="zh-HK", difficulty_level=lvl,
                raw_ai_json=json.dumps({
                    "question": f"{year} Q{i + 1}", "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                    "correct_answer": "A", "hkdse_trap": "", "solution": "s", "difficulty": lvl,
                    "question_number": f"Q{i + 1}", "knowledge_code": codes[i % len(codes)],
                    "source_knowledge_points": ["指數定律" if i % 2 else "直線方程"],
                }, ensure_ascii=False),
            ))
        db.session.commit()


def test_43_mock_paper():
    client = get_test_client()
    _seed_paper()
    papers = client.get("/api/mock-papers?lang=zh-HK", headers=_auth_headers("student")).get_json()
    assert papers["years"] == [{"year": "2018", "done": False}] and papers["minutes"] == 75
    resp = client.post("/api/mock-sessions", json={"year": "2018", "lang": "zh-HK"}, headers=_auth_headers("student"))
    assert resp.status_code == 200, resp.get_json()
    sid = resp.get_json()["session_id"]
    paper = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student")).get_json()
    qs = paper["questions"]
    assert len(qs) == 45 and [q["question"] for q in qs[:3]] == ["2018 Q1", "2018 Q2", "2018 Q3"]
    assert 4400 < paper["seconds_left"] <= 4500 and "correct_answer" not in qs[0]
    assert _answer(client, qs[0]["id"], "A").get("error")              # 不能逐题作答
    # 前 30 题作答：A-01 的题全对，其余全错；后 15 题留空
    answers = {q["id"]: ("A" if q["knowledge_code"] == "A-01" else "B") for q in qs[:30]}
    res = client.post(f"/api/sessions/{sid}/submit-mock", json={"answers": answers},
                      headers=_auth_headers("student")).get_json()
    assert res["correct_count"] == 10 and res["answered"] == 30 and res["total_questions"] == 45, res
    assert {t["code"]: t["correct"] for t in res["topics"]} == {"A-01": 10, "G-01": 0, "A-02": 0}
    assert len(res["answers"]) == 45 and res["answers"][0]["correct_answer"] == "A"
    assert client.post(f"/api/sessions/{sid}/submit-mock", json={"answers": {}},
                       headers=_auth_headers("student")).status_code == 409
    assert client.post(f"/api/sessions/{sid}/retry-wrong", headers=_auth_headers("student")).status_code == 400
    # 作答按题目所属知识点计分；留空不计入 θ
    kg = _kg(client)
    assert kg["A-01"]["scored_count"] == 10 and kg["G-01"]["scored_count"] == 10 and kg["A-02"]["scored_count"] == 10
    assert _theta("A-01") > 0 > _theta("G-01")
    # 模拟卷做过的题，按知识点练习时排在后面
    _seed_bank("A-01", ["moderate"])
    sid2, qs2 = _start(client, "A-01", 1)
    assert not qs2[0]["question"].startswith("2018")
    dash = client.get("/api/dashboard", headers=_auth_headers("student")).get_json()
    assert [m["correct"] for m in dash["mocks"]] == [10]
    assert all(t["code"] != "MOCK" for t in dash["topic_stats"])
    assert dash["total_questions"] == 30 and dash["total_correct"] == 10   # 留空的 15 题不算刷题量
    assert dash["position"] is not None and dash["position"]["approximate"]
    assert client.get("/api/mock-papers?lang=zh-HK", headers=_auth_headers("student")).get_json()["years"][0]["done"]
    # 混合卷：2:3:3:2，从易到难
    resp = client.post("/api/mock-sessions", json={"lang": "zh-HK"}, headers=_auth_headers("student")).get_json()
    mixed = client.get(f"/api/sessions/{resp['session_id']}/questions", headers=_auth_headers("student")).get_json()
    bs = [q["question_difficulty"] for q in mixed["questions"]]
    assert bs == sorted(bs) and len(bs) == 45
    print("[PASS] 测试43 通过: 限时模拟卷（真题年份 / 混合卷）")


def test_44_position_and_weak_points():
    assert app_engine.dse_level_for_percentile(0.5) == "3"
    assert app_engine.dse_level_for_percentile(0.99) == "5**"
    assert app_engine.dse_level_for_percentile(0.05) == "U"
    client = get_test_client()
    dash = client.get("/api/dashboard", headers=_auth_headers("student")).get_json()
    assert dash["position"] is None and dash["weak_points"] == []
    _seed_paper()
    sid = client.post("/api/mock-sessions", json={"year": "2018", "lang": "zh-HK"},
                      headers=_auth_headers("student")).get_json()["session_id"]
    qs = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student")).get_json()["questions"]
    # 「直线方程」（单数题号）全错，「指数定律」全对
    answers = {q["id"]: ("A" if i % 2 else "B") for i, q in enumerate(qs)}
    client.post(f"/api/sessions/{sid}/submit-mock", json={"answers": answers}, headers=_auth_headers("student"))
    dash = client.get("/api/dashboard", headers=_auth_headers("student")).get_json()
    assert [w["tag"] for w in dash["weak_points"]] == ["直線方程"], dash["weak_points"]
    pos = dash["position"]
    assert pos["percentile_low"] <= pos["percentile"] <= pos["percentile_high"]
    print("[PASS] 测试44 通过: 全港位置估计与弱点汇总")


def test_45_dev_login_is_local_and_opt_in():
    """Password-free test sign-in: off unless DEV_AUTO_LOGIN is set, and never through a proxy."""
    client = get_test_client()
    original = Config.DEV_AUTO_LOGIN
    try:
        Config.DEV_AUTO_LOGIN = ""
        assert client.post("/api/auth/dev-login").status_code == 404
        Config.DEV_AUTO_LOGIN = "test_teacher"
        r = client.post("/api/auth/dev-login")
        assert r.status_code == 200 and r.get_json()["user"]["username"] == "test_teacher"
        token = r.get_json()["token"]
        assert client.get("/api/auth/profile", headers={"Authorization": f"Bearer {token}"}).status_code == 200
        forwarded = client.post("/api/auth/dev-login", headers={"X-Forwarded-For": "203.0.113.5"})
        assert forwarded.status_code == 404
        remote = client.post("/api/auth/dev-login", environ_base={"REMOTE_ADDR": "192.168.1.20"})
        assert remote.status_code == 404
        Config.DEV_AUTO_LOGIN = "no_such_user"
        assert client.post("/api/auth/dev-login").status_code == 404
    finally:
        Config.DEV_AUTO_LOGIN = original
    print("[PASS] 测试45 通过: 免密测试登录仅限本机且需显式开启")
