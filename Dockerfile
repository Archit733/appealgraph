# The assistant web service. Qwen runs on the Mac (Ollama), not in here; data is attached read-only at run time.
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY scripts ./scripts
ENV APPEALGRAPH_IN_CONTAINER=1 \
    APPEALGRAPH_BIND=0.0.0.0 \
    APPEALGRAPH_OLLAMA_URL=http://host.docker.internal:11434 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "scripts/serve.py"]
