FROM python:3.12-slim
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ .
RUN useradd -u 1000 appuser && mkdir /data && chown appuser /data
USER appuser
ENV DB_PATH=/data/tasks.db
EXPOSE 5000
# One worker keeps the in-memory metrics consistent
CMD ["gunicorn", "-b", "0.0.0.0:5000", "-w", "1", "--threads", "4", "--access-logfile", "-", "app:create_app()"]
