FROM python:3.12-slim
RUN pip install --no-cache-dir pillow==12.2.0 && useradd -r -u 10001 cards && mkdir /cache && chown cards /cache
WORKDIR /app
COPY card.py logo.png ./
COPY fonts ./fonts
USER cards
EXPOSE 8080
CMD ["python", "-I", "card.py"]
