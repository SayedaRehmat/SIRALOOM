ARG SIRALOOM_CODE=source
ARG BCFTOOLS_LOCK_FILE=configs/bioinformatics/profiles/bcftools-1.25-samtools-1.25-linux-64.lock
ARG BCFTOOLS_PLATFORM=linux-64
ARG BCFTOOLS_PROFILE_ID=bcftools-1.25-htslib-1.25-linux-64
ARG BCFTOOLS_VERSION=1.25
ARG HTSLIB_VERSION=1.25
ARG SAMTOOLS_VERSION=1.25
ARG VEP_LOCK_FILE=configs/bioinformatics/profiles/ensembl-vep-116.3-linux-64.lock
ARG VEP_VERSION=116.3
ARG BCFTOOLS_BASE_IMAGE=python:3.12-slim-trixie@sha256:b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30
ARG DEBIAN_SNAPSHOT_TIMESTAMP=20261225T000000Z
ARG UV_VERSION=0.10.0
ARG UV_ARCHIVE_SHA256=230e328948c92dd1ebad83949c4d56e83813dfe9c6362a4c519e6a227973f1ae

FROM mambaorg/micromamba:2.3.1@sha256:6113627f42f39d065f116b8649e3f699ed2bbe076a58b64ae50fafb4acb8aaf3 AS bcftools

ARG BCFTOOLS_LOCK_FILE
ARG BCFTOOLS_PLATFORM
ENV MAMBA_ROOT_PREFIX=/opt/conda
COPY --chown=$MAMBA_USER:$MAMBA_USER ${BCFTOOLS_LOCK_FILE} /tmp/bcftools-explicit.lock
RUN case "$(uname -m):${BCFTOOLS_PLATFORM}" in \
        x86_64:linux-64) ;; \
        *) echo "No locked BCFtools profile for build architecture $(uname -m) and platform ${BCFTOOLS_PLATFORM}" >&2; exit 1 ;; \
    esac \
    && micromamba install --yes --name base --file /tmp/bcftools-explicit.lock \
    && micromamba clean --all --yes \
    && rm -rf /opt/conda/lib/perl5 /opt/conda/bin/perl* /opt/conda/conda-meta/perl-*.json   # only for scripts that SIRALOOM does not use

# Ensembl VEP lives in its own locked prefix: its Bio::DB::HTS binding pins an
# older htslib than the BCFtools profile, and the two must never share libraries.
FROM mambaorg/micromamba:2.3.1@sha256:6113627f42f39d065f116b8649e3f699ed2bbe076a58b64ae50fafb4acb8aaf3 AS vep

ARG VEP_LOCK_FILE
# CVE-2026-151128 and CVE-2026-151129 in the Perl that VEP brings along: the corrected module of its publisher.
ARG MODULE_LOAD_VERSION=0.40
ARG MODULE_LOAD_SHA256=07aa8d6b8ceeac098e82f6537646e2a39c4cfce051ae43b4c0e9ca5d598a2d45
ADD --checksum=sha256:${MODULE_LOAD_SHA256} https://cpan.metacpan.org/authors/id/B/BI/BINGOS/Module-Load-${MODULE_LOAD_VERSION}.tar.gz /tmp/module-load.tar.gz
ENV MAMBA_ROOT_PREFIX=/opt/conda
USER root
COPY ${VEP_LOCK_FILE} /tmp/vep-explicit.lock
RUN micromamba create --yes --prefix /opt/vep --file /tmp/vep-explicit.lock \
    && tar -xzf /tmp/module-load.tar.gz -C /tmp \
    && cp "/tmp/Module-Load-${MODULE_LOAD_VERSION}/lib/Module/Load.pm" /opt/vep/lib/perl5/core_perl/Module/Load.pm \
    && test "$(/opt/vep/bin/perl -MModule::Load -e 'print $Module::Load::VERSION')" = "${MODULE_LOAD_VERSION}" \
    && micromamba clean --all --yes

# VEP brings a compiler, a database server, Java and about thirty other programs along. Only what VEP itself uses goes into the package.
FROM ${BCFTOOLS_BASE_IMAGE} AS vep-only
COPY --from=bcftools /opt/conda /opt/conda
COPY --from=vep /opt/vep /opt/vep
COPY scripts/release/slim_vep.py /tmp/slim_vep.py
RUN python /tmp/slim_vep.py /opt/vep /opt/conda \
    && LD_LIBRARY_PATH=/opt/vep/lib /opt/vep/bin/perl -e 'use Bio::DB::HTS::Faidx; use Bio::DB::HTS::Tabix; use DBI; use JSON; use Set::IntervalTree;'

