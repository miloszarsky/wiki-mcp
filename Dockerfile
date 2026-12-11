FROM python:3.12-slim

# Pick up Debian security fixes at build time (CI always builds with --pull --no-cache).
RUN apt-get update \
 && apt-get upgrade -y \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip setuptools wheel \
 && pip install --no-cache-dir . \
 # build tooling is not needed at runtime (and pip vendors an old setuptools)
 && python -m pip uninstall -y setuptools wheel pip \
 && rm -rf /usr/local/lib/python3.12/ensurepip /app/src/*.egg-info \
 && useradd --system --uid 10001 --no-create-home app

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"
CMD ["python", "-m", "wiki_mcp"]
