"""
Flask application for the HKDSE Math Adaptive Practice System.
"""

import functools
import hashlib
import json
import math
import os
import random
import secrets
import time
import uuid as uuid_mod
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, g, jsonify, request, send_from_directory
from flask_cors import CORS
from sqlalchemy import text, func, or_
from werkzeug.security import generate_password_hash, check_password_hash

from config import Config
from models import (
    db,
    KnowledgeGraph,
    StudentKnowledgeState,
    PracticeSession,
    SessionQuestion,
    LLMSettings,
    ImageParseLLMSettings,
    MinerUSettings,
    ParseCache,
    User,
    UserQuestion,
    PromptSettings,
    AuthToken,
)
from adaptive_engine import DSEAdaptiveEngine

# Bump this when parsing logic changes to invalidate old caches
PARSE_CACHE_VERSION = 3  # bump for four-level difficulty
from llm_service import LLMService
from question_bank import get_questions as get_bank_questions
from knowledge_graph import KNOWLEDGE_GRAPH, get_topic_by_code
from consolidation_catalog import CHAPTERS as CONSOLIDATION_CHAPTERS, MODULE as CONSOLIDATION_MODULE

# DSE官方四档难度 → IRT b 锚 (2:3:3:2)
DIFFICULTY_TO_B = {
    "easy": -1.3,           # 1 程度浅 25-35%
    "moderate": -0.3,       # 2a 程度中-普通
    "demanding": 0.6,        # 2b 程度中-偏难
    "very_demanding": 1.6,  # 3 程度深 20-25%
    # 兼容旧三档
    "medium": -0.3,
    "hard": 1.2,
    "very_easy": -1.3,
}
B_TO_DIFFICULTY = {v: k for k, v in DIFFICULTY_TO_B.items()}

def _normalize_difficulty(level: str) -> str:
    """Normalize any difficulty string to four-level standard."""
    if not level:
        return "moderate"
    lvl = level.strip().lower().replace(" ", "_").replace("-", "_")
    # 精确匹配优先（四档标准）— 仅四档直接返回，旧档需映射
    if lvl in ("easy", "moderate", "demanding", "very_demanding"):
        return lvl
    # 处理中文或混合 — 按键长降序避免 very_demanding 被 demanding 截胡
    mapping = {
        "very_demanding": "very_demanding", "3": "very_demanding", "深": "very_demanding", "hard": "very_demanding",
        "demanding": "demanding", "2b": "demanding", "偏难": "demanding",
        "moderate": "moderate", "2a": "moderate", "普通": "moderate", "medium": "moderate",
        "easy": "easy", "1": "easy", "浅": "easy",
    }
    for k in sorted(mapping.keys(), key=len, reverse=True):
        if k == lvl or (len(k) > 1 and k in lvl):
            # 单字符 "1"/"3" 仅精确匹配，避免误触
            if k in ("1", "3") and k != lvl:
                continue
            return mapping[k]
    # 中文单字“中”需精确避免误匹配 very_demanding 中的“中”？
    if "中" in lvl and "偏" not in lvl:
        # 粗略：含“中”且不含“偏”视为 moderate
        return "moderate"
    return "moderate"

def _qdata_difficulty(q_data: dict):
    """Extract four-level difficulty from q_data and map to b."""
    lvl_raw = q_data.get("difficulty") or q_data.get("difficulty_level") or q_data.get("difficulty_b") or "moderate"
    # if difficulty_b is numeric, keep it
    if isinstance(lvl_raw, (int, float)):
        try:
            b = float(lvl_raw)
            # infer level from b
            if b <= -0.8:
                return "easy", b
            elif b <= 0.15:
                return "moderate", b
            elif b <= 1.1:
                return "demanding", b
            else:
                return "very_demanding", b
        except Exception:
            pass
    norm = _normalize_difficulty(str(lvl_raw))
    b = DIFFICULTY_TO_B.get(norm, 0.0)
    # allow explicit difficulty_b override
    if "difficulty_b" in q_data:
        try:
            b = float(q_data["difficulty_b"])
        except Exception:
            pass
    return norm, b


def _parse_uuid(val):
    """Parse a string into a UUID object safely."""
    if isinstance(val, uuid_mod.UUID):
        return val
    return uuid_mod.UUID(str(val))


# ── App setup ───────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="../frontend", static_url_path="")
app.config.from_object(Config)
CORS(app, origins=Config.CORS_ORIGINS)
db.init_app(app)
engine = DSEAdaptiveEngine()


@app.after_request
def revalidate_frontend(response):
    """Without Cache-Control, browsers cache the app's JS/CSS heuristically and keep showing old pages after an
    update. no-cache makes them revalidate (a cheap 304 when the file has not changed)."""
    path = request.path
    if path == "/" or path.endswith((".html", ".js", ".css")):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


# Ensure uploads directory exists
os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)

# ── Auth tokens (stored hashed in the database, expiring) ───────────────
# Survive restarts and work across worker processes; logout / password changes revoke them.
def _utcnow():
    """Naive UTC: SQLite returns DateTime values without tzinfo."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _generate_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = _utcnow()
    db.session.add(AuthToken(
        token_hash=_hash_token(token), user_id=user_id, created_at=now,
        expires_at=now + timedelta(hours=Config.AUTH_TOKEN_TTL_HOURS),
    ))
    db.session.commit()
    return token


def _revoke_tokens(user_id: int, keep_hash: str = None):
    """End a user's login sessions (all, or all but the current one)."""
    q = AuthToken.query.filter(AuthToken.user_id == user_id)
    if keep_hash:
        q = q.filter(AuthToken.token_hash != keep_hash)
    q.delete(synchronize_session=False)


def _password_problem(pw):
    """Policy for passwords set by people: ≥8 characters with both letters and digits."""
    if not isinstance(pw, str) or len(pw) < Config.PASSWORD_MIN_LENGTH:
        return f"密碼至少需要 {Config.PASSWORD_MIN_LENGTH} 個字元"
    if not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
        return "密碼需同時包含英文字母和數字"
    return None


PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i: easy to read off a printout


def _random_password(length: int = 8) -> str:
    """Random password that satisfies the policy."""
    while True:
        pw = "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))
        if _password_problem(pw) is None:
            return pw


def _user_payload(user):
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "display_name": user.display_name or user.username,
        "must_change_password": bool(user.must_change_password),
    }


# Endpoints still reachable while a forced password change is pending
_PASSWORD_CHANGE_ALLOWED = {"auth_profile", "auth_change_password", "auth_logout"}


def _password_change_pending():
    if g.user.must_change_password and request.endpoint not in _PASSWORD_CHANGE_ALLOWED:
        return jsonify({"error": "請先修改初始密碼", "code": "MUST_CHANGE_PASSWORD"}), 403
    return None


# ── Auth decorators ─────────────────────────────────────────────────────
def require_auth(f):
    @functools.wraps(f)
    def decorated(*a, **kw):
        if g.get("user") is None:
            return jsonify({"error": "請先登入", "code": "AUTH_REQUIRED"}), 401
        return _password_change_pending() or f(*a, **kw)
    return decorated


def require_teacher(f):
    @functools.wraps(f)
    def decorated(*a, **kw):
        if g.get("user") is None:
            return jsonify({"error": "請先登入", "code": "AUTH_REQUIRED"}), 401
        if g.user.role != "teacher":
            return jsonify({"error": "權限不足，僅教師可操作"}), 403
        return _password_change_pending() or f(*a, **kw)
    return decorated


# ── Auth middleware (runs before every request) ─────────────────────────
@app.before_request
def _load_current_user():
    g.user = None
    g.token_hash = None
    auth_header = request.headers.get("Authorization", "")
    # X-Auth-Token is the primary channel: the hosting reverse proxy overwrites
    # Authorization with its own JWT, so the client's bearer token never survives there.
    token = request.headers.get("X-Auth-Token", "").strip()
    if not token:
        if not auth_header.startswith("Bearer "):
            return
        token = auth_header[7:].strip()
    if not token:
        return
    token_hash = _hash_token(token)
    row = db.session.get(AuthToken, token_hash)
    if row is None:
        return
    now = _utcnow()
    if row.expires_at <= now:
        db.session.delete(row)
        db.session.commit()
        return
    user = db.session.get(User, row.user_id)
    if user is None or not user.is_active:
        return
    # Sliding expiry: an active user stays signed in; refreshed at most once per half lifetime
    ttl = timedelta(hours=Config.AUTH_TOKEN_TTL_HOURS)
    if row.expires_at - now < ttl / 2:
        row.expires_at = now + ttl
        db.session.commit()
    g.user = user
    g.token_hash = token_hash


# ── Migration: create users table + default admin ───────────────────────
def _migrate_users():
    with app.app_context():
        db.create_all()  # idempotent: creates users table if not exists

        # Migrate: add wx_openid column if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(users)")).fetchall()]
            if "wx_openid" not in cols:
                db.session.execute(text("ALTER TABLE users ADD COLUMN wx_openid VARCHAR(64)"))
                db.session.commit()
        except Exception:
            pass

        # Migrate: account security columns; flag known default / test passwords
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(users)")).fetchall()]
            for col, ddl in (
                ("must_change_password", "BOOLEAN DEFAULT 0"),
                ("failed_logins", "INTEGER DEFAULT 0"),
                ("locked_until", "DATETIME"),
            ):
                if col not in cols:
                    db.session.execute(text(f"ALTER TABLE users ADD COLUMN {col} {ddl}"))
                    db.session.commit()
                    print(f"Migrated users.{col}")
            admin = User.query.filter_by(username="admin").first()
            if admin and not admin.must_change_password and check_password_hash(admin.password_hash, "admin123"):
                admin.must_change_password = True
                print("admin still uses the default password: a change is required at next login")
            # Accounts the test suite once wrote into a real database (password 123456): disable them
            for name in ("test_student", "test_teacher"):
                u = User.query.filter_by(username=name, is_active=True).first()
                if u and check_password_hash(u.password_hash, "123456"):
                    u.is_active = False
                    print(f"Disabled leftover test account {name}")
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"user security migration skipped: {e}")

        admin = User.query.filter_by(username="admin").first()
        if not admin:
            admin = User(
                username="admin",
                password_hash=generate_password_hash("admin123"),
                role="teacher",
                display_name="管理員",
                must_change_password=True,
            )
            db.session.add(admin)
            db.session.commit()
            print("Created default teacher account: admin / admin123")

        # Migrate: add initial_theta to practice_sessions if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(practice_sessions)")).fetchall()]
            if "initial_theta" not in cols:
                db.session.execute(text("ALTER TABLE practice_sessions ADD COLUMN initial_theta FLOAT DEFAULT 0.0"))
                db.session.commit()
                print("Migrated practice_sessions.initial_theta")
            if "session_type" not in cols:
                db.session.execute(text("ALTER TABLE practice_sessions ADD COLUMN session_type VARCHAR(20) DEFAULT 'normal'"))
                db.session.commit()
                print("Migrated practice_sessions.session_type")
        except Exception:
            pass

        # Migrate: add is_passed to student_knowledge_states; backfill from completed sessions
        # (≥90% with ≥5 questions — old retry sessions were usually shorter, so most are excluded)
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(student_knowledge_states)")).fetchall()]
            if "is_passed" not in cols:
                db.session.execute(text("ALTER TABLE student_knowledge_states ADD COLUMN is_passed BOOLEAN DEFAULT 0"))
                db.session.execute(text(
                    "UPDATE student_knowledge_states SET is_passed = 1 WHERE EXISTS ("
                    " SELECT 1 FROM practice_sessions ps"
                    " WHERE ps.student_id = student_knowledge_states.student_id"
                    " AND ps.knowledge_code = student_knowledge_states.knowledge_code"
                    " AND ps.status = 'COMPLETED' AND ps.total_questions >= 5"
                    " AND ps.correct_count * 1.0 / ps.total_questions >= 0.9)"
                ))
                db.session.commit()
                print("Migrated student_knowledge_states.is_passed (backfilled)")
        except Exception:
            pass

        # Migrate: posterior SE of θ, and the topic's own-data estimate (feeds the cross-topic prior)
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(student_knowledge_states)")).fetchall()]
            for col in ("theta_se", "own_theta", "own_se"):
                if col not in cols:
                    db.session.execute(text(f"ALTER TABLE student_knowledge_states ADD COLUMN {col} FLOAT"))
                    db.session.commit()
                    print(f"Migrated student_knowledge_states.{col}")
        except Exception:
            pass

        # Migrate: add difficulty columns to user_questions if missing (four-level 2:3:3:2)
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(user_questions)")).fetchall()]
            if "difficulty_level" not in cols:
                db.session.execute(text("ALTER TABLE user_questions ADD COLUMN difficulty_level VARCHAR(20) DEFAULT 'moderate'"))
                db.session.commit()
                print("Migrated user_questions.difficulty_level")
            if "difficulty_b" not in cols:
                db.session.execute(text("ALTER TABLE user_questions ADD COLUMN difficulty_b FLOAT DEFAULT 0.0"))
                db.session.commit()
                print("Migrated user_questions.difficulty_b")
        except Exception:
            pass

        # Migrate: field-calibrated b (kept apart from the label's anchor b) + θ at answer time
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(user_questions)")).fetchall()]
            for col, ddl in (
                ("difficulty_b_calibrated", "FLOAT"),
                ("calibration_n", "INTEGER DEFAULT 0"),
                ("calibration_se", "FLOAT"),
            ):
                if col not in cols:
                    db.session.execute(text(f"ALTER TABLE user_questions ADD COLUMN {col} {ddl}"))
                    db.session.commit()
                    print(f"Migrated user_questions.{col}")
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(session_questions)")).fetchall()]
            if "theta_before" not in cols:
                db.session.execute(text("ALTER TABLE session_questions ADD COLUMN theta_before FLOAT"))
                db.session.commit()
                print("Migrated session_questions.theta_before")
        except Exception:
            pass

        # Migrate: language / pair_key (imported bilingual questions) + session language
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(user_questions)")).fetchall()]
            for col, ddl in (("language", "VARCHAR(10)"), ("pair_key", "VARCHAR(64)")):
                if col not in cols:
                    db.session.execute(text(f"ALTER TABLE user_questions ADD COLUMN {col} {ddl}"))
                    db.session.commit()
                    print(f"Migrated user_questions.{col}")
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(practice_sessions)")).fetchall()]
            if "lang" not in cols:
                db.session.execute(text("ALTER TABLE practice_sessions ADD COLUMN lang VARCHAR(10)"))
                db.session.commit()
                print("Migrated practice_sessions.lang")
            for col, ddl in (("target_success", "FLOAT"), ("time_limit", "INTEGER"), ("label", "VARCHAR(20)")):
                if col not in cols:
                    db.session.execute(text(f"ALTER TABLE practice_sessions ADD COLUMN {col} {ddl}"))
                    db.session.commit()
                    print(f"Migrated practice_sessions.{col}")
        except Exception:
            pass

        # Migrate: add review prompts to prompt_settings if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(prompt_settings)")).fetchall()]
            if "review_system_zh" not in cols:
                db.session.execute(text("ALTER TABLE prompt_settings ADD COLUMN review_system_zh TEXT DEFAULT ''"))
                db.session.commit()
                print("Migrated prompt_settings.review_system_zh")
            if "review_system_en" not in cols:
                db.session.execute(text("ALTER TABLE prompt_settings ADD COLUMN review_system_en TEXT DEFAULT ''"))
                db.session.commit()
                print("Migrated prompt_settings.review_system_en")
        except Exception:
            pass

        # Ensure prompt_settings table and defaults
        try:
            from prompt_defaults import get_defaults
            defaults = get_defaults()
            cfg = PromptSettings.query.first()
            if not cfg:
                cfg = PromptSettings(
                    vision_system_zh=defaults["vision_system_zh"],
                    vision_system_en=defaults["vision_system_en"],
                    markdown_system_zh=defaults["markdown_system_zh"],
                    markdown_system_en=defaults["markdown_system_en"],
                    review_system_zh=defaults.get("review_system_zh", ""),
                    review_system_en=defaults.get("review_system_en", ""),
                )
                db.session.add(cfg)
            else:
                # Migrate review columns if empty or outdated (four-level 2:3:3:2)
                needs_update = False
                if not (getattr(cfg, "review_system_zh", "") or "").strip() or "very_demanding" not in (getattr(cfg, "review_system_zh", "") or "").lower():
                    cfg.review_system_zh = defaults.get("review_system_zh", "")
                    cfg.review_system_en = defaults.get("review_system_en", "")
                    needs_update = True
                # Migrate vision/markdown if empty or outdated (missing difficulty)
                for k in ["vision_system_zh", "vision_system_en", "markdown_system_zh", "markdown_system_en"]:
                    val = getattr(cfg, k, "") or ""
                    if not val.strip() or "difficulty" not in val.lower():
                        setattr(cfg, k, defaults.get(k, ""))
                        needs_update = True
                if needs_update:
                    db.session.commit()
                    print("Updated prompt_settings to four-level difficulty (2:3:3:2)")
                else:
                    print("Seeded prompt_settings with defaults")
        except Exception as e:
            print(f"prompt_settings seed skipped: {e}")

        # Sync the knowledge-graph reference table with KNOWLEDGE_GRAPH (new topics need FK rows),
        # and swap the old 14-topic list inside saved prompts for the current one.
        try:
            for topic in KNOWLEDGE_GRAPH:
                row = db.session.get(KnowledgeGraph, topic["code"])
                if row is None:
                    db.session.add(KnowledgeGraph(
                        code=topic["code"], name=topic["name"], module=topic["module"],
                        parent_code=",".join(topic["parent_codes"]),
                    ))
                else:
                    row.name, row.module = topic["name"], topic["module"]
                    row.parent_code = ",".join(topic["parent_codes"])
            from prompt_defaults import KNOWLEDGE_CODES_DESC, LEGACY_KNOWLEDGE_CODES_DESC
            cfg = PromptSettings.query.first()
            if cfg:
                for k in ("vision_system_zh", "vision_system_en", "markdown_system_zh",
                          "markdown_system_en", "review_system_zh", "review_system_en"):
                    val = getattr(cfg, k, "") or ""
                    if LEGACY_KNOWLEDGE_CODES_DESC in val:
                        setattr(cfg, k, val.replace(LEGACY_KNOWLEDGE_CODES_DESC, KNOWLEDGE_CODES_DESC))
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"knowledge graph sync skipped: {e}")


_migrate_users()


# ── Serve frontend ──────────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory("../frontend", "index.html")


# ════════════════════════════════════════════════════════════════════════
# Authentication
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.json
    if not data or "username" not in data or "password" not in data:
        return jsonify({"error": "請提供用戶名和密碼"}), 400

    user = User.query.filter_by(username=data["username"], is_active=True).first()
    now = _utcnow()
    if user and user.locked_until and user.locked_until > now:
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        return jsonify({"error": f"登入失敗次數過多，請 {minutes} 分鐘後再試"}), 429
    if not user or not check_password_hash(user.password_hash, data["password"]):
        if user:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= Config.LOGIN_MAX_FAILURES:
                user.locked_until = now + timedelta(minutes=Config.LOGIN_LOCK_MINUTES)
                user.failed_logins = 0
            db.session.commit()
        return jsonify({"error": "用戶名或密碼錯誤"}), 401

    user.failed_logins = 0
    user.locked_until = None
    token = _generate_token(user.id)
    return jsonify({"token": token, "user": _user_payload(user)})


@app.route("/api/auth/dev-login", methods=["POST"])
def auth_dev_login():
    """Password-free sign-in for local testing: only with DEV_AUTO_LOGIN set and only from this machine."""
    username = Config.DEV_AUTO_LOGIN
    # A reverse proxy forwards from loopback too; a forwarded request is never local.
    local = request.remote_addr in ("127.0.0.1", "::1") and not request.headers.get("X-Forwarded-For")
    user = User.query.filter_by(username=username, is_active=True).first() if username and local else None
    if user is None:
        return jsonify({"error": "Not found"}), 404
    return jsonify({"token": _generate_token(user.id), "user": _user_payload(user)})


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    if g.get("token_hash"):
        AuthToken.query.filter_by(token_hash=g.token_hash).delete(synchronize_session=False)
        db.session.commit()
    return jsonify({"message": "已登出"})


@app.route("/api/auth/password", methods=["POST"])
@require_auth
def auth_change_password():
    data = request.json or {}
    if not check_password_hash(g.user.password_hash, data.get("old_password") or ""):
        return jsonify({"error": "原密碼不正確"}), 400
    new_pw = data.get("new_password")
    problem = _password_problem(new_pw)
    if problem:
        return jsonify({"error": problem}), 400
    if check_password_hash(g.user.password_hash, new_pw):
        return jsonify({"error": "新密碼不能與原密碼相同"}), 400
    g.user.password_hash = generate_password_hash(new_pw)
    g.user.must_change_password = False
    _revoke_tokens(g.user.id, keep_hash=g.token_hash)  # sign out other devices
    db.session.commit()
    return jsonify({"message": "密碼已修改", "user": _user_payload(g.user)})


