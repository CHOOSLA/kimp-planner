FROM nginx:1.27-alpine

COPY index.html style.css config.js charts.js app.js /usr/share/nginx/html/

EXPOSE 80
