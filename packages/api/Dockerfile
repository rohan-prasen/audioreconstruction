FROM nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/venv

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    MODEL_PATH=/opt/model/model.onnx \
    CONFIG_PATH=/opt/model/config.json \
    PORT=8080

WORKDIR /opt/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY __init__.py app.py audio_io.py batcher.py blob_storage.py ./api/
COPY model/*.py ./api/model/
COPY model-assets/model.onnx model-assets/config.json /opt/model/

CMD ["sh", "-c", "exec uvicorn api.app:app --host 0.0.0.0 --port \"${PORT}\""]
