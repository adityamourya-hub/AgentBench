# Runs untrusted submissions. Start it without network access:
#   docker build -t agentbench .
#   docker run --rm --network none agentbench validate
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /bench

COPY pyproject.toml README.md ./
COPY evaluator ./evaluator
RUN pip install --no-cache-dir .

COPY tasks ./tasks
COPY tests ./tests
COPY results ./results

RUN useradd --create-home bench && chown -R bench results
USER bench

ENTRYPOINT ["agentbench"]
CMD ["validate"]
