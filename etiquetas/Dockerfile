FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV BIND=0.0.0.0
ENV PORT=8091
ENV ETQ_DATA_DIR=/var/lib/apinil/etiquetas
EXPOSE 8091

CMD ["sh", "-c", "uvicorn app.main:app --host ${BIND:-0.0.0.0} --port ${PORT:-8091} --no-server-header"]
