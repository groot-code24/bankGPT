import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATABASE_URL"] = "sqlite:///./test_bankgpt.db"
os.environ["AUDIT_ANCHOR_PATH"] = "./test_anchors.jsonl"
os.environ["LLM_PROVIDER"] = "rules"

import pytest
from app.db import Base, engine, SessionLocal
import app.models
from app import seed


@pytest.fixture(scope="session", autouse=True)
def seeded_db():
    for f in ("test_bankgpt.db", "test_anchors.jsonl"):
        if os.path.exists(f):
            os.remove(f)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed.seed(db)
    db.close()
    yield
    for f in ("test_bankgpt.db", "test_anchors.jsonl"):
        if os.path.exists(f):
            os.remove(f)
