# Print service (#114): renders trail guides, state guides and map posters to PDF on request.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt && useradd -u 10001 -m printer && mkdir -p /cache && chown printer /cache
COPY *.py *.css /app/
COPY fonts /app/fonts
COPY data /app/data
WORKDIR /app
USER printer
EXPOSE 8000
CMD ["python", "-I", "/app/server.py"]
