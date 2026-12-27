from app.data.store import connect

MAX_HISTORY_MESSAGES = 12
MAX_STORED_MESSAGES = 50


def get_history(user_id: str, conversation_id: str) -> list[dict[str, str]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT role, content
            FROM chat_messages
            WHERE user_id = ? AND conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, conversation_id, MAX_HISTORY_MESSAGES),
        ).fetchall()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def conversation_exists(user_id: str, conversation_id: str) -> bool:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT 1 FROM chat_messages
            WHERE user_id = ? AND conversation_id = ?
            LIMIT 1
            """,
            (user_id, conversation_id),
        ).fetchone()
    return row is not None


def save_exchange(
    user_id: str,
    conversation_id: str,
    prompt: str,
    response: str,
) -> None:
    with connect() as connection:
        connection.executemany(
            """
            INSERT INTO chat_messages (user_id, conversation_id, role, content)
            VALUES (?, ?, ?, ?)
            """,
            [
                (user_id, conversation_id, "user", prompt),
                (user_id, conversation_id, "assistant", response),
            ],
        )
        connection.execute(
            """
            DELETE FROM chat_messages
            WHERE user_id = ? AND conversation_id = ? AND id NOT IN (
                SELECT id FROM chat_messages
                WHERE user_id = ? AND conversation_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
            """,
            (
                user_id,
                conversation_id,
                user_id,
                conversation_id,
                MAX_STORED_MESSAGES,
            ),
        )


def delete_conversation(user_id: str, conversation_id: str) -> bool:
    with connect() as connection:
        cursor = connection.execute(
            """
            DELETE FROM chat_messages
            WHERE user_id = ? AND conversation_id = ?
            """,
            (user_id, conversation_id),
        )
    return cursor.rowcount > 0
