FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 8501
# Render 등은 PORT 환경변수를 주입합니다.
CMD streamlit run app.py --server.port=${PORT:-8501} --server.address=0.0.0.0
