FROM node:24.24.0-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS base
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app

FROM base AS build
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit && npm cache clean --force
COPY . .
# Reject stale external API build arguments rather than sending drafts off-origin.
ARG NEXT_PUBLIC_API_URL=""
RUN npm run build && chmod -R a+rX .next/standalone .next/static public \
    && cp -a .next/static .next/standalone/.next/ \
    && cp -a public .next/standalone/

FROM base AS runtime
# The standalone server only needs Node. Keep install tools out of the running image.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
    /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
    /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn-v*
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /app/.next/standalone ./
USER node
EXPOSE 3000
CMD ["node", "server.js"]
