FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY platform/requirements.txt /app/platform/requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends default-jre-headless \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r /app/platform/requirements.txt

COPY platform /app/platform
ARG APK_VERSION=1.10.9
ARG APK_URL=https://github.com/write2mustaf-cpu/tempmail-pro/releases/download/v${APK_VERSION}/TempMailPro-${APK_VERSION}.apk
RUN mkdir -p /app/dist \
    && python3 -c "import urllib.request; urllib.request.urlretrieve('${APK_URL}', '/app/dist/TempMailPro-${APK_VERSION}.apk')" \
    && sha256sum "/app/dist/TempMailPro-${APK_VERSION}.apk" > /app/dist/SHA256SUMS

RUN find /app/platform -type d -exec chmod 755 {} + \
    && find /app/platform -type f -name '*.py' -exec chmod 644 {} + \
    && chmod +x /app/platform/run.sh /app/platform/allinone.sh /app/platform/platformctl.sh /app/platform/botctl.sh /app/platform/backendctl.sh

EXPOSE 12000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=5 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:12000/api/v1/health', timeout=4)"

CMD ["/app/platform/run.sh"]
