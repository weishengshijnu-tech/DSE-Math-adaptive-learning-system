"""
SQLAlchemy models for the DSE Math Adaptive Practice System.
"""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base, relationship

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

# DSE四档难度 → IRT b 锚 (2:3:3:2)
DIFFICULTY_TO_B = {
    "easy": -1.3, "moderate": -0.3, "demanding": 0.6, "very_demanding": 1.6,
    "medium": -0.3, "hard": 1.2, "very_easy": -1.3,
}
def _norm_diff(lvl: str) -> str:
    if not lvl:
        return "moderate"
    s = str(lvl).strip().lower().replace(" ", "_").replace("-", "_")
    if s in ("easy", "moderate", "demanding", "very_demanding"):
        return s
    mapping = {
        "very_demanding": "very_demanding", "3": "very_demanding", "深": "very_demanding", "hard": "very_demanding",
        "demanding": "demanding", "2b": "demanding", "偏难": "demanding",
        "moderate": "moderate", "2a": "moderate", "普通": "moderate", "medium": "moderate",
        "easy": "easy", "1": "easy", "浅": "easy",
    }
    for k in sorted(mapping.keys(), key=len, reverse=True):
        if k == s or (len(k) > 1 and k in s):
            if k in ("1", "3") and k != s:
                continue
            return mapping[k]
    if "中" in s and "偏" not in s:
        return "moderate"
    return "moderate"
Base = db.Model


def _uuid_column(pk=False):
    """Return a UUID-compatible column type for both PostgreSQL and SQLite."""
    try:
        from sqlalchemy.dialects.postgresql import UUID as PG_UUID
        return Column(PG_UUID(as_uuid=True), primary_key=pk, default=uuid.uuid4)
    except ImportError:
        return Column(String(36), primary_key=pk, default=lambda: str(uuid.uuid4()))


def _uuid_fk_column(fk_target):
    """Return a UUID-compatible FK column type for both PostgreSQL and SQLite."""
    try:
        from sqlalchemy.dialects.postgresql import UUID as PG_UUID
        return Column(PG_UUID(as_uuid=True), ForeignKey(fk_target), nullable=False)
    except ImportError:
        return Column(String(36), ForeignKey(fk_target), nullable=False)


# ── Knowledge Graph ─────────────────────────────────────────────────────
class KnowledgeGraph(Base):
    """Static reference data for DSE knowledge topics."""

    __tablename__ = "dse_knowledge_graph"

    code = Column(String(10), primary_key=True)
    name = Column(String(200), nullable=False)
    module = Column(String(100), nullable=False)
    parent_code = Column(String(200))  # comma-separated codes


# ── Student Knowledge State ─────────────────────────────────────────────
class StudentKnowledgeState(Base):
    """Per-student unlock status & IRT ability for each topic."""

    __tablename__ = "student_knowledge_states"

    student_id = Column(Integer, primary_key=True)
    knowledge_code = Column(
        String(10),
        ForeignKey("dse_knowledge_graph.code"),
        primary_key=True,
    )
    theta_ability = Column(Float, default=0.0)    # 后验均值（先验来自该生其他知识点）
    theta_se = Column(Float)                      # 后验标准差；NULL = 尚未按后验重算
    own_theta = Column(Float)                     # 只用本章作答、先验 N(0,1) 的估计；
    own_se = Column(Float)                        # 供其他知识点的先验使用，NULL = 本章未测
    is_unlocked = Column(Boolean, default=False)  # 冗余快照；以前置是否全部 is_passed 为准
    is_passed = Column(Boolean, default=False)    # 本章后验达到过关把握时置 True（重练不计）
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── Practice Session ────────────────────────────────────────────────────
class PracticeSession(Base):
    """A single practice session for a student on one topic."""

    __tablename__ = "practice_sessions"

    session_id = _uuid_column(pk=True)
    student_id = Column(Integer, nullable=False, index=True)
    knowledge_code = Column(
        String(10),
        ForeignKey("dse_knowledge_graph.code"),
        nullable=False,
    )
    target_difficulty = Column(Float, default=0.0)
    initial_theta = Column(Float, default=0.0)  # snapshot at creation for gain calculation
    status = Column(String(20), default="GENERATING")  # GENERATING / ACTIVE / COMPLETED
    session_type = Column(String(20), default="normal")  # normal | continue（同 normal）| retry（重练错题：只练习，不计分不过关）| review（错题间隔复习：计分）| mock（限时模拟卷，knowledge_code=MOCK，逐题按题目所属知识点计分）
    lang = Column(String(10))  # 建会话时的界面语言（zh-HK / en），逐题选题按它过滤题库
    target_success = Column(Float)  # 热身档：选题让预期答对率约为该值（如 0.8）；None = 信息量最大
    time_limit = Column(Integer)    # 模拟卷限时（秒）；None = 不限时
    label = Column(String(20))      # 模拟卷标签：试卷年份（如 "2018"）或 "mixed"
    total_questions = Column(Integer, default=5)
    correct_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    questions = relationship("SessionQuestion", backref="session", lazy="dynamic")


