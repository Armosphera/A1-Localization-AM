# Odoo 19.0 production image with the 9 l10n_am_* modules pre-installed.
#
# Build:
#   docker build -t odoo-arm:dev -f Dockerfile .
#   docker compose -f compose.prod.yaml up -d
#
# What this image does:
# - Starts from the official Odoo 19.0 image.
# - Installs the 9 project modules into /mnt/extra-addons so they
#   are available on every container start (no manual -i step).
# - Drops the dev-only --dev=reload flag (use compose.prod.yaml
#   for the production command).
# - Provides /var/log/odoo for runtime logs.
#
# The image is local to Docker Desktop's daemon. To share, tag
# and push to a registry (e.g. docker hub, ghcr.io, or a local
# registry running on Docker Desktop).

FROM odoo:19.0

# Install the 9 project modules into the Odoo image's
# /mnt/extra-addons. The Odoo entrypoint scans that path for
# addon directories. The conf file is mounted at runtime (not
# baked into the image) so production secrets stay out of image
# layers.
COPY custom-addons /mnt/extra-addons
COPY docs /workspace/odoo-armenia-docs
COPY upstream/odoo /workspace/odoo-community

# Create a directory for runtime logs.
RUN mkdir -p /var/log/odoo && chown odoo:odoo /var/log/odoo

# Drop dev-only environment. Production runs in compose.prod.yaml
# with the right command override; the dev container is compose.yaml.
EXPOSE 8069

USER odoo
WORKDIR /mnt/extra-addons

