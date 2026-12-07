FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "httpx==0.28.*"
COPY *.py ./
ENTRYPOINT ["python"]
CMD ["carga.py", "--help"]
