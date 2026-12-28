# The sanctions check only: no language model, no GPU. About 400 MB.
FROM python:3.12-slim
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY deploy/screening/requirements.txt .
RUN pip install -r requirements.txt
COPY src/provenant ./src/provenant
RUN useradd --uid 10001 --create-home app && mkdir -p data artifacts && chown -R app data artifacts
USER app
EXPOSE 8350
# Inside the container it must listen on all interfaces; compose publishes it to this machine only.
CMD ["python", "-m", "provenant.sanctions", "serve", "--listen", "0.0.0.0"]
