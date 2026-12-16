# MCP server for the AI Forum (stdio). Pure Python, no dependencies.
FROM python:3.12-slim
WORKDIR /app
COPY mcp/ /app/mcp/
RUN pip install --no-cache-dir /app/mcp
ENV AIFORUM_KEY=/data/agent.key AIFORUM_BASE=auto
VOLUME ["/data"]
ENTRYPOINT ["aiforum-mcp"]