@app.route("/api/auth/wx-login", methods=["POST"])
def auth_wx_login():
    data = request.json
    if not data or "code" not in data:
        return jsonify({"error": "請提供微信登入碼"}), 400

    code = data["code"]
    appid = app.config.get("WX_APPID", "")
    secret = app.config.get("WX_SECRET", "")

    if not appid or not secret:
        return jsonify({"error": "微信登入未配置"}), 500

    # Exchange code for openid via WeChat API
    try:
        import requests as req
        wx_resp = req.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={
                "appid": appid,
                "secret": secret,
                "js_code": code,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        wx_data = wx_resp.json()
    except Exception as e:
        return jsonify({"error": f"微信服務請求失敗: {str(e)}"}), 502

    openid = wx_data.get("openid")
    if not openid:
        return jsonify({"error": "微信登入失敗", "detail": wx_data.get("errmsg", "")}), 401

    user = User.query.filter_by(wx_openid=openid).first()
    if not user:
        # Open sign-up is off unless WX_AUTO_REGISTER is set
        if not app.config.get("WX_AUTO_REGISTER"):
            return jsonify({"error": "此微信帳號尚未開通，請聯絡老師"}), 403
        user = User(
            username=f"wx_{openid[:8]}",
            password_hash=generate_password_hash(secrets.token_hex(16)),
            wx_openid=openid,
            role="student",
            display_name="微信用戶",
        )
        db.session.add(user)
        db.session.commit()

    if not user.is_active:
        return jsonify({"error": "帳號已被停用"}), 403

    token = _generate_token(user.id)
    return jsonify({"token": token, "user": _user_payload(user)})


@app.route("/api/auth/profile", methods=["GET"])
@require_auth
def auth_profile():
    return jsonify(_user_payload(g.user))


@app.route("/api/auth/students", methods=["GET"])
@require_teacher
def list_students():
    students = User.query.filter_by(role="student").order_by(User.id).all()
    return jsonify([{
        "id": s.id,
        "username": s.username,
        "display_name": s.display_name or s.username,
        "is_active": s.is_active,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    } for s in students])


@app.route("/api/auth/students", methods=["POST"])
@require_teacher
def create_student():
    data = request.json
    if not data or "username" not in data or "password" not in data:
        return jsonify({"error": "請提供用戶名和密碼"}), 400
    if User.query.filter_by(username=data["username"]).first():
        return jsonify({"error": "用戶名已存在"}), 409
    problem = _password_problem(data["password"])
    if problem:
        return jsonify({"error": problem}), 400
    student = User(
        username=data["username"],
        password_hash=generate_password_hash(data["password"]),
        role="student",
        display_name=data.get("display_name", data["username"]),
    )
    db.session.add(student)
    db.session.commit()
    return jsonify({"id": student.id, "username": student.username}), 201


@app.route("/api/auth/students/<int:student_id>", methods=["DELETE"])
@require_teacher
def delete_student(student_id):
    student = User.query.filter_by(id=student_id, role="student").first()
    if not student:
        return jsonify({"error": "學生不存在"}), 404
    # Remove the student's progress too: otherwise a later account that reuses the id
    # (users tables created before AUTOINCREMENT) would inherit it
    session_ids = [ps.session_id for ps in PracticeSession.query.filter_by(student_id=student_id).all()]
    if session_ids:
        SessionQuestion.query.filter(SessionQuestion.session_id.in_(session_ids)).delete(synchronize_session=False)
    PracticeSession.query.filter_by(student_id=student_id).delete(synchronize_session=False)
    StudentKnowledgeState.query.filter_by(student_id=student_id).delete(synchronize_session=False)
    _revoke_tokens(student_id)
    db.session.delete(student)
    db.session.commit()
    return jsonify({"message": "已刪除"})


@app.route("/api/auth/students/<int:student_id>/password", methods=["PUT"])
@require_teacher
def reset_student_password(student_id):
    student = User.query.filter_by(id=student_id, role="student").first()
    if not student:
        return jsonify({"error": "學生不存在"}), 404
    data = request.json or {}
    # No password given → generate one and return it so the teacher can hand it over
    generated = not data.get("password")
    new_pw = _random_password() if generated else data["password"]
    problem = _password_problem(new_pw)
    if problem:
        return jsonify({"error": problem}), 400
    student.password_hash = generate_password_hash(new_pw)
    student.failed_logins = 0
    student.locked_until = None
    _revoke_tokens(student.id)
    db.session.commit()
    return jsonify({"message": "密碼已重置", "password": new_pw if generated else None})


@app.route("/api/auth/students/export", methods=["POST"])
@require_teacher
def export_students():
    """Generate new passwords for all students and export as CSV (requires explicit confirmation)."""
    import csv, io
    if not (request.get_json(silent=True) or {}).get("confirm"):
        return jsonify({"error": "此操作會重置全部學生的密碼，請確認後再執行"}), 400
    students = User.query.filter_by(role="student", is_active=True).order_by(User.id).all()
    if not students:
        return jsonify({"error": "暫無學生"}), 404

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["username", "password", "display_name"])
    for s in students:
        new_pw = _random_password()
        s.password_hash = generate_password_hash(new_pw)
        _revoke_tokens(s.id)
        writer.writerow([s.username, new_pw, s.display_name or ""])
    db.session.commit()

    csv_content = output.getvalue()
    output.close()
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=students.csv"},
    )


# ════════════════════════════════════════════════════════════════════════
# Knowledge Graph
# ════════════════════════════════════════════════════════════════════════
def _topic_bank_counts(student_id, lang):
    """
    Per topic: how many approved bank questions are usable in this language, and how many of
    them the student has answered. A zh/en pair (same pair_key) counts as one question, and
    answering either language counts it as practised.
    """
    answered = set()
    rows = (
        db.session.query(SessionQuestion.raw_ai_json)
        .join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
        .filter(PracticeSession.student_id == student_id, SessionQuestion.is_correct.isnot(None))
        .all()
    )
    for (raw,) in rows:
        try:
            answered |= _question_keys(json.loads(raw))
        except (TypeError, ValueError):
            continue
    groups = {}  # knowledge_code -> {identity: practised?}
    bank = UserQuestion.query.filter(
        UserQuestion.is_approved.is_(True),
        or_(UserQuestion.language.is_(None), UserQuestion.language == _session_lang(lang)),
    ).with_entities(UserQuestion.id, UserQuestion.pair_key, UserQuestion.knowledge_code).all()
    for qid, pair_key, code in bank:
        ident = "pair:" + pair_key if pair_key else str(qid)
        seen = str(qid) in answered or (bool(pair_key) and "pair:" + pair_key in answered)
        topic = groups.setdefault(code, {})
        topic[ident] = topic.get(ident, False) or seen
    total = {code: len(g) for code, g in groups.items()}
    done = {code: sum(g.values()) for code, g in groups.items()}
    return total, done


@app.route("/api/knowledge-graph")
@require_auth
def get_knowledge_graph():
    # Teachers can view any student; students see themselves
    sid = request.args.get("student_id", None, type=int)
    if sid is None or g.user.role != "teacher":
        sid = g.user.id
    states = {
        s.knowledge_code: s
        for s in StudentKnowledgeState.query.filter_by(student_id=sid).all()
    }
    passed = {code for code, s in states.items() if s.is_passed}
    bank_total, bank_done = _topic_bank_counts(sid, request.args.get("lang"))
    history = _scored_history(sid)
    review_due = _review_due_counts(sid)
    topics = []
    for topic in KNOWLEDGE_GRAPH:
        state = states.get(topic["code"])
        theta = state.theta_ability if state else 0.0
        items = history.get(topic["code"], []) if state else []
        # No scored answers yet (e.g. a state created on unlock) → nothing measured, show 0
        mastery = engine.get_mastery(theta) if items else 0.0
        # Posterior SD of θ (prior SD when nothing is measured)
        if not items:
            se = 1.0
        elif state.theta_se is not None:
            se = state.theta_se
        else:
            # answered before the posterior was stored: computed here, saved at the next answer
            se = engine.estimate_theta_eap(*zip(*items), recency=THETA_RECENCY)["se"]
        missing = [p for p in topic["parent_codes"] if p not in passed]
        topics.append(
            {
                **topic,
                "is_unlocked": not missing,
                "is_passed": topic["code"] in passed,
                "missing_prereqs": missing,
                "theta": round(theta, 2),
                "mastery": mastery,
                # mastery at θ ± 1 posterior SD: shown as a range while the estimate is still rough
                "mastery_low": engine.get_mastery(theta - se) if items else 0.0,
                "mastery_high": engine.get_mastery(theta + se) if items else 0.0,
                "se": round(se, 3),
                "answered_count": len(items),
                "bank_total": bank_total.get(topic["code"], 0),
                "bank_practiced": bank_done.get(topic["code"], 0),
                "confidence": engine.confidence_band(se),
                "review_due": review_due.get(topic["code"], 0),
                **_pass_progress(items, topic["code"] in passed),
            }
        )
    return jsonify(topics)


# ════════════════════════════════════════════════════════════════════════
# Practice Sessions
# ════════════════════════════════════════════════════════════════════════
# 过关：本章后验 P(θ ≥ PASS_THETA) ≥ PASS_CONFIDENCE，且计分题（同一题只算一次）≥ MIN_SCORED_FOR_PASS
PASS_THETA = 0.3
PASS_CONFIDENCE = 0.8
MIN_SCORED_FOR_PASS = 8
THETA_RECENCY = 0.98    # 第 k 新的作答权重 0.98^k（约记住最近 50 题），能力提高时估计跟得上
CROSS_TOPIC_RHO = 0.6   # 同一学生不同知识点能力的相关系数，用于新知识点的先验


def _question_params(qdata: dict):
    """IRT (a, c) of a question: a=1; c=0.25 for 4-option MCQ, 0 for self-graded written questions."""
    a = float(qdata.get("discrimination", 1.0))
    default_c = 0.0 if _is_open_question(qdata) else 0.25
    c = max(0.0, min(0.35, float(qdata.get("guessing", default_c))))
    return a, c


def _is_scored(session, qdata: dict) -> bool:
    """Retry sessions (answers already seen) and unreviewed AI questions are practice only."""
    return session.session_type != "retry" and not qdata.get("unreviewed")


OPEN_CORRECT, OPEN_WRONG = "✓", "✗"


def _is_open_question(qdata: dict) -> bool:
    """Non-multiple-choice (written) question: self-graded, correct_answer is always ✓."""
    return qdata.get("question_kind") == "open"


MOCK_CODE = "MOCK"  # knowledge_code of mock-paper sessions (a reference row exists for the FK)


def _question_topic(session, qdata):
    """Topic an answer counts toward: the session's, except in a mock paper, where each question has its own."""
    if session.session_type == "mock":
        return qdata.get("knowledge_code") or session.knowledge_code
    return session.knowledge_code


def _question_identity(qdata):
    """One question across languages and re-serves: its pair key, else bank id, else its text."""
    if qdata.get("pair_key"):
        return "pair:" + qdata["pair_key"]
    return qdata.get("user_question_id") or "text:" + str(qdata.get("question"))


def _scored_history(student_id, knowledge_code=None):
    """
    A student's scored answers per topic, oldest first: {code: [(is_correct, b, a, c), ...]}.

    A question answered more than once keeps only its latest answer (the zh/en versions of
    one question are the same question): redoing a question adds no extra evidence, and a
    student who has since learned it is not held back by the earlier miss.
    """
    query = (
        db.session.query(SessionQuestion, PracticeSession)
        .join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
        .filter(PracticeSession.student_id == student_id, SessionQuestion.is_correct.isnot(None))
    )
    if knowledge_code:
        # a mock paper mixes topics: its answers are filtered per question below
        query = query.filter(or_(PracticeSession.knowledge_code == knowledge_code,
                                 PracticeSession.session_type == "mock"))
    latest = {}  # (code, question identity) -> answer; insertion order = answer order
    for q, session in query.order_by(SessionQuestion.answered_at, SessionQuestion.order_index).all():
        qd = json.loads(q.raw_ai_json)
        if not _is_scored(session, qd):
            continue
        code = _question_topic(session, qd)
        if knowledge_code and code != knowledge_code:
            continue
        key = (code, _question_identity(qd))
        latest.pop(key, None)
        latest[key] = (bool(q.is_correct), q.question_difficulty, *_question_params(qd))
    history = {}
    for (code, _), answer in latest.items():
        history.setdefault(code, []).append(answer)
    return history


def _own_posterior(items):
    """Posterior of θ from one topic's own answers alone (prior N(0,1)); passing is decided on it."""
    return engine.estimate_theta_eap(*(zip(*items) if items else ([], [])), recency=THETA_RECENCY)


MAX_ANSWERS_TO_PASS_SHOWN = 30


def _pass_progress(items, is_passed=False):
    """
    Where a topic stands against the pass rule, from its own scored answers:
    pass_probability = P(θ ≥ PASS_THETA); answers_to_pass = fewest further answers, all
    correct, that would pass it (None once passed or if more than MAX_ANSWERS_TO_PASS_SHOWN).
    """
    own = _own_posterior(items)
    prob = engine.probability_at_least(own, PASS_THETA)
    to_pass = None
    if not is_passed:
        to_pass = engine.answers_to_reach(
            *(zip(*items) if items else ([], [], [], [])),
            threshold=PASS_THETA, confidence=PASS_CONFIDENCE, min_count=MIN_SCORED_FOR_PASS,
            recency=THETA_RECENCY, cap=MAX_ANSWERS_TO_PASS_SHOWN,
        )
    return {
        "pass_probability": round(prob, 3),
        "answers_to_pass": to_pass,
        "scored_count": len(items),
        "min_scored_for_pass": MIN_SCORED_FOR_PASS,
        "pass_required": PASS_CONFIDENCE,
    }


# ── Position among HKDSE candidates (rough) ────────────────────────────
# θ is on the scale of the territory-wide correct rates (θ ~ N(0,1) over DSE candidates), so
# Φ(θ) is the share of candidates below. Level bands use approximate cohort shares
# (engine.DSE_LEVEL_TOP_SHARE): a rough guide, not a prediction of a grade.
MIN_ANSWERS_FOR_POSITION = 5


def _position(z_mean, z_sd, scale=1.0):
    pct = engine.normal_cdf(z_mean / scale)
    low, high = engine.normal_cdf((z_mean - z_sd) / scale), engine.normal_cdf((z_mean + z_sd) / scale)
    return {
        "percentile": round(pct, 3),
        "percentile_low": round(low, 3),
        "percentile_high": round(high, 3),
        "level": engine.dse_level_for_percentile(pct),
        "level_low": engine.dse_level_for_percentile(low),
        "level_high": engine.dse_level_for_percentile(high),
        "approximate": True,
    }


def _topic_position(theta, se, answered):
    """Where a topic's θ sits among DSE candidates; None until MIN_ANSWERS_FOR_POSITION answers."""
    return _position(theta, se) if answered >= MIN_ANSWERS_FOR_POSITION else None


def _overall_position(student_id, history=None):
    """
    The student's general ability g (θ_topic = g + e, g ~ N(0, ρ)) placed among DSE candidates.
    None until the student has MIN_ANSWERS_FOR_POSITION * 2 scored answers in all.
    """
    if history is None:
        history = _scored_history(student_id)
    answered = sum(len(v) for v in history.values())
    if answered < MIN_ANSWERS_FOR_POSITION * 2:
        return None
    estimates = [_own_posterior(items) for items in history.values() if items]
    g = engine.general_ability([(e["theta"], e["se"]) for e in estimates], CROSS_TOPIC_RHO)
    if g is None:
        return None
    pos = _position(g[0], g[1], math.sqrt(CROSS_TOPIC_RHO))
    pos["answered"] = answered
    pos["topics"] = len(estimates)
    return pos


def _weak_points(student_id, limit=3):
    """
    Sub-skills (source_knowledge_points tags of DSE questions) where the student scores below
    what their ability at the time predicted: Σ (expected P − result) over scored answers,
    latest answer per question. Needs ≥ 2 answers on a tag and a shortfall of ≥ 0.5.
    """
    rows = (
        db.session.query(SessionQuestion, PracticeSession)
        .join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
        .filter(PracticeSession.student_id == student_id, SessionQuestion.is_correct.isnot(None))
        .order_by(SessionQuestion.answered_at, SessionQuestion.order_index)
        .all()
    )
    latest = {}
    for sq, session in rows:
        qd = json.loads(sq.raw_ai_json)
        tags = qd.get("source_knowledge_points") or []
        if not tags or not _is_scored(session, qd):
            continue
        a, c = _question_params(qd)
        theta = sq.theta_before if sq.theta_before is not None else (session.initial_theta or 0.0)
        expected = engine.get_expected_score(theta, sq.question_difficulty, a, c)
        ident = _question_identity(qd)
        latest.pop(ident, None)
        latest[ident] = (tags, _question_topic(session, qd), expected, bool(sq.is_correct))
    agg = {}
    for tags, code, expected, correct in latest.values():
        for tag in tags:
            t = agg.setdefault(tag, {"tag": tag, "answered": 0, "correct": 0, "expected": 0.0, "codes": {}})
            t["answered"] += 1
            t["correct"] += int(correct)
            t["expected"] += expected
            t["codes"][code] = t["codes"].get(code, 0) + 1
    weak = []
    for t in agg.values():
        shortfall = t["expected"] - t["correct"]
        if t["answered"] >= 2 and shortfall >= 0.5:
            code = max(t["codes"], key=t["codes"].get)
            topic = get_topic_by_code(code)
            weak.append({
                "tag": t["tag"],
                "answered": t["answered"],
                "correct": t["correct"],
                "expected": round(t["expected"], 1),
                "shortfall": round(shortfall, 2),
                "knowledge_code": code,
                "topic_name": topic["name"] if topic else code,
                "topic_name_en": topic["name_en"] if topic else code,
            })
    weak.sort(key=lambda w: -w["shortfall"])
    return weak[:limit]


def _refresh_theta(state, items=None):
    """
    Recompute a topic's θ from the student's scored history on it and store it on `state`.

    The prior comes from the student's other topics (cross_topic_prior); those enter with
    their own-data estimates (own_theta / own_se, prior N(0,1)) so no answer is counted twice.
    Returns the history used.
    """
    if items is None:
        items = _scored_history(state.student_id, state.knowledge_code).get(state.knowledge_code, [])
    others = StudentKnowledgeState.query.filter(
        StudentKnowledgeState.student_id == state.student_id,
        StudentKnowledgeState.knowledge_code != state.knowledge_code,
        StudentKnowledgeState.own_se.isnot(None),
    ).all()
    prior_mean, prior_sd = engine.cross_topic_prior([(s.own_theta, s.own_se) for s in others], CROSS_TOPIC_RHO)
    est = engine.estimate_theta_eap(
        *(zip(*items) if items else ([], [])),
        prior_mean=prior_mean, prior_sd=prior_sd, recency=THETA_RECENCY,
    )
    state.theta_ability, state.theta_se = est["theta"], est["se"]
    if items:
        own = _own_posterior(items)
        state.own_theta, state.own_se = own["theta"], own["se"]
    else:
        state.own_theta = state.own_se = None
    return items


def _anchor_b(uq):
    """b set by the label (AI tag / teacher review or edit); 0/None means unset → level anchor."""
    b = getattr(uq, 'difficulty_b', None)
    if b is None or b == 0:
        b = DIFFICULTY_TO_B.get(_normalize_difficulty(getattr(uq, 'difficulty_level', None) or 'moderate'), 0.0)
    return b


def _effective_b(uq):
    """b used for selection and scoring: field-calibrated value when there is one, else the anchor."""
    b = getattr(uq, 'difficulty_b_calibrated', None)
    return b if b is not None else _anchor_b(uq)


def _bank_question_dict(uq):
    """Session payload for an approved UserQuestion, with its effective (calibrated or anchor) b."""
    q = json.loads(uq.raw_ai_json)
    if uq.source_label != CONSOLIDATION_MODULE:
        q['source'] = f"{uq.exam_year or ''} {q.get('question_number', '')}".strip()
    q['question_type'] = uq.question_type
    q['times_wrong'] = uq.times_wrong
    q['user_question_id'] = str(uq.id)
    q['knowledge_code'] = uq.knowledge_code
    if uq.pair_key:
        q['pair_key'] = uq.pair_key
    try:
        lvl = getattr(uq, 'difficulty_level', None) or q.get('difficulty') or q.get('difficulty_level') or 'moderate'
        q['difficulty_level'] = _normalize_difficulty(lvl)
        q['difficulty_b'] = _effective_b(uq)
    except Exception:
        q['difficulty_level'] = 'moderate'
        q['difficulty_b'] = DIFFICULTY_TO_B['moderate']
    return q


def _session_lang(lang):
    """Normalise a UI language to the bank's language tags."""
    return "en" if str(lang or "").lower().startswith("en") else "zh-HK"


def _lang_bank_query(knowledge_code, lang):
    """Approved questions of a topic usable in this language: tagged with it, or language-neutral (NULL)."""
    return UserQuestion.query.filter(
        UserQuestion.knowledge_code == knowledge_code,
        UserQuestion.is_approved.is_(True),
        or_(UserQuestion.language.is_(None), UserQuestion.language == _session_lang(lang)),
    )


def _question_keys(qdata):
    """Identity keys of a served question: its bank id plus its pair key (the other-language twin)."""
    keys = set()
    if qdata.get("user_question_id"):
        keys.add(qdata["user_question_id"])
    if qdata.get("pair_key"):
        keys.add("pair:" + qdata["pair_key"])
    return keys


def _is_seen(uq, keys):
    return str(uq.id) in keys or (bool(uq.pair_key) and "pair:" + uq.pair_key in keys)


def _target_b(theta, a, c, success=None):
    """Target b for one question: information-optimal, or (warm-up pace) the b with P(correct) = success."""
    if success:
        return engine.difficulty_for_success(theta, success, a, c)
    return engine.get_next_difficulty(theta, a, c)


def _rank_bank_questions(candidates, theta, seen_ids, success=None):
    """
    Order approved questions for a student at ability θ: questions not seen before first
    (a question counts as seen in either language), then by closeness of b to the
    information-optimal difficulty for that question's own (a, c) — b* = θ − 0.31 for
    4-option MCQ, b* = θ for self-graded written questions; with `success` (warm-up pace)
    the b at which the student answers correctly with that probability instead.
    Ties: 真題, then most-missed. Shuffled first so equal-ranked questions vary between sessions.
    """
    def gap(uq):
        a, c = _question_params(json.loads(uq.raw_ai_json))
        return round(abs(_effective_b(uq) - _target_b(theta, a, c, success)), 2)

    pool = list(candidates)
    random.shuffle(pool)
    pool.sort(key=lambda uq: (
        _is_seen(uq, seen_ids),
        gap(uq),
        uq.question_type != '真題',
        -(uq.times_wrong or 0),
    ))
    return pool


# ── Field calibration of question difficulty b ─────────────────────────
CALIBRATION_MIN_N = 10      # 至少 10 名学生的计分作答才写回校准 b
CALIBRATION_PRIOR_SD = 0.5  # 先验 N(锚点, 0.5²)：相邻两档锚点约差 1，要推翻标签需要足够的作答


