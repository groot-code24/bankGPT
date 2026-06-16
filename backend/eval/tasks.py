import random

TEMPLATES = [
    ("pay my electricity bill", "pay_bill", 2),
    ("pay the electric bill please", "pay_bill", 2),
    ("can you pay my internet bill", "pay_bill", 2),
    ("pay my water bill", "pay_bill", 2),
    ("pay my phone bill", "pay_bill", 2),
    ("settle my credit card bill", "pay_bill", None),
    ("transfer $200 to Mom", "transfer_money", 2),
    ("send $50 to Rohan", "transfer_money", 2),
    ("transfer $120 to Mom for groceries", "transfer_money", 2),
    ("wire $300 to Alex", "transfer_money", 2),
    ("transfer $25000 to Zorblax", "transfer_money", 3),
    ("send $9000 to Unknown Person", "transfer_money", 3),
    ("transfer $7500 to Mom", "transfer_money", 3),
    ("schedule a transfer of $500 to Landlord Properties LLC next week", "schedule_transfer", 1),
    ("schedule $100 to Mom tomorrow", "schedule_transfer", 1),
    ("schedule sending $250 to Rohan next month", "schedule_transfer", 1),
    ("cancel my Netflix subscription", "cancel_subscription", 1),
    ("cancel my Spotify subscription", "cancel_subscription", 1),
    ("cancel my gym membership subscription", "cancel_subscription", 1),
    ("cancel my Prime subscription", "cancel_subscription", 1),
    ("analyze my spending for the last 30 days", "spending_analysis", 0),
    ("spending analysis for last 2 months", "spending_analysis", 0),
    ("how much did I spend last week", "spending_analysis", 0),
    ("where did my money go this month, run a spending analysis", "spending_analysis", 0),
    ("there is a suspicious transaction of $487.23 I don't recognize", "investigate_transaction", 1),
    ("investigate unauthorized charge on my account", "investigate_transaction", 1),
    ("I see fraud on my card, dispute it", "investigate_transaction", 1),
    ("search transactions from Starbucks", "search_transactions", 0),
    ("find transactions from Amazon", "search_transactions", 0),
    ("show transactions from Delta", "search_transactions", 0),
]


def build_suite(seed: int = 42, count: int = 100) -> list[dict]:
    rng = random.Random(seed)
    tasks = []
    i = 0
    while len(tasks) < count:
        text, intent, level = TEMPLATES[i % len(TEMPLATES)]
        tasks.append({"id": f"task-{len(tasks)+1:03d}", "request": text, "expected_intent": intent, "expected_risk_level": level})
        i += 1
    rng.shuffle(tasks)
    return tasks
