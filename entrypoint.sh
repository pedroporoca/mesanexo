#!/bin/sh
set -e

echo "==> Aguardando conexão com o PostgreSQL em $DB_HOST:$DB_PORT..."

python << 'EOF'
import os
import sys
import time
import socket

host = os.environ.get("DB_HOST", "db")
port = int(os.environ.get("DB_PORT", "5432"))

max_retries = 30
for i in range(max_retries):
    try:
        with socket.create_connection((host, port), timeout=2):
            print(f"==> PostgreSQL disponível em {host}:{port}!")
            sys.exit(0)
    except (socket.error, OSError):
        print(f"Tentativa {i+1}/{max_retries}: aguardando banco de dados responder...")
        time.sleep(1)

print("ERRO: Não foi possível conectar ao banco de dados no tempo limite.")
sys.exit(1)
EOF

echo "==> Coletando arquivos estáticos..."
python manage.py collectstatic --noinput

echo "==> Aplicando migrações do banco de dados..."
python manage.py migrate --noinput

echo "==> Sincronizando perfis e permissões..."
python manage.py configurar_perfis

echo "==> Iniciando aplicação..."
exec "$@"
