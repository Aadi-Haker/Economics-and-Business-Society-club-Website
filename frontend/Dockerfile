FROM node:24-alpine AS admin-assets
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build:admin

WORKDIR /app
COPY index.html ./index.html
COPY css/ ./css/
COPY js/ ./js/
COPY assets/ ./assets/
COPY scripts/build-static-site.mjs ./scripts/build-static-site.mjs
RUN node scripts/build-static-site.mjs

FROM nginx:1.30.9-alpine
COPY infrastructure/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=admin-assets /app/frontend/dist/site/ /usr/share/nginx/html/
COPY admin/ /usr/share/nginx/html/admin/
COPY --from=admin-assets /frontend/dist/admin/ /usr/share/nginx/html/admin/
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
