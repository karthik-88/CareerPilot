from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    BigInteger,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)

metadata = MetaData()

shortlist_entries = Table(
    "shortlist_entries",
    metadata,
    Column("user_id", String(200), primary_key=True),
    Column("job_id", BigInteger, primary_key=True),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
)

chat_messages = Table(
    "chat_messages",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", String(200), nullable=False),
    Column("conversation_id", String(36), nullable=False),
    Column("role", String(9), nullable=False),
    Column("content", Text, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    CheckConstraint("role IN ('user', 'assistant')", name="chat_message_role"),
)
Index(
    "chat_messages_owner",
    chat_messages.c.user_id,
    chat_messages.c.conversation_id,
    chat_messages.c.id,
)

rate_limit_buckets = Table(
    "rate_limit_buckets",
    metadata,
    Column("user_id", String(200), primary_key=True),
    Column("bucket", Integer, primary_key=True),
    Column("request_count", Integer, nullable=False),
)

jobs = Table(
    "jobs",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("source", String(20), nullable=False),
    Column("external_id", String(300), nullable=False),
    Column("role", String(500), nullable=False),
    Column("company", String(300), nullable=False),
    Column("location", String(500), nullable=False),
    Column("experience", String(200), nullable=False, server_default="Not specified"),
    Column("skills", JSON, nullable=False, server_default="[]"),
    Column("remote", Boolean, nullable=False, server_default="false"),
    Column("url", Text, nullable=False),
    Column("description", Text, nullable=False, server_default=""),
    Column("posted_at", DateTime(timezone=True)),
    Column(
        "last_seen_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("active", Boolean, nullable=False, server_default="true"),
    UniqueConstraint("source", "external_id", name="jobs_source_external_id"),
)
Index("jobs_active_source", jobs.c.active, jobs.c.source)
