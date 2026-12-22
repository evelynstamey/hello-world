FROM node:25-slim AS build
WORKDIR /page
COPY page/package.json page/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY page ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY --from=build /page/dist /usr/share/nginx/html
