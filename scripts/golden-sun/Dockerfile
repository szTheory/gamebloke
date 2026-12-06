# Phase 44 golden-sun trace runner image (Linux build of gamebloke-run).
#
# Build context: a clean-tree, full-history `git clone --no-hardlinks` snapshot made by
# tests/gates/phase44_trace.py build. Only committed files can enter the context, so no
# ignored local content and no game byte is ever copied. Both stages use the same
# digest-pinned base as scripts/linux-lane.sh.

FROM ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c AS build
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        ca-certificates cmake curl gcc git libc6-dev make ninja-build python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
COPY . /work
RUN set -eu; \
    git config --global --add safe.directory /work; \
    cmake --preset ci; \
    cmake --build --preset ci --target gamebloke-run --parallel 2; \
    mkdir -p /out; \
    cp build/ci/gamebloke-run /out/gamebloke-run; \
    python3 -B tests/gates/phase44_trace.py write-control-roms --out /out; \
    chmod 0555 /out/gamebloke-run; \
    chmod 0444 /out/arm-swi.gba /out/thumb-swi.gba; \
    cmake_version=$(cmake --version | sed -n '1s/^cmake version //p'); \
    gcc_version=$(gcc --version | sed -n '1s/.* //p'); \
    printf 'cmake=%s;gcc=%s;arch=%s\n' "$cmake_version" "$gcc_version" "$(uname -m)" \
        > /out/toolchain.txt; \
    sha256sum /out/gamebloke-run | cut -d ' ' -f 1 > /out/binary.sha256; \
    chmod 0444 /out/toolchain.txt /out/binary.sha256

FROM ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c
LABEL gamebloke.project=gamebloke
LABEL gamebloke.task=golden-sun-trace
COPY --from=build /out/gamebloke-run /usr/local/bin/gamebloke-run
COPY --from=build /out/arm-swi.gba /out/thumb-swi.gba /out/toolchain.txt /out/binary.sha256 /usr/local/share/gbl44/
COPY scripts/golden-sun/controls.sh /usr/local/lib/gbl44/controls.sh
RUN mkdir -p /rom /scratch \
    && touch /rom/in.gba \
    && chmod 0555 /usr/local/lib/gbl44/controls.sh
