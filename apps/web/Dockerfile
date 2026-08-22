# Dev-mode container: serves via the Vite dev server with HMR, matching
# `docker compose up` as the "just try it" path. A production nginx-based
# build is a straightforward addition (see docs/architecture/) once there's
# an actual deployment target to build it for.
FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
