# Build context is src/frontend/ itself.
#
# The page calls /api on its own origin and nginx passes that on to a container
# named "backend" (see nginx.conf), so the same image works at any address.
# VITE_API_BASE_URL is only for an API with its own https:// address. It is
# embedded at BUILD time, and the build fails if it is remote plain HTTP.
#
# Build and run it together with the API: docker compose up --build

FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
