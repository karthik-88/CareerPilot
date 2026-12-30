from datetime import UTC, datetime, timedelta

from app.data.maintenance import purge_expired_chat
from app.data.models import chat_messages
from app.data.store import connect


def test_chat_retention_purges_old_messages_but_keeps_recent(
    monkeypatch,
):
    monkeypatch.setenv("CAREERPILOT_CHAT_RETENTION_DAYS", "90")
    old_date = datetime.now(UTC) - timedelta(days=100)
    with connect() as connection:
        connection.execute(
            chat_messages.insert(),
            [
                {
                    "user_id": "retention-user",
                    "conversation_id": "old-conversation",
                    "role": "user",
                    "content": "old",
                    "created_at": old_date,
                },
                {
                    "user_id": "retention-user",
                    "conversation_id": "new-conversation",
                    "role": "user",
                    "content": "new",
                    "created_at": datetime.now(UTC),
                },
            ],
        )

    assert purge_expired_chat() == 1
    with connect() as connection:
        remaining = connection.execute(
            chat_messages.select().with_only_columns(chat_messages.c.content).where(
                chat_messages.c.user_id == "retention-user"
            )
        ).scalars().all()

    assert remaining == ["new"]
