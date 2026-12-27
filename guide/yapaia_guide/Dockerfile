ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-debian:bookworm

# Leere Vorgabe für die Integration -- der Bau ersetzt sie per
# `--build-context yapaia-integration=integration/custom_components`.
FROM scratch AS yapaia-integration

FROM ${BUILD_FROM}

# OpenCV (Bild, Erkennung), Pillow (Schrift), aiohttp (Web/Protokoll).
# Alles aus Debian: keine pip-Räder, läuft auf amd64 und aarch64 gleich.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 python3-aiohttp python3-numpy python3-opencv python3-pil \
        fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY rootfs /
COPY --from=yapaia-integration / /opt/yapaia/integration/

ARG BUILD_VERSION=dev
ENV YAPAIA_VERSION=${BUILD_VERSION} \
    YAPAIA_APP=/opt/yapaia \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/yapaia

RUN chmod a+x /etc/s6-overlay/s6-rc.d/yapaia/run /etc/s6-overlay/s6-rc.d/yapaia/finish

LABEL \
    io.hass.name="Yapaia Guide" \
    io.hass.description="Turn hints in the live camera picture (AR navigation)" \
    io.hass.type="addon" \
    io.hass.version="${BUILD_VERSION}" \
    org.opencontainers.image.title="Yapaia Guide" \
    org.opencontainers.image.source="https://github.com/Yapaia/yapaia" \
    org.opencontainers.image.licenses="GPL-3.0-or-later"
