FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
USER 10001:10001
EXPOSE 8080
# One process makes cooldown and lock effective across simultaneous webhooks.
CMD ["gunicorn", "--workers=1", "--threads=4", "--bind=0.0.0.0:8080", "app:app"]
