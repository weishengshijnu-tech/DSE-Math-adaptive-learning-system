"""
Database seed script.

Run once to initialise tables and populate reference data:

    python seed_db.py
"""

from app import app, db
from models import KnowledgeGraph, StudentKnowledgeState, LLMSettings, ImageParseLLMSettings, MinerUSettings
from knowledge_graph import KNOWLEDGE_GRAPH


def seed():
    with app.app_context():
        # Create all tables
        db.create_all()

        # ── Knowledge graph ───────────────────────────────────────────
        for topic in KNOWLEDGE_GRAPH:
            existing = KnowledgeGraph.query.get(topic["code"])
            if not existing:
                row = KnowledgeGraph(
                    code=topic["code"],
                    name=topic["name"],
                    module=topic["module"],
                    parent_code=",".join(topic["parent_codes"]),
                )
                db.session.add(row)
        db.session.flush()
        print(f"[seed] Knowledge graph: {len(KNOWLEDGE_GRAPH)} topics")

        # ── Default student (id=1) with ALL topics unlocked ────────────
        student_id = 1
        for topic in KNOWLEDGE_GRAPH:
            state = StudentKnowledgeState.query.filter_by(
                student_id=student_id, knowledge_code=topic["code"]
            ).first()
            if not state:
                state = StudentKnowledgeState(
                    student_id=student_id,
                    knowledge_code=topic["code"],
                    is_unlocked=True,
                    theta_ability=0.0,
                )
                db.session.add(state)
        print(f"[seed] Default student {student_id} created with all {len(KNOWLEDGE_GRAPH)} topics unlocked")

        # ── Default LLM settings ──────────────────────────────────────
        llm = LLMSettings.query.first()
        if not llm:
            llm = LLMSettings(
                api_url="https://api.deepseek.com/chat/completions",
                api_key="",
                model_name="deepseek-chat",
            )
            db.session.add(llm)
            print("[seed] Default LLM settings created")

        # ── Image parse LLM settings (empty by default) ───────────────
        parse_llm = ImageParseLLMSettings.query.first()
        if not parse_llm:
            parse_llm = ImageParseLLMSettings(
                api_url="",
                api_key="",
                model_name="",
            )
            db.session.add(parse_llm)
            print("[seed] Image parse LLM settings table created")

        # ── MinerU settings (empty by default) ────────────────────────
        mineru = MinerUSettings.query.first()
        if not mineru:
            mineru = MinerUSettings(
                api_url="",
                api_key="",
                enabled=False,
            )
            db.session.add(mineru)
            print("[seed] MinerU settings table created")

        db.session.commit()
        print("[seed] Done.")


if __name__ == "__main__":
    seed()