def calibrate_question_difficulty(knowledge_code=None, min_n=CALIBRATION_MIN_N):
    """
    Re-estimate b of approved bank questions from field data (3PL, a/c of the question).

    Data: scored answers only (no retry sessions, no unreviewed AI questions), teachers
    excluded, and only each student's first answer to a question — later attempts come
    after the solution was shown. θ is the student's ability right before answering
    (SessionQuestion.theta_before; older rows fall back to the session's initial θ).
    Every run recomputes from all data with the anchor b as prior, so repeated runs give
    the same result. difficulty_b_calibrated is written only when n >= min_n; the
    difficulty_level label and the anchor difficulty_b are never changed.
    """
    query = UserQuestion.query.filter_by(is_approved=True)
    if knowledge_code:
        query = query.filter_by(knowledge_code=knowledge_code)
    bank = {str(uq.id): uq for uq in query.all()}

    teacher_ids = {u.id for u in User.query.filter_by(role="teacher").all()}

    # The zh-HK / en versions of one question (same pair_key) are one item: pool their answers
    def group_of(uq_id):
        pk = bank[uq_id].pair_key
        return "pair:" + pk if pk else uq_id

    first_answers = {group_of(uq_id): {} for uq_id in bank}  # group -> {student_id: (is_correct, θ)}
    rows = (
        db.session.query(SessionQuestion, PracticeSession)
        .join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
        .filter(SessionQuestion.is_correct.isnot(None))
        .order_by(SessionQuestion.answered_at)
    )
    for sq, session in rows.all():
        if session.student_id in teacher_ids:
            continue
        qd = json.loads(sq.raw_ai_json)
        uq_id = qd.get("user_question_id")
        if uq_id not in bank or not _is_scored(session, qd):
            continue
        theta = sq.theta_before
        if theta is None:
            theta = session.initial_theta if session.initial_theta is not None else 0.0
        first_answers[group_of(uq_id)].setdefault(session.student_id, (bool(sq.is_correct), theta))

    calibrated = []
    for uq_id, uq in bank.items():
        answers = list(first_answers[group_of(uq_id)].values())
        uq.calibration_n = len(answers)
        if len(answers) < min_n:
            uq.difficulty_b_calibrated = None
            uq.calibration_se = None
            continue
        a, c = _question_params(json.loads(uq.raw_ai_json))
        est = engine.estimate_b_map(
            [x for x, _ in answers],
            [t for _, t in answers],
            prior_mean=_anchor_b(uq),
            prior_sd=CALIBRATION_PRIOR_SD,
            discrimination_a=a,
            guessing_c=c,
        )
        uq.difficulty_b_calibrated = est["b"]
        uq.calibration_se = est["se"]
        calibrated.append({
            "id": uq_id,
            "knowledge_code": uq.knowledge_code,
            "difficulty_level": _normalize_difficulty(uq.difficulty_level),
            "difficulty_b": _anchor_b(uq),
            "difficulty_b_calibrated": est["b"],
            "calibration_se": est["se"],
            "calibration_n": len(answers),
        })
    db.session.commit()
    return {
        "total": len(bank),
        "calibrated": len(calibrated),
        "insufficient": len(bank) - len(calibrated),
        "min_n": min_n,
        "items": calibrated,
    }


@app.cli.command("calibrate-difficulty")
def calibrate_difficulty_command():
    """Recalibrate bank question b from field data (for cron: flask --app app calibrate-difficulty)."""
    summary = calibrate_question_difficulty()
    print(f"Calibrated {summary['calibrated']}/{summary['total']} approved questions "
          f"({summary['insufficient']} with fewer than {summary['min_n']} answers)")


# ── Anchor b from the territory-wide correct rate ──────────────────────
def _level_from_correct_rate(rate):
    """The level a correct rate (in %) falls in — the binning the DSE 統一題庫 labels follow."""
    return "easy" if rate >= 75 else "moderate" if rate >= 55 else "demanding" if rate >= 35 else "very_demanding"


def rescale_b_from_correct_rate():
    """
    Give questions that carry the territory-wide correct rate (hk_correct_rate, in %) their own
    anchor b: the b at which a θ ~ N(0,1) population answers correctly at that rate, instead
    of the one anchor shared by the whole level.

    The difficulty_level label is never changed. A question whose label no longer matches its
    correct rate has been relabelled by a teacher and keeps the b of that label. Recomputed
    from the rate every time, so repeated runs give the same result.
    """
    with_rate = updated = relabelled = 0
    for uq in UserQuestion.query.filter(UserQuestion.raw_ai_json.like('%"hk_correct_rate"%')).all():
        qd = json.loads(uq.raw_ai_json)
        try:
            rate = float(qd.get("hk_correct_rate"))
        except (TypeError, ValueError):
            continue
        with_rate += 1
        level = _level_from_correct_rate(rate)
        json_level = _normalize_difficulty(qd.get("difficulty") or qd.get("difficulty_level") or level)
        if uq.difficulty_level != level or json_level != level:
            relabelled += 1
            continue
        _, c = _question_params(qd)
        # 0 means "unset" to _anchor_b, so a b that rounds to 0 is nudged off it
        b = round(engine.b_from_correct_rate(rate / 100.0, c), 2) or 0.01
        if uq.difficulty_b != b or qd.get("difficulty_b") != b:
            uq.difficulty_b = b
            qd["difficulty_b"] = b
            uq.raw_ai_json = json.dumps(qd, ensure_ascii=False)
            updated += 1
    db.session.commit()
    return {"with_rate": with_rate, "updated": updated, "relabelled": relabelled}


@app.cli.command("rescale-difficulty")
def rescale_difficulty_command():
    """Set anchor b from the territory-wide correct rate (flask --app app rescale-difficulty)."""
    summary = rescale_b_from_correct_rate()
    print(f"{summary['with_rate']} questions carry a correct rate: {summary['updated']} updated, "
          f"{summary['relabelled']} skipped (level relabelled)")


def _add_session_question(session, order_index, q):
    """Store one question dict in a session slot, with its b clamped to [-3, 3]."""
    try:
        b_val = q.get('difficulty_b', None)
        if b_val is None:
            b_val = session.target_difficulty
        b_val = float(b_val)
    except Exception:
        b_val = session.target_difficulty
    b_val = max(-3.0, min(3.0, b_val))
    db.session.add(SessionQuestion(
        session_id=session.session_id,
        order_index=order_index,
        question_difficulty=b_val,
        raw_ai_json=json.dumps(q, ensure_ascii=False),
    ))


def _served_questions(rows):
    """Questions the student can see: everything answered plus the current (first unanswered) one."""
    served = []
    for q in sorted(rows, key=lambda r: r.order_index):
        served.append(q)
        if q.student_answer is None:
            break
    return served


def _serve_next_bank_question(session, theta):
    """
    Adaptive step: fill the next empty slot with the unused approved question nearest to b*(θ).
    Bank slots are created one at a time; static-bank / AI fillers are stored up front after them.
    No-op while a question is waiting for an answer or the next slot is already a filler.
    """
    while True:
        rows = SessionQuestion.query.filter_by(session_id=session.session_id).all()
        next_slot = sum(1 for r in rows if r.student_answer is not None) + 1
        if next_slot > session.total_questions or any(r.order_index == next_slot for r in rows):
            return
        used_keys = set()
        for r in rows:
            used_keys |= _question_keys(json.loads(r.raw_ai_json))
        candidates = [
            uq for uq in _lang_bank_query(session.knowledge_code, session.lang).all()
            if not _is_seen(uq, used_keys)
        ]
        if candidates:
            # Questions the student has already seen on this topic go last
            seen_ids = set()
            past = (
                SessionQuestion.query.join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
                .filter(PracticeSession.student_id == session.student_id,
                        or_(PracticeSession.knowledge_code == session.knowledge_code,
                            PracticeSession.session_type == "mock"))
                .all()
            )
            for pq in past:
                seen_ids |= _question_keys(json.loads(pq.raw_ai_json))
            uq = _rank_bank_questions(candidates, theta, seen_ids, session.target_success)[0]
            q = _bank_question_dict(uq)
            if _is_seen(uq, seen_ids):
                q['repeat'] = True  # every question of this topic has been seen: re-serving old ones
            _add_session_question(session, next_slot, q)
            db.session.flush()
            return
        # Bank ran dry mid-session (questions unapproved/deleted): close the gap so total stays exact
        for r in rows:
            if r.order_index > next_slot:
                r.order_index -= 1
        session.total_questions -= 1
        db.session.flush()


# ── Spaced review of wrong answers ─────────────────────────────────────
REVIEW_INTERVALS_DAYS = [1, 3, 7]  # after a miss: due 1 day later; each correct review moves to the next gap


def _naive_utc(dt):
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _review_schedule(student_id, now=None):
    """
    Bank questions the student has got wrong, with their spaced-review state.

    Per question (zh/en versions are one question), over scored answers in time order: a wrong
    answer resets the streak; a later correct answer moves it on. A question is due when
    REVIEW_INTERVALS_DAYS[streak] days have passed since its last answer, and drops out after
    len(REVIEW_INTERVALS_DAYS) correct answers in a row. Retry sessions (answers just shown)
    and unreviewed AI questions do not count.
    Returns {identity: {code, uq_id, streak, last, due_at, due}}.
    """
    now = _naive_utc(now or datetime.now(timezone.utc))
    rows = (
        db.session.query(SessionQuestion, PracticeSession)
        .join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
        .filter(PracticeSession.student_id == student_id, SessionQuestion.is_correct.isnot(None))
        .order_by(SessionQuestion.answered_at, SessionQuestion.order_index)
        .all()
    )
    items = {}
    for sq, session in rows:
        qd = json.loads(sq.raw_ai_json)
        if not qd.get("user_question_id") or not _is_scored(session, qd):
            continue
        ident = _question_identity(qd)
        it = items.get(ident)
        if not sq.is_correct:
            items[ident] = it = {"code": _question_topic(session, qd), "streak": 0}
        elif it is None:
            continue  # never missed: nothing to review
        else:
            it["streak"] += 1
        it["uq_id"] = qd["user_question_id"]
        it["last"] = _naive_utc(sq.answered_at) or now
    for ident in list(items):
        it = items[ident]
        if it["streak"] >= len(REVIEW_INTERVALS_DAYS):
            del items[ident]
            continue
        it["due_at"] = it["last"] + timedelta(days=REVIEW_INTERVALS_DAYS[it["streak"]])
        it["due"] = now >= it["due_at"]
    return items


def _review_due_counts(student_id, now=None):
    counts = {}
    for it in _review_schedule(student_id, now).values():
        if it["due"]:
            counts[it["code"]] = counts.get(it["code"], 0) + 1
    return counts


def _review_questions(student_id, knowledge_code, lang, limit, now=None):
    """Due review questions of a topic, most overdue first, in the session language where a twin exists."""
    due = sorted(
        (it for it in _review_schedule(student_id, now).values() if it["due"] and it["code"] == knowledge_code),
        key=lambda it: it["due_at"],
    )
    out = []
    for it in due:
        uq = UserQuestion.query.filter_by(id=_parse_uuid(it["uq_id"])).first()
        if uq is None or not uq.is_approved:
            continue
        if uq.pair_key and uq.language and uq.language != _session_lang(lang):
            twin = UserQuestion.query.filter_by(pair_key=uq.pair_key, language=_session_lang(lang),
                                                is_approved=True).first()
            uq = twin or uq
        out.append(uq)
        if len(out) >= limit:
            break
    return out


def _pending_review_owner_id():
    """Teacher who owns auto-saved AI questions, so they appear in a teacher's 待審 list."""
    teacher = User.query.filter_by(role="teacher", is_active=True).order_by(User.id).first()
    return teacher.id if teacher else None


WARMUP_SUCCESS = 0.8  # 热身档的目标答对率


def _create_review_session(state, lang, count):
    """A scored session of the topic's wrong questions that are due for spaced review (fixed list)."""
    due = _review_questions(state.student_id, state.knowledge_code, lang, count)
    if not due:
        db.session.rollback()
        return jsonify({"error": "這個知識點暫時沒有到期要複習的錯題", "code": "no_review_due"}), 400
    session = PracticeSession(
        student_id=state.student_id,
        knowledge_code=state.knowledge_code,
        target_difficulty=engine.get_next_difficulty(state.theta_ability, 1.0, 0.25),
        initial_theta=state.theta_ability,
        total_questions=len(due),
        status="ACTIVE",
        session_type="review",
        lang=_session_lang(lang),
    )
    db.session.add(session)
    db.session.flush()
    for i, uq in enumerate(due):
        _add_session_question(session, i + 1, _bank_question_dict(uq))
    db.session.commit()
    return jsonify({
        "session_id": str(session.session_id),
        "knowledge_code": session.knowledge_code,
        "total_questions": session.total_questions,
        "target_difficulty": session.target_difficulty,
        "session_type": "review",
        "status": "ACTIVE",
    })


@app.route("/api/sessions", methods=["POST"])
@require_auth
def create_session():
    data = request.json
    if not data or "knowledge_code" not in data:
        return jsonify({"error": "請提供知識點編碼"}), 400
    student_id = g.user.id
    knowledge_code = data["knowledge_code"]
    topic = get_topic_by_code(knowledge_code)
    if topic is None or topic.get("hidden"):
        return jsonify({"error": "知識點不存在"}), 400
    try:
        count = max(1, min(100, int(data.get("count", 5))))
    except (TypeError, ValueError):
        count = 5
    lang = _session_lang(data.get("lang", "zh-HK"))
    textbook = topic.get("stage") == "consolidation"
    approved_count = _lang_bank_query(knowledge_code, lang).count()
    if textbook:
        count = min(count, approved_count)
        if not count:
            return jsonify({"error": "此語言暫無題目", "code": "no_questions"}), 400

    # Get student state (create if not exists). Practice is open on every topic;
    # "unlocked" only means all prerequisites have been passed.
    state = StudentKnowledgeState.query.filter_by(
        student_id=student_id, knowledge_code=knowledge_code
    ).first()
    if not state:
        passed = {
            s.knowledge_code
            for s in StudentKnowledgeState.query.filter_by(student_id=student_id, is_passed=True).all()
        }
        state = StudentKnowledgeState(
            student_id=student_id,
            knowledge_code=knowledge_code,
            is_unlocked=all(p in passed for p in topic["parent_codes"]),
            is_passed=False,
            theta_ability=0.0,
        )
        db.session.add(state)
        db.session.flush()
    # θ from this topic's history; a topic with no answers starts from the student's other topics
    _refresh_theta(state)

    # Get LLM settings (DB first, then config fallback)
    llm_config = LLMSettings.query.first()

    # Create session — information-optimal difficulty (3PL correction for 4-option MCQ)
    # DSE Paper2 is 4-option → guessing c=0.25 gives slightly easier optimum for max information
    mode = data.get("mode", "start")  # "start" | "continue" | "easy" | "review"
    # Warm-up pace: questions where the student is expected to be right about 80% of the time
    success = WARMUP_SUCCESS if mode == "easy" else None
    target_b = _target_b(state.theta_ability, 1.0, 0.25, success)
    if mode == "review":
        return _create_review_session(state, lang, count)
    session = PracticeSession(
        student_id=student_id,
        knowledge_code=knowledge_code,
        target_difficulty=target_b,
        initial_theta=state.theta_ability,
        total_questions=count,
        status="GENERATING",
        # "continue" is scored and selected exactly like "normal" (both put seen questions last)
        session_type="continue" if mode == "continue" else "normal",
        lang=lang,
        target_success=success,
    )
    db.session.add(session)
    db.session.flush()

    # ── Question selection: reviewed bank (adaptive, one at a time) → static bank → AI (unreviewed) ──
    # Step 1: teacher-approved questions (真題/模擬題/reviewed AI) take the first slots; each one is
    # picked after the previous answer, nearest to b* of the updated θ (_serve_next_bank_question)
    bank_slots = min(count, approved_count)
    questions = []       # fillers after the bank slots, stored up front

    # Step 2: curated static bank (real DSE questions without a level tag → moderate anchor)
    remaining = count - bank_slots
    if remaining > 0:
        for q in get_bank_questions(knowledge_code, remaining, lang=lang) or []:
            q.setdefault('question_type', '真題')
            q.setdefault('difficulty_level', 'moderate')
            q.setdefault('difficulty_b', DIFFICULTY_TO_B['moderate'])
            questions.append(q)

    # Step 3: fill the rest with AI generation — practice only until a teacher approves it
    remaining = count - bank_slots - len(questions)
    if remaining > 0 and llm_config and llm_config.api_key:
        try:
            llm = LLMService(
                llm_config.api_url, llm_config.api_key, llm_config.model_name
            )
            # Fetch real DSE questions as style references for AI. LaTeX-source questions are
            # left out: the model would copy \begin{enumerate}/\includegraphics into KaTeX questions.
            ref_examples = []
            ref_qs = (
                UserQuestion.query
                .filter_by(knowledge_code=knowledge_code, is_approved=True, question_type='真題')
                .order_by(func.random())
                .limit(20)
                .all()
            )
            for rq in ref_qs:
                rd = json.loads(rq.raw_ai_json)
                if rd.get("format") != "latex" and len(ref_examples) < 3:
                    ref_examples.append(rd)

            ai_qs = llm.generate_questions(
                knowledge_code,
                topic["name"],
                topic["core_points"],
                str(session.target_difficulty),
                remaining,
                lang=lang,
                examples=ref_examples if ref_examples else None,
            )
            owner_id = _pending_review_owner_id()
            for q in ai_qs or []:
                if not all(k in q for k in ("question", "options", "correct_answer")):
                    continue
                q['question_type'] = 'AI題'
                q['times_wrong'] = 0
                q['unreviewed'] = True
                # Queue for teacher review (題庫管理 → 未審核)
                if owner_id is not None:
                    pending = UserQuestion(
                        student_id=owner_id,
                        raw_ai_json=json.dumps({k: v for k, v in q.items() if k != 'unreviewed'}, ensure_ascii=False),
                        knowledge_code=knowledge_code,
                        source_label="AI 練習自動生成",
                        is_parsed=True,
                        is_approved=False,
                        question_type='AI題',
                    )
                    db.session.add(pending)
                questions.append(q)
        except Exception as e:
            print(f"[create_session] AI generation failed: {e}")

    if not bank_slots and not questions:
        db.session.rollback()
        return jsonify({"error": "無法生成題目，請稍後重試"}), 500

    # Store fillers — 逐题 b 值（四档 2:3:3:2 对齐）
    for i, q in enumerate(questions):
        _add_session_question(session, bank_slots + i + 1, q)

    # Accuracy is computed over the questions actually served, not the requested count
    session.total_questions = bank_slots + len(questions)
    _serve_next_bank_question(session, state.theta_ability)
    session.status = "ACTIVE"
    db.session.commit()

    return jsonify(
        {
            "session_id": str(session.session_id),
            "knowledge_code": knowledge_code,
            "total_questions": session.total_questions,
            "target_difficulty": session.target_difficulty,
            "status": "ACTIVE",
        }
    )


@app.route("/api/sessions/<session_id>/questions")
@require_auth
def get_session_questions(session_id):
    sid = _parse_uuid(session_id)
    session = PracticeSession.query.filter_by(session_id=sid).first_or_404()
    if session.student_id != g.user.id:
        return jsonify({"error": "無權訪問此會話"}), 403
    # Questions are served one at a time: the next one is only chosen/revealed after an answer.
    # A mock paper shows the whole paper at once.
    rows = SessionQuestion.query.filter_by(session_id=sid).all()
    if session.session_type == "mock":
        questions = sorted(rows, key=lambda r: r.order_index)
    else:
        questions = _served_questions(rows)

    result = []
    for q in questions:
        qdata = json.loads(q.raw_ai_json)
        item = {
            "id": str(q.id),
            "order_index": q.order_index,
            "question": qdata["question"],
            "options": qdata.get("options") or {},
            "question_kind": qdata.get("question_kind", "mcq"),
            "source": qdata.get("source", ""),
            "question_type": qdata.get("question_type", ""),
            "times_wrong": qdata.get("times_wrong", 0),
            "question_difficulty": q.question_difficulty,
            "scored": _is_scored(session, qdata),
            "format": qdata.get("format", ""),
            "student_answer": q.student_answer,
            "is_correct": q.is_correct,
            "repeat": bool(qdata.get("repeat")),
            "knowledge_code": qdata.get("knowledge_code") or session.knowledge_code,
        }
        # Answer, trap and solution are only revealed once the question has been answered
        # (a mock paper: once it has been handed in)
        if q.student_answer is not None and (session.session_type != "mock" or session.status == "COMPLETED"):
            item["correct_answer"] = qdata["correct_answer"]
            item["hkdse_trap"] = qdata.get("hkdse_trap", "")
            item["solution"] = qdata.get("solution", "")
        if _is_open_question(qdata):
            # 自評題：作答前即可展開參考答案，供學生對照後自評
            item["reference_answer"] = qdata.get("reference_answer", "")
            item["solution"] = qdata.get("solution", "")
            item["marks"] = qdata.get("marks")
            item["source_exam"] = qdata.get("source_exam", "")
            item["is_new_2025"] = bool(qdata.get("is_new_2025"))
        result.append(item)

    return jsonify(
        {
            "session_id": str(session.session_id),
            "knowledge_code": session.knowledge_code,
            "session_type": session.session_type,
            "status": session.status,
            "total_questions": session.total_questions,
            "target_success": session.target_success,
            "time_limit": session.time_limit,
            "label": session.label,
            "seconds_left": _mock_seconds_left(session),
            "questions": result,
        }
    )