# ── Session Question ────────────────────────────────────────────────────
class SessionQuestion(Base):
    """Individual question within a practice session."""

    __tablename__ = "session_questions"

    id = _uuid_column(pk=True)
    session_id = _uuid_fk_column("practice_sessions.session_id")
    order_index = Column(Integer, nullable=False)
    question_difficulty = Column(Float, default=0.0)
    raw_ai_json = Column(Text, nullable=False)
    student_answer = Column(String(1))
    is_correct = Column(Boolean)
    answered_at = Column(DateTime)
    theta_before = Column(Float)  # 作答者答这题之前的 θ（题目 b 值校准用；旧数据为空，回退到会话 initial_theta）


# ── User-Uploaded Question ───────────────────────────────────────────────
class UserQuestion(Base):
    """User-uploaded question, parsed by AI or manually entered."""

    __tablename__ = "user_questions"

    id = _uuid_column(pk=True)
    student_id = Column(Integer, nullable=False, index=True, default=1)
    raw_ai_json = Column(Text, nullable=False)
    knowledge_code = Column(
        String(10),
        ForeignKey("dse_knowledge_graph.code"),
        nullable=False,
    )
    exam_year = Column(String(10))
    question_number = Column(String(20))
    source_label = Column(String(100))
    image_filenames = Column(Text)  # JSON array: ["uuid1.png", ...]
    is_parsed = Column(Boolean, default=False)
    is_approved = Column(Boolean, default=False)
    question_type = Column(String(20), default="AI題")  # 真題 | 模擬題 | AI題
    difficulty_level = Column(String(20), default="moderate")  # easy | moderate | demanding | very_demanding (DSE 1/2a/2b/3, 2:3:3:2)
    difficulty_b = Column(Float, default=0.0)  # IRT b 锚：easy -1.3 / moderate -0.3 / demanding 0.6 / very_demanding 1.6
    difficulty_b_calibrated = Column(Float)     # 实战校准后的 b（MAP，先验=锚点）；作答数不足阈值时为空
    calibration_n = Column(Integer, default=0)  # 参与校准的计分作答数（每名学生只计首次）
    calibration_se = Column(Float)              # 校准 b 的后验 SE
    language = Column(String(10))   # zh-HK | en | NULL（不分语言，旧题）
    pair_key = Column(String(64))   # 同一道题的中英两版共享，如 DSE-2012-P2-Q04
    times_wrong = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

# Auto-populate difficulty from raw_ai_json if not set (four-level 2:3:3:2)
from sqlalchemy import event
import json as _json
@event.listens_for(UserQuestion, "before_insert")
def _uq_before_insert(mapper, connection, target):
    try:
        qd = _json.loads(target.raw_ai_json) if target.raw_ai_json else {}
        # 优先用显式 difficulty 字段，否则用 target 已设值
        lvl_raw = qd.get("difficulty") or qd.get("difficulty_level") or getattr(target, "difficulty_level", None) or "moderate"
        # 若 qd 明确带 b 值，则尊重
        if "difficulty_b" in qd:
            try:
                b_explicit = float(qd["difficulty_b"])
                # 反推 level
                # find closest b
                closest = min(DIFFICULTY_TO_B.items(), key=lambda kv: abs(kv[1]-b_explicit))
                norm = closest[0]
                target.difficulty_level = norm
                target.difficulty_b = b_explicit
            except Exception:
                norm = _norm_diff(str(lvl_raw))
                target.difficulty_level = norm
                target.difficulty_b = DIFFICULTY_TO_B.get(norm, 0.0)
        else:
            norm = _norm_diff(str(lvl_raw))
            target.difficulty_level = norm
            target.difficulty_b = DIFFICULTY_TO_B.get(norm, 0.0)
        # 同步回 raw_ai_json，保证会话取用 per-question b
        if isinstance(qd, dict):
            qd["difficulty_level"] = target.difficulty_level
            qd["difficulty"] = target.difficulty_level
            qd["difficulty_b"] = target.difficulty_b
            target.raw_ai_json = _json.dumps(qd, ensure_ascii=False)
    except Exception:
        pass

