FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY platform/requirements.txt /app/platform/requirements.txt
RUN pip install --no-cache-dir -r /app/platform/requirements.txt

COPY platform /app/platform
COPY dist/SHA256SUMS /app/dist/SHA256SUMS
ARG APK_VERSION=1.10.0
COPY dist/TempMailPro-${APK_VERSION}.apk /app/dist/TempMailPro-${APK_VERSION}.apk

RUN find /app/platform -type d -exec chmod 755 {} + \
    && find /app/platform -type f -name '*.py' -exec chmod 644 {} + \
    && chmod +x /app/platform/run.sh /app/platform/platformctl.sh /app/platform/botctl.sh /app/platform/backendctl.sh

EXPOSE 12000

CMD ["/app/platform/run.sh"]
