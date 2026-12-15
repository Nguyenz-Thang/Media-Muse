FROM ubuntu:24.04
# python, ffmpeg để dựng video, font Thái + libraqm để vẽ chữ Thái đúng
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-venv ffmpeg fonts-thai-tlwg libraqm0 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /venv
ENV PATH=/venv/bin:$PATH
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV SERVER=1 HOST=0.0.0.0 PORT=5000 DATA_DIR=/data NO_BROWSER=1 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 5000
CMD ["python", "app.py"]
