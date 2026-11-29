# 本地 Docker 化部署(对应 deploy/README.md 架构的容器封装)。
# 用法:docker compose up -d --build(编排见仓库根目录 docker-compose.yml)。
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 国内网络加速:Debian 与 PyPI 均走镜像源(可在构建时按需改回官方源)。
RUN sed -i -e 's|deb.debian.org|mirrors.ustc.edu.cn|g' \
           -e 's|security.debian.org|mirrors.ustc.edu.cn|g' \
        /etc/apt/sources.list.d/debian.sources

# mysqlclient 在 linux/arm64 无预编译 wheel,需要源码编译;git 供 import_tutorial
# 执行 git archive(从提交快照构建内容版本)。
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential pkg-config default-libmysqlclient-dev git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
        -r requirements.txt

# 源码 + .git(import_tutorial 通过 git archive 从提交快照构建内容)。
COPY . .

RUN mkdir -p var/static var/public-assets var/private-assets var/media \
    && chmod +x deploy/docker/entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["./deploy/docker/entrypoint.sh"]
