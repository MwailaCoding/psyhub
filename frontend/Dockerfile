# syntax=docker/dockerfile:1

FROM node:22-alpine AS base
WORKDIR /app

# Stage 1: Install dependencies cleanly
FROM base AS deps
COPY package.json package-lock.json ./
RUN npm ci

# Stage 2: Build standalone Next.js public showcase
FROM base AS builder
ARG NEXT_PUBLIC_PUBLIC_PREVIEW_MODE=true
ARG NEXT_PUBLIC_APP_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV NEXT_OUTPUT_STANDALONE=true
ENV NEXT_PUBLIC_PUBLIC_PREVIEW_MODE=${NEXT_PUBLIC_PUBLIC_PREVIEW_MODE}
ENV NEXT_PUBLIC_APP_ENV=${NEXT_PUBLIC_APP_ENV}

COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# Stage 3: Minimal production runtime for PrimeCloud
FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV HOSTNAME=0.0.0.0
ENV PORT=3000

RUN addgroup --system --gid 1001 nodejs \
  && adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000

CMD ["node", "server.js"]
