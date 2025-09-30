
FROM python:3.9-slim
RUN apt-get update && apt-get install -y --no-install-recommends     poppler-utils tesseract-ocr ffmpeg ghostscript libgl1     && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt
COPY . /app
EXPOSE 5000
CMD ["python", "app.py"]
