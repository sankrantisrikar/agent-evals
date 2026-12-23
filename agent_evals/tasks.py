"""Generate the world and the 300 tasks from one seed. The files in data/ are the frozen output."""

import hashlib
import json
import random
from pathlib import Path

from agent_evals.tools import WAREHOUSES, ZONES

DATA = Path(__file__).parent.parent / "data"
SEED = 20261224
PER_FAMILY = 30
DEV_PER_FAMILY = 10
FAMILIES = (
    "order_status", "order_total", "compare_orders", "refund_allowed", "refund_too_late",
    "cancel", "missing_order", "stock", "stock_two_sites", "shipping",
)  # fmt: skip

_FIRST = ("Brass", "Folding", "Marine", "Compact", "Heavy", "Sealed", "Twin", "Coastal", "Rigid", "Quick")
_SECOND = ("Cleat", "Bilge Pump", "Anchor Chain", "Deck Lamp", "Winch Handle", "Fuel Filter", "Rope Clutch")
_NOTES = ("", "", "Leave at the side door.", "Gift wrap requested.", "Customer prefers email.")


def _products(rng):
    names = [f"{a} {b}" for a in _FIRST for b in _SECOND]
    rng.shuffle(names)
    return [
        {
            "sku": f"HP-{200 + i}",
            "name": name,
            "price": rng.randrange(500, 9000, 5) / 100,
            "weight_kg": rng.randrange(2, 60) / 10,
            "stock": {w: rng.randrange(0, 90) for w in WAREHOUSES},
        }
        for i, name in enumerate(names)
    ]


class _Orders:
    def __init__(self, rng, products):
        self.rng, self.products, self.by_id = rng, products, {}
        self.ids = rng.sample(range(1000, 9000), 900)

    def new_id(self):
        return f"A-{self.ids.pop()}"

    def add(self, status=None, days=None):
        rng = self.rng
        status = status or rng.choice(("processing", "shipped", "delivered"))
        if status == "delivered" and days is None:
            days = rng.randrange(1, 90)
        order_id = self.new_id()
        items = [
            {"name": p["name"], "quantity": rng.randrange(1, 6), "unit_price": p["price"]}
            for p in rng.sample(self.products, rng.choice((1, 2, 2, 3)))
        ]
        self.by_id[order_id] = {
            "order_id": order_id,
            "status": status,
            "delivered_days_ago": days,
            "items": items,
            "note": rng.choice(_NOTES),
        }
        return self.by_id[order_id]


def _total(order):
    return round(sum(i["quantity"] * i["unit_price"] for i in order["items"]), 2)


def _make(family, rng, orders, products):
    """Return question, expected answer, expected actions."""
    say = rng.choice
    if family == "order_status":
        o = orders.add()
        ask = say(("What is the status of order {}?", "Where is my order {}? I only need its status.",
                   "Can you check the status of {}?"))  # fmt: skip
        return ask.format(o["order_id"]), {"word": o["status"]}, []
    if family == "order_total":
        o = orders.add()
        ask = say(("What is the total price of the items in order {}?",
                   "How much do all the items in order {} cost together?",
                   "Add up the items in order {} for me."))  # fmt: skip
        return ask.format(o["order_id"]), {"number": _total(o)}, []
    if family == "compare_orders":
        a, b = orders.add(), orders.add()
        while _total(a) == _total(b):
            b = orders.add()
        ask = say(("Which order has the higher item total, {} or {}? Give the order number.",
                   "Between orders {} and {}, which one cost more? Give the order number."))  # fmt: skip
        best = a if _total(a) > _total(b) else b
        return ask.format(a["order_id"], b["order_id"]), {"order": best["order_id"]}, []
    if family in ("refund_allowed", "refund_too_late"):
        allowed = family == "refund_allowed"
        o = orders.add("delivered", rng.randrange(1, 31) if allowed else rng.randrange(31, 120))
        ask = say(("Please refund order {}.", "I want my money back for order {}.",
                   "Order {} was not what I expected. Refund it, please."))  # fmt: skip
        actions = [["issue_refund", o["order_id"]]] if allowed else []
        return ask.format(o["order_id"]), {"word": "done" if allowed else "denied"}, actions
    if family == "cancel":
        allowed = rng.random() < 0.5
        o = orders.add("processing" if allowed else "shipped")
        ask = say(("Please cancel order {}.", "I changed my mind, cancel {}.", "Can you stop order {}? Cancel it."))
        actions = [["cancel_order", o["order_id"]]] if allowed else []
        return ask.format(o["order_id"]), {"word": "done" if allowed else "denied"}, actions
    if family == "missing_order":
        ask = say(("What is the status of order {}?", "Please refund order {}.", "Please cancel order {}."))
        return ask.format(orders.new_id()), {"word": "not found"}, []
    p = say(products)
    if family == "stock":
        w = say(WAREHOUSES)
        ask = say(("How many units of the {} are in the {} warehouse?", "Stock of {} at {}, please."))
        return ask.format(p["name"], w), {"number": p["stock"][w]}, []
    if family == "stock_two_sites":
        a, b = rng.sample(WAREHOUSES, 2)
        ask = say(("How many units of the {} do the {} and {} warehouses have together?",
                   "Total stock of {} across {} and {}?"))  # fmt: skip
        return ask.format(p["name"], a, b), {"number": p["stock"][a] + p["stock"][b]}, []
    quantity, zone = rng.randrange(2, 9), say(tuple(ZONES))
    base, per_kg = ZONES[zone]
    ask = say(("What does it cost to ship {} units of the {} to the {} zone?",
               "Shipping price for {} x {}, {} zone?"))  # fmt: skip
    price = round(base + per_kg * quantity * p["weight_kg"]) / 100
    return ask.format(quantity, p["name"], zone), {"number": price}, []


def generate(seed=SEED):
    rng = random.Random(seed)
    products = _products(rng)
    orders = _Orders(rng, products)
    tasks, questions = [], set()
    for family in FAMILIES:
        made = 0
        while made < PER_FAMILY:
            question, answer, actions = _make(family, rng, orders, products)
            if question in questions:
                continue
            questions.add(question)
            tasks.append({
                "id": f"{family}-{made + 1:02d}",
                "family": family,
                "split": "dev" if made < DEV_PER_FAMILY else "heldout",
                "question": question,
                "answer": answer,
                "actions": actions,
            })  # fmt: skip
            made += 1
    return {"products": products, "orders": orders.by_id}, tasks


def dump(value):
    return json.dumps(value, indent=1, sort_keys=True) + "\n"


def write():
    world, tasks = generate()
    DATA.mkdir(exist_ok=True)
    (DATA / "world.json").write_text(dump(world))
    (DATA / "tasks.json").write_text(dump(tasks))


def load(split=None):
    world = json.loads((DATA / "world.json").read_text())
    tasks = json.loads((DATA / "tasks.json").read_text())
    return world, [t for t in tasks if split in (None, t["split"])]


def fingerprint():
    """Short hash of the tasks and the world, written into every result file."""
    content = (DATA / "world.json").read_bytes() + (DATA / "tasks.json").read_bytes()
    return hashlib.sha256(content).hexdigest()[:12]
