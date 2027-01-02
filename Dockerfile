# The web demo: one image with the built page, the API and the MCP server.

# Node is only needed to build the page, so it stays out of the final image.
FROM node:24-slim AS page
WORKDIR /page
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim
WORKDIR /app
COPY requirements-web.txt ./
RUN pip install --no-cache-dir -r requirements-web.txt
COPY agent.py server.py datasets.json ./
COPY web/ web/
COPY contexts/ contexts/
COPY --from=page /page/dist frontend/dist

# The app runs as a user who can write only to /data, where the question log is.
RUN useradd --no-create-home demo && mkdir /data && chown demo /data
USER demo
ENV DEMO_DB=/data/demo.db PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000

# --no-access-log keeps visitors' addresses out of the logs.
# Behind the proxy every request comes from the proxy's address. The visitor's
# own is in the X-Forwarded-For header, trusted only from Docker's networks.
CMD ["uvicorn", "--factory", "web.app:create_app", \
     "--host", "0.0.0.0", "--port", "8000", "--no-access-log", \
     "--proxy-headers", "--forwarded-allow-ips", "172.16.0.0/12,192.168.0.0/16"]
