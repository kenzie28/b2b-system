# Build context is the repo root:
#   docker build -f docker/admin-frontend/Dockerfile -t docker-b2b-system-admin-frontend .

FROM node:22-alpine AS build

WORKDIR /app

COPY admin-frontend/package.json admin-frontend/package-lock.json ./
RUN npm ci

COPY admin-frontend/ ./

# Same-origin /api. nginx injects X-Api-Key when it proxies to the backend.
ENV VITE_API_URL=/api

RUN npm run build \
 && grep -R -q '/api' dist/assets \
 || (echo "ERROR: built SPA does not reference /api." >&2; exit 1)

FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY docker/admin-frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
RUN rm -f /etc/nginx/conf.d/default.conf

EXPOSE 80
