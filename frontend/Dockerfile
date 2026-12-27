# TerraTwin frontend — Next.js
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Địa chỉ backend mà TRÌNH DUYỆT gọi — Next nhúng lúc dựng (lib/api.ts). Gói tại chỗ: --build-arg NEXT_PUBLIC_API=https://...
ARG NEXT_PUBLIC_API=http://localhost:8000
ENV NEXT_PUBLIC_API=$NEXT_PUBLIC_API
RUN npm run build

FROM node:20-alpine AS run
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/package.json /app/package-lock.json ./
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/.next ./.next
COPY --from=build /app/public ./public
COPY --from=build /app/next.config.mjs ./next.config.mjs

# Chạy bằng người dùng `node` (uid 1000, khớp deploy/helm); Next ghi bộ nhớ đệm vào .next/cache nên chuyển quyền thư mục.
RUN chown -R node:node /app
USER node
EXPOSE 1825
CMD ["npm", "run", "start", "--", "-p", "1825"]
