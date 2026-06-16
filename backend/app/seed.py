import random
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .models import Account, Bill, Beneficiary, Subscription, Transaction

MERCHANTS = [
    ("Whole Foods", "groceries", 40, 180),
    ("Shell", "fuel", 30, 80),
    ("Amazon", "shopping", 15, 250),
    ("Uber", "transport", 8, 45),
    ("Starbucks", "dining", 5, 18),
    ("Chipotle", "dining", 10, 25),
    ("CVS Pharmacy", "health", 10, 60),
    ("Delta Airlines", "travel", 200, 600),
]


def seed(db: Session, reset: bool = False):
    user = settings.demo_user_id
    if reset:
        for model in (Transaction, Bill, Beneficiary, Subscription, Account):
            for row in db.execute(select(model)).scalars().all():
                db.delete(row)
        db.commit()
    if db.execute(select(Account).where(Account.user_id == user)).scalars().first():
        return
    rng = random.Random(7)
    checking = Account(id="acct-chk-001", user_id=user, name="Everyday Checking", balance=8420.55)
    savings = Account(id="acct-sav-001", user_id=user, name="High-Yield Savings", balance=21500.00)
    db.add_all([checking, savings])

    now = datetime.now(timezone.utc)
    db.add_all([
        Bill(user_id=user, biller="Pacific Gas & Electric", category="electricity", amount=142.37, due_date=now + timedelta(days=5)),
        Bill(user_id=user, biller="Comcast Xfinity", category="internet", amount=89.99, due_date=now + timedelta(days=9)),
        Bill(user_id=user, biller="City Water Utility", category="water", amount=54.12, due_date=now + timedelta(days=12)),
        Bill(user_id=user, biller="Chase Sapphire", category="credit_card", amount=1230.45, due_date=now + timedelta(days=15)),
        Bill(user_id=user, biller="T-Mobile", category="phone", amount=75.00, due_date=now + timedelta(days=7)),
    ])
    db.add_all([
        Beneficiary(user_id=user, name="Mom", account_ref="****4471", trusted=True),
        Beneficiary(user_id=user, name="Rohan", account_ref="****8832", trusted=True),
        Beneficiary(user_id=user, name="Landlord Properties LLC", account_ref="****1190", trusted=True),
        Beneficiary(user_id=user, name="Alex", account_ref="****5512", trusted=False),
    ])
    db.add_all([
        Subscription(user_id=user, merchant="Netflix", amount=15.49),
        Subscription(user_id=user, merchant="Spotify", amount=10.99),
        Subscription(user_id=user, merchant="Equinox Gym", amount=185.00),
        Subscription(user_id=user, merchant="Amazon Prime", amount=14.99),
    ])
    for day in range(90):
        ts = now - timedelta(days=day, hours=rng.randint(1, 20))
        for _ in range(rng.randint(0, 3)):
            name, cat, lo, hi = rng.choice(MERCHANTS)
            db.add(Transaction(account_id=checking.id, amount=round(rng.uniform(lo, hi), 2), direction="debit", counterparty=name, category=cat, created_at=ts))
        if day % 14 == 0:
            db.add(Transaction(account_id=checking.id, amount=3200.00, direction="credit", counterparty="Trellion Payroll", category="income", created_at=ts))
    db.add(Transaction(account_id=checking.id, amount=487.23, direction="debit", counterparty="LUXGADGETS-PRO Ltd", category="shopping", memo="card-not-present", created_at=now - timedelta(days=2)))
    db.commit()
