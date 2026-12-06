FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "psycopg[binary]==3.2.*" "httpx==0.28.*"
COPY *.py ./
CMD ["python", "gerar.py"]