# Where the program comes from: the source text (development), or the image that docker/code.Dockerfile made (a package).
FROM scratch AS source
COPY backend /app/backend
COPY alembic.ini /app/
COPY migrations /app/migrations
COPY workflows /app/workflows
COPY configs /app/configs
COPY scripts /app/scripts
FROM ${SIRALOOM_CODE} AS code

FROM ${BCFTOOLS_BASE_IMAGE}

ARG BCFTOOLS_PROFILE_ID
ARG BCFTOOLS_VERSION
ARG HTSLIB_VERSION
ARG SAMTOOLS_VERSION
ARG DEBIAN_SNAPSHOT_TIMESTAMP
ARG UV_VERSION
ARG UV_ARCHIVE_SHA256
ARG SIRALOOM_RELEASE=
ENV SIRALOOM_RELEASE=${SIRALOOM_RELEASE}
ENV BCFTOOLS_PROFILE_ID=${BCFTOOLS_PROFILE_ID} BCFTOOLS_VERSION=${BCFTOOLS_VERSION} HTSLIB_VERSION=${HTSLIB_VERSION} SAMTOOLS_VERSION=${SAMTOOLS_VERSION} BCFTOOLS_EXECUTABLE=/opt/conda/bin/bcftools CELERY_QUEUES=celery,bioinformatics.bcftools.1_25
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_PROGRESS=1
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt SSL_CERT_DIR=/etc/ssl/certs
WORKDIR /app

# The API, Celery worker, Beat scheduler, migrations, and scientific tools all
# run as this fixed unprivileged identity. Lab bind mounts and file-backed
# Compose secrets must grant this UID/GID only the access each service needs.
RUN test "$(uname -m)" = "x86_64" || { echo "This locked BCFtools runtime is qualified only for Linux AMD64 (x86_64)." >&2; exit 1; } \
    && groupadd --system --gid 10001 siraloom \
    && useradd --system --uid 10001 --gid siraloom --create-home \
        --home-dir /home/siraloom --shell /usr/sbin/nologin siraloom \
    && mkdir -p \
        /data/siraloom/artifacts \
        /data/siraloom/resource-cache \
        /data/siraloom/scratch \
        /data/siraloom/beat \
        /data/references \
    && chown -R 10001:10001 /data/siraloom
ENV HOME=/home/siraloom SIRALOOM_CONFIG_ROOT=/app

COPY --from=bcftools /opt/conda /opt/conda
COPY --from=vep-only /opt/vep /opt/vep
ARG VEP_VERSION
# The wrapper gives VEP its own Perl and htslib regardless of the worker's PATH/LD_LIBRARY_PATH.
RUN printf '#!/bin/sh\nPATH=/opt/vep/bin:/usr/bin:/bin LD_LIBRARY_PATH=/opt/vep/lib PERL5LIB= exec /opt/vep/bin/vep "$@"\n' > /usr/local/bin/vep \
    && chmod 0755 /usr/local/bin/vep
ENV VEP_VERSION=${VEP_VERSION} VEP_EXECUTABLE=/usr/local/bin/vep
ENV PATH="/opt/venv/bin:/opt/conda/bin:${PATH}" LD_LIBRARY_PATH="/opt/conda/lib" BCFTOOLS_PLUGINS=/opt/conda/libexec/bcftools

