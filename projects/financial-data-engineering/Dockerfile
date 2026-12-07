FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY finance/ finance/
COPY data/ data/
USER 65534:65534
ENTRYPOINT ["python", "-m", "finance"]
