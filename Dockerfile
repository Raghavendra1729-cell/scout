# 1. Build the React pages.
FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. The Python app, which also serves those pages.
FROM python:3.12-slim
WORKDIR /srv/app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist ./static
ENV STATIC_DIR=/srv/app/static
# CV files. The volume takes this folder's owner when it is first made.
RUN mkdir /srv/files && chown nobody /srv/files
ENV FILES_DIR=/srv/files
USER nobody
# One process only: the background worker depends on it.
# No access log: candidate links carry private tokens, and other tools on this server read container logs.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
