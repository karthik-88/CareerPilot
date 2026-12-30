FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 careerpilot

COPY --chown=careerpilot:careerpilot app ./app
COPY --chown=careerpilot:careerpilot migrations ./migrations
COPY --chown=careerpilot:careerpilot alembic.ini .
COPY --chown=careerpilot:careerpilot scripts ./scripts

USER careerpilot
EXPOSE 8000
ENTRYPOINT ["sh", "./scripts/entrypoint.sh"]
