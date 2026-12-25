FROM node:22-alpine AS deps
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./frontend/
WORKDIR /app/frontend
RUN npm ci

FROM node:22-alpine AS builder
WORKDIR /app
COPY --from=deps /app/frontend/node_modules ./frontend/node_modules
COPY frontend ./frontend
COPY scripts ./scripts
WORKDIR /app/frontend
ARG NEXT_PUBLIC_SIRALOOM_API_BASE
ARG NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE=lab
ARG NEXT_PUBLIC_FIREBASE_API_KEY
ARG NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ARG NEXT_PUBLIC_FIREBASE_PROJECT_ID
ARG NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ARG NEXT_PUBLIC_FIREBASE_APP_ID
ENV NEXT_PUBLIC_SIRALOOM_API_BASE=$NEXT_PUBLIC_SIRALOOM_API_BASE
ENV NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE=$NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE
ENV NEXT_PUBLIC_FIREBASE_API_KEY=$NEXT_PUBLIC_FIREBASE_API_KEY
ENV NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ENV NEXT_PUBLIC_FIREBASE_PROJECT_ID=$NEXT_PUBLIC_FIREBASE_PROJECT_ID
ENV NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET=$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ENV NEXT_PUBLIC_FIREBASE_APP_ID=$NEXT_PUBLIC_FIREBASE_APP_ID
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
ENV HOSTNAME=0.0.0.0
ENV PORT=3000
# npm is only needed to build; what is not there cannot be attacked and needs no update.
RUN apk upgrade --no-cache && rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /opt/yarn*
RUN addgroup -S -g 10001 siraloom && adduser -S -u 10001 -G siraloom siraloom
COPY --from=builder --chown=10001:10001 /app/frontend/.next/standalone ./
COPY --from=builder --chown=10001:10001 /app/frontend/.next/static ./.next/static
COPY --from=builder --chown=10001:10001 /app/frontend/public ./public
USER 10001:10001
EXPOSE 3000
CMD ["node", "server.js"]
