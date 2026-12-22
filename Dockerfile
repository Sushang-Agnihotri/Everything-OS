FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ backend/
COPY plugins/ plugins/
COPY --from=ui /ui/dist frontend/dist
RUN useradd -m eos && mkdir /data && chown eos /data
USER eos
ENV EOS_DATA=/data EOS_HOST=0.0.0.0 EOS_NO_BROWSER=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
EXPOSE 8777
CMD ["python", "-m", "eos"]
