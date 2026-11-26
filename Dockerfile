# Imagem do backend SAGS (Django + Gunicorn), usada tanto pela API (React)
# quanto pela versão HTMX — as duas vivem no mesmo projeto Django.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependências primeiro: enquanto o requirements.txt não mudar, o Docker
# reaproveita esta camada e o rebuild fica rápido.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Junta os estáticos (admin + versão HTMX) em /app/staticfiles, de onde o
# WhiteNoise serve em produção.
RUN python manage.py collectstatic --noinput

# O processo não precisa ser root dentro do container.
RUN useradd --system --no-create-home app && chown -R app /app
USER app

EXPOSE 8000

# Aplica as migrations pendentes e sobe o Gunicorn.
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn core.wsgi:application --bind 0.0.0.0:8000 --workers 3 --access-logfile -"]
