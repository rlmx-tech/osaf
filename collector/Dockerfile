FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for lxml
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libxml2-dev libxslt1-dev && \
    rm -rf /var/lib/apt/lists/*

# Install exactly what uv.lock pins, hash-checked, so production runs the versions
# the tests ran. Installing from pyproject.toml alone resolved the newest release of
# every dependency at build time; on 2026-12-09 that pulled SQLAlchemy 2.1, whose
# change of default Postgres driver broke `alembic upgrade`.
COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project --output-file /tmp/requirements.txt && \
    uv pip install --system --no-cache --require-hashes -r /tmp/requirements.txt && \
    rm /tmp/requirements.txt

COPY . ./collector

# State persistence volume
RUN mkdir -p /app/data

RUN groupadd --gid 10001 osaf && \
    useradd --uid 10001 --gid osaf --no-create-home --shell /usr/sbin/nologin osaf && \
    chown -R osaf:osaf /app

USER 10001:10001

CMD ["python", "-m", "collector.main"]
