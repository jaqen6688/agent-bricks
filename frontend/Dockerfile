# 砖 7：frontend 容器化（Next.js + CopilotKit）
# 构建上下文是 ./frontend（docker-compose 里 build: ./frontend）
FROM node:20-alpine

WORKDIR /app

# 先拷依赖清单装包（package.json 不变时命中缓存）
COPY package*.json ./
RUN npm install

# 再拷源码并构建
COPY . .
RUN npm run build

EXPOSE 3000
CMD ["npm", "run", "start"]
