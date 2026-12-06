FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

# Host 0.0.0.0 is required *inside the container* so Docker can publish the port.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