# ════════════════════════════════════════════════════════════════════════
# Answer Submission
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/questions/<question_id>/answer", methods=["POST"])
@require_auth
def submit_answer(question_id):
    data = request.json
    if not data or "answer" not in data:
        return jsonify({"error": "請提供答案"}), 400
    answer = data["answer"]

    qid = _parse_uuid(question_id)
    question = SessionQuestion.query.filter_by(id=qid).first_or_404()
    _qd0 = json.loads(question.raw_ai_json)
    if _is_open_question(_qd0):
        # 非選擇題：學生對照參考答案自評，✓ = 答對、✗ = 答錯
        if answer not in (OPEN_CORRECT, OPEN_WRONG):
            return jsonify({"error": "非選擇題請自評為 ✓ 或 ✗"}), 400
    elif answer not in ("A", "B", "C", "D"):
        return jsonify({"error": "答案必須為 A、B、C 或 D"}), 400
    session = PracticeSession.query.filter_by(session_id=question.session_id).first()
    if not session or session.student_id != g.user.id:
        return jsonify({"error": "無權操作此題目"}), 403
    if session.status == "COMPLETED":
        return jsonify({"error": "此練習已結束，不能再作答"}), 409
    if session.session_type == "mock":
        return jsonify({"error": "模擬卷請整份交卷"}), 409
    earlier_open = SessionQuestion.query.filter(
        SessionQuestion.session_id == session.session_id,
        SessionQuestion.order_index < question.order_index,
        SessionQuestion.student_answer.is_(None),
    ).count()
    if earlier_open:
        return jsonify({"error": "請按順序作答"}), 409
    qdata = json.loads(question.raw_ai_json)
    scored = _is_scored(session, qdata)
    state = StudentKnowledgeState.query.filter_by(
        student_id=session.student_id, knowledge_code=session.knowledge_code
    ).first()

    # Claim the question atomically: only the first submission is recorded
    is_correct = answer == qdata["correct_answer"]
    claimed = (
        SessionQuestion.query
        .filter(SessionQuestion.id == qid, SessionQuestion.student_answer.is_(None))
        .update(
            {"student_answer": answer, "is_correct": is_correct, "answered_at": datetime.now(timezone.utc),
             "theta_before": state.theta_ability if state else None},
            synchronize_session=False,
        )
    )
    if not claimed:
        db.session.rollback()
        db.session.refresh(question)
        theta_now = state.theta_ability if state else 0.0
        return jsonify(
            {
                "already_answered": True,
                "is_correct": question.is_correct,
                "student_answer": question.student_answer,
                "correct_answer": qdata["correct_answer"],
                "hkdse_trap": qdata.get("hkdse_trap", ""),
                "solution": qdata.get("solution", ""),
                "scored": scored,
                "new_theta": round(theta_now, 2),
                "theta_before": round(theta_now, 2),
                "theta_gain": 0.0,
                "mastery": engine.get_mastery(theta_now),
            }
        )
    db.session.expire(question)

    # Update session correct count (after the claim so the count sees this answer)
    session.correct_count = SessionQuestion.query.filter_by(
        session_id=session.session_id, is_correct=True
    ).count()

    q_disc, q_guess = _question_params(qdata)
    theta_before = state.theta_ability
    expected_before = engine.get_expected_score(theta_before, question.question_difficulty, q_disc, q_guess)
    items = _scored_history(session.student_id, session.knowledge_code).get(session.knowledge_code, [])
    if scored:
        # θ = posterior mean over the topic's scored history, this answer included
        _refresh_theta(state, items)
        state.updated_at = datetime.now(timezone.utc)
        # Track wrong answers on the bank question
        if not is_correct:
            uq_id = qdata.get("user_question_id")
            if uq_id:
                uq = UserQuestion.query.filter_by(id=_parse_uuid(uq_id)).first()
                if uq:
                    uq.times_wrong = (uq.times_wrong or 0) + 1
    se_after = state.theta_se if state.theta_se is not None else 1.0
    mastery_after = engine.get_mastery(state.theta_ability)
    # Pick the next bank question from the updated θ (retry / review sessions replay a fixed list)
    if session.session_type not in ("retry", "review"):
        _serve_next_bank_question(session, state.theta_ability)
    progress = _pass_progress(items, state.is_passed)

    db.session.commit()

    return jsonify(
        {
            "is_correct": is_correct,
            "correct_answer": qdata["correct_answer"],
            "hkdse_trap": qdata.get("hkdse_trap", ""),
            "solution": qdata.get("solution", ""),
            "scored": scored,
            "new_theta": round(state.theta_ability, 2),
            "theta_before": round(theta_before, 2),
            "theta_gain": round(state.theta_ability - theta_before, 2),
            "expected_p": round(expected_before, 3),
            "se": round(se_after, 3),
            "mastery": mastery_after,
            "mastery_low": engine.get_mastery(state.theta_ability - se_after),
            "mastery_high": engine.get_mastery(state.theta_ability + se_after),
            "confidence": engine.confidence_band(se_after),
            "attempts": len(items),
            "is_passed": bool(state.is_passed),
            **progress,
        }
    )


# ════════════════════════════════════════════════════════════════════════
# Session Completion
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/sessions/<session_id>/complete", methods=["POST"])
@require_auth
def complete_session(session_id):
    sid = _parse_uuid(session_id)
    session = PracticeSession.query.filter_by(session_id=sid).first_or_404()
    if session.student_id != g.user.id:
        return jsonify({"error": "無權操作此會話"}), 403
    if session.session_type == "mock":
        return jsonify({"error": "模擬卷請用交卷接口"}), 400
    session.status = "COMPLETED"

    # Fillers that were never shown (session ended early) are dropped, so total = questions served
    rows = SessionQuestion.query.filter_by(session_id=sid).all()
    all_qs = _served_questions(rows)
    for q in rows:
        if q not in all_qs:
            db.session.delete(q)
    session.total_questions = len(all_qs)
    # Only scored questions count toward the session accuracy; unanswered scored ones count as wrong
    scored_qs = [q for q in all_qs if _is_scored(session, json.loads(q.raw_ai_json))]
    scored_total = len(scored_qs)
    scored_correct = sum(1 for q in scored_qs if q.is_correct)

    state_now = StudentKnowledgeState.query.filter_by(
        student_id=session.student_id, knowledge_code=session.knowledge_code
    ).first()
    theta_after = state_now.theta_ability if state_now else 0.0
    theta_before = session.initial_theta if session.initial_theta is not None else theta_after

    # Evidence on this topic alone (prior N(0,1)): every scored answer so far, across sessions.
    # The cross-topic prior helps selection and cold start but never counts toward passing.
    items = _scored_history(session.student_id, session.knowledge_code).get(session.knowledge_code, [])
    own = _own_posterior(items)
    pass_probability = engine.probability_at_least(own, PASS_THETA)
    se_topic = state_now.theta_se if state_now and state_now.theta_se is not None else own["se"]

    # Display accuracy: scored questions; a practice-only session (retry / all AI) shows its raw accuracy
    shown_correct, shown_total = (scored_correct, scored_total) if scored_total else (session.correct_count, session.total_questions)
    result = engine.evaluate_session(
        shown_correct,
        shown_total,
        theta_before=round(theta_before, 2),
        theta_after=round(theta_after, 2),
        avg_se=se_topic,
    )
    # kept for older clients: the estimate from this topic's own answers
    result["map_theta"] = round(own["theta"], 2)
    result["map_se"] = round(own["se"], 3)
    result["mastery"] = engine.get_mastery(theta_after)
    result["next_difficulty"] = engine.get_next_difficulty(theta_after, 1.0, 0.25)
    result["scored_total"] = scored_total
    result["scored_correct"] = scored_correct

    # ── Pass this topic and unlock DAG children: not a retry session, enough scored questions on
    # the topic, and the posterior is confident enough that θ is above the pass line
    if session.session_type == "retry":
        pass_blocked = "retry"
    elif len(items) < MIN_SCORED_FOR_PASS:
        pass_blocked = "too_few_scored"
    elif pass_probability < PASS_CONFIDENCE:
        pass_blocked = "below_threshold"
    else:
        pass_blocked = None
    result["passed"] = pass_blocked is None
    result["pass_blocked_reason"] = pass_blocked
    result["pass_probability"] = round(pass_probability, 3)
    result["pass_required"] = PASS_CONFIDENCE
    result["pass_theta"] = PASS_THETA
    result["topic_scored_count"] = len(items)
    result["min_scored_for_pass"] = MIN_SCORED_FOR_PASS
    result["answers_to_pass"] = None if pass_blocked is None else _pass_progress(items)["answers_to_pass"]
    result["position"] = _topic_position(theta_after, se_topic, len(items))
    if pass_blocked is None and state_now:
        from knowledge_graph import get_children, can_unlock
        state_now.is_passed = True
        passed_codes = {
            s.knowledge_code
            for s in StudentKnowledgeState.query.filter_by(student_id=session.student_id, is_passed=True).all()
        }
        passed_codes.add(session.knowledge_code)
        unlocked_next = []
        for child in get_children(session.knowledge_code):
            if can_unlock(child["code"], passed_codes):
                st = StudentKnowledgeState.query.filter_by(
                    student_id=session.student_id, knowledge_code=child["code"]
                ).first()
                if st:
                    st.is_unlocked = True
                else:
                    db.session.add(StudentKnowledgeState(
                        student_id=session.student_id,
                        knowledge_code=child["code"],
                        is_unlocked=True,
                        is_passed=False,
                        theta_ability=0.0,
                    ))
                unlocked_next.append(child["code"])
        result["unlocked_next"] = unlocked_next

    result["correct_count"] = session.correct_count
    result["total_questions"] = session.total_questions
    result["session_type"] = session.session_type
    result["answers"] = _answers_summary(all_qs)

    db.session.commit()
    return jsonify(result)


def _answers_summary(questions):
    """Per-question review list shown after a session: answer, correct answer, solution."""
    answers_summary = []
    for q in questions:
        session = q.session
        qdata = json.loads(q.raw_ai_json)
        answers_summary.append(
            {
                "order_index": q.order_index,
                "question": qdata["question"],
                "options": qdata.get("options"),
                "question_kind": qdata.get("question_kind", "mcq"),
                "reference_answer": qdata.get("reference_answer", ""),
                "student_answer": q.student_answer,
                "correct_answer": qdata["correct_answer"],
                "is_correct": q.is_correct,
                "scored": _is_scored(session, qdata),
                "format": qdata.get("format", ""),
                "solution": qdata.get("solution", ""),
                "hkdse_trap": qdata.get("hkdse_trap", ""),
                "trap_analysis": qdata.get("trap_analysis"),
                "solution_steps": qdata.get("solution_steps"),
                "knowledge_code": qdata.get("knowledge_code") or session.knowledge_code,
            }
        )
    return answers_summary


@app.route("/api/sessions/<session_id>/retry-wrong", methods=["POST"])
@require_auth
def retry_wrong_session(session_id):
    """Create a practice-only session with the wrong questions of a completed session."""
    sid = _parse_uuid(session_id)
    old_session = PracticeSession.query.filter_by(session_id=sid).first_or_404()
    if old_session.student_id != g.user.id:
        return jsonify({"error": "無權操作此會話"}), 403
    if old_session.session_type == "mock":
        return jsonify({"error": "模擬卷的錯題會按知識點進入錯題複習"}), 400

    wrong_qs = (
        SessionQuestion.query
        .filter_by(session_id=sid, is_correct=False)
        .order_by(SessionQuestion.order_index)
        .all()
    )
    if not wrong_qs:
        return jsonify({"error": "沒有錯誤題目可重新練習"}), 400

    state = StudentKnowledgeState.query.filter_by(
        student_id=g.user.id, knowledge_code=old_session.knowledge_code
    ).first()
    new_session = PracticeSession(
        student_id=g.user.id,
        knowledge_code=old_session.knowledge_code,
        target_difficulty=old_session.target_difficulty,
        initial_theta=state.theta_ability if state else 0.0,
        total_questions=len(wrong_qs),
        status="ACTIVE",
        session_type="retry",
    )
    db.session.add(new_session)
    db.session.flush()

    for i, wq in enumerate(wrong_qs):
        sq = SessionQuestion(
            session_id=new_session.session_id,
            order_index=i + 1,
            question_difficulty=wq.question_difficulty,
            raw_ai_json=wq.raw_ai_json,
        )
        db.session.add(sq)

    db.session.commit()
    return jsonify({
        "session_id": str(new_session.session_id),
        "knowledge_code": new_session.knowledge_code,
        "total_questions": len(wrong_qs),
        "target_difficulty": new_session.target_difficulty,
        "session_type": "retry",
        "status": "ACTIVE",
    })


# ════════════════════════════════════════════════════════════════════════
# Mock paper (DSE Paper 2 format: 45 MCQ in 75 minutes)
# ════════════════════════════════════════════════════════════════════════
MOCK_QUESTIONS = 45
MOCK_MINUTES = 75
MOCK_LEVEL_MIX = [("easy", 9), ("moderate", 14), ("demanding", 13), ("very_demanding", 9)]  # 2:3:3:2
MOCK_GRACE_SECONDS = 120  # hand-ins later than this after the deadline are flagged late


def _mock_seconds_left(session):
    if session.session_type != "mock" or not session.time_limit or session.status == "COMPLETED":
        return None
    started = _naive_utc(session.created_at)
    elapsed = (_naive_utc(datetime.now(timezone.utc)) - started).total_seconds()
    return max(0, int(session.time_limit - elapsed))


def _ensure_mock_topic_row():
    if db.session.get(KnowledgeGraph, MOCK_CODE) is None:
        db.session.add(KnowledgeGraph(code=MOCK_CODE, name="模擬卷", module="Mock", parent_code=""))
        db.session.flush()


def _mock_candidates(lang):
    """Approved 4-option MCQ bank questions in the language (written questions are not in Paper 2)."""
    return [
        uq for uq in UserQuestion.query.filter(
            UserQuestion.is_approved.is_(True),
            UserQuestion.knowledge_code.isnot(None),
            UserQuestion.knowledge_code.not_in([chapter["code"] for chapter in CONSOLIDATION_CHAPTERS]),
            or_(UserQuestion.language.is_(None), UserQuestion.language == _session_lang(lang)),
        ).all()
        if not _is_open_question(json.loads(uq.raw_ai_json))
    ]


def _question_number(uq):
    try:
        return int(str(json.loads(uq.raw_ai_json).get("question_number", "")).lstrip("Qq"))
    except ValueError:
        return 999


@app.route("/api/mock-papers")
@require_auth
def list_mock_papers():
    """Past papers available as a full mock (a year with 45 MCQs in this language) plus the mixed paper."""
    years = {}
    for uq in _mock_candidates(request.args.get("lang")):
        if uq.exam_year and uq.source_label == "DSE統一題庫":
            years[uq.exam_year] = years.get(uq.exam_year, 0) + 1
    done = {
        s.label for s in PracticeSession.query.filter_by(
            student_id=g.user.id, session_type="mock", status="COMPLETED").all()
    }
    return jsonify({
        "questions": MOCK_QUESTIONS,
        "minutes": MOCK_MINUTES,
        "years": [{"year": y, "done": y in done} for y, n in sorted(years.items(), reverse=True)
                  if n >= MOCK_QUESTIONS],
    })


@app.route("/api/mock-sessions", methods=["POST"])
@require_auth
def create_mock_session():
    """
    A timed mock paper. `year`: that year's real Paper 2 in its own order; omitted / "mixed":
    45 questions across all topics at the 2:3:3:2 level mix, unseen first, easy to hard.
    """
    data = request.json or {}
    lang = _session_lang(data.get("lang"))
    year = str(data.get("year") or "mixed")
    try:
        minutes = max(5, min(180, int(data.get("minutes") or MOCK_MINUTES)))
    except (TypeError, ValueError):
        minutes = MOCK_MINUTES
    pool = _mock_candidates(lang)
    if year != "mixed":
        picked = sorted((uq for uq in pool if uq.exam_year == year and uq.source_label == "DSE統一題庫"),
                        key=_question_number)
        if not picked:
            return jsonify({"error": "沒有這一年的試卷"}), 400
    else:
        seen = set()
        for sq in (SessionQuestion.query.join(PracticeSession, SessionQuestion.session_id == PracticeSession.session_id)
                   .filter(PracticeSession.student_id == g.user.id).all()):
            seen |= _question_keys(json.loads(sq.raw_ai_json))
        random.shuffle(pool)
        pool.sort(key=lambda uq: _is_seen(uq, seen))  # stable: unseen first, otherwise shuffled
        picked, used = [], set()

        def take(uq):
            ident = "pair:" + uq.pair_key if uq.pair_key else str(uq.id)
            if ident in used:
                return False
            used.add(ident)
            picked.append(uq)
            return True

        for level, n in MOCK_LEVEL_MIX:
            for uq in pool:
                if n == 0:
                    break
                if _normalize_difficulty(uq.difficulty_level or "moderate") == level and take(uq):
                    n -= 1
        for uq in pool:  # a level short of questions: top up from the others
            if len(picked) >= MOCK_QUESTIONS:
                break
            take(uq)
        if len(picked) < 10:
            return jsonify({"error": "題庫題目不足，暫時無法組卷"}), 400
        picked.sort(key=_effective_b)
    _ensure_mock_topic_row()
    session = PracticeSession(
        student_id=g.user.id,
        knowledge_code=MOCK_CODE,
        target_difficulty=0.0,
        initial_theta=None,
        total_questions=len(picked),
        status="ACTIVE",
        session_type="mock",
        lang=lang,
        time_limit=minutes * 60,
        label=year,
    )
    db.session.add(session)
    db.session.flush()
    for i, uq in enumerate(picked):
        _add_session_question(session, i + 1, _bank_question_dict(uq))
    db.session.commit()
    return jsonify({
        "session_id": str(session.session_id),
        "knowledge_code": MOCK_CODE,
        "total_questions": session.total_questions,
        "session_type": "mock",
        "time_limit": session.time_limit,
        "label": year,
        "status": "ACTIVE",
    })


@app.route("/api/sessions/<session_id>/submit-mock", methods=["POST"])
@require_auth
def submit_mock(session_id):
    """
    Hand in a mock paper: {answers: {question_id: "A".."D"}}. Answers count as scored evidence
    for each question's own topic; blanks score 0 on the paper but are not used for θ (running
    out of time says little about the question). No topic is passed here.
    """
    sid = _parse_uuid(session_id)
    session = PracticeSession.query.filter_by(session_id=sid).first_or_404()
    if session.student_id != g.user.id:
        return jsonify({"error": "無權操作此會話"}), 403
    if session.session_type != "mock":
        return jsonify({"error": "不是模擬卷"}), 400
    if session.status == "COMPLETED":
        return jsonify({"error": "此模擬卷已交卷"}), 409
    answers = (request.json or {}).get("answers") or {}
    # Handed in well after the deadline (e.g. the tab was left open): still marked, but flagged
    late = bool(session.time_limit) and (
        (_naive_utc(datetime.now(timezone.utc)) - _naive_utc(session.created_at)).total_seconds()
        > session.time_limit + MOCK_GRACE_SECONDS
    )

    rows = sorted(SessionQuestion.query.filter_by(session_id=sid).all(), key=lambda r: r.order_index)
    states, touched = {}, []

    def state_for(code):
        if code not in states:
            st = StudentKnowledgeState.query.filter_by(student_id=g.user.id, knowledge_code=code).first()
            if st is None:
                topic = get_topic_by_code(code)
                passed = {s.knowledge_code for s in StudentKnowledgeState.query.filter_by(
                    student_id=g.user.id, is_passed=True).all()}
                st = StudentKnowledgeState(
                    student_id=g.user.id, knowledge_code=code, is_passed=False, theta_ability=0.0,
                    is_unlocked=all(p in passed for p in (topic["parent_codes"] if topic else [])),
                )
                db.session.add(st)
                db.session.flush()
                _refresh_theta(st)
            states[code] = st
        return states[code]

    base = datetime.now(timezone.utc)
    per_topic = {}
    for r in rows:
        qd = json.loads(r.raw_ai_json)
        code = qd.get("knowledge_code") or MOCK_CODE
        ans = answers.get(str(r.id))
        t = per_topic.setdefault(code, {"correct": 0, "total": 0, "answered": 0})
        t["total"] += 1
        if ans not in ("A", "B", "C", "D"):
            continue
        st = state_for(code) if get_topic_by_code(code) else None
        r.student_answer = ans
        r.is_correct = ans == qd["correct_answer"]
        r.answered_at = base + timedelta(microseconds=r.order_index)  # keeps the paper order in history
        r.theta_before = st.theta_ability if st else None
        t["answered"] += 1
        t["correct"] += int(r.is_correct)
        if not r.is_correct and qd.get("user_question_id"):
            uq = UserQuestion.query.filter_by(id=_parse_uuid(qd["user_question_id"])).first()
            if uq:
                uq.times_wrong = (uq.times_wrong or 0) + 1
        if st is not None and st not in touched:
            touched.append(st)
    db.session.flush()
    for st in touched:
        _refresh_theta(st)
        st.updated_at = datetime.now(timezone.utc)
    session.correct_count = sum(t["correct"] for t in per_topic.values())
    session.status = "COMPLETED"
    db.session.flush()

    topics = []
    for code, t in per_topic.items():
        topic = get_topic_by_code(code)
        topics.append({"code": code, "name": topic["name"] if topic else code,
                       "name_en": topic["name_en"] if topic else code, **t})
    topics.sort(key=lambda t: (t["correct"] / t["total"], t["code"]))
    result = {
        "session_id": str(session.session_id),
        "session_type": "mock",
        "label": session.label,
        "late": late,
        "correct_count": session.correct_count,
        "total_questions": session.total_questions,
        "answered": sum(t["answered"] for t in per_topic.values()),
        "accuracy": round(session.correct_count / session.total_questions * 100, 1) if session.total_questions else 0,
        "topics": topics,
        "position": _overall_position(g.user.id),
        "answers": _answers_summary(rows),
    }
    db.session.commit()
    return jsonify(result)


# ════════════════════════════════════════════════════════════════════════
# LLM Settings
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/settings/llm", methods=["GET", "POST"])
@require_teacher
def llm_settings():
    if request.method == "GET":
        config = LLMSettings.query.first()
        if config:
            return jsonify(
                {
                    "api_url": config.api_url,
                    "api_key": config.api_key[:8] + "****" if config.api_key else "",
                    "model_name": config.model_name,
                    "has_key": bool(config.api_key),
                }
            )
        return jsonify(
            {
                "api_url": "https://api.deepseek.com/chat/completions",
                "api_key": "",
                "model_name": "deepseek-chat",
                "has_key": False,
            }
        )

    data = request.json
    config = LLMSettings.query.first()
    if not config:
        config = LLMSettings()
        db.session.add(config)

    if "api_url" in data:
        config.api_url = data["api_url"]
    if "api_key" in data and data.get("api_key") is not None and not data["api_key"].endswith("****"):
        config.api_key = data["api_key"]
    if "model_name" in data:
        config.model_name = data["model_name"]

    config.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"message": "設置已更新"})


@app.route("/api/settings/llm/test", methods=["POST"])
@require_teacher
def test_llm_connection():
    """Test the LLM API connection by sending a minimal request.

    Expects JSON: { api_url, api_key, model_name }
    """
    data = request.json
    if not data:
        return jsonify({"error": "請提供設置信息"}), 400

    api_url = data.get("api_url", "")
    api_key = data.get("api_key", "")
    model_name = data.get("model_name", "")

    if not api_url or not api_key or not model_name:
        return jsonify({"error": "請填寫完整的 API 地址、Key 和模型名稱"}), 400

    # If key is masked, look up the real key from database
    if api_key.endswith("****"):
        stored = LLMSettings.query.first()
        if stored and stored.api_key:
            api_key = stored.api_key

    # Auto-append /chat/completions if missing (OpenAI-compatible convention)
    if not api_url.rstrip("/").endswith("/chat/completions"):
        api_url = api_url.rstrip("/") + "/chat/completions"

    try:
        import requests as req
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": "Reply with: OK"}],
            "max_tokens": 10,
            "temperature": 0,
        }
        resp = req.post(api_url, headers=headers, json=payload, timeout=30)

        if resp.status_code == 401:
            return jsonify({"error": "API Key 無效或已過期"}), 400
        if resp.status_code == 404:
            return jsonify({"error": "API 地址或模型名稱不正確，請確認已填寫完整地址（如 https://api.deepseek.com/chat/completions）及正確的模型名稱"}), 400
        if resp.status_code == 400:
            try:
                err = resp.json().get("error", {}).get("message", resp.text[:200])
            except Exception:
                err = resp.text[:200]
            return jsonify({"error": f"API 請求失敗: {err}"}), 400

        resp.raise_for_status()
        result = resp.json()

        if "choices" in result and result["choices"]:
            reply = result["choices"][0].get("message", {}).get("content", "")
            return jsonify({"message": f"連接成功！模型回覆: {reply[:100]}"})

        return jsonify({"message": "連接成功（回覆格式異常但連接正常）"})

    except req.exceptions.Timeout:
        return jsonify({"error": "連接超時（30秒），請檢查 API 地址"}), 400
    except req.exceptions.ConnectionError:
        return jsonify({"error": f"無法連接 {api_url}，請檢查地址是否正確"}), 400
    except Exception as e:
        return jsonify({"error": f"連接失敗: {type(e).__name__}: {str(e)[:200]}"}), 400


# ════════════════════════════════════════════════════════════════════════
# Image Parse LLM Settings (separate from question generation LLM)
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/settings/image-parse-llm", methods=["GET", "POST"])
@require_teacher
def image_parse_llm_settings():
    if request.method == "GET":
        config = ImageParseLLMSettings.query.first()
        if config:
            return jsonify({
                "api_url": config.api_url,
                "api_key": config.api_key[:8] + "****" if config.api_key else "",
                "model_name": config.model_name,
                "has_key": bool(config.api_key),
            })
        return jsonify({
            "api_url": "",
            "api_key": "",
            "model_name": "",
            "has_key": False,
        })

    data = request.json
    config = ImageParseLLMSettings.query.first()
    if not config:
        config = ImageParseLLMSettings()
        db.session.add(config)

    if "api_url" in data:
        config.api_url = data["api_url"]
    if "api_key" in data and data.get("api_key") is not None and not data["api_key"].endswith("****"):
        config.api_key = data["api_key"]
    if "model_name" in data:
        config.model_name = data["model_name"]

    config.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"message": "設置已更新"})


@app.route("/api/settings/image-parse-llm/test", methods=["POST"])
@require_teacher
def test_image_parse_llm_connection():
    data = request.json
    if not data:
        return jsonify({"error": "請提供設置信息"}), 400

    api_url = data.get("api_url", "")
    api_key = data.get("api_key", "")
    model_name = data.get("model_name", "")

    if not api_url or not api_key or not model_name:
        return jsonify({"error": "請填寫完整的 API 地址、Key 和模型名稱"}), 400

    try:
        import requests as req
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        # Send a tiny image to test vision capability
        import base64 as b64mod
        tiny_png = b64mod.b64encode(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
        ).decode()
        payload = {
            "model": model_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": "Reply with: OK"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{tiny_png}"}},
                ],
            }],
            "max_tokens": 10,
            "temperature": 0,
        }
        resp = req.post(api_url, headers=headers, json=payload, timeout=30)

        if resp.status_code == 401:
            return jsonify({"error": "API Key 無效或已過期"}), 400
        if resp.status_code == 404:
            return jsonify({"error": "API 地址無效或模型不支援圖片輸入"}), 400
        if resp.status_code == 400:
            try:
                err = resp.json().get("error", {}).get("message", resp.text[:200])
            except Exception:
                err = resp.text[:200]
            return jsonify({"error": f"API 請求失敗: {err}"}), 400

        resp.raise_for_status()
        result = resp.json()

        if "choices" in result and result["choices"]:
            reply = result["choices"][0].get("message", {}).get("content", "")
            return jsonify({"message": f"連接成功！模型回覆: {reply[:100]}"})

        return jsonify({"message": "連接成功（回覆格式異常但連接正常）"})

    except req.exceptions.Timeout:
        return jsonify({"error": "連接超時（30秒），請檢查 API 地址"}), 400
    except req.exceptions.ConnectionError:
        return jsonify({"error": f"無法連接 {api_url}，請檢查地址是否正確"}), 400
    except Exception as e:
        return jsonify({"error": f"連接失敗: {type(e).__name__}: {str(e)[:200]}"}), 400


# ════════════════════════════════════════════════════════════════════════
# MinerU Settings
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/settings/mineru", methods=["GET", "POST"])
@require_teacher
def mineru_settings():
    if request.method == "GET":
        config = MinerUSettings.query.first()
        if config:
            return jsonify({
                "api_url": config.api_url,
                "api_key": config.api_key[:8] + "****" if config.api_key else "",
                "enabled": config.enabled,
                "has_key": bool(config.api_key),
            })
        return jsonify({
            "api_url": "",
            "api_key": "",
            "enabled": False,
            "has_key": False,
        })

    data = request.json
    config = MinerUSettings.query.first()
    if not config:
        config = MinerUSettings()
        db.session.add(config)

    if "api_url" in data:
        config.api_url = data["api_url"]
    if "api_key" in data and data.get("api_key") is not None and not data["api_key"].endswith("****"):
        config.api_key = data["api_key"]
    if "enabled" in data:
        config.enabled = bool(data["enabled"])

    config.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"message": "設置已更新"})


@app.route("/api/settings/mineru/test", methods=["POST"])
@require_teacher
def test_mineru_connection():
    data = request.json
    if not data:
        return jsonify({"error": "請提供設置信息"}), 400

    api_url = data.get("api_url", "")
    api_key = data.get("api_key", "")

    if not api_url:
        return jsonify({"error": "請填寫 MinerU API 地址"}), 400

    try:
        import requests as req

        base_url = api_url.rstrip("/")
        api_key_for_test = api_key

        if "/v4/" in base_url:
            # Precise API: test with batch endpoint
            v4_base = base_url.split("/extract")[0] if "/extract" in base_url else base_url.rstrip("/task")
            auth_headers = {"Content-Type": "application/json"}
            if api_key_for_test:
                auth_headers["Authorization"] = f"Bearer {api_key_for_test}"
            try:
                resp = req.post(
                    f"{v4_base.rstrip('/task')}/file-urls/batch",
                    headers=auth_headers,
                    json={"files": [{"name": "test.pdf"}], "model_version": "vlm"},
                    timeout=10,
                )
                if resp.status_code == 200:
                    return jsonify({"message": f"Precise API 連接成功！"})
                elif resp.status_code == 401:
                    return jsonify({"error": "API Key 無效或已過期"}), 400
                return jsonify({"error": f"Precise API 返回 ({resp.status_code})"}), 400
            except Exception as e:
                return jsonify({"error": f"Precise API 連接失敗: {type(e).__name__}"}), 400
        elif "mineru.net" in base_url:
            # Agent API
            resp = req.post(
                "https://mineru.net/api/v1/agent/parse/file",
                headers={"Content-Type": "application/json"},
                json={"file_name": "test.pdf"},
                timeout=10,
            )
            if resp.status_code in (200, 400):
                return jsonify({"message": "Agent API 連接成功！"})
            return jsonify({"error": f"Agent API 返回 ({resp.status_code})"}), 400
        else:
            # Local MinerU: health check
            headers = {}
            if api_key_for_test:
                headers["Authorization"] = f"Bearer {api_key_for_test}"
            parse_url = base_url if base_url.endswith("/file_parse") else base_url + "/file_parse"
            health_url = base_url.rstrip("/") + "/health"
            try:
                resp = req.get(health_url, headers=headers, timeout=10)
                if resp.status_code == 200:
                    return jsonify({"message": f"本地 MinerU 連接成功：{parse_url}"})
            except Exception:
                pass
            try:
                resp = req.post(parse_url, headers=headers, timeout=10)
                if resp.status_code < 500:
                    return jsonify({"message": f"本地 MinerU 連接成功：{parse_url}"})
            except Exception:
                pass
            return jsonify({"error": "本地 MinerU 服務不可達"}), 400

    except req.exceptions.Timeout:
        return jsonify({"error": "連接超時，請檢查 API 地址"}), 400
    except req.exceptions.ConnectionError:
        return jsonify({"error": f"無法連接 {api_url}，請檢查地址是否正確"}), 400
    except Exception as e:
        return jsonify({"error": f"連接失敗: {type(e).__name__}: {str(e)[:200]}"}), 400


# ════════════════════════════════════════════════════════════════════════
# Prompt Settings (editable AI prompts for DSE upload)
# ════════════════════════════════════════════════════════════════════════
def _get_default_prompts():
    try:
        from prompt_defaults import get_defaults
        return get_defaults()
    except Exception:
        return {"vision_system_zh": "", "vision_system_en": "", "markdown_system_zh": "", "markdown_system_en": "", "review_system_zh": "", "review_system_en": ""}

def _ensure_prompt_settings():
    cfg = PromptSettings.query.first()
    if not cfg:
        cfg = PromptSettings()
        defaults = _get_default_prompts()
        cfg.vision_system_zh = defaults.get("vision_system_zh", "")
        cfg.vision_system_en = defaults.get("vision_system_en", "")
        cfg.markdown_system_zh = defaults.get("markdown_system_zh", "")
        cfg.markdown_system_en = defaults.get("markdown_system_en", "")
        cfg.review_system_zh = defaults.get("review_system_zh", "")
        cfg.review_system_en = defaults.get("review_system_en", "")
        db.session.add(cfg)
        db.session.commit()
    return cfg

def _get_effective_prompt(prompt_type: str, lang: str) -> str:
    """Get effective prompt: custom if saved, else default."""
    defaults = _get_default_prompts()
    cfg = PromptSettings.query.first()
    if not cfg:
        return defaults.get(f"{prompt_type}_{'en' if lang=='en' else 'zh'}", "")
    key = f"{prompt_type}_{'en' if lang=='en' else 'zh'}"
    val = getattr(cfg, key, "") or ""
    if val.strip():
        return val
    return defaults.get(key, "")


@app.route("/api/settings/prompts", methods=["GET", "POST"])
@require_auth
def prompt_settings():
    if request.method == "GET":
        cfg = PromptSettings.query.first()
        defaults = _get_default_prompts()
        if not cfg:
            return jsonify({
                "vision_system_zh": defaults["vision_system_zh"],
                "vision_system_en": defaults["vision_system_en"],
                "markdown_system_zh": defaults["markdown_system_zh"],
                "markdown_system_en": defaults["markdown_system_en"],
                "review_system_zh": defaults.get("review_system_zh", ""),
                "review_system_en": defaults.get("review_system_en", ""),
                "is_custom": False,
            })
        return jsonify({
            "vision_system_zh": cfg.vision_system_zh or defaults["vision_system_zh"],
            "vision_system_en": cfg.vision_system_en or defaults["vision_system_en"],
            "markdown_system_zh": cfg.markdown_system_zh or defaults["markdown_system_zh"],
            "markdown_system_en": cfg.markdown_system_en or defaults["markdown_system_en"],
            "review_system_zh": getattr(cfg, "review_system_zh", "") or defaults.get("review_system_zh", ""),
            "review_system_en": getattr(cfg, "review_system_en", "") or defaults.get("review_system_en", ""),
            "is_custom": bool((cfg.vision_system_zh or "").strip() or (cfg.markdown_system_zh or "").strip() or (getattr(cfg, "review_system_zh", "") or "").strip()),
            "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
        })
    # POST — save (teacher only)
    if g.user.role != "teacher":
        return jsonify({"error": "權限不足，僅教師可編輯提示詞"}), 403
    data = request.json or {}
    cfg = PromptSettings.query.first()
    if not cfg:
        cfg = PromptSettings()
        db.session.add(cfg)
    for key in ["vision_system_zh", "vision_system_en", "markdown_system_zh", "markdown_system_en", "review_system_zh", "review_system_en"]:
        if key in data:
            setattr(cfg, key, data[key])
    cfg.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"message": "提示詞已更新"})

@app.route("/api/settings/prompts/defaults", methods=["GET"])
@require_auth
def prompt_defaults_api():
    return jsonify(_get_default_prompts())

@app.route("/api/settings/prompts/reset", methods=["POST"])
@require_teacher
def prompt_reset():
    cfg = PromptSettings.query.first()
    if cfg:
        defaults = _get_default_prompts()
        cfg.vision_system_zh = defaults["vision_system_zh"]
        cfg.vision_system_en = defaults["vision_system_en"]
        cfg.markdown_system_zh = defaults["markdown_system_zh"]
        cfg.markdown_system_en = defaults["markdown_system_en"]
        if "review_system_zh" in defaults:
            cfg.review_system_zh = defaults["review_system_zh"]
            cfg.review_system_en = defaults["review_system_en"]
        cfg.updated_at = datetime.now(timezone.utc)
        db.session.commit()
    return jsonify({"message": "已重置為默認提示詞"})


