# Built by compose.yaml with the safebox-ia submodule as the additional context "ia".
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
# CPU build of PyTorch keeps the image small; versions match safebox-ia/requirements.txt.
RUN pip install --no-cache-dir torch==2.14.1 torchvision==0.29.1 \
        --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir ultralytics==8.4.178 pillow==12.3.0 \
        fastapi==0.162.5 uvicorn==0.54.0
COPY --from=ia app ./app
COPY --from=ia models/safebox-yolo26m-v3 ./models/safebox-yolo26m-v3
COPY server.py ./server.py
EXPOSE 8001
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001"]
