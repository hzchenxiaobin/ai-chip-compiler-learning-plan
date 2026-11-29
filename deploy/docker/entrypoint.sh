#!/bin/sh
# 容器入口:等待 MySQL → migrate → collectstatic → 按需导入内容 → 确保管理员 → Gunicorn。
set -e

DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_NAME="${DB_NAME:-learning}"
DB_USER="${DB_USER:-learning}"
DB_PASSWORD="${DB_PASSWORD:-learning}"

echo "==> 等待 MySQL ${DB_HOST}:${DB_PORT} 可用 ..."
until python - "$DB_HOST" "$DB_PORT" "$DB_NAME" "$DB_USER" "$DB_PASSWORD" 2>/dev/null <<'PY'
import sys
import MySQLdb
MySQLdb.connect(
    host=sys.argv[1], port=int(sys.argv[2]), db=sys.argv[3],
    user=sys.argv[4], passwd=sys.argv[5],
)
PY
do
    sleep 2
done
echo "==> MySQL 就绪"

echo "==> 数据库迁移(migrate)"
python manage.py migrate --noinput

echo "==> 收集静态文件(collectstatic)"
python manage.py collectstatic --noinput

echo "==> 检查内容版本是否需要导入"
# 注意:不用 manage.py shell -c——它的自动导入横幅会污染 stdout,导致判断失效。
NEED_IMPORT=$(python -c "
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.prod')
django.setup()
import subprocess
from apps.content.models import ContentRelease, ReleaseStatus
head = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
rel = ContentRelease.objects.filter(commit=head, config_version=1).first()
skip = rel is not None and rel.status in (ReleaseStatus.ACTIVE, ReleaseStatus.READY)
print('no' if skip else 'yes')
")
if [ "$NEED_IMPORT" = "yes" ]; then
    echo "==> 导入 168 天教程并激活(import_tutorial HEAD)"
    python manage.py import_tutorial --commit HEAD
else
    echo "==> 当前提交的内容版本已存在,跳过导入"
fi

echo "==> 确保管理员账号 admin"
python -c "
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.prod')
django.setup()
from django.contrib.auth import get_user_model
User = get_user_model()
if User.objects.filter(username='admin').exists():
    print('管理员 admin 已存在')
else:
    User.objects.create_superuser('admin', 'admin@example.com',
                                  os.environ.get('DJANGO_SUPERUSER_PASSWORD', '123456'))
    print('已创建管理员 admin')
"

echo "==> 启动 Gunicorn(0.0.0.0:8000)"
exec gunicorn config.wsgi -c deploy/gunicorn.conf.py -b 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}"
