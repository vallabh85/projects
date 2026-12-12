FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    GRADIO_ANALYTICS_ENABLED=False HF_HUB_DISABLE_XET=1 HF_HUB_DOWNLOAD_TIMEOUT=120 \
    OMP_NUM_THREADS=2 HF_HOME=/home/app/.cache/huggingface PORT=7860
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 1000 app
WORKDIR /opt/atlas
RUN chown app:app /opt/atlas
COPY --chown=app:app pyproject.toml requirements.txt ./
COPY --chown=app:app src src
RUN pip install 'torch>=2.6,<3' --index-url https://download.pytorch.org/whl/cpu \
    && pip install '.[search,app]'
USER app
COPY --chown=app:app data/seeds data/seeds
COPY --chown=app:app data/translation.json data/translation.json
RUN python -m scheme_assistant.prepare && python -m scheme_assistant.search --build
EXPOSE 7860
CMD ["sh", "-c", "exec uvicorn scheme_assistant.web:app --host 0.0.0.0 --port ${PORT:-7860} --no-access-log"]
