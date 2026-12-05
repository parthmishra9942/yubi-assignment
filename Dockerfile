FROM python:3.12.8-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY src ./src
COPY tests ./tests
COPY pyproject.toml Makefile ./
ENV PYTHONPATH=/app/src PYTHONHASHSEED=0
CMD ["python", "-m", "yubi_p2.run"]