# Resolve the application dependency graph only from the committed uv lock.
# The lock manager itself is pinned and removed from the final runtime image.
COPY pyproject.toml uv.lock ./
# Programs for disks, terminals and logins are removed as well: nothing here starts them.
# Their libraries libmount1 and libblkid1 stay: the library that draws the report PDF loads them.
# Perl of the operating system is removed after the last installation, and its weaknesses go with it. VEP starts with "env perl":
# that name now leads to the Perl that VEP brings along.
RUN set -eux \
    && printf '%s\n' "deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/${DEBIAN_SNAPSHOT_TIMESTAMP}/ trixie main" > /etc/apt/sources.list \
    && printf '%s\n' "deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/${DEBIAN_SNAPSHOT_TIMESTAMP}/ trixie-updates main" >> /etc/apt/sources.list \
    && printf '%s\n' "deb [check-valid-until=no] https://snapshot.debian.org/archive/debian-security/${DEBIAN_SNAPSHOT_TIMESTAMP}/ trixie-security main" >> /etc/apt/sources.list \
    && rm -f /etc/apt/sources.list.d/debian.sources \
    && apt_update_succeeded=0 \
    && for attempt in 1 2 3 4 5; do \
        if apt-get -o Acquire::Check-Valid-Until=false -o Acquire::http::Timeout=60 -o Acquire::https::Timeout=60 -o Acquire::Retries=2 -o APT::Update::Error-Mode=any update; then \
            apt_update_succeeded=1; \
            break; \
        fi; \
        sleep "$((attempt * 10))"; \
    done \
    && test "$apt_update_succeeded" = 1 \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends ca-certificates libcairo2 libpango-1.0-0 libpangoft2-1.0-0 fonts-noto-core openjdk-21-jre-headless \
    && test -s /etc/ssl/certs/ca-certificates.crt \
    && python -c 'import os, ssl; p=ssl.get_default_verify_paths(); expected=os.environ["SSL_CERT_FILE"]; assert p.cafile == expected, f"Python TLS CA file is {p.cafile}, expected {expected}"; assert os.path.isdir(os.environ["SSL_CERT_DIR"])' \
    && rm -rf /var/lib/apt/lists/* \
    && dpkg --purge --force-remove-essential --force-depends perl-base \
    && dpkg --purge --force-all login mount util-linux bsdutils ncurses-bin libsmartcols1 liblastlog2-2 libncursesw6 \
    && python -c 'import readline, sqlite3, ssl, uuid' \
    && ln -s /opt/vep/bin/perl /usr/local/bin/perl \
    && python -c 'import hashlib, os, urllib.request; version=os.environ["UV_VERSION"]; expected=os.environ["UV_ARCHIVE_SHA256"]; url=f"https://github.com/astral-sh/uv/releases/download/{version}/uv-x86_64-unknown-linux-gnu.tar.gz"; data=urllib.request.urlopen(url, timeout=60).read(); actual=hashlib.sha256(data).hexdigest(); print("uv archive SHA-256:", actual); assert actual == expected, f"uv archive SHA-256 mismatch: {actual}"; open("/tmp/uv.tar.gz","wb").write(data)' \
    && tar -xzf /tmp/uv.tar.gz -C /tmp \
    && install -m 0755 /tmp/uv-x86_64-unknown-linux-gnu/uv /usr/local/bin/uv \
    && rm -rf /tmp/uv.tar.gz /tmp/uv-x86_64-unknown-linux-gnu \
    && test "$(uv --version)" = "uv ${UV_VERSION}" \
    && lock_sha_before="$(sha256sum uv.lock | cut -d ' ' -f1)" \
    && uv lock --check \
    && uv sync --python /usr/local/bin/python --locked --no-dev --no-install-project \
    && test "$lock_sha_before" = "$(sha256sum uv.lock | cut -d ' ' -f1)"

COPY --from=code /app/ ./
RUN chmod +x scripts/start_worker.sh scripts/start_api_with_worker.sh

RUN lock_sha_before="$(sha256sum uv.lock | cut -d ' ' -f1)" \
    && uv sync --python /usr/local/bin/python --locked --no-dev \
    && test "$lock_sha_before" = "$(sha256sum uv.lock | cut -d ' ' -f1)" \
    && python -c "import redis; import kombu.transport.redis; import backend.app.platform.license" \
    && HOME=/tmp/pdf python -c "from weasyprint import HTML; assert HTML(string='<p>report</p>').write_pdf().startswith(b'%PDF')" && rm -rf /tmp/pdf \
    && test "$(bcftools --version | head -n1)" = "bcftools ${BCFTOOLS_VERSION}" \
    && test "$(bcftools --version | sed -n '2s/.*htslib //p')" = "${HTSLIB_VERSION}" \
    && test "$(samtools --version | head -n1)" = "samtools ${SAMTOOLS_VERSION}" \
    && vep --help | grep -Eq "ensembl-vep +: ${VEP_VERSION%%.*}\." \
    && "$(python -c "from backend.app.domain.data_sources import vep_program; print(vep_program())")" --help | grep -Eq "ensembl-vep +: ${VEP_VERSION%%.*}\." \
    && java -version 2>&1 | grep -Eq 'version "21' \
    && rm -f /usr/local/bin/uv

RUN chmod +x scripts/start_api_with_worker.sh

USER 10001:10001

CMD ["./scripts/start_api_with_worker.sh"]
