# Throw-away environment for HealGuard's released offline analysis. Nothing of ours is inside.
# BUILD (network allowed):  docker build -t hg-offline experiments/healguard
# RUN   (no network):       see README.md (docker run --network none, read-only, no mounts of the home folder)
FROM python:3.12.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 UV_LINK_MODE=copy
RUN apt-get update && apt-get install -y --no-install-recommends \
      git unzip ca-certificates curl && rm -rf /var/lib/apt/lists/*

# CodeQL CLI 2.26.1, checked against the checksum GitHub publishes next to the release.
ARG CODEQL_SHA256=15480dda6e20336a9c7ddcb6171e0e9155f1fe73a1d31baeac153821cb89aeab
RUN curl -fsSL -o /tmp/codeql.zip \
      https://github.com/github/codeql-cli-binaries/releases/download/v2.26.1/codeql-linux64.zip \
 && echo "${CODEQL_SHA256}  /tmp/codeql.zip" | sha256sum -c - \
 && mkdir -p /opt/hg/.tools && unzip -q /tmp/codeql.zip -d /opt/hg/.tools && rm /tmp/codeql.zip

# HealGuard at the commit we read, plus the three rule sources at the commits its README pins.
ARG HG_COMMIT=e68d238
RUN git clone https://github.com/IntelligentDDS/HealGuard.git /opt/hg/src \
 && git -C /opt/hg/src checkout ${HG_COMMIT} \
 && mv /opt/hg/.tools /opt/hg/src/.tools \
 && git clone https://github.com/github/codeql.git /opt/hg/src/refs/codeql \
 && git -C /opt/hg/src/refs/codeql checkout 14450f5bf38ea9a3ce2e0e45dcf51c0bbdd01af5 \
 && git clone https://github.com/semgrep/semgrep-rules.git /opt/hg/src/refs/semgrep-rules \
 && git -C /opt/hg/src/refs/semgrep-rules checkout e5b5a42ec061854378c11e0d01f19250b52bc2e9 \
 && git clone https://github.com/facebook/pyre-check.git /opt/hg/src/refs/pyre-check \
 && git -C /opt/hg/src/refs/pyre-check checkout d5614e0a75f539443225fce3c3c55a77cfbfb72c

# Only what the offline analysis imports. Versions follow HealGuard's pyproject where it pins them.
RUN pip install loguru==0.7.3 pyyaml jinja2 tree-sitter tree-sitter-language-pack==1.14.3 \
      semgrep bandit rapidfuzz "datasets==2.21.0" pandas==3.0.0 matplotlib==3.10.8 scipy \
      "litellm>=1.84.1,!=1.82.7,!=1.82.8" python-dotenv==1.2.1

# the Bandit plugin is installed with --no-build-isolation, so setuptools must already be here
RUN pip install "setuptools>=82.0.1" wheel

ENV PATH="/opt/hg/src/.tools/codeql:${PATH}" PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/hg/src
RUN useradd -m hg && mkdir -p /work && chown -R hg /work /opt/hg/src
COPY fetch_parser.py /tmp/fetch_parser.py
# tree-sitter would fetch its Python parser at run time; fetch it now (checked against the release checksum)
RUN pip install zstandard && python /tmp/fetch_parser.py /home/hg && chown -R hg /home/hg
USER hg

# Build-time smoke test (still with network): every module the offline pipeline imports must load.
# A missing package shows up here, not in the middle of the pilot.
RUN cd scripts && python -c "import util, agenticheal, heal_repository_scope, instrument_guard, run_instrument_all, run_find_points_sinks, run_find_points_keypoints, run_guard_analysis_tracepoint, run_build_sink_rules" \
 && /opt/hg/src/.tools/codeql/codeql version