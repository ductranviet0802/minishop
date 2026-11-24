# syntax=docker/dockerfile:1
FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2 AS runtime-dependencies
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt

FROM runtime-dependencies AS test-dependencies
COPY requirements-test.txt /tmp/requirements-test.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements-test.txt

FROM test-dependencies AS browser-dependencies
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && python -m playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

FROM runtime-dependencies AS runtime
ARG MINISHOP_REVISION=unknown
LABEL org.opencontainers.image.title="Mini Shop API Lab" \
      org.opencontainers.image.revision=$MINISHOP_REVISION
WORKDIR /srv/minishop
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM test-dependencies AS test
ENV PYTHONPATH=/srv/minishop
WORKDIR /srv/minishop
COPY --from=runtime /srv/minishop .
COPY .coveragerc ./
COPY tests ./tests
USER 10001:10001
CMD ["pytest", "tests/unit"]

FROM browser-dependencies AS acceptance
ENV PYTHONPATH=/srv/minishop
WORKDIR /srv/minishop
COPY --from=test /srv/minishop .
USER 10001:10001
CMD ["pytest", "tests/acceptance", "--junitxml=/reports/acceptance.xml"]
