# 1. Build
FROM node:22-slim AS build
WORKDIR /build
ENV NEXT_TELEMETRY_DISABLED=1 BUILD_FOR_DOCKER=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . ./
RUN npm run build

# 2. Run: only the files that Next.js needs
FROM node:22-slim
WORKDIR /clem
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /build/.next/standalone ./
COPY --from=build /build/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
