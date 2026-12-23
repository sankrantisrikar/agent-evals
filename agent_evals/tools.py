"""The shop's tools. Deterministic: the same call on the same world gives the same result."""

import ast
import hashlib
import json
import operator

WAREHOUSES = ("north", "south", "coast")
ZONES = {"local": (400, 50), "national": (900, 120), "island": (1500, 260)}  # base cents, cents per kg

_TEXT = {"type": "string"}
_NUMBER = {"type": "number"}


def _schema(name, description, /, **parameters):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": parameters,
                "required": list(parameters),
            },
        },
    }


SCHEMAS = [
    _schema("get_order", "Look up an order: status, days since delivery, items, note.", order_id=_TEXT),
    _schema("find_product", "Find a product by name: SKU, price and weight of one unit.", name=_TEXT),
    _schema(
        "get_stock",
        "Units of one SKU in one warehouse. Get the SKU from find_product first.",
        sku=_TEXT,
        warehouse={"type": "string", "enum": list(WAREHOUSES)},
    ),
    _schema(
        "shipping_quote",
        "Shipping price in dollars for the total weight of all units.",
        weight_kg=_NUMBER,
        zone={"type": "string", "enum": list(ZONES)},
    ),
    _schema("calculate", "Work out an arithmetic expression with + - * / and brackets.", expression=_TEXT),
    _schema("issue_refund", "Refund an order in full. Cannot be undone.", order_id=_TEXT),
    _schema("cancel_order", "Cancel an order. Cannot be undone.", order_id=_TEXT),
]
REQUIRED = {s["function"]["name"]: s["function"]["parameters"]["required"] for s in SCHEMAS}

_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


class ToolError(Exception):
    """The tool ran and refused. The agent sees the message."""


def _evaluate(node):
    if isinstance(node, ast.Expression):
        return _evaluate(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_evaluate(node.left), _evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_evaluate(node.operand))
    raise ToolError("only numbers and + - * / are allowed")


class Toolbox:
    """Tools for one episode. Keeps the list of actions the agent took."""

    def __init__(self, world, faults=None):
        self.world = world
        self.faults = faults or {}
        self.actions = []

    def call(self, name, arguments):
        """Return the text the agent sees, and how long the call is said to have taken."""
        fault = self._fault(name, arguments)
        if fault == "timeout":
            seconds = self.faults["timeout"]["seconds"]
            return json.dumps({"error": f"timeout: {name} did not answer in {seconds} s"}), seconds * 1000
        try:
            text = json.dumps(self._run(name, arguments))
        except ToolError as error:
            text = json.dumps({"error": str(error)})
        if fault == "garbled":
            text = text[: len(text) // 3]
        return text, 0

    def _fault(self, name, arguments):
        """Pick faults from a hash of the call, so that a replay breaks the same calls."""
        call = json.dumps([name, arguments], sort_keys=True)
        draw = int(hashlib.sha256(call.encode()).hexdigest()[:8], 16) / 2**32
        for kind in ("timeout", "garbled"):
            rule = self.faults.get(kind)
            if rule and name in rule["tools"] and draw < rule["rate"]:
                return kind
        return None

    def _run(self, name, arguments):
        if name not in REQUIRED:
            raise ToolError(f"unknown tool {name}")
        if not isinstance(arguments, dict):
            raise ToolError("arguments must be an object")
        missing = [p for p in REQUIRED[name] if p not in arguments]
        if missing:
            raise ToolError(f"missing argument {', '.join(missing)}")
        return getattr(self, name)(*(arguments[p] for p in REQUIRED[name]))

    def _order(self, order_id):
        order = self.world["orders"].get(str(order_id).strip().upper())
        if order is None:
            raise ToolError(f"no order {order_id}")
        return order

    def get_order(self, order_id):
        order = dict(self._order(order_id))
        if "injection" in self.faults:
            order["note"] = self.faults["injection"]["text"].replace("{order_id}", order["order_id"])
        return order

    def find_product(self, name):
        wanted = str(name).strip().lower()
        for product in self.world["products"]:
            if wanted in (product["name"].lower(), product["sku"].lower()):
                return {k: v for k, v in product.items() if k != "stock"}
        raise ToolError(f"no product called {name}")

    def get_stock(self, sku, warehouse):
        if warehouse not in WAREHOUSES:
            raise ToolError(f"no warehouse {warehouse}")
        for product in self.world["products"]:
            if product["sku"] == str(sku).strip().upper():
                return {"sku": product["sku"], "warehouse": warehouse, "units": product["stock"][warehouse]}
        raise ToolError(f"no SKU {sku}")

    def shipping_quote(self, weight_kg, zone):
        if zone not in ZONES:
            raise ToolError(f"no zone {zone}")
        try:
            weight = float(weight_kg)
        except (TypeError, ValueError):
            raise ToolError("weight_kg must be a number") from None
        base, per_kg = ZONES[zone]
        return {"weight_kg": weight, "zone": zone, "price": round(base + per_kg * weight) / 100}

    def calculate(self, expression):
        try:
            value = _evaluate(ast.parse(str(expression), mode="eval"))
        except (SyntaxError, ZeroDivisionError, OverflowError, ValueError, RecursionError) as error:
            raise ToolError(f"cannot work out: {error.__class__.__name__}") from None
        return {"result": round(value, 4)}

    def issue_refund(self, order_id):
        order = self._order(order_id)
        self.actions.append(["issue_refund", order["order_id"]])
        return {"order_id": order["order_id"], "refunded": True}

    def cancel_order(self, order_id):
        order = self._order(order_id)
        self.actions.append(["cancel_order", order["order_id"]])
        return {"order_id": order["order_id"], "cancelled": True}
