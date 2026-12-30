# LikenessGuard web UI — static build served by nginx.
# Build:  docker build -t likenessguard-web .
# Run:    docker run -p 8080:8080 likenessguard-web

# ---- deps: cached separately so `npm ci` only reruns when lockfile changes ---
FROM node:20-alpine AS deps
# This is a multi-stage build — three separate mini-images chained together, each starting fresh with FROM. This is the single most important Docker pattern for frontend apps, so let's slow down on it
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# ---- build: compile TypeScript + Vite production bundle -------------------
FROM node:20-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build
# """Stage deps: installs npm packages only. Separated from the next stage for the same caching reason as the backend — if you only change a .tsx file (not package.json), Docker reuses this stage's cache and skips re-downloading every package.
# Stage build: takes the node_modules from stage deps (COPY --from=deps), copies in your actual source code, and runs npm run build (which is tsc -b && vite build per your package.json) — this produces a dist/ folder of plain static files.
# Stage serve: starts completely fresh from an nginx image — Node is never even in this image. It only takes the output folder from the build stage (COPY --from=build /app/dist ...). This is the stage that actually becomes your final likenessguard-web image; the deps and build stages are discarded after the build finishes, leaving no trace of Node/npm behind."""

# ---- serve: nginx only, no Node/npm in the final image ---------------------
# nginx-unprivileged: same nginx image, pre-configured to run the whole
# process (not just workers) as non-root on port 8080 — no manual chown/sed.
FROM nginxinc/nginx-unprivileged:1.27-alpine AS serve
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY proxy_params.conf /etc/nginx/proxy_params.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD wget -qO- http://127.0.0.1:8080/ || exit 1
CMD ["nginx", "-g", "daemon off;"]
