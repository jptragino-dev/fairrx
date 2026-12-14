FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Dependências primeiro: a camada fica em cache enquanto só o código muda
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

COPY config ./config

# Usuário sem privilégios de root
RUN useradd --create-home fairrx && mkdir -p /app/data && chown fairrx /app/data
USER fairrx

ENTRYPOINT ["fairrx"]
CMD ["tudo"]
