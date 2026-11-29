# syntax=docker/dockerfile:1
# Imagem do STUDIA para o servidor Linux. Como subir, atualizar e voltar versão: _app/servidor/README.md.
#
# O código roda do fonte, no mesmo layout do repositório (/app/_app/backend/estudos). __main__.py acha _app/ por
# Path(__file__).parents[2] (config.toml e frontend/dist) e o assistente lê os papéis por __file__: instalar o pacote
# no site-packages quebraria os dois. Por isso o uv instala só as dependências (--no-install-project) e o PYTHONPATH
# aponta o fonte.

ARG NODE_IMAGE=node:24.15.0-slim
ARG PYTHON_IMAGE=python:3.13.13-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.10

FROM ${UV_IMAGE} AS uv

FROM ${NODE_IMAGE} AS frontend
# Mesmo layout do repositório: a tela de Ajuda importa '../../../../docs/guia.md?raw' a partir de
# _app/frontend/src/componentes/, então o guia tem de estar em /build/docs/ e o frontend em /build/_app/frontend/.
WORKDIR /build/_app/frontend
COPY _app/frontend/package.json _app/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY docs/guia.md /build/docs/guia.md
COPY _app/frontend/ ./
RUN npm run build

FROM ${PYTHON_IMAGE}
ENV TZ=America/Recife \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONSAFEPATH=1 \
    PYTHONPATH=/app/_app/backend \
    PATH=/app/.venv/bin:$PATH \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1

# tzdata: sem ele o TZ=America/Recife é ignorado e o "Hoje" vira o dia às 21h (UTC).
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && ln -sf /usr/share/zoneinfo/America/Recife /etc/localtime \
    && echo America/Recife > /etc/timezone \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 studia \
    && useradd --uid 1000 --gid 1000 --no-create-home --shell /usr/sbin/nologin studia

WORKDIR /app/_app/backend
COPY _app/backend/pyproject.toml _app/backend/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv sync --locked --no-dev --no-install-project

COPY _app/backend/estudos ./estudos
COPY _app/config.toml /app/_app/config.toml
COPY --from=frontend /build/_app/frontend/dist /app/_app/frontend/dist

# uid 1000: o mesmo dono de /srv/studia no host (o primeiro usuário do Ubuntu)
USER 1000:1000
WORKDIR /data
EXPOSE 8790
# Host, porta, modo remoto e pastas vêm das variáveis STUDIA_* do docker-compose.yml
CMD ["python", "-m", "estudos", "--sem-navegador"]
