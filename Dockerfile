FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 REQUIRE_EXISTING_DATABASE=1
WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-postgres.txt
COPY *.py ./
COPY templates templates
COPY static static
COPY frontend frontend
USER 10001
CMD ["sh","-c","exec gunicorn --preload --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 60 wsgi:app"]
