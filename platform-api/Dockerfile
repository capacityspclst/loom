# Posterra Platform API with the Posterra Admin Console built in.
# Build from the repository root:
#   docker build -f platform-api/Dockerfile -t ghcr.io/capacityspclst/posterra/platform-api:0.6.0 .

FROM docker.io/library/node:22.21.1-alpine AS console
WORKDIR /src
COPY portal/package.json portal/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY portal/ ./
RUN npm run build

FROM docker.io/library/python:3.13.9-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY platform-api/pyproject.toml ./
COPY platform-api/loom_platform ./loom_platform
RUN pip install --no-compile . && rm -rf /root/.cache
COPY --from=console /src/dist /app/console
# Release notes for the console's Releases page (GET /api/releases)
COPY CHANGELOG.md /app/CHANGELOG.md
RUN useradd --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin loom
USER 10001
EXPOSE 8080
ENTRYPOINT ["loom-platform"]
CMD ["serve"]
