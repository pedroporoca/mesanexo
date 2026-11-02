#!/usr/bin/env bash
# Interrompe a execução imediatamente em caso de erro
set -o errexit

# Instala as dependências do projeto
pip install -r requirements.txt

# Coleta os arquivos estáticos para o WhiteNoise
python manage.py collectstatic --no-input

# Executa migrações pendentes no banco PostgreSQL
python manage.py migrate

# Garante que os perfis (Administrador, Atendimento, Caixa) estejam configurados
python manage.py configurar_perfis
