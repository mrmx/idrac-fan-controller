FROM python:3.11-slim-bookworm

LABEL org.opencontainers.image.title="idrac-fan-controller"
LABEL org.opencontainers.image.description="Python Dell iDRAC/IPMI fan controller"
LABEL org.opencontainers.image.source="https://github.com/mrmx/idrac-fan-controller"
LABEL org.opencontainers.image.url="https://github.com/mrmx/idrac-fan-controller"

ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ipmitool \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir .

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD idrac-fan-controller validate-config

ENTRYPOINT ["idrac-fan-controller"]
CMD ["run", "--apply"]
