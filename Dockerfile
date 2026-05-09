FROM python:3.12-slim

# Install cron and curl (needed for pip bootstrap if required)
RUN apt-get update \
    && apt-get install -y --no-install-recommends cron \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install runtime Python dependencies (layer cached until requirements change)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY src/ src/
COPY pyproject.toml .

# Install crontab
COPY crontab /etc/cron.d/stock-cron
RUN chmod 0644 /etc/cron.d/stock-cron \
    && crontab /etc/cron.d/stock-cron

# Entrypoint dumps runtime env vars into /etc/environment so cron jobs
# inherit MOTHERDUCK_TOKEN and other Docker env vars.
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Environment variables are injected via docker-compose env_file
# MOTHERDUCK_TOKEN must be set at runtime — never baked into the image
ENTRYPOINT ["/entrypoint.sh"]
CMD ["cron", "-f"]
