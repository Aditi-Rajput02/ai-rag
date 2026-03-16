# ============================================================
# RAG Frontend — Docker Image (React)
# Multi-stage build: build → serve with nginx reverse proxy
#
# nginx proxies /api/* → http://backend:5000/*
# so the frontend never needs to know the backend host.
# ============================================================

# ── Stage 1: Build the React app ─────────────────────────────
FROM node:18-alpine AS builder

WORKDIR /app

# Copy package files first (layer caching)
COPY package.json package-lock.json* ./
RUN npm install --silent

# Copy source and build
COPY . .
RUN npm run build

# ── Stage 2: Serve with nginx ─────────────────────────────────
FROM nginx:alpine

# Copy built React app to nginx html directory
COPY --from=builder /app/build /usr/share/nginx/html

# nginx config:
#   - Serves React SPA on port 3000
#   - Proxies /api/* to the backend container (http://backend:5000)
#     so the browser calls /api/upload, /api/query, etc.
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 3000

CMD ["nginx", "-g", "daemon off;"]
