"""
HKDSE 數學自適應刷題系統 — 10 個測試用例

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

# Ensure backend is on path
sys.path.insert(0, os.path.dirname(__file__))

from app import app, db, _auth_tokens, _generate_token
from models import KnowledgeGraph, StudentKnowledgeState, PracticeSession, SessionQuestion, LLMSettings, User
from adaptive_engine import DSEAdaptiveEngine
from knowledge_graph import KNOWLEDGE_GRAPH, get_topic_by_code, get_unlock_order, can_unlock
from question_bank import get_questions
from werkzeug.security import generate_password_hash


# ════════════════════════════════════════════════════════════════════════
# Fixtures
# ════════════════════════════════════════════════════════════════════════

_TEST_TOKENS = {}  # role -> token

def get_test_client():
    """Create a Flask test client with an in-memory SQLite database."""
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["TESTING"] = True
    # clear token store
    _auth_tokens.clear()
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


# ════════════════════════════════════════════════════════════════════════
# 测试用例 1: 知识图谱 API 返回正确结构
# ════════════════════════════════════════════════════════════════════════

def test_01_knowledge_graph_returns_correct_structure():
    """验证 /api/knowledge-graph 返回完整知识图谱，所有知识点已解锁。"""
    client = get_test_client()
    resp = client.get("/api/knowledge-graph?student_id=1", headers=_auth_headers("student"))
    assert resp.status_code == 200
    data = resp.get_json()

    # 应有 14 个知识点
    assert len(data) == 14, f"期望 14 个知识点，实际 {len(data)}"

    # 每个知识点应有必需字段
    required_fields = {"code", "name", "name_en", "module", "parent_codes",
                       "core_points", "dse_weight", "is_unlocked", "theta"}
    for topic in data:
        missing = required_fields - set(topic.keys())
        assert not missing, f"知识点 {topic.get('code')} 缺少字段: {missing}"

    # 所有知识点应已解锁
    for topic in data:
        assert topic["is_unlocked"] is True, f"{topic['code']} 应已解锁"
        assert topic["theta"] == 0.0, f"{topic['code']} 初始 θ 应为 0.0"

    print("[PASS] 测试1 通过: 知识图谱 API 返回正确结构，所有知识点已解锁")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 2: 未解锁知识点无法创建练习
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
    assert len(questions) >= 1

    # 每道题应有完整结构
    for q in questions:
        assert "question" in q and len(q["question"]) > 0
        assert set(q["options"].keys()) == {"A", "B", "C", "D"}
        assert q["correct_answer"] in {"A", "B", "C", "D"}
        assert len(q["hkdse_trap"]) > 0
        assert len(q["solution"]) > 0
        assert q["student_answer"] is None
        assert q["is_correct"] is None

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
        "answer": q["correct_answer"],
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
    wrong_options = {"A", "B", "C", "D"} - {q0["correct_answer"]}
    client.post(f"/api/questions/{q0['id']}/answer", json={
        "answer": q0["correct_answer"],
    }, headers=_auth_headers("student"))

    # 答错第二题
    q1 = questions[1]
    wrong_answer = next(iter({"A", "B", "C", "D"} - {q1["correct_answer"]}))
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

    # 极端情况：θ = 3.0，连续答对不应超过 3.0
    theta = 3.0
    for _ in range(10):
        theta = engine.update_theta(theta, -3.0, True)  # 答对最简单的题
    assert theta <= 3.0, f"θ 不应超过 3.0，实际: {theta}"

    # 极端情况：θ = -3.0，连续答错不应低于 -3.0
    theta = -3.0
    for _ in range(10):
        theta = engine.update_theta(theta, 3.0, False)  # 答错最难的题
    assert theta >= -3.0, f"θ 不应低于 -3.0，实际: {theta}"

    # 预期概率应在 (0, 1)
    p = engine.get_expected_score(0.0, 0.0)
    assert 0.4 < p < 0.6, f"θ=b 时 P 应 ≈ 0.5，实际: {p}"

    print(f"[PASS] 测试6 通过: IRT 边界值正确 (θ ∈ [-3, 3])")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 7: 全对解锁下一知识点 (≥90% 阈值)
# ════════════════════════════════════════════════════════════════════════

def test_07_perfect_score_returns_excellent():
    """验证全部答对 (100%) 后完成会话，返回 EXCELLENT。"""
    client = get_test_client()

    # 创建会话
    resp = client.post("/api/sessions", json={
        "student_id": 1, "knowledge_code": "A-01", "count": 5,
    }, headers=_auth_headers("student"))
    sid = resp.get_json()["session_id"]

    # 获取题目
    resp = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student"))
    questions = resp.get_json()["questions"]

    # 全部答对
    for q in questions:
        client.post(f"/api/questions/{q['id']}/answer", json={
            "answer": q["correct_answer"],
        }, headers=_auth_headers("student"))

    # 完成会话
    resp = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    assert resp.status_code == 200
    result = resp.get_json()
    assert result["action"] == "EXCELLENT"
    assert result["accuracy"] == 100.0
    assert result["correct_count"] == len(questions)

    print(f"[PASS] 测试7 通过: {result['accuracy']}% 正确率，評級 EXCELLENT")


# ════════════════════════════════════════════════════════════════════════
# 测试用例 8: 未达 90% 不解锁
# ════════════════════════════════════════════════════════════════════════

def test_08_below_threshold_needs_practice():
    """验证正确率 < 90% 时返回 NEEDS_PRACTICE。"""
    client = get_test_client()

    # 创建会话
    resp = client.post("/api/sessions", json={
        "student_id": 1, "knowledge_code": "A-01", "count": 5,
    }, headers=_auth_headers("student"))
    sid = resp.get_json()["session_id"]

    # 获取题目
    resp = client.get(f"/api/sessions/{sid}/questions", headers=_auth_headers("student"))
    questions = resp.get_json()["questions"]

    # 只答对 2/5 = 40%
    for i, q in enumerate(questions):
        if i < 2:
            client.post(f"/api/questions/{q['id']}/answer", json={
                "answer": q["correct_answer"],
            }, headers=_auth_headers("student"))
        else:
            wrong = next(iter({"A", "B", "C", "D"} - {q["correct_answer"]}))
            client.post(f"/api/questions/{q['id']}/answer", json={
                "answer": wrong,
            }, headers=_auth_headers("student"))

    # 完成会话
    resp = client.post(f"/api/sessions/{sid}/complete", headers=_auth_headers("student"))
    result = resp.get_json()
    assert result["action"] == "NEEDS_PRACTICE"
    assert result["accuracy"] == 40.0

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
    # 拓扑排序应返回 14 个节点
    order = get_unlock_order()
    assert len(order) == 14, f"拓扑排序应含 14 个节点，实际 {len(order)}"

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
# 主入口
# ════════════════════════════════════════════════════════════════════════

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
    ]

    print("=" * 60)
    print("  HKDSE 數學自適應刷題系統 — 測試套件 (10 個用例)")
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
