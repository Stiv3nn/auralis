# STAGE 1: Build dell'applicazione React
FROM node:20-alpine AS build

WORKDIR /app

COPY package*.json ./
RUN npm install

COPY . .
RUN npm run build

# STAGE 2: Servire i file statici con Nginx (senza root)
FROM nginxinc/nginx-unprivileged:alpine

# Copia la configurazione personalizzata di Nginx
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copia i file compilati dallo Stage 1 dentro la cartella pubblica di Nginx
COPY --from=build /app/dist /usr/share/nginx/html

# Copia i file compilati dallo Stage 1 dentro la cartella pubblica di Nginx
COPY --from=build /app/dist /usr/share/nginx/html

# Esplicita l'utente non root (già previsto da nginx-unprivileged)
USER nginx

# Nginx ascolta sulla 8080 (le porte sotto 1024 richiedono root)
EXPOSE 8080

# Nginx ascolta sulla 8080 (le porte sotto 1024 richiedono root)
EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]