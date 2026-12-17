# TempMail Pro is an Android app: the APK is the product and nothing in this image runs Android code. The image
# is the download mirror — nginx serves the signed APK, its checksum and a small page describing the build, so a
# consumer can install the release with `docker run` instead of hunting through release assets.
FROM nginx:1.29-alpine

ARG VERSION=0.0.0
ARG REVISION=unknown

LABEL org.opencontainers.image.title="TempMail Pro" \
      org.opencontainers.image.description="Temporary inbox Android app: the signed APK, its checksum and a download page, served over HTTP." \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.licenses="LicenseRef-TempMail-Pro-Free-1.0" \
      org.opencontainers.image.source="https://github.com/write2mustaf-cpu/tempmail-pro" \
      org.opencontainers.image.documentation="https://github.com/write2mustaf-cpu/tempmail-pro#readme" \
      org.opencontainers.image.url="https://github.com/write2mustaf-cpu/tempmail-pro/releases" \
      org.opencontainers.image.vendor="BHN Softech"

COPY packaging/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --chown=nginx:nginx packaging/html/ /usr/share/nginx/html/

EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD wget -qO- http://127.0.0.1/healthz >/dev/null || exit 1
