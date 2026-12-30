from sqlalchemy import text

from app.data.store import connect

MAX_HISTORY_MESSAGES = 12
MAX_STORED_MESSAGES = 50


def get_history(user_id: str, conversation_id: str) -> list[dict[str, str]]:
    with connect() as connection:
        rows = connection.execute(
            text("""
            SELECT role, content
            FROM chat_messages
            WHERE user_id = :user_id AND conversation_id = :conversation_id
            ORDER BY id DESC
            LIMIT :limit
            """),
            {
                "user_id": user_id,
                "conversation_id": conversation_id,
                "limit": MAX_HISTORY_MESSAGES,
            },
        ).mappings().all()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def conversation_exists(user_id: str, conversation_id: str) -> bool:
    with connect() as connection:
        row = connection.execute(
            text("""
            SELECT 1 FROM chat_messages
            WHERE user_id = :user_id AND conversation_id = :conversation_id
            LIMIT 1
            """),
            {"user_id": user_id, "conversation_id": conversation_id},
        ).fetchone()
    return row is not None


def save_exchange(
    user_id: str,
    conversation_id: str,
    prompt: str,
    response: str,
) -> None:
    with connect() as connection:
        connection.execute(
            text("""
            INSERT INTO chat_messages (user_id, conversation_id, role, content)
            VALUES (:user_id, :conversation_id, :role, :content)
            """),
            [
                {
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "role": "user",
                    "content": prompt,
                },
                {
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "role": "assistant",
                    "content": response,
                },
            ],
        )
        connection.execute(
            text("""
            DELETE FROM chat_messages
            WHERE user_id = :user_id
              AND conversation_id = :conversation_id
              AND id NOT IN (
                SELECT id FROM chat_messages
                WHERE user_id = :user_id AND conversation_id = :conversation_id
                ORDER BY id DESC
                LIMIT :max_stored
            )
            """),
            {
                "user_id": user_id,
                "conversation_id": conversation_id,
                "max_stored": MAX_STORED_MESSAGES,
            },
        )


def delete_conversation(user_id: str, conversation_id: str) -> bool:
    with connect() as connection:
        cursor = connection.execute(
            text("""
            DELETE FROM chat_messages
            WHERE user_id = :user_id AND conversation_id = :conversation_id
            """),
            {"user_id": user_id, "conversation_id": conversation_id},
        )
    return cursor.rowcount > 0
