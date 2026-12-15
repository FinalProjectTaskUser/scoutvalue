# ---- build stage ----
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# set to 1 to build a self-contained demo that does not need the backend
ARG VITE_USE_MOCKS=0
ENV VITE_USE_MOCKS=${VITE_USE_MOCKS}
RUN npm run build

# ---- runtime stage ----
FROM nginx:1.27-alpine
# BACKEND_URL is substituted into the nginx template at container start
ENV BACKEND_URL=http://backend:8000
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