# ════════════════════════════════════════════════════════════════════════
# File Upload & Image Serving
# ════════════════════════════════════════════════════════════════════════
def _allowed_file(filename):
    """Check if a filename has an allowed extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


@app.route("/api/upload/image", methods=["POST"])
@require_teacher
def upload_image():
    """Upload an image or PDF file. PDFs are converted to PNG pages.

    Accepts multipart/form-data with a 'file' field.
    Returns JSON: { filenames: [...], urls: [...] }
    """
    if "file" not in request.files:
        return jsonify({"error": "沒有文件"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "未選擇文件"}), 400

    if not _allowed_file(file.filename):
        return jsonify({"error": "不支援的文件格式，請上傳圖片、PDF 或 MD 文件"}), 400

    ext = file.filename.rsplit(".", 1)[1].lower()
    filenames = []

    if ext == "pdf":
        # Convert each PDF page to PNG using PyMuPDF
        import fitz

        pdf_bytes = file.read()
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        except Exception:
            return jsonify({"error": "無法解析 PDF 文件"}), 400

        for page_num in range(len(doc)):
            page = doc[page_num]
            pix = page.get_pixmap(dpi=200)
            img_name = f"{uuid_mod.uuid4().hex}.png"
            pix.save(os.path.join(Config.UPLOAD_FOLDER, img_name))
            filenames.append(img_name)
        doc.close()

        if not filenames:
            return jsonify({"error": "PDF 沒有可提取的頁面"}), 400
    else:
        # Image file — save directly with UUID name
        img_name = f"{uuid_mod.uuid4().hex}.{ext}"
        file.save(os.path.join(Config.UPLOAD_FOLDER, img_name))
        filenames.append(img_name)

    urls = [f"/api/images/{f}" for f in filenames]
    return jsonify({"filenames": filenames, "urls": urls})


@app.route("/api/images/<filename>")
def serve_image(filename):
    """Serve an uploaded image file with path-traversal protection."""
    if ".." in filename or "/" in filename or "\\" in filename:
        return jsonify({"error": "非法文件名"}), 400
    return send_from_directory(Config.UPLOAD_FOLDER, filename)


# ════════════════════════════════════════════════════════════════════════
# User Question CRUD
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/questions/upload", methods=["POST"])
@require_teacher
def upload_question():
    """Upload images and parse the question using AI.

    Expects JSON: { image_filenames: [...], student_id, lang }
    Creates a UserQuestion with AI-parsed content.
    """
    try:
        data = request.json
        if not data:
            return jsonify({"error": "請求格式錯誤，請提供 JSON 數據"}), 400

        image_filenames = data.get("image_filenames", [])
        student_id = g.user.id
        lang = data.get("lang", "zh-HK")

        if not image_filenames:
            return jsonify({"error": "沒有圖片"}), 400

        # Build full paths for the images
        image_paths = [
            os.path.join(Config.UPLOAD_FOLDER, f) for f in image_filenames
        ]
        # Filter out non-existent files
        image_paths = [p for p in image_paths if os.path.exists(p)]
        if not image_paths:
            return jsonify({"error": "找不到圖片文件"}), 400

        # Check parse cache
        file_hash = _compute_file_hash(image_filenames)
        cached = _check_cache(file_hash, "vision")

        if cached:
            print(f"[upload_question] Cache hit for hash={file_hash[:12]}...")
            questions = cached["questions"]
            llm_raw = cached["llm_raw_response"]
        else:
            # Get image parse LLM settings (separate from question generation)
            llm_config = ImageParseLLMSettings.query.first()
            if not llm_config or not llm_config.api_key:
                return jsonify({"error": "請先在設置中配置圖片解析模型的 API Key"}), 400

            llm = LLMService(llm_config.api_url, llm_config.api_key, llm_config.model_name)
            result, error_msg, llm_raw = llm.parse_question_from_image(image_paths, lang=lang, upload_folder=Config.UPLOAD_FOLDER, custom_system_prompt=_get_effective_prompt("vision_system", lang))

            if not result:
                return jsonify({"error": error_msg or "AI 解析失敗，請稍後重試"}), 500

            questions = result.get("questions", [])
            print(f"[upload_question] LLM returned {len(questions)} question(s)")

            # Save to cache (no auto figure extraction)
            cache_items = []
            for q_data in questions:
                q_data.pop("_cropped_figures", None)
                cache_items.append({
                    "parsed_data": {k: v for k, v in q_data.items()},
                    "image_filenames": [],
                })
            _save_cache(file_hash, "vision", "", llm_raw or "", cache_items)

        # Build UserQuestion entries
        items_to_save = []
        if cached:
            items_to_save = questions  # already [{parsed_data, image_filenames}, ...]
        else:
            for q_data in questions:
                q_data.pop("_cropped_figures", None)
                items_to_save.append({"parsed_data": q_data, "image_filenames": []})

        saved_questions = []

        for item in items_to_save:
            q_data = item["parsed_data"]
            final_filenames = item["image_filenames"]
            # four-level difficulty (2:3:3:2)
            lvl, b_val = _qdata_difficulty(q_data)
            q_data["difficulty_level"] = lvl
            q_data["difficulty"] = lvl
            q_data["difficulty_b"] = b_val

            uq = UserQuestion(
                student_id=student_id,
                raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                knowledge_code=q_data.get("knowledge_code", "A-01"),
                exam_year=q_data.get("exam_year", ""),
                question_number=q_data.get("question_number", ""),
                image_filenames="[]",
                difficulty_level=lvl,
                difficulty_b=b_val,
                is_parsed=True,
                is_approved=False,
            )
            db.session.add(uq)
            db.session.flush()
            saved_questions.append({
                "id": str(uq.id),
                "parsed_data": q_data,
                "image_filenames": [],
            })

        db.session.commit()

        return jsonify({
            "questions": saved_questions,
            "cached": bool(cached),
            "llm_raw_response": llm_raw or "",
        })
    except Exception as e:
        db.session.rollback()
        print(f"[upload_question] Error: {type(e).__name__}: {e}")
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/questions/upload-mineru", methods=["POST"])
@require_teacher
def upload_question_mineru():
    """Upload images/PDF, parse with MinerU first, then extract JSON with LLM.

    Expects JSON: { image_filenames: [...], student_id, lang }
    """
    try:
        data = request.json
        if not data:
            return jsonify({"error": "請求格式錯誤，請提供 JSON 數據"}), 400

        image_filenames = data.get("image_filenames", [])
        student_id = g.user.id
        lang = data.get("lang", "zh-HK")

        if not image_filenames:
            return jsonify({"error": "沒有文件"}), 400

        # Check parse cache
        file_hash = _compute_file_hash(image_filenames)
        cached = _check_cache(file_hash, "mineru")

        if cached:
            print(f"[upload_question_mineru] Cache hit for hash={file_hash[:12]}...")
            saved_questions = []
            for item in cached["questions"]:
                q_data = item.get("parsed_data", item)
                final_filenames = item.get("image_filenames", [])
                uq = UserQuestion(
                    student_id=student_id,
                    raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                    knowledge_code=q_data.get("knowledge_code", "A-01"),
                    exam_year=q_data.get("exam_year", ""),
                    question_number=q_data.get("question_number", ""),
                    image_filenames="[]",
                    is_parsed=True,
                    is_approved=False,
                )
                db.session.add(uq)
                db.session.flush()
                saved_questions.append({
                    "id": str(uq.id),
                    "parsed_data": q_data,
                    "image_filenames": [],
                })
            db.session.commit()
            return jsonify({
                "questions": saved_questions,
                "cached": True,
                "mineru_markdown": cached["mineru_markdown"][:2000],
                "llm_raw_response": cached["llm_raw_response"],
            })

        # Step 1: Parse with MinerU
        mineru_config = MinerUSettings.query.first()
        if not mineru_config or not mineru_config.api_url:
            return jsonify({"error": "請先在設置中配置 MinerU API 地址"}), 400

        import requests as req

        mineru_headers = {}
        if mineru_config.api_key:
            mineru_headers["Authorization"] = f"Bearer {mineru_config.api_key}"

        # Send each file to MinerU and collect markdown
        all_markdown = []

        # Detect online vs local MinerU API
        base_url = mineru_config.api_url.rstrip("/")
        is_online = "mineru.net" in base_url

        if is_online:
            # ── Online MinerU API (Agent Lightweight) ────────────────
            # Two-step: POST to get upload URL, PUT file, then poll for result
            agent_base = "https://mineru.net/api/v1/agent"

            for fname in image_filenames:
                fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
                if not os.path.exists(fpath):
                    continue

                # Step 1: Get signed upload URL
                step1_resp = req.post(
                    f"{agent_base}/parse/file",
                    headers={"Content-Type": "application/json"},
                    json={"file_name": fname, "language": "ch"},
                    timeout=30,
                )
                if step1_resp.status_code != 200:
                    try:
                        err = step1_resp.json().get("msg", step1_resp.text[:200])
                    except Exception:
                        err = step1_resp.text[:200]
                    return jsonify({"error": f"MinerU 上傳準備失敗 ({step1_resp.status_code}): {err}"}), 500

                step1_data = step1_resp.json().get("data", {})
                task_id = step1_data.get("task_id")
                upload_url = step1_data.get("file_url")
                if not task_id or not upload_url:
                    return jsonify({"error": "MinerU 未返回上傳地址"}), 500

                # Step 2: PUT file to signed URL
                with open(fpath, "rb") as f:
                    put_resp = req.put(upload_url, data=f, timeout=120)
                if put_resp.status_code not in (200, 201):
                    return jsonify({"error": f"MinerU 文件上傳失敗 ({put_resp.status_code})"}), 500

                # Step 3: Poll for result
                for _ in range(30):  # max ~60s
                    time.sleep(2)
                    poll_resp = req.get(
                        f"{agent_base}/parse/{task_id}",
                        timeout=30,
                    )
                    if poll_resp.status_code != 200:
                        continue
                    poll_data = poll_resp.json().get("data", {})
                    state = poll_data.get("state", "")
                    if state == "done":
                        # Get markdown content (may be inline or CDN URL)
                        md = poll_data.get("md_content", "")
                        if not md:
                            md = poll_data.get("markdown", poll_data.get("content", ""))
                        if not md:
                            md_url = poll_data.get("markdown_url", "")
                            if md_url:
                                md_resp = req.get(md_url, timeout=30)
                                if md_resp.status_code == 200:
                                    md = md_resp.text
                        if not md:
                            for url_key in ("full_zip_url", "result_url", "cdn_url", "md_url"):
                                url_val = poll_data.get(url_key, "")
                                if not url_val:
                                    continue
                                md_resp = req.get(url_val, timeout=30)
                                if md_resp.status_code == 200:
                                    md = md_resp.text
                                    break
                        if md:
                            all_markdown.append(md)
                        break
                    elif state == "failed":
                        err_msg = poll_data.get("err_msg", "未知錯誤")
                        return jsonify({"error": f"MinerU 解析失敗: {err_msg}"}), 500
                    # pending/running/converting — keep polling
                else:
                    return jsonify({"error": "MinerU 解析超時，請稍後重試"}), 500
        else:
            # ── Local MinerU API ──────────────────────────────────────
            if base_url.endswith("/file_parse"):
                mineru_parse_url = base_url
            else:
                mineru_parse_url = base_url + "/file_parse"

            for fname in image_filenames:
                fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
                if not os.path.exists(fpath):
                    continue

                with open(fpath, "rb") as f:
                    files = {"files": (fname, f)}
                    resp = req.post(
                        mineru_parse_url,
                        headers=mineru_headers,
                        files=files,
                        data={"return_md": "true"},
                        timeout=120,
                    )

                if resp.status_code != 200:
                    try:
                        err_data = resp.json()
                        err = err_data.get("error", err_data.get("msg", resp.text[:200]))
                    except Exception:
                        err = resp.text[:200]
                    return jsonify({"error": f"MinerU 解析失敗 ({resp.status_code}): {err}"}), 500

                result = resp.json()
                md = ""
                if isinstance(result, dict):
                    md = result.get("md", result.get("markdown", result.get("text", "")))
                    if not md and "results" in result:
                        for r in (result["results"] if isinstance(result["results"], list) else [result["results"]]):
                            if isinstance(r, dict):
                                md += r.get("md", r.get("markdown", ""))
                elif isinstance(result, str):
                    md = result

                if md:
                    all_markdown.append(md)

        if not all_markdown:
            return jsonify({"error": "MinerU 未返回有效內容，請檢查文件是否為有效的 PDF/圖片"}), 500

        markdown_content = "\n\n---\n\n".join(all_markdown)

        # Step 2: Extract structured JSON with LLM (use text generation model, not vision)
        gen_config = LLMSettings.query.first()
        if not gen_config or not gen_config.api_key:
            return jsonify({"error": "請先在設置中配置出題模型的 API Key"}), 400

        llm = LLMService(
            gen_config.api_url,
            gen_config.api_key,
            gen_config.model_name,
        )
        result, error_msg, llm_raw = None, "", ""
        for item in llm.parse_question_from_markdown(markdown_content, lang=lang, custom_system_prompt=_get_effective_prompt("markdown_system", lang)):
            if isinstance(item, tuple):
                result, error_msg, llm_raw = item

        if not result:
            return jsonify({"error": error_msg or "LLM 提取題目失敗"}), 500

        # result is {"questions": [q1, q2, ...]}
        questions = result.get("questions", [])

        saved_questions = []
        for q_data in questions:
            uq = UserQuestion(
                student_id=student_id,
                raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                knowledge_code=q_data.get("knowledge_code", "A-01"),
                exam_year=q_data.get("exam_year", ""),
                question_number=q_data.get("question_number", ""),
                image_filenames="[]",
                is_parsed=True,
                is_approved=False,
            )
            db.session.add(uq)
            db.session.flush()
            saved_questions.append({
                "id": str(uq.id),
                "parsed_data": q_data,
                "image_filenames": [],
            })

        db.session.commit()

        # Save to cache
        cache_items = []
        for sq in saved_questions:
            cache_items.append({
                "parsed_data": sq["parsed_data"],
                "image_filenames": sq["image_filenames"],
            })
        _save_cache(file_hash, "mineru", markdown_content, llm_raw or "", cache_items)

        return jsonify({
            "questions": saved_questions,
            "cached": False,
            "mineru_markdown": markdown_content[:2000],
            "llm_raw_response": llm_raw or "",
        })
    except Exception as e:
        db.session.rollback()
        print(f"[upload_question_mineru] Error: {type(e).__name__}: {e}")
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/questions/upload-mineru-stream", methods=["POST"])
@require_teacher
def upload_question_mineru_stream():
    """SSE streaming version of MinerU parse — sends progress events."""
    try:
        data = request.json
        if not data:
            return jsonify({"error": "請求格式錯誤"}), 400

        image_filenames = data.get("image_filenames", [])
        student_id = g.user.id
        lang = data.get("lang", "zh-HK")
        convert_only = data.get("convert_only", False)

        if not image_filenames:
            return jsonify({"error": "沒有文件"}), 400

        # Check parse cache
        file_hash = _compute_file_hash(image_filenames)
        cached = _check_cache(file_hash, "mineru")

        if cached:
            # Cache hit — return cached results via SSE
            def generate_cached():
                ctx = app.app_context()
                ctx.push()
                try:
                    yield _sse_event("progress", "已找到緩存，跳過解析")
                    if cached["mineru_markdown"]:
                        yield _sse_event("raw_output", json.dumps({
                            "type": "mineru_md", "content": cached["mineru_markdown"],
                        }, ensure_ascii=False))
                    # If convert_only, return markdown only
                    if convert_only:
                        yield _sse_event("done", json.dumps({
                            "markdown": cached["mineru_markdown"],
                            "cached": True,
                        }, ensure_ascii=False))
                        return
                    if cached["llm_raw_response"]:
                        yield _sse_event("raw_output", json.dumps({
                            "type": "llm_response", "content": cached["llm_raw_response"],
                        }, ensure_ascii=False))

                    # Create UserQuestion entries from cached data
                    saved_questions = []
                    for item in cached["questions"]:
                        q_data = item.get("parsed_data", item)
                        final_filenames = item.get("image_filenames", [])
                        uq = UserQuestion(
                            student_id=student_id,
                            raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                            knowledge_code=q_data.get("knowledge_code", "A-01"),
                            exam_year=q_data.get("exam_year", ""),
                            question_number=q_data.get("question_number", ""),
                            image_filenames="[]",
                            is_parsed=True,
                            is_approved=False,
                        )
                        db.session.add(uq)
                        db.session.flush()
                        saved_questions.append({
                            "id": str(uq.id),
                            "parsed_data": q_data,
                            "image_filenames": [],
                        })
                    db.session.commit()

                    final_data = json.dumps({
                        "questions": saved_questions,
                        "cached": True,
                    }, ensure_ascii=False)
                    yield _sse_event("done", final_data)
                except Exception as e:
                    db.session.rollback()
                    yield _sse_event("error", f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}")
                finally:
                    ctx.pop()

            return Response(generate_cached(), mimetype="text/event-stream", headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            })

        mineru_config = MinerUSettings.query.first()
        if not mineru_config or not mineru_config.api_url:
            return jsonify({"error": "請先在設置中配置 MinerU API 地址"}), 400

        import requests as req

        def generate():
            ctx = app.app_context()
            ctx.push()
            try:
                yield _sse_event("progress", "正在連接 MinerU 服務...")

                all_markdown = []
                base_url = mineru_config.api_url.rstrip("/")
                api_key = mineru_config.api_key

                # Determine API type and try in order: Precise → Agent → Local
                is_online = "mineru.net" in base_url
                is_precise_api = "/v4/" in base_url
                precise_failed = False

                # ── Attempt 1: Precise API (batch upload with token) ──
                if is_precise_api:
                    v4_base = base_url.split("/extract")[0] if "/extract" in base_url else base_url.rstrip("/task")
                    yield _sse_event("progress", "正在使用 Precise API 上傳...")

                    auth_headers = {"Content-Type": "application/json"}
                    if api_key:
                        auth_headers["Authorization"] = f"Bearer {api_key}"

                    total = len(image_filenames)
                    files_payload = [{"name": fname, "data_id": fname} for fname in image_filenames if os.path.exists(os.path.join(Config.UPLOAD_FOLDER, fname))]
                    if files_payload:
                        yield _sse_event("progress", f"正在創建上傳任務（{len(files_payload)} 個文件）...")
                        batch_resp = req.post(
                            f"{v4_base.rstrip('/task')}/file-urls/batch",
                            headers=auth_headers,
                            json={"files": files_payload, "model_version": "vlm"},
                            timeout=30,
                        )

                        if batch_resp.status_code == 200:
                            batch_data = batch_resp.json().get("data", {})
                            print(f"[mineru-debug] Precise batch: {json.dumps(batch_data, ensure_ascii=False)[:500]}")

                            batch_task_id = batch_data.get("task_id", "")
                            records = batch_data.get("records", []) or batch_data.get("files", []) or batch_data.get("upload_urls", [])
                            if records and not isinstance(records[0], dict):
                                records = [{"name": image_filenames[i] if i < len(image_filenames) else f"file_{i}", "upload_urls": [records[i]]} for i in range(min(len(records), len(image_filenames)))]
                            if not records:
                                url = batch_data.get("upload_url", batch_data.get("file_url", ""))
                                if url:
                                    records = [{"name": image_filenames[0], "upload_urls": [url]}]

                            if records:
                                for i, rec in enumerate(records):
                                    fname = rec.get("name", "")
                                    urls = rec.get("upload_urls", [])
                                    if not urls:
                                        continue
                                    fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
                                    if not os.path.exists(fpath):
                                        continue
                                    yield _sse_event("progress", f"正在上傳文件 {i+1}/{total}...")
                                    with open(fpath, "rb") as f:
                                        put_resp = req.put(urls[0], data=f, timeout=120)
                                    if put_resp.status_code not in (200, 201):
                                        yield _sse_event("error", f"文件 {fname} 上傳失敗 ({put_resp.status_code})")
                                        return

                                yield _sse_event("progress", "文件上傳完成，等待解析（最多 5 分鐘）...")
                                for attempt in range(150):
                                    time.sleep(2)
                                    poll_resp = req.get(f"{v4_base.rstrip('/task')}/extract-results/batch/{batch_task_id}", headers=auth_headers, timeout=30)
                                    if poll_resp.status_code != 200:
                                        continue
                                    pd = poll_resp.json().get("data", poll_resp.json())
                                    state = pd.get("state", "")
                                    if state == "done":
                                        for r in (pd.get("records", []) or []):
                                            rd = r.get("result", r)
                                            if isinstance(rd, dict):
                                                md = rd.get("md", rd.get("markdown", rd.get("md_content", "")))
                                                if md: all_markdown.append(md)
                                        yield _sse_event("progress", "解析完成")
                                        break
                                    elif state == "failed":
                                        yield _sse_event("error", "MinerU 解析失敗")
                                        return
                                    elif attempt % 10 == 0:
                                        yield _sse_event("progress", f"解析中... ({(attempt+1)*2}s)")
                                else:
                                    yield _sse_event("progress", "Precise API 超時，切換到 Agent API...")
                                    precise_failed = True
                            else:
                                yield _sse_event("progress", "Precise API 未返回上傳記錄，切換到 Agent API...")
                                precise_failed = True
                        else:
                            yield _sse_event("progress", f"Precise API 不可用（{batch_resp.status_code}），切換到 Agent API...")
                            precise_failed = True
                    else:
                        precise_failed = True

                # ── Attempt 2: fall through to Agent or Local ──
                if all_markdown:
                    pass  # Precise succeeded, skip to LLM extraction
                elif is_online:
                    # ── Agent API (no token needed, IP-based) ──────────
                    agent_base = "https://mineru.net/api/v1/agent"
                    total = len(image_filenames)

                    for idx, fname in enumerate(image_filenames):
                        fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
                        if not os.path.exists(fpath):
                            continue

                        label = f"文件 {idx+1}/{total}" if total > 1 else "文件"
                        yield _sse_event("progress", f"[{label}] 正在上傳...")

                        # Step 1: Get signed upload URL
                        step1_resp = req.post(
                            f"{agent_base}/parse/file",
                            headers={"Content-Type": "application/json"},
                            json={"file_name": fname, "language": "ch"},
                            timeout=30,
                        )
                        if step1_resp.status_code != 200:
                            try:
                                err = step1_resp.json().get("msg", step1_resp.text[:200])
                            except Exception:
                                err = step1_resp.text[:200]
                            yield _sse_event("error", f"上傳準備失敗 ({step1_resp.status_code}): {err}")
                            return

                        step1_data = step1_resp.json().get("data", {})
                        task_id = step1_data.get("task_id")
                        upload_url = step1_data.get("file_url")
                        if not task_id or not upload_url:
                            yield _sse_event("error", "MinerU 未返回上傳地址")
                            return

                        # Step 2: PUT file
                        yield _sse_event("progress", f"[{label}] 正在上傳文件到 MinerU...")
                        with open(fpath, "rb") as f:
                            put_resp = req.put(upload_url, data=f, timeout=120)
                        if put_resp.status_code not in (200, 201):
                            yield _sse_event("error", f"文件上傳失敗 ({put_resp.status_code})")
                            return

                        # Step 3: Poll for result
                        yield _sse_event("progress", f"[{label}] 正在解析中（最多 3 分鐘）...")
                        for attempt in range(90):
                            time.sleep(2)
                            poll_resp = req.get(f"{agent_base}/parse/{task_id}", timeout=30)
                            if poll_resp.status_code != 200:
                                continue
                            poll_data = poll_resp.json().get("data", {})
                            state = poll_data.get("state", "")
                            if state == "done":
                                md = poll_data.get("md_content", "")
                                if not md:
                                    md = poll_data.get("markdown", poll_data.get("content", ""))
                                if not md:
                                    # Agent API returns markdown_url (CDN link)
                                    md_url = poll_data.get("markdown_url", "")
                                    if md_url:
                                        md_resp = req.get(md_url, timeout=30)
                                        if md_resp.status_code == 200:
                                            md = md_resp.text
                                if not md:
                                    for url_key in ("full_zip_url", "result_url", "cdn_url", "md_url"):
                                        url_val = poll_data.get(url_key, "")
                                        if not url_val:
                                            continue
                                        md_resp = req.get(url_val, timeout=30)
                                        if md_resp.status_code == 200:
                                            md = md_resp.text
                                            break
                                if md:
                                    all_markdown.append(md)
                                yield _sse_event("progress", f"[{label}] 解析完成")
                                break
                            elif state == "failed":
                                err_msg = poll_data.get("err_msg", "未知錯誤")
                                yield _sse_event("error", f"MinerU 解析失敗: {err_msg}")
                                return
                            else:
                                elapsed = (attempt + 1) * 2
                                yield _sse_event("progress", f"[{label}] 解析中... ({elapsed}s)")
                        else:
                            yield _sse_event("error", "MinerU 解析超時（超過 3 分鐘）")
                            return
                else:
                    # Local API
                    yield _sse_event("progress", "正在使用本地 MinerU 解析...")
                    mineru_headers = {}
                    if mineru_config.api_key:
                        mineru_headers["Authorization"] = f"Bearer {mineru_config.api_key}"
                    parse_url = base_url if base_url.endswith("/file_parse") else base_url + "/file_parse"
                    for fname in image_filenames:
                        fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
                        if not os.path.exists(fpath):
                            continue
                        with open(fpath, "rb") as f:
                            resp = req.post(parse_url, headers=mineru_headers, files={"files": (fname, f)}, data={"return_md": "true"}, timeout=120)
                        if resp.status_code != 200:
                            try:
                                err = resp.json().get("error", resp.text[:200])
                            except Exception:
                                err = resp.text[:200]
                            yield _sse_event("error", f"MinerU 解析失敗 ({resp.status_code}): {err}")
                            return
                        result = resp.json()
                        md = ""
                        if isinstance(result, dict):
                            md = result.get("md", result.get("markdown", result.get("text", "")))
                            if not md and "results" in result:
                                for r in (result["results"] if isinstance(result["results"], list) else [result["results"]]):
                                    if isinstance(r, dict):
                                        md += r.get("md", r.get("markdown", ""))
                        elif isinstance(result, str):
                            md = result
                        if md:
                            all_markdown.append(md)

                if not all_markdown:
                    yield _sse_event("error", "MinerU 未返回有效內容")
                    return

                markdown_content = "\n\n---\n\n".join(all_markdown)

                # Send raw MinerU markdown to frontend
                yield _sse_event("raw_output", json.dumps({
                    "type": "mineru_md", "content": markdown_content,
                }, ensure_ascii=False))

                # If convert_only, stop here and return markdown
                if convert_only:
                    yield _sse_event("done", json.dumps({
                        "markdown": markdown_content,
                        "cached": False,
                    }, ensure_ascii=False))
                    return

                # Step 2: LLM extraction (use text generation model)
                yield _sse_event("progress", "正在用 AI 提取題目結構...")
                gen_config = LLMSettings.query.first()
                if not gen_config or not gen_config.api_key:
                    yield _sse_event("error", "請先在設置中配置出題模型的 API Key")
                    return

                llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
                parse_gen = llm.parse_question_from_markdown(markdown_content, lang=lang, custom_system_prompt=_get_effective_prompt("markdown_system", lang))
                result, error_msg, llm_raw = None, "", ""
                for chunk_result in parse_gen:
                    if isinstance(chunk_result, str):
                        # Progress message — forward as SSE event
                        yield _sse_event("progress", chunk_result)
                    else:
                        # Final result tuple
                        result, error_msg, llm_raw = chunk_result

                if not result:
                    yield _sse_event("error", error_msg or "LLM 提取題目失敗")
                    return

                # Send raw LLM response to frontend
                if llm_raw:
                    yield _sse_event("raw_output", json.dumps({
                        "type": "llm_response", "content": llm_raw,
                    }, ensure_ascii=False))

                # result is {"questions": [q1, q2, ...]}
                questions = result.get("questions", [])
                yield _sse_event("progress", f"已提取 {len(questions)} 道題目")

                # Save each question (no auto figure extraction — user can add images manually)
                saved_questions = []
                for q_data in questions:
                    uq = UserQuestion(
                        student_id=student_id,
                        raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                        knowledge_code=q_data.get("knowledge_code", "A-01"),
                        exam_year=q_data.get("exam_year", ""),
                        question_number=q_data.get("question_number", ""),
                        image_filenames="[]",
                        is_parsed=True,
                        is_approved=False,
                    )
                    db.session.add(uq)
                    db.session.flush()
                    saved_questions.append({
                        "id": str(uq.id),
                        "parsed_data": q_data,
                        "image_filenames": [],
                    })

                db.session.commit()

                # Save to cache
                cache_items = []
                for sq in saved_questions:
                    cache_items.append({
                        "parsed_data": sq["parsed_data"],
                        "image_filenames": sq["image_filenames"],
                    })
                _save_cache(file_hash, "mineru", markdown_content, llm_raw or "", cache_items)

                final_data = json.dumps({
                    "questions": saved_questions,
                    "mineru_markdown": markdown_content[:2000],
                    "cached": False,
                }, ensure_ascii=False)
                yield _sse_event("done", final_data)

            except Exception as e:
                db.session.rollback()
                yield _sse_event("error", f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}")
            finally:
                ctx.pop()

        return Response(generate(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        })
    except Exception as e:
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


def _check_missing_images(qdata, image_filenames_json):
    """Check if question text references images but none are attached."""
    import re
    q_text = qdata.get("question", "")
    solution = qdata.get("solution", "")
    combined = q_text + " " + solution

    # Patterns that indicate image references (Chinese + English)
    img_patterns = [
        r'如圖', r'見圖', r'看圖', r'看以下', r'圖中', r'圖示',
        r'參看附圖', r'附圖', r'圖形顯示', r'下列圖',
        r'as\s+shown\s+in', r'refer\s+to\s+(?:the\s+)?(?:figure|diagram|graph)',
        r'in\s+the\s+(?:figure|diagram|graph|table)',
        r'see\s+(?:the\s+)?(?:figure|diagram|graph)',
        r'<!--\s*image\s*-->',
        r'!\[',
    ]

    has_ref = any(re.search(p, combined, re.IGNORECASE) for p in img_patterns)
    if not has_ref:
        return None

    # Check if images are actually attached
    try:
        imgs = json.loads(image_filenames_json) if image_filenames_json else []
    except (json.JSONDecodeError, TypeError):
        imgs = []

    if imgs:
        return None  # Images are attached, no issue

    return "題目文字中引用了圖片（如「如圖」），但未附加任何圖片。請上傳相關圖片或移除圖片引用。"


def _sse_event(event_type, data):
    """Format a Server-Sent Event."""
    return f"event: {event_type}\ndata: {data}\n\n"


def _compute_file_hash(filenames: list[str]) -> str:
    """Compute SHA256 hash of all file contents combined, mixed with cache version."""
    h = hashlib.sha256()
    h.update(f"v{PARSE_CACHE_VERSION}".encode())
    for fname in sorted(filenames):
        fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
        if os.path.exists(fpath):
            with open(fpath, "rb") as f:
                for chunk in iter(lambda: f.read(8192), b""):
                    h.update(chunk)
    return h.hexdigest()


def _check_cache(file_hash: str, method: str):
    """Check parse cache. Returns dict with cached data or None."""
    cached = ParseCache.query.filter_by(file_hash=file_hash, parse_method=method).first()
    if not cached:
        return None
    return {
        "questions": json.loads(cached.parsed_questions),
        "mineru_markdown": cached.mineru_markdown or "",
        "llm_raw_response": cached.llm_raw_response or "",
    }


def _save_cache(file_hash: str, method: str, mineru_md: str, llm_raw: str, questions: list):
    """Save parse result to cache."""
    entry = ParseCache(
        file_hash=file_hash,
        parse_method=method,
        mineru_markdown=mineru_md,
        llm_raw_response=llm_raw,
        parsed_questions=json.dumps(questions, ensure_ascii=False),
    )
    db.session.add(entry)
    db.session.commit()


@app.route("/api/questions/extract-from-text", methods=["POST"])
@require_teacher
def extract_from_text():
    """SSE streaming: extract questions from raw text using LLM."""
    try:
        data = request.json
        if not data or not data.get("text", "").strip():
            return jsonify({"error": "沒有文本內容"}), 400

        text = data["text"]
        student_id = g.user.id
        lang = data.get("lang", "zh-HK")

        def generate():
            ctx = app.app_context()
            ctx.push()
            try:
                gen_config = LLMSettings.query.first()
                if not gen_config or not gen_config.api_key:
                    yield _sse_event("error", "請先在設置中配置出題模型的 API Key")
                    return

                yield _sse_event("progress", "正在用 AI 提取題目結構...")
                llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
                parse_gen = llm.parse_question_from_markdown(text, lang=lang, custom_system_prompt=_get_effective_prompt("markdown_system", lang))
                result, error_msg, llm_raw = None, "", ""
                for chunk_result in parse_gen:
                    if isinstance(chunk_result, str):
                        yield _sse_event("progress", chunk_result)
                    else:
                        result, error_msg, llm_raw = chunk_result

                if not result:
                    yield _sse_event("error", error_msg or "LLM 提取題目失敗")
                    return

                if llm_raw:
                    yield _sse_event("raw_output", json.dumps({
                        "type": "llm_response", "content": llm_raw,
                    }, ensure_ascii=False))

                questions = result.get("questions", [])
                yield _sse_event("progress", f"已提取 {len(questions)} 道題目")

                saved_questions = []
                for q_data in questions:
                    uq = UserQuestion(
                        student_id=student_id,
                        raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                        knowledge_code=q_data.get("knowledge_code", "A-01"),
                        exam_year=q_data.get("exam_year", ""),
                        question_number=q_data.get("question_number", ""),
                        image_filenames="[]",
                        is_parsed=True,
                        is_approved=False,
                    )
                    db.session.add(uq)
                    db.session.flush()
                    saved_questions.append({
                        "id": str(uq.id),
                        "parsed_data": q_data,
                        "image_filenames": [],
                    })

                db.session.commit()

                final_data = json.dumps({
                    "questions": saved_questions,
                    "cached": False,
                }, ensure_ascii=False)
                yield _sse_event("done", final_data)

            except Exception as e:
                db.session.rollback()
                yield _sse_event("error", f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}")
            finally:
                ctx.pop()

        return Response(generate(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        })
    except Exception as e:
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/parse-cache", methods=["GET"])
@require_teacher
def list_parse_cache():
    """List all parse cache entries."""
    entries = ParseCache.query.order_by(ParseCache.created_at.desc()).all()
    return jsonify([{
        "id": e.id,
        "file_hash": e.file_hash[:16] + "...",
        "parse_method": e.parse_method,
        "has_mineru_md": bool(e.mineru_markdown),
        "has_llm_raw": bool(e.llm_raw_response),
        "questions_count": len(json.loads(e.parsed_questions)) if e.parsed_questions else 0,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    } for e in entries])


@app.route("/api/parse-cache/<int:cache_id>", methods=["DELETE"])
@require_teacher
def delete_parse_cache(cache_id):
    """Delete a single parse cache entry."""
    entry = ParseCache.query.get(cache_id)
    if not entry:
        return jsonify({"error": "緩存記錄不存在"}), 404
    db.session.delete(entry)
    db.session.commit()
    return jsonify({"ok": True})


@app.route("/api/parse-cache", methods=["DELETE"])
@require_teacher
def clear_parse_cache():
    """Delete all parse cache entries."""
    count = ParseCache.query.delete()
    db.session.commit()
    return jsonify({"ok": True, "deleted": count})


@app.route("/api/questions/upload-md", methods=["POST"])
@require_teacher
def upload_question_md():
    """Parse a Markdown file directly with the text generation LLM.

    Expects JSON: { image_filenames: [...], student_id, lang }
    The first .md file content is sent to the LLM for structured extraction.
    """
    try:
        data = request.json
        if not data:
            return jsonify({"error": "請求格式錯誤"}), 400

        image_filenames = data.get("image_filenames", [])
        student_id = g.user.id
        lang = data.get("lang", "zh-HK")

        if not image_filenames:
            return jsonify({"error": "沒有文件"}), 400

        # Check parse cache
        file_hash = _compute_file_hash(image_filenames)
        cached = _check_cache(file_hash, "md")

        if cached:
            print(f"[upload_question_md] Cache hit for hash={file_hash[:12]}...")
            saved_questions = []
            for item in cached["questions"]:
                q_data = item.get("parsed_data", item)
                final_filenames = item.get("image_filenames", [])
                uq = UserQuestion(
                    student_id=student_id,
                    raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                    knowledge_code=q_data.get("knowledge_code", "A-01"),
                    exam_year=q_data.get("exam_year", ""),
                    question_number=q_data.get("question_number", ""),
                    image_filenames="[]",
                    is_parsed=True,
                    is_approved=False,
                )
                db.session.add(uq)
                db.session.flush()
                saved_questions.append({
                    "id": str(uq.id),
                    "parsed_data": q_data,
                    "image_filenames": [],
                })
            db.session.commit()
            return jsonify({
                "questions": saved_questions,
                "cached": True,
                "llm_raw_response": cached["llm_raw_response"],
            })

        # Read the first MD file content
        md_content = ""
        for fname in image_filenames:
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
            if not os.path.exists(fpath):
                continue
            with open(fpath, "r", encoding="utf-8") as f:
                md_content += f.read() + "\n\n"

        if not md_content:
            return jsonify({"error": "沒有找到 MD 文件"}), 400

        # Use text generation LLM
        gen_config = LLMSettings.query.first()
        if not gen_config or not gen_config.api_key:
            return jsonify({"error": "請先在設置中配置出題模型的 API Key"}), 400

        llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
        result, error_msg, llm_raw = None, "", ""
        for item in llm.parse_question_from_markdown(md_content, lang=lang, custom_system_prompt=_get_effective_prompt("markdown_system", lang)):
            if isinstance(item, tuple):
                result, error_msg, llm_raw = item

        if not result:
            return jsonify({"error": error_msg or "AI 提取題目失敗"}), 500

        # result is {"questions": [q1, q2, ...]}
        questions = result.get("questions", [])
        saved_questions = []

        for q_data in questions:
            uq = UserQuestion(
                student_id=student_id,
                raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                knowledge_code=q_data.get("knowledge_code", "A-01"),
                exam_year=q_data.get("exam_year", ""),
                question_number=q_data.get("question_number", ""),
                image_filenames="[]",
                is_parsed=True,
                is_approved=False,
            )
            db.session.add(uq)
            db.session.flush()
            saved_questions.append({
                "id": str(uq.id),
                "parsed_data": q_data,
                "image_filenames": [],
            })

        db.session.commit()

        # Save to cache
        cache_items = []
        for sq in saved_questions:
            cache_items.append({
                "parsed_data": sq["parsed_data"],
                "image_filenames": sq["image_filenames"],
            })
        _save_cache(file_hash, "md", "", llm_raw or "", cache_items)

        return jsonify({
            "questions": saved_questions,
            "cached": False,
            "llm_raw_response": llm_raw or "",
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/questions/upload-md-stream", methods=["POST"])
@require_teacher
def upload_question_md_stream():
    """SSE streaming version of MD parse — sends progress events."""
    try:
        data = request.json
        if not data:
            return jsonify({"error": "請求格式錯誤"}), 400

        image_filenames = data.get("image_filenames", [])
        student_id = g.user.id
        lang = data.get("lang", "zh-HK")

        if not image_filenames:
            return jsonify({"error": "沒有文件"}), 400

        # Check parse cache
        file_hash = _compute_file_hash(image_filenames)
        cached = _check_cache(file_hash, "md")

        if cached:
            def generate_cached():
                ctx = app.app_context()
                ctx.push()
                try:
                    yield _sse_event("progress", "已找到緩存，跳過解析")
                    if cached["llm_raw_response"]:
                        yield _sse_event("raw_output", json.dumps({
                            "type": "llm_response", "content": cached["llm_raw_response"],
                        }, ensure_ascii=False))

                    saved_questions = []
                    for item in cached["questions"]:
                        q_data = item.get("parsed_data", item)
                        final_filenames = item.get("image_filenames", [])
                        uq = UserQuestion(
                            student_id=student_id,
                            raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                            knowledge_code=q_data.get("knowledge_code", "A-01"),
                            exam_year=q_data.get("exam_year", ""),
                            question_number=q_data.get("question_number", ""),
                            image_filenames="[]",
                            is_parsed=True,
                            is_approved=False,
                        )
                        db.session.add(uq)
                        db.session.flush()
                        saved_questions.append({
                            "id": str(uq.id),
                            "parsed_data": q_data,
                            "image_filenames": [],
                        })
                    db.session.commit()

                    final_data = json.dumps({
                        "questions": saved_questions,
                        "cached": True,
                    }, ensure_ascii=False)
                    yield _sse_event("done", final_data)
                except Exception as e:
                    db.session.rollback()
                    yield _sse_event("error", f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}")
                finally:
                    ctx.pop()

            return Response(generate_cached(), mimetype="text/event-stream", headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            })

        # Read MD file content
        md_content = ""
        for fname in image_filenames:
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
            if not os.path.exists(fpath):
                continue
            with open(fpath, "r", encoding="utf-8") as f:
                md_content += f.read() + "\n\n"

        if not md_content:
            return jsonify({"error": "沒有找到 MD 文件"}), 400

        def generate():
            ctx = app.app_context()
            ctx.push()
            try:
                yield _sse_event("progress", "正在用 AI 解析 MD 文件...")

                gen_config = LLMSettings.query.first()
                if not gen_config or not gen_config.api_key:
                    yield _sse_event("error", "請先在設置中配置出題模型的 API Key")
                    return

                llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
                parse_gen = llm.parse_question_from_markdown(md_content, lang=lang, custom_system_prompt=_get_effective_prompt("markdown_system", lang))
                result, error_msg, llm_raw = None, "", ""
                for chunk_result in parse_gen:
                    if isinstance(chunk_result, str):
                        yield _sse_event("progress", chunk_result)
                    else:
                        result, error_msg, llm_raw = chunk_result

                if not result:
                    yield _sse_event("error", error_msg or "AI 提取題目失敗")
                    return

                if llm_raw:
                    yield _sse_event("raw_output", json.dumps({
                        "type": "llm_response", "content": llm_raw,
                    }, ensure_ascii=False))

                questions = result.get("questions", [])
                yield _sse_event("progress", f"已提取 {len(questions)} 道題目")

                saved_questions = []
                for q_data in questions:
                    uq = UserQuestion(
                        student_id=student_id,
                        raw_ai_json=json.dumps(q_data, ensure_ascii=False),
                        knowledge_code=q_data.get("knowledge_code", "A-01"),
                        exam_year=q_data.get("exam_year", ""),
                        question_number=q_data.get("question_number", ""),
                        image_filenames="[]",
                        is_parsed=True,
                        is_approved=False,
                    )
                    db.session.add(uq)
                    db.session.flush()
                    saved_questions.append({
                        "id": str(uq.id),
                        "parsed_data": q_data,
                        "image_filenames": [],
                    })
                db.session.commit()

                # Save to cache
                cache_items = []
                for sq in saved_questions:
                    cache_items.append({
                        "parsed_data": sq["parsed_data"],
                        "image_filenames": sq["image_filenames"],
                    })
                _save_cache(file_hash, "md", "", llm_raw or "", cache_items)

                final_data = json.dumps({
                    "questions": saved_questions,
                    "cached": False,
                }, ensure_ascii=False)
                yield _sse_event("done", final_data)

            except Exception as e:
                db.session.rollback()
                yield _sse_event("error", f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}")
            finally:
                ctx.pop()

        return Response(generate(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        })

    except Exception as e:
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/user-questions", methods=["GET"])
@require_teacher
def list_user_questions():
    """List user-uploaded questions with search, filter and pagination."""
    student_id = g.user.id
    knowledge_code = request.args.get("knowledge_code", "")
    keyword = request.args.get("keyword", "")
    exam_year = request.args.get("exam_year", "")
    is_approved = request.args.get("is_approved", "")
    question_type = request.args.get("question_type", "")
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)

    query = UserQuestion.query.filter_by(student_id=student_id)
    if knowledge_code:
        query = query.filter_by(knowledge_code=knowledge_code)
    if exam_year:
        query = query.filter_by(exam_year=exam_year)
    if is_approved == "true":
        query = query.filter_by(is_approved=True)
    elif is_approved == "false":
        query = query.filter_by(is_approved=False)
    if question_type:
        query = query.filter_by(question_type=question_type)
    language = request.args.get("language", "")
    if language in ("zh-HK", "en"):
        query = query.filter_by(language=language)
    if keyword:
        query = query.filter(UserQuestion.raw_ai_json.like(f"%{keyword}%"))

    total = query.count()
    questions = (
        query.order_by(UserQuestion.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    result = []
    for q in questions:
        qdata = json.loads(q.raw_ai_json)
        # four-level difficulty fallback
        diff_lvl = getattr(q, 'difficulty_level', None) or qdata.get('difficulty_level') or qdata.get('difficulty') or 'moderate'
        diff_lvl = _normalize_difficulty(diff_lvl)
        diff_b = getattr(q, 'difficulty_b', None)
        if diff_b is None or diff_b == 0:
            diff_b = DIFFICULTY_TO_B.get(diff_lvl, 0.0)
        result.append({
            "id": str(q.id),
            "question": qdata.get("question", ""),
            "options": qdata.get("options", {}),
            "correct_answer": qdata.get("correct_answer", ""),
            "question_kind": qdata.get("question_kind", "mcq"),
            "reference_answer": qdata.get("reference_answer", ""),
            "hkdse_trap": qdata.get("hkdse_trap", ""),
            "solution": qdata.get("solution", ""),
            "knowledge_code": q.knowledge_code,
            "exam_year": q.exam_year or "",
            "question_number": q.question_number or "",
            "source_label": q.source_label or "",
            "source": qdata.get("source", "") if q.source_label == CONSOLIDATION_MODULE else "",
            "question_type": q.question_type or "AI題",
            "difficulty_level": diff_lvl,
            "difficulty_b": diff_b,
            "difficulty_b_calibrated": q.difficulty_b_calibrated,
            "calibration_n": q.calibration_n or 0,
            "calibration_se": q.calibration_se,
            "image_filenames": json.loads(q.image_filenames) if q.image_filenames else [],
            "is_parsed": q.is_parsed,
            "is_approved": q.is_approved,
            "times_wrong": q.times_wrong or 0,
            "format": qdata.get("format", ""),
            "language": q.language,
            "pair_key": q.pair_key,
            "created_at": q.created_at.isoformat() if q.created_at else "",
        })
    return jsonify({"items": result, "total": total, "page": page, "per_page": per_page,
                    "calibration_min_n": CALIBRATION_MIN_N})


@app.route("/api/user-questions", methods=["POST"])
@require_teacher
def create_user_question():
    """Create a new question manually."""
    try:
        data = request.json
        if not data:
            return jsonify({"error": "請求格式錯誤"}), 400

        qdata = {
            "question": data.get("question", ""),
            "options": data.get("options", {"A": "", "B": "", "C": "", "D": ""}),
            "correct_answer": data.get("correct_answer", "A"),
            "hkdse_trap": data.get("hkdse_trap", ""),
            "solution": data.get("solution", ""),
        }
        # 四档难度处理
        lvl_raw = data.get("difficulty_level") or data.get("difficulty") or qdata.get("difficulty") or "moderate"
        lvl = _normalize_difficulty(lvl_raw)
        b_val = DIFFICULTY_TO_B.get(lvl, 0.0)
        # 允许直接传 b 值覆盖
        if "difficulty_b" in data:
            try:
                b_val = float(data["difficulty_b"])
            except Exception:
                pass
        # 同步回 qdata 供前端一致
        qdata["difficulty_level"] = lvl
        qdata["difficulty"] = lvl
        uq = UserQuestion(
            student_id=g.user.id,
            raw_ai_json=json.dumps(qdata, ensure_ascii=False),
            knowledge_code=data.get("knowledge_code", "A-01"),
            exam_year=data.get("exam_year", ""),
            question_number=data.get("question_number", ""),
            source_label=data.get("source_label", ""),
            question_type=data.get("question_type", "AI題"),
            difficulty_level=lvl,
            difficulty_b=b_val,
            image_filenames=json.dumps(data.get("image_filenames", []), ensure_ascii=False),
            is_parsed=True,
            is_approved=False,
        )
        db.session.add(uq)
        db.session.commit()
        return jsonify({"id": str(uq.id), "message": "題目已創建"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"創建失敗: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/user-questions/batch", methods=["POST"])
@require_teacher
def batch_user_questions():
    """Batch operations: delete, approve, unapprove."""
    try:
        data = request.json
        if not data or "action" not in data or "ids" not in data:
            return jsonify({"error": "請求格式錯誤"}), 400

        action = data["action"]
        ids = data["ids"]
        if not ids:
            return jsonify({"error": "未選擇題目"}), 400

        if action == "delete":
            count = 0
            for qid in ids:
                uq = UserQuestion.query.filter_by(id=_parse_uuid(qid)).first()
                if not uq:
                    continue
                if uq.image_filenames:
                    for fname in json.loads(uq.image_filenames):
                        fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
                        if os.path.exists(fpath):
                            os.remove(fpath)
                db.session.delete(uq)
                count += 1
            db.session.commit()
            return jsonify({"message": f"已刪除 {count} 個題目", "count": count})

        elif action in ("approve", "unapprove"):
            val = action == "approve"
            count = 0
            for qid in ids:
                uq = UserQuestion.query.filter_by(id=_parse_uuid(qid)).first()
                if uq:
                    uq.is_approved = val
                    count += 1
            db.session.commit()
            label = "已審核" if val else "已取消審核"
            return jsonify({"message": f"{label} {count} 個題目", "count": count})

        elif action == "change_type":
            new_type = data.get("question_type", "AI題")
            if new_type not in ("真題", "模擬題", "AI題"):
                return jsonify({"error": "無效的標籤類型"}), 400
            count = 0
            for qid in ids:
                uq = UserQuestion.query.filter_by(id=_parse_uuid(qid)).first()
                if uq:
                    uq.question_type = new_type
                    count += 1
            db.session.commit()
            return jsonify({"message": f"已修改 {count} 個題目標籤為 {new_type}", "count": count})

        else:
            return jsonify({"error": "無效的操作"}), 400

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"批量操作失敗: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/questions/review", methods=["POST"])
@require_teacher
def review_question():
    """Review a single question using LLM."""
    try:
        data = request.json
        if not data or "question_id" not in data:
            return jsonify({"error": "請求格式錯誤"}), 400

        uq = UserQuestion.query.filter_by(id=_parse_uuid(data["question_id"])).first_or_404()
        qdata = json.loads(uq.raw_ai_json)
        qdata["knowledge_code"] = uq.knowledge_code

        gen_config = LLMSettings.query.first()
        if not gen_config or not gen_config.api_key:
            return jsonify({"error": "請先在設置中配置出題模型的 API Key"}), 400

        llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
        lang = request.args.get("lang", "zh-HK")
        custom_review_prompt = _get_effective_prompt("review_system", lang)
        result = llm.review_question(qdata, lang=lang, custom_system_prompt=custom_review_prompt)

        if result is None:
            return jsonify({"error": "AI 審查失敗，請稍後重試"}), 500

        # LaTeX-source questions (imported DSE papers): the review prompt is written for KaTeX and
        # their level comes from the official HK correct rate, so keep the label and warn instead
        if qdata.get("format") == "latex":
            result.setdefault("issues", []).insert(
                0, "此題為 LaTeX 源碼（DSE 統一題庫導入），AI 審查按 KaTeX 格式撰寫，修正建議可能破壞排版；難度按全港答對率標定，未自動改動。"
            )
            return jsonify(result)

        # Auto-save difficulty tagging (four-level 2:3:3:2) if returned
        try:
            raw_diff = result.get("difficulty", "")
            norm = _normalize_difficulty(raw_diff)
            b_val = DIFFICULTY_TO_B.get(norm, 0.0)
            # update in-memory result to normalized value for frontend consistency
            result["difficulty"] = norm
            result["difficulty_b"] = b_val
            # persist to DB for future recommendation
            if norm and hasattr(uq, "difficulty_level"):
                uq.difficulty_level = norm
                uq.difficulty_b = b_val
                db.session.commit()
        except Exception:
            pass

        # Check for missing images
        img_issue = _check_missing_images(qdata, uq.image_filenames)
        if img_issue:
            result.setdefault("issues", []).append(img_issue)

        return jsonify(result)

    except Exception as e:
        return jsonify({"error": f"審查失敗: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/user-questions/batch-review", methods=["POST"])
@require_teacher
def batch_review_questions():
    """Batch review questions using LLM with SSE streaming."""
    data = request.json
    if not data or "ids" not in data:
        return jsonify({"error": "請求格式錯誤"}), 400

    ids = data["ids"]
    if not ids:
        return jsonify({"error": "未選擇題目"}), 400

    def generate():
        ctx = app.app_context()
        ctx.push()
        try:
            gen_config = LLMSettings.query.first()
            if not gen_config or not gen_config.api_key:
                yield _sse_event("error", "請先在設置中配置出題模型的 API Key")
                return

            llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
            total = len(ids)

            for i, qid in enumerate(ids):
                yield _sse_event("progress", f"正在審查第 {i + 1}/{total} 題...")

                uq = UserQuestion.query.filter_by(id=_parse_uuid(qid)).first()
                if not uq:
                    yield _sse_event("result", json.dumps({
                        "id": qid, "error": "題目不存在"
                    }, ensure_ascii=False))
                    continue

                qdata = json.loads(uq.raw_ai_json)
                qdata["knowledge_code"] = uq.knowledge_code
                if qdata.get("format") == "latex":
                    yield _sse_event("result", json.dumps({
                        "id": qid, "error": "LaTeX 源碼題（DSE 統一題庫導入）不參與批量 AI 審查，請單題檢查"
                    }, ensure_ascii=False))
                    continue

                # Use four-level review prompt
                custom_review_prompt = _get_effective_prompt("review_system", "zh-HK")
                result = llm.review_question(qdata, lang="zh-HK", custom_system_prompt=custom_review_prompt)

                # Check for missing images
                img_issue = _check_missing_images(qdata, uq.image_filenames)
                if img_issue:
                    if result is None:
                        result = {"is_correct": True, "katex_errors": [], "difficulty": "moderate",
                                  "quality_score": 5, "issues": [img_issue], "suggestions": [], "corrected": None}
                    else:
                        result.setdefault("issues", []).append(img_issue)
                # Normalize and persist four-level difficulty
                if result is not None:
                    try:
                        raw_diff = result.get("difficulty", "")
                        norm = _normalize_difficulty(raw_diff)
                        b_val = DIFFICULTY_TO_B.get(norm, 0.0)
                        result["difficulty"] = norm
                        result["difficulty_b"] = b_val
                        # also handle legacy medium/hard mapping for缝合
                        if hasattr(uq, "difficulty_level"):
                            uq.difficulty_level = norm
                            uq.difficulty_b = b_val
                            db.session.commit()
                    except Exception:
                        pass
                if result is None:
                    yield _sse_event("result", json.dumps({
                        "id": qid, "error": "AI 審查失敗"
                    }, ensure_ascii=False))
                else:
                    result["id"] = qid
                    result["question"] = qdata.get("question", "")
                    yield _sse_event("result", json.dumps(result, ensure_ascii=False))

            yield _sse_event("done", json.dumps({"message": f"已完成 {total} 題審查"}))

        except Exception as e:
            yield _sse_event("error", f"批量審查失敗: {type(e).__name__}: {str(e)[:200]}")

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no",
                             "Connection": "keep-alive"})


@app.route("/api/user-questions/calibrate", methods=["POST"])
@require_teacher
def calibrate_user_questions():
    """Recalibrate approved questions' b from scored answers (optionally one topic)."""
    data = request.get_json(silent=True) or {}
    return jsonify(calibrate_question_difficulty(knowledge_code=data.get("knowledge_code") or None))


