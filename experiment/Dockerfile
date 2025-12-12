FROM python:3.12-slim

WORKDIR /app

# Keep it minimal; Cavendish only requires Dockerfile + pyproject.toml + src/<package>/__init__.py
COPY pyproject.toml /app/pyproject.toml
COPY parameters.schema.json /app/parameters.schema.json
COPY src/ /app/src/

ENV PYTHONPATH=/app/src

CMD ["python", "-m", "cavendish_example_experiment"]


