FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8080 OPTIMEZCLAS_DATA=/data
WORKDIR /opt/optimezclas
RUN groupadd --gid 10001 optimezclas && useradd --uid 10001 --gid optimezclas --no-create-home optimezclas && mkdir /data && chown optimezclas:optimezclas /data
COPY --chown=optimezclas:optimezclas app ./app
USER optimezclas
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=2)" || exit 1
CMD ["python", "-m", "app.server"]
