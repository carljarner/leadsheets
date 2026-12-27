FROM python:3.12-slim

WORKDIR /app
# Liberation Sans: Arial's metrics, for the lyrics PDF (lyrics_pdf.py).
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-liberation \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Coolify keeps the old container answering until this passes for the new one.
# Without it a deploy leaves the site down for a few seconds.
HEALTHCHECK --interval=5s --timeout=5s --start-period=10s --retries=6 \
    CMD python -c "import http.client as h; c = h.HTTPConnection('127.0.0.1', 10000, timeout=4); c.request('GET', '/login'); exit(c.getresponse().status != 200)"

# No access log: it would keep the IP address of everyone who visits. Errors are
# still logged.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "10000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
