# Build: docker build -t insurance/notification-service services/notification-service
FROM node:22-alpine
ENV NODE_ENV=production
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force
COPY src ./src
USER 10001
EXPOSE 8006
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD wget -qO- http://localhost:8006/health || exit 1
CMD ["node", "src/server.js"]
