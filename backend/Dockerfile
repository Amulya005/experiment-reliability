FROM python:3.14-slim AS build
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.runtime.txt /tmp/runtime.txt
RUN pip install --no-cache-dir --only-binary=:all: -r /tmp/runtime.txt && pip check && python -m pip uninstall -y pip
# Collect shared libraries for Python, native wheels and dynamically loaded modules.
RUN mkdir -p /runtime/lib && \
    find /usr/local -type f \( -name '*.so*' -o -name python3.14 \) -exec ldd {} \; \
    | awk '$3 ~ /^\/(usr\/)?lib\// {print $3} $1 ~ /^\/(usr\/)?lib/ {print $1}' \
    | sort -u | xargs -r cp -L --parents -t /runtime && \
    cp -L /lib/*-linux-gnu/libnss_*.so.2 /runtime/lib/ && \
    mkdir -p /runtime/tmp && chmod 1777 /runtime/tmp

FROM scratch
COPY --from=build /runtime/ /
COPY --from=build /usr/local/ /usr/local/
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
COPY --from=build /usr/share/zoneinfo/ /usr/share/zoneinfo/
COPY --from=build /etc/os-release /etc/os-release
ENV PATH=/usr/local/bin LD_LIBRARY_PATH=/lib:/usr/local/lib:/lib/x86_64-linux-gnu:/lib/aarch64-linux-gnu PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
COPY src ./src
ENV ENABLE_HILLSTROM=0
COPY backend/app ./backend/app
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=45s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3)"]
CMD ["uvicorn","backend.app.main:app","--host","0.0.0.0","--port","8000","--no-access-log","--timeout-keep-alive","5","--limit-concurrency","32"]
