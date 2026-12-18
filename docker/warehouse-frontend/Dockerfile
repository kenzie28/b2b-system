# Build context is the repo root:
#   docker build -f docker/warehouse-frontend/Dockerfile -t docker-b2b-system-warehouse-frontend .
#
# The warehouse app for phones (Preact). Same-origin /api like the admin app; nginx injects
# X-Api-Key when it proxies to the backend.

FROM node:22-alpine AS build

WORKDIR /app

COPY warehouse-frontend/package.json warehouse-frontend/package-lock.json ./
RUN npm ci

COPY warehouse-frontend/ ./

RUN npm run build \
 && grep -R -q '/api/warehouse' dist/assets \
 || (echo "ERROR: built warehouse app does not reference /api/warehouse." >&2; exit 1)

FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY docker/warehouse-frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
RUN rm -f /etc/nginx/conf.d/default.conf

EXPOSE 80
