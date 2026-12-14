FROM node:20-alpine AS build
WORKDIR /dashboard
COPY package*.json ./
RUN npm ci
COPY . .
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_WS_URL
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:20-alpine
WORKDIR /dashboard
ENV HOSTNAME=0.0.0.0 NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=build /dashboard/.next/standalone ./
COPY --from=build /dashboard/.next/static ./.next/static
USER node
CMD ["node", "server.js"]
