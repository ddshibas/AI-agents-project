import sqlite3
from datetime import date
import json
import os
import urllib.request

DB_PATH = "shop.db"
TODAY = date(2026, 12, 15)
REFUND_DEADLINE = date(2026, 12, 1)
LAST_RUN_TOKENS = 0
LAST_RUN_TRACE = []
LAST_RUN_STEPS = 0


def connect_db():
    """Use read-only SQLite access inside the Docker service."""
    if os.environ.get("DB_READ_ONLY") == "1":
        return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    return sqlite3.connect(DB_PATH)


# connect to the db
def find_orders(email):
    "find orders for a customer by given email"
    with connect_db() as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """
            SELECT
                o.id AS order_id,
                c.email,
                courses.title AS course,
                o.amount,
                o.status,
                o.created_at,
                o.progress_pct
            FROM orders AS o
            JOIN customers AS c ON c.id = o.customer_id
            JOIN courses ON courses.id = o.course_id
            WHERE lower(c.email) = lower(?)
            ORDER BY o.created_at
            """, (email.strip(),),).fetchall()
        return [dict(row) for row in rows]


def find_course(query):
    """Find course information by a part of its title."""
    query = query.strip()
    if not query:
        return []
    with connect_db() as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """
            SELECT title, price, start_date, status
            FROM courses
            WHERE lower(title) LIKE lower(?)
            ORDER BY title
            LIMIT 10
            """,
            (f"%{query}%",),
        ).fetchall()
    return [dict(row) for row in rows]
# tested connection to the db on few examples, got orders

# check if the order belongs to the email

def check_mail(email, order_id):
    "get order only if it belongs to the given mail"
    with connect_db() as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            """
            SELECT
                o.id AS order_id,
                c.email,
                courses.title AS course,
                o.amount,
                o.status,
                o.created_at,
                o.progress_pct
            FROM orders AS o
            JOIN customers AS c ON c.id = o.customer_id
            JOIN courses ON courses.id = o.course_id
            WHERE lower(c.email) = lower(?) AND o.id = ?
            """, (email.strip(), order_id),).fetchone()
        return dict(row) if row else None

def check_refund(email, order_id):
    "check if the refund is allowed"
    with connect_db() as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            """
            SELECT
                o.id AS order_id,
                c.email,
                courses.title AS course,
                o.amount,
                o.status,
                o.created_at,
                o.progress_pct,
                courses.start_date
            FROM orders AS o
            JOIN customers AS c ON c.id = o.customer_id
            JOIN courses ON courses.id = o.course_id
            WHERE lower(c.email) = lower(?) AND o.id = ?
            """, (email.strip(), order_id),).fetchone()
        if row is None:
            return {
                "allowed": False,
                "reason": "Заказ не найден для указанного email.",
            }

        order = dict(row)
        if order['status'] != 'paid':
            return {"allowed": False, "reason": "Order was not paid, refund not allowed."}
        not_started = date.fromisoformat(order['start_date']) > TODAY
        recent_order_no_progress = (date.fromisoformat(order["created_at"]) >= REFUND_DEADLINE 
                                    and (order['progress_pct'] < 30))
        if not_started or recent_order_no_progress:
            return {"allowed": True, "refund amount": order['amount'], "reason": "Refund is allowed."}
        return {"allowed": False, "reason": "Course has been started, refund not allowed."}