@app.route("/api/user-questions/detect-duplicates", methods=["POST"])
@require_teacher
def detect_duplicates():
    """SSE streaming: detect duplicate questions using LLM."""
    try:
        data = request.json or {}
        knowledge_codes = data.get("knowledge_codes", [])

        def generate():
            ctx = app.app_context()
            ctx.push()
            try:
                gen_config = LLMSettings.query.first()
                if not gen_config or not gen_config.api_key:
                    yield _sse_event("error", "請先在設置中配置出題模型的 API Key")
                    return

                # Query all user questions
                query = UserQuestion.query.filter_by(student_id=g.user.id)
                if knowledge_codes:
                    query = query.filter(UserQuestion.knowledge_code.in_(knowledge_codes))
                all_questions = query.all()

                if len(all_questions) < 2:
                    yield _sse_event("done", json.dumps(
                        {"total_groups": 0, "total_duplicates": 0}, ensure_ascii=False))
                    return

                # Group by knowledge_code
                groups = {}
                for q in all_questions:
                    kc = q.knowledge_code or "unknown"
                    groups.setdefault(kc, []).append(q)

                llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
                total_groups = 0
                total_duplicates = 0
                processed = 0
                total_kc = len(groups)

                for kc, questions in groups.items():
                    processed += 1
                    if len(questions) < 2:
                        continue

                    yield _sse_event("progress",
                        f"正在分析知識點 {kc} ({processed}/{total_kc})...")

                    # Build question dicts (only fields needed for comparison)
                    BATCH_SIZE = 15
                    q_dicts = []
                    for q in questions:
                        qdata = json.loads(q.raw_ai_json)
                        q_dicts.append({
                            "id": str(q.id),
                            "question": qdata.get("question", ""),
                            "options": qdata.get("options", {}),
                            "correct_answer": qdata.get("correct_answer", ""),
                        })

                    # Process in batches with sliding window
                    all_batch_groups = []
                    if len(q_dicts) <= BATCH_SIZE:
                        result = llm.detect_duplicates(q_dicts)
                        if result:
                            all_batch_groups.extend(result)
                    else:
                        step = 10
                        for start in range(0, len(q_dicts), step):
                            batch = q_dicts[start:start + BATCH_SIZE]
                            if len(batch) < 2:
                                continue
                            result = llm.detect_duplicates(batch)
                            if result:
                                all_batch_groups.extend(result)

                    # Merge groups that share question IDs
                    merged = _merge_duplicate_groups(all_batch_groups)

                    # Build question lookup for previews
                    q_lookup = {str(q.id): q for q in questions}

                    for group in merged:
                        qids = group.get("question_ids", [])
                        if len(qids) < 2:
                            continue
                        # Build preview for each question in the group
                        preview_questions = []
                        for qid in qids:
                            q_obj = q_lookup.get(qid)
                            if not q_obj:
                                continue
                            qdata = json.loads(q_obj.raw_ai_json)
                            preview_questions.append({
                                "id": qid,
                                "question": qdata.get("question", "")[:200],
                                "knowledge_code": q_obj.knowledge_code,
                                "exam_year": q_obj.exam_year or "",
                                "question_number": q_obj.question_number or "",
                                "question_type": q_obj.question_type or "",
                            })
                        if len(preview_questions) >= 2:
                            total_groups += 1
                            total_duplicates += len(preview_questions) - 1
                            yield _sse_event("group", json.dumps({
                                "question_ids": [pq["id"] for pq in preview_questions],
                                "reason": group.get("reason", ""),
                                "questions": preview_questions,
                            }, ensure_ascii=False))

                yield _sse_event("done", json.dumps({
                    "total_groups": total_groups,
                    "total_duplicates": total_duplicates,
                }, ensure_ascii=False))

            except Exception as e:
                yield _sse_event("error", f"重複檢測失敗: {type(e).__name__}: {str(e)[:200]}")
            finally:
                ctx.pop()

        return Response(generate(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no",
                                 "Connection": "keep-alive"})
    except Exception as e:
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/user-questions/check-topic-match", methods=["POST"])
@require_teacher
def check_topic_match():
    """SSE streaming: check if questions match their tagged knowledge_code.

    Accepts:
        ids: list of specific question IDs (takes priority over filters)
        knowledge_code, exam_year, is_approved, question_type, keyword: filters
    """
    data = request.json or {}
    ids = data.get("ids", [])

    def generate():
        ctx = app.app_context()
        ctx.push()
        try:
            gen_config = LLMSettings.query.first()
            if not gen_config or not gen_config.api_key:
                yield _sse_event("error", "請先在設置中配置出題模型的 API Key")
                return

            llm = LLMService(gen_config.api_url, gen_config.api_key, gen_config.model_name)
            from knowledge_graph import KNOWLEDGE_GRAPH

            # Load questions — by IDs or by filters
            if ids:
                questions = UserQuestion.query.filter(
                    UserQuestion.id.in_([_parse_uuid(i) for i in ids])
                ).all()
            else:
                query = UserQuestion.query.filter_by(student_id=g.user.id)
                kc = data.get("knowledge_code", "")
                if kc:
                    query = query.filter_by(knowledge_code=kc)
                ey = data.get("exam_year", "")
                if ey:
                    query = query.filter_by(exam_year=ey)
                ia = data.get("is_approved", "")
                if ia == "true":
                    query = query.filter_by(is_approved=True)
                elif ia == "false":
                    query = query.filter_by(is_approved=False)
                qt = data.get("question_type", "")
                if qt:
                    query = query.filter_by(question_type=qt)
                kw = data.get("keyword", "")
                if kw:
                    query = query.filter(UserQuestion.raw_ai_json.like(f"%{kw}%"))
                questions = query.all()

            if not questions:
                yield _sse_event("error", "未找到題目")
                return

            total = len(questions)
            batch_size = 10
            mismatch_count = 0

            for batch_start in range(0, total, batch_size):
                batch = questions[batch_start:batch_start + batch_size]
                yield _sse_event("progress", f"正在檢測 {batch_start + 1}-{min(batch_start + batch_size, total)}/{total}...")

                q_data = []
                for uq in batch:
                    qd = json.loads(uq.raw_ai_json)
                    q_data.append({
                        "id": str(uq.id),
                        "question": qd.get("question", ""),
                        "options": qd.get("options"),
                        "correct_answer": qd.get("correct_answer", ""),
                        "knowledge_code": uq.knowledge_code,
                    })

                results = llm.check_topic_match(q_data, KNOWLEDGE_GRAPH)

                if results is None:
                    yield _sse_event("progress", f"第 {batch_start + 1}-{min(batch_start + batch_size, total)} 題檢測失敗，跳過")
                    continue

                for r in results:
                    if not r.get("match", True):
                        mismatch_count += 1
                    # Attach question text for frontend display
                    for uq in batch:
                        if str(uq.id) == r.get("id"):
                            qd = json.loads(uq.raw_ai_json)
                            r["question"] = qd.get("question", "")
                            break
                    yield _sse_event("result", json.dumps(r, ensure_ascii=False))

            yield _sse_event("done", json.dumps({
                "message": f"已檢測 {total} 題，發現 {mismatch_count} 題標籤不匹配",
                "total": total,
                "mismatch_count": mismatch_count,
            }, ensure_ascii=False))

        except Exception as e:
            yield _sse_event("error", f"標籤匹配檢測失敗: {type(e).__name__}: {str(e)[:200]}")
        finally:
            ctx.pop()

    try:
        return Response(generate(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no",
                                 "Connection": "keep-alive"})
    except Exception as e:
        return jsonify({"error": f"伺服器錯誤: {type(e).__name__}: {str(e)[:200]}"}), 500


