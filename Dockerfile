FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
RUN useradd --create-home bot && mkdir -p data/calls && chown -R bot data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER bot
