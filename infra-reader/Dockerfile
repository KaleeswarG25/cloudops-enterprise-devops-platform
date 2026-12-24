FROM python:3.11-slim

WORKDIR /app

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AIR_LOG_LEVEL=INFO \
    AIR_COLOR_OUTPUT=false

COPY pyproject.toml README.md ./
COPY requirements.txt ./
COPY requirements-dev.txt ./

RUN pip install --no-cache-dir -e ".[dev]"

COPY src ./src
COPY tests ./tests

RUN pip install -e .

ENTRYPOINT ["infra-reader"]
CMD ["--help"]
