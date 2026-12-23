FROM docker.io/library/node:24-bookworm-slim AS build
WORKDIR /src
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app ./app
COPY public ./public
COPY *.config.mjs ./
RUN npm run build

FROM docker.io/library/python:3.14-slim
WORKDIR /app
COPY --from=build /src/out ./out
COPY imports.py server.py training.py ./
ENTRYPOINT ["python3","-B","server.py"]