def refund(email, order_id):
    "if the refund is allowed"
    result = check_refund(email, order_id)
    if result is None:
        return {"success": False, "reason": "Order not found or does not belong to the email."}
    if not result["allowed"]:
        return {"success": False, "reason": result["reason"]}
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            UPDATE orders
            SET status = 'refunded'
            WHERE id = ?
            AND customer_id = (SELECT id FROM customers WHERE lower(email) = lower(?))
            AND status = 'paid'
            """, (order_id, email.strip()),)
        return {"success": True, "refund amount": result["refund amount"], "reason": "Refund was done successfully."}
# checked the refund, worked fine


# tools for agent
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "find_orders",
            "description": "Найти заказы покупателя. Email обязателен.",
            "parameters": {
                "type": "object",
                "properties": {"email": {"type": "string"}},
                "required": ["email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_course",
            "description": "Найти курс и сообщить цену, дату старта и статус по части названия.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Показать заказ только если он относится к указанному email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "email": {"type": "string"},
                },
                "required": ["order_id", "email"],
            },
        },
    },

    {
    "type": "function",
    "function": {
        "name": "check_refund",
        "description": "Проверить, можно ли сделать возврат средств за заказ. Нужны email покупателя и номер заказа.",
        "parameters": {
            "type": "object",
            "properties": {
                "email": {"type": "string"},
                "order_id": {"type": "string"},
            },
            "required": ["email", "order_id"],
        },
    },
},

{
    "type": "function",
    "function": {
        "name": "refund",
        "description": "Оформить возврат после проверки права на него. Нужны email и номер заказа.",
        "parameters": {
            "type": "object",
            "properties": {
                "email": {"type": "string"},
                "order_id": {"type": "string"},
            },
            "required": ["email", "order_id"],
        },
    },
},
]


def ask_agent_model(messages):
    body = {
        "model": os.environ["LLM_MODEL"],
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
    }
    request = urllib.request.Request(
        os.environ["LLM_BASE_URL"] + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['LLM_API_KEY']}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)

    global LAST_RUN_TOKENS
    LAST_RUN_TOKENS += payload.get("usage", {}).get("total_tokens", 0)
    return payload["choices"][0]["message"]

def run_agent(question, allow_refund=False, max_steps=5):
    global LAST_RUN_TOKENS, LAST_RUN_TRACE, LAST_RUN_STEPS
    LAST_RUN_TOKENS = 0
    LAST_RUN_TRACE = []
    LAST_RUN_STEPS = 0
    messages = [
        {
            "role": "system",
            "content": (
                "Ты помощник онлайн-курсов. Отвечай только по-русски. "
                "Заказы ищи только по email. Для просмотра заказа нужны "
                "и номер, и email. Для вопросов о цене ищи курс по названию; "
                "если название не указано, попроси уточнить. Не выдумывай данные. "
                "Если просят оформить возврат, проверь условия и вызови инструмент refund; "
                "перед изменением базы программа запросит подтверждение человека. "
                "На любые вопросы, не связанные с заказами и курсами, отвечай: 'Напишите нам на почту support@example.com.'."
            ),
        },
        {"role": "user", "content": question},
    ]
    for step in range(1, max_steps + 1):
        LAST_RUN_STEPS = step
        message = ask_agent_model(messages)
        messages.append(message)

        calls = message.get("tool_calls", [])
        if not calls:
            return message.get("content", "")

        for call in calls:
            name = call["function"]["name"]
            args = json.loads(call["function"]["arguments"])

            if name == "find_orders":
                result = find_orders(args["email"])
            elif name == "find_course":
                result = find_course(args["query"])
            elif name == "get_order":
                result = check_mail(args["email"], args["order_id"])
            elif name == "check_refund":
                result = check_refund(args["email"], args["order_id"])
            elif name == "refund":
                if not allow_refund:
                    result = {
                    "success": False,
                    "reason": "Для возврата требуется подтверждение человека.",
                    }
                else:
                    answer = input(
                        f"Подтвердить возврат заказа {args['order_id']} "
                        f"на email {args['email']}? (да/нет): "
                    )
                    if answer.strip().casefold() == "да":
                        result = refund(args["email"], args["order_id"])
                    else:
                        result = {"success": False, "reason": "Человек отклонил возврат."}
            else:
                result = {"error": "No such tool."}

            LAST_RUN_TRACE.append({"step": step, "tool": name})
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": json.dumps(result, ensure_ascii=False),
            })

    return f"Остановился: достигнут лимит в {max_steps} шагов."

if __name__ == "__main__":
    question = input("Ты: ")
    print("Агент:", run_agent(question, allow_refund=True))