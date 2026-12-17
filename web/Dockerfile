FROM node:22-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:22-alpine
WORKDIR /web
ENV NODE_ENV=production PORT=3000 HOST=0.0.0.0
COPY --from=build /web/.output ./.output
USER node
EXPOSE 3000
CMD ["node", ".output/server/index.mjs"]
