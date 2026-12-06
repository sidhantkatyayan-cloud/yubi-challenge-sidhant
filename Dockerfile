FROM python:3.12.8-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY tests ./tests
COPY pyproject.toml Makefile ./
# tests gate the run: a failing invariant fails the container
CMD ["sh", "-c", "python -m pytest -q && python -m vva bench --calls 100000 --seed 7 --out out"]