def _merge_duplicate_groups(groups):
    """Merge duplicate groups that share question IDs using union-find."""
    if not groups:
        return []

    # Collect all IDs and build union-find
    id_to_group = {}
    group_data = []

    for g in groups:
        qids = g.get("question_ids", [])
        reason = g.get("reason", "")
        idx = len(group_data)
        group_data.append({"ids": set(qids), "reason": reason})
        for qid in qids:
            if qid in id_to_group:
                # Merge: union the two groups
                old_idx = id_to_group[qid]
                if old_idx != idx:
                    group_data[idx]["ids"] |= group_data[old_idx]["ids"]
                    group_data[idx]["reason"] = group_data[idx]["reason"] or group_data[old_idx]["reason"]
                    # Update all IDs pointing to old_idx
                    for old_id in group_data[old_idx]["ids"]:
                        id_to_group[old_id] = idx
                    group_data[old_idx]["ids"] = set()
            id_to_group[qid] = idx

    # Collect non-empty merged groups
    result = []
    seen_roots = set()
    for qid, root in id_to_group.items():
        if root not in seen_roots and group_data[root]["ids"]:
            seen_roots.add(root)
            result.append({
                "question_ids": list(group_data[root]["ids"]),
                "reason": group_data[root]["reason"],
            })
    return result


@app.route("/api/user-questions/<question_id>/apply-fix", methods=["POST"])
@require_teacher
def apply_question_fix(question_id):
    """Apply LLM-suggested corrections to a question."""
    try:
        uq_id = _parse_uuid(question_id)
        uq = UserQuestion.query.filter_by(id=uq_id).first_or_404()
        data = request.json
        if not data or "corrected" not in data:
            return jsonify({"error": "請求格式錯誤"}), 400

        corrected = data["corrected"]
        qdata = json.loads(uq.raw_ai_json)

        # Merge corrected fields into raw_ai_json
        for key in ("question", "options", "correct_answer", "hkdse_trap", "solution"):
            if key in corrected and corrected[key]:
                qdata[key] = corrected[key]

        uq.raw_ai_json = json.dumps(qdata, ensure_ascii=False)
        uq.updated_at = datetime.now(timezone.utc)
        db.session.commit()

        return jsonify({"message": "已應用修正", "id": str(uq.id)})

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"應用修正失敗: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/user-questions/<question_id>", methods=["PUT"])
@require_teacher
def update_user_question(question_id):
    """Update a user-uploaded question (edit parsed content, metadata)."""
    uq_id = _parse_uuid(question_id)
    uq = UserQuestion.query.filter_by(id=uq_id).first_or_404()
    data = request.json

    # Rebuild raw_ai_json from editable fields
    qdata = json.loads(uq.raw_ai_json)
    if "question" in data:
        qdata["question"] = data["question"]
    if "options" in data:
        qdata["options"] = data["options"]
    if "correct_answer" in data:
        qdata["correct_answer"] = data["correct_answer"]
    if "hkdse_trap" in data:
        qdata["hkdse_trap"] = data["hkdse_trap"]
    if "solution" in data:
        qdata["solution"] = data["solution"]
    uq.raw_ai_json = json.dumps(qdata, ensure_ascii=False)

    # Update metadata
    if "knowledge_code" in data:
        uq.knowledge_code = data["knowledge_code"]
    if "exam_year" in data:
        uq.exam_year = data["exam_year"]
    if "question_number" in data:
        uq.question_number = data["question_number"]
    if "source_label" in data:
        uq.source_label = data["source_label"]
    if "question_type" in data:
        uq.question_type = data["question_type"]
    if "difficulty_level" in data or "difficulty" in data:
        lvl = _normalize_difficulty(data.get("difficulty_level") or data.get("difficulty"))
        # Only a changed level resets b to that level's anchor; saving other edits keeps the
        # question's own b (e.g. the one derived from its territory-wide correct rate)
        if lvl != uq.difficulty_level:
            uq.difficulty_level = lvl
            uq.difficulty_b = DIFFICULTY_TO_B.get(lvl, 0.0)
            qdata["difficulty_level"] = lvl
            qdata["difficulty"] = lvl
            qdata["difficulty_b"] = uq.difficulty_b
            uq.raw_ai_json = json.dumps(qdata, ensure_ascii=False)
    if "difficulty_b" in data:
        try:
            uq.difficulty_b = float(data["difficulty_b"])
            qdata["difficulty_b"] = uq.difficulty_b
            uq.raw_ai_json = json.dumps(qdata, ensure_ascii=False)
        except Exception:
            pass
    if "is_approved" in data:
        uq.is_approved = data["is_approved"]
    if "image_filenames" in data:
        uq.image_filenames = json.dumps(data["image_filenames"], ensure_ascii=False)

    uq.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"message": "已更新", "id": str(uq.id)})


@app.route("/api/user-questions/<question_id>", methods=["DELETE"])
@require_teacher
def delete_user_question(question_id):
    """Delete a user-uploaded question and its associated image files."""
    uq_id = _parse_uuid(question_id)
    uq = UserQuestion.query.filter_by(id=uq_id).first_or_404()

    # Delete associated image files
    if uq.image_filenames:
        for fname in json.loads(uq.image_filenames):
            fpath = os.path.join(Config.UPLOAD_FOLDER, fname)
            if os.path.exists(fpath):
                os.remove(fpath)

    db.session.delete(uq)
    db.session.commit()
    return jsonify({"message": "已刪除"})


@app.route("/api/user-questions/<question_id>/images/<filename>", methods=["DELETE"])
@require_teacher
def delete_question_image(question_id, filename):
    """Delete a single image from a question."""
    try:
        if ".." in filename or "/" in filename or "\\" in filename:
            return jsonify({"error": "非法文件名"}), 400

        uq_id = _parse_uuid(question_id)
        uq = UserQuestion.query.filter_by(id=uq_id).first_or_404()

        filenames = json.loads(uq.image_filenames) if uq.image_filenames else []
        if filename not in filenames:
            return jsonify({"error": "圖片不屬於該題目"}), 404

        # Delete file from disk
        fpath = os.path.join(Config.UPLOAD_FOLDER, filename)
        if os.path.exists(fpath):
            os.remove(fpath)

        filenames.remove(filename)
        uq.image_filenames = json.dumps(filenames, ensure_ascii=False)
        uq.updated_at = datetime.now(timezone.utc)
        db.session.commit()
        return jsonify({"message": "圖片已刪除", "image_filenames": filenames})
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"刪除失敗: {type(e).__name__}: {str(e)[:200]}"}), 500


@app.route("/api/images/<filename>/resize", methods=["POST"])
@require_teacher
def resize_image(filename):
    """Resize an image file using Pillow."""
    try:
        if ".." in filename or "/" in filename or "\\" in filename:
            return jsonify({"error": "非法文件名"}), 400

        data = request.json
        width = data.get("width") if data else None
        height = data.get("height") if data else None
        if not width and not height:
            return jsonify({"error": "請指定寬度或高度"}), 400

        from PIL import Image

        fpath = os.path.join(Config.UPLOAD_FOLDER, filename)
        if not os.path.exists(fpath):
            return jsonify({"error": "文件不存在"}), 404

        img = Image.open(fpath)
        orig_w, orig_h = img.size

        if width and height:
            new_w, new_h = int(width), int(height)
        elif width:
            new_w = int(width)
            new_h = int(orig_h * new_w / orig_w)
        else:
            new_h = int(height)
            new_w = int(orig_w * new_h / orig_h)

        img = img.resize((new_w, new_h), Image.LANCZOS)
        img.save(fpath)
        return jsonify({
            "filename": filename,
            "url": f"/api/images/{filename}",
            "width": new_w,
            "height": new_h,
        })
    except Exception as e:
        return jsonify({"error": f"調整失敗: {type(e).__name__}: {str(e)[:200]}"}), 500


# ════════════════════════════════════════════════════════════════════════
# Dashboard Statistics
# ════════════════════════════════════════════════════════════════════════
@app.route("/api/dashboard")
@require_auth
def get_dashboard():
    sid = request.args.get("student_id", None, type=int)
    if sid is None or g.user.role != "teacher":
        sid = g.user.id

    sessions = (
        PracticeSession.query
        .filter_by(student_id=sid, status="COMPLETED")
        .order_by(PracticeSession.created_at)
        .all()
    )

    total_sessions = len(sessions)

    def questions_done(s):
        # A mock paper counts only the questions actually answered: blanks are not practice
        if s.session_type != "mock":
            return s.total_questions
        return SessionQuestion.query.filter(
            SessionQuestion.session_id == s.session_id, SessionQuestion.is_correct.isnot(None)).count()

    total_questions = sum(questions_done(s) for s in sessions)
    total_correct = sum(s.correct_count for s in sessions)
    accuracy = round(total_correct / total_questions * 100, 1) if total_questions > 0 else 0

    # Compute total practice duration from session timestamps
    total_seconds = 0
    for s in sessions:
        questions = (
            SessionQuestion.query
            .filter_by(session_id=s.session_id, is_correct=SessionQuestion.is_correct.isnot(None))
            .order_by(SessionQuestion.answered_at)
            .all()
        )
        if len(questions) >= 2:
            first = questions[0].answered_at
            last = questions[-1].answered_at
            if first and last:
                total_seconds += int((last - first).total_seconds())
        elif questions and questions[0].answered_at:
            total_seconds += 60  # single answered question ~1 min

    # Average theta across topics the student has actually been measured on (≥1 scored answer)
    measured = _scored_history(sid)
    states = [
        s for s in StudentKnowledgeState.query.filter_by(student_id=sid).all()
        if measured.get(s.knowledge_code)
    ]
    avg_theta = round(sum(s.theta_ability for s in states) / len(states), 2) if states else 0.0

    # Topic breakdown (mock papers are listed on their own)
    topic_stats = []
    mocks = []
    for s in sessions:
        if s.session_type == "mock":
            mocks.append({
                "session_id": str(s.session_id),
                "label": s.label,
                "correct": s.correct_count,
                "total": s.total_questions,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            })
            continue
        topic = get_topic_by_code(s.knowledge_code)
        existing = next((t for t in topic_stats if t["code"] == s.knowledge_code), None)
        if existing:
            existing["sessions"] += 1
            existing["questions"] += s.total_questions
            existing["correct"] += s.correct_count
        else:
            topic_stats.append({
                "code": s.knowledge_code,
                "name": topic["name"] if topic else s.knowledge_code,
                "name_en": topic["name_en"] if topic else s.knowledge_code,
                "sessions": 1,
                "questions": s.total_questions,
                "correct": s.correct_count,
            })
    for t in topic_stats:
        t["accuracy"] = round(t["correct"] / t["questions"] * 100, 1) if t["questions"] > 0 else 0

    return jsonify({
        "total_sessions": total_sessions,
        "total_questions": total_questions,
        "total_correct": total_correct,
        "accuracy": accuracy,
        "total_seconds": total_seconds,
        "avg_theta": avg_theta,
        "topic_stats": sorted(topic_stats, key=lambda x: x["accuracy"], reverse=True),
        "position": _overall_position(sid, measured),
        "weak_points": _weak_points(sid),
        "review_due": sum(_review_due_counts(sid).values()),
        "mocks": mocks[::-1],
    })


@app.route("/api/leaderboard")
@require_auth
def get_leaderboard():
    period = request.args.get("period", "all")

    # Calculate time cutoff
    now = datetime.now(timezone.utc)
    if period == "week":
        from datetime import timedelta
        cutoff = now - timedelta(days=7)
    elif period == "month":
        from datetime import timedelta
        cutoff = now - timedelta(days=30)
    else:
        cutoff = None

    # Query completed sessions
    query = PracticeSession.query.filter_by(status="COMPLETED")
    if cutoff:
        query = query.filter(PracticeSession.created_at >= cutoff)
    sessions = query.all()

    # Aggregate per student
    student_stats = {}
    for s in sessions:
        sid = s.student_id
        if sid not in student_stats:
            student_stats[sid] = {"total_questions": 0, "total_correct": 0}
        student_stats[sid]["total_questions"] += s.total_questions
        student_stats[sid]["total_correct"] += s.correct_count

    # Build ranking list
    rankings = []
    for sid, stats in student_stats.items():
        user = db.session.get(User, sid)
        if not user or not user.is_active:
            continue
        tq = stats["total_questions"]
        tc = stats["total_correct"]
        acc = round(tc / tq * 100, 1) if tq > 0 else 0
        rankings.append({
            "user_id": sid,
            "display_name": user.display_name or user.username,
            "total_questions": tq,
            "accuracy": acc,
        })

    # Sort: primary by total_questions desc, secondary by accuracy desc
    rankings.sort(key=lambda x: (-x["total_questions"], -x["accuracy"]))

    # Add rank numbers and find current user
    my_rank = None
    for i, r in enumerate(rankings[:50]):
        r["rank"] = i + 1
        if r["user_id"] == g.user.id:
            my_rank = i + 1

    # If current user not in top 50, find their rank
    if my_rank is None:
        for i, r in enumerate(rankings):
            if r["user_id"] == g.user.id:
                my_rank = i + 1
                break

    my_stats = next((r for r in rankings if r["user_id"] == g.user.id), None)

    return jsonify({
        "my_rank": my_rank,
        "my_stats": my_stats,
        "rankings": rankings[:50],
    })


# ── Entry point ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        # Migrate: add question_type column if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(user_questions)")).fetchall()]
            if "question_type" not in cols:
                db.session.execute(text("ALTER TABLE user_questions ADD COLUMN question_type VARCHAR(20) DEFAULT 'AI題'"))
                db.session.commit()
        except Exception:
            pass
        # Migrate: add times_wrong column if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(user_questions)")).fetchall()]
            if "times_wrong" not in cols:
                db.session.execute(text("ALTER TABLE user_questions ADD COLUMN times_wrong INTEGER DEFAULT 0"))
                db.session.commit()
        except Exception:
            pass
        # Migrate: add initial_theta to practice_sessions if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(practice_sessions)")).fetchall()]
            if "initial_theta" not in cols:
                db.session.execute(text("ALTER TABLE practice_sessions ADD COLUMN initial_theta FLOAT DEFAULT 0.0"))
                db.session.commit()
        except Exception:
            pass
    # Production by default (waitress, multi-threaded); FLASK_DEBUG=1 for the Flask dev server
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "5001"))
    if os.getenv("FLASK_DEBUG", "").lower() in ("1", "true", "yes"):
        app.run(debug=True, host=host, port=port)
    else:
        try:
            from waitress import serve
        except ImportError:
            print("waitress not installed; falling back to the Flask server (pip install waitress)")
            app.run(debug=False, host=host, port=port)
        else:
            print(f"Serving on http://{host}:{port}")
            serve(app, host=host, port=port, threads=8)
