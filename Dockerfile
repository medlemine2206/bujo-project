# Image minimale pour utiliser la CLI bujo sans rien installer.
#   docker build -t bujo .
#   docker run --rm -v bujo-data:/data bujo add "* • Tester Docker"
#   docker run --rm -v bujo-data:/data bujo today
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY bujo ./bujo
RUN pip install --no-cache-dir . && useradd --create-home bujo \
    && mkdir /data && chown bujo /data

USER bujo
ENV BUJO_FILE=/data/journal.json
VOLUME ["/data"]
ENTRYPOINT ["bujo"]
CMD ["--help"]
