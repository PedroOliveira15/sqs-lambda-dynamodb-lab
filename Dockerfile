FROM python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc AS builder
WORKDIR /build
COPY requirements.txt .
RUN python -m pip install --disable-pip-version-check --no-cache-dir --no-compile \
    --only-binary=:all: --target /asset --require-hashes -r requirements.txt
COPY handler.py /asset/
COPY scripts/package.py .
RUN python -B package.py

FROM scratch AS artifact
COPY --from=builder /build/ingest.zip /ingest.zip
