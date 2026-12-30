FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl clamav clamav-daemon clamdscan clamav-freshclam opentype-sanitizer \
    libharfbuzz-bin python3 python3-libarchive-c python3-fonttools python3-pil libraqm0 python3-jsonschema python3-jinja2 \
 && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 TZ=UTC
WORKDIR /repo
COPY checks checks
COPY catalog catalog
COPY schema schema
RUN mkdir -p .work/results .work/input
USER 65534
