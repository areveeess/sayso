FROM python:3.12-slim
COPY --from=node:24-slim /usr/local/bin/node /usr/local/bin/node
RUN pip install --no-cache-dir pytest==9.2.0