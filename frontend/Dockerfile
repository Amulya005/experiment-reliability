FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM alpine:3.25
RUN apk --no-cache upgrade && apk --no-cache add 'nginx>=1.30.9-r0' gettext-envsubst
ENV API_UPSTREAM=api:8000
COPY frontend/default.conf.template /etc/nginx/site.template
COPY --from=build /app/dist /usr/share/nginx/html
USER 101:101
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=5s --start-period=20s --start-interval=2s --retries=3 CMD wget -q -T 3 -O /dev/null http://127.0.0.1:8080/api/health || exit 1
CMD ["sh", "-ec", "envsubst '$API_UPSTREAM' < /etc/nginx/site.template > /tmp/nginx.conf && exec nginx -e stderr -c /tmp/nginx.conf -g 'daemon off;'"]
