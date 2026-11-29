# Nginx 入口容器镜像(配置见同目录 nginx.conf)。
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
