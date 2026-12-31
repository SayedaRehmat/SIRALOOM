# The program for a package: compiled, with the license key of SIRALOOM sealed in it, and without its source text.
# Only the result leaves this file: an image of its own that the API and the worker image copy it from. Copied into those
# images first and removed later, the source text would still be in their layers.
ARG CODE_BASE_IMAGE=python:3.12-slim-trixie@sha256:b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30

FROM ${CODE_BASE_IMAGE} AS build
ARG DEBIAN_SNAPSHOT_TIMESTAMP=20261225T000000Z
ARG SIRALOOM_LICENSE_PUBLIC_KEY=
RUN rm -f /etc/apt/sources.list.d/debian.sources \
    && printf 'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/%s/ trixie main\n' "${DEBIAN_SNAPSHOT_TIMESTAMP}" > /etc/apt/sources.list \
    && apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Retries=5 update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && printf 'cython==3.3.2 --hash=sha256:15aec2b43368e9781a80e7e52ff470ffda8d93e1f115a47467b14fe189af1536\n' > /tmp/cython.txt \
    && pip install --no-cache-dir --require-hashes -r /tmp/cython.txt
WORKDIR /source
COPY scripts ./scripts
COPY backend ./backend
COPY alembic.ini ./
COPY deploy/vendor/canceled-licenses.txt ./deploy/vendor/
COPY frontend/public/licenses ./frontend/public/licenses
COPY migrations ./migrations
COPY workflows ./workflows
COPY configs ./configs
RUN python scripts/release/protect_code.py --out /protected --tests-out /for-tests --key "${SIRALOOM_LICENSE_PUBLIC_KEY}"

# Only for scripts/release/test_delivered_program.sh (docker build --target tests); no package holds it.
FROM ${CODE_BASE_IMAGE} AS tests
COPY --from=build /for-tests /for-tests

FROM scratch
COPY --from=build /protected /app
