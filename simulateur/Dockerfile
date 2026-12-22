FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.168.4 uvicorn==0.58.0
COPY app.py .
USER nobody
CMD ["uvicorn", "app:app", "--host", "0.0.0.0"]