@event.listens_for(UserQuestion, "before_update")
def _uq_before_update(mapper, connection, target):
    try:
        # if raw_ai_json changed, re-sync difficulty
        qd = _json.loads(target.raw_ai_json) if target.raw_ai_json else {}
        if "difficulty" in qd or "difficulty_level" in qd:
            norm = _norm_diff(str(qd.get("difficulty") or qd.get("difficulty_level")))
            if norm != getattr(target, "difficulty_level", None):
                target.difficulty_level = norm
                target.difficulty_b = DIFFICULTY_TO_B.get(norm, 0.0)
    except Exception:
        pass


# ── LLM Settings ────────────────────────────────────────────────────────
class LLMSettings(Base):
    """Server-side LLM configuration (API key, URL, model)."""

    __tablename__ = "llm_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_url = Column(
        String(500),
        default="https://api.deepseek.com/chat/completions",
    )
    api_key = Column(String(500), default="")
    model_name = Column(String(100), default="deepseek-chat")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── Image Parse LLM Settings ────────────────────────────────────────────
class ImageParseLLMSettings(Base):
    """Separate LLM config for image/PDF question parsing (requires vision model)."""

    __tablename__ = "image_parse_llm_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_url = Column(String(500), default="")
    api_key = Column(String(500), default="")
    model_name = Column(String(100), default="")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── Parse Cache ───────────────────────────────────────────────────────
class ParseCache(Base):
    """Cached parse results to avoid re-invoking MinerU/LLM for the same files."""

    __tablename__ = "parse_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    file_hash = Column(String(64), nullable=False, index=True)  # SHA256
    parse_method = Column(String(20), nullable=False)  # 'vision' | 'mineru' | 'md'
    mineru_markdown = Column(Text)            # MinerU raw markdown (if applicable)
    llm_raw_response = Column(Text)           # LLM raw response text
    parsed_questions = Column(Text, nullable=False)  # JSON array of parsed questions
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── MinerU Settings ─────────────────────────────────────────────────────
class MinerUSettings(Base):
    """MinerU document parsing API configuration."""

    __tablename__ = "mineru_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_url = Column(String(500), default="")
    api_key = Column(String(500), default="")
    enabled = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── Prompt Settings ────────────────────────────────────────────────────
class PromptSettings(Base):
    """Editable AI prompts for DSE question parsing."""

    __tablename__ = "prompt_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # Vision parsing (image/PDF → DSE)
    vision_system_zh = Column(Text, default="")
    vision_system_en = Column(Text, default="")
    # Markdown parsing (MinerU markdown → DSE)
    markdown_system_zh = Column(Text, default="")
    markdown_system_en = Column(Text, default="")
    # Review difficulty tagging ( четыре档 2:3:3:2 )
    review_system_zh = Column(Text, default="")
    review_system_en = Column(Text, default="")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── User / Authentication ────────────────────────────────────────────────
class User(Base):
    """Teacher and student accounts."""

    __tablename__ = "users"
    # AUTOINCREMENT: a deleted student's id is never handed to a new account
    # (only takes effect for newly created tables; delete_student also purges the old data)
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(20), nullable=False, default="student")
    display_name = Column(String(100))
    is_active = Column(Boolean, default=True)
    wx_openid = Column(String(64), unique=True, nullable=True)
    must_change_password = Column(Boolean, default=False)  # 默认/重置后的密码，登录后须先改
    failed_logins = Column(Integer, default=0)             # 连续登录失败次数
    locked_until = Column(DateTime)                        # 失败过多时锁定到此时间（UTC）
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ── Auth tokens ─────────────────────────────────────────────────────────
class AuthToken(Base):
    """Login sessions. Only a SHA-256 of the bearer token is stored; rows expire."""

    __tablename__ = "auth_tokens"

    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime, nullable=False)
