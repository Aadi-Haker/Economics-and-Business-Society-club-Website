FROM node:24-alpine AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
COPY index.html /index.html
COPY js/app.js /js/app.js
COPY assets/ /app/public/assets/
RUN npm run build

FROM nginx:1.30.9-alpine
COPY infrastructure/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/
COPY --from=build /css/tailwind.generated.css /usr/share/nginx/html/css/tailwind.generated.css
COPY admin/ /usr/share/nginx/html/admin/
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
