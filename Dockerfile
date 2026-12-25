FROM python:3.13-slim
LABEL org.opencontainers.image.source=https://github.com/Joweeel/morning-paper org.opencontainers.image.licenses=MIT
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 1000 paper && mkdir /data && chown paper /data
COPY morning_paper morning_paper
USER paper
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/health', timeout=4)"]
CMD ["python", "-m", "morning_paper"]
