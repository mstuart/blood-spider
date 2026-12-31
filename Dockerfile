FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS base
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

FROM base AS build
RUN apt-get update && apt-get install -y --no-install-recommends clang git libc6-dev libcurl4-openssl-dev \
    && rm -rf /var/lib/apt/lists/*
ARG TARGETARCH
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    set -eu; \
    case "$TARGETARCH" in \
      amd64) arch=x86_64; digest=cf8ed8424b7a6bf28425c3464ba9f4d4c005bd0a3c424a14df612ece0e28878a ;; \
      arm64) arch=arm64; digest=ad4bcbe4fe12e65ca046b0d20f3ee0da6071c7149c9a466cf1626da9133971a8 ;; \
      *) echo "Unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    curl --fail --location --retry 3 --output /tmp/blood.tar.gz \
        "https://github.com/anomalyco/blood/releases/download/v0.0.27/blood-0.0.27-linux-${arch}.tar.gz"; \
    printf '%s  /tmp/blood.tar.gz\n' "$digest" | sha256sum --check; \
    mkdir /opt/blood; tar xzf /tmp/blood.tar.gz -C /opt/blood
ENV PATH="/opt/blood:${PATH}" BLOOD_TOOLCHAIN=local BLOOD_CC=clang BLOOD_CPU=generic
WORKDIR /build
COPY pool/main.c ./pool/main.c
RUN clang -std=c11 -O2 -Wall -Wextra -Werror pool/main.c -lcurl -o /usr/local/bin/spider-pool
COPY package.blood package.lock ./
COPY src/*.blood ./src/
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    blood pkg fetch && blood build --release --frozen -o /usr/local/bin/spider

FROM base AS runtime
LABEL org.opencontainers.image.source="https://github.com/mstuart/blood-spider" \
      org.opencontainers.image.title="Blood Spider" \
      org.opencontainers.image.licenses="MIT"
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-lxml \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 10001 -g 10001 /work
COPY --from=build --chmod=755 /usr/local/bin/spider /usr/local/bin/spider
COPY --from=build --chmod=755 /usr/local/bin/spider-pool /usr/local/bin/spider-pool
COPY --chmod=644 pipeline/*.py /opt/spider/pipeline/
COPY --chmod=644 LICENSE THIRD-PARTY-NOTICES.md /usr/share/doc/blood-spider/
COPY --chmod=644 notices/* /usr/share/doc/blood-spider/notices/
COPY --chmod=644 examples/original.html examples/product.json examples/regression.json /usr/share/doc/blood-spider/examples/
RUN chmod 755 /opt/spider /opt/spider/pipeline /usr/share/doc/blood-spider /usr/share/doc/blood-spider/*/
ENV PYTHONPATH=/opt/spider PYTHONDONTWRITEBYTECODE=1 PYTHONSAFEPATH=1 HOME=/work
USER 10001:10001
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/spider"]
CMD ["--help"]
