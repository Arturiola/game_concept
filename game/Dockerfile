FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BIND=0.0.0.0 PORT=8000 DATA=/data
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY server.py engine.py story.py ./
COPY web/ web/
COPY private/ private/
USER 10001:10001
EXPOSE 8000
CMD ["python", "server.py"]
