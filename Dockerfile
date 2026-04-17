FROM python:3.11-slim

WORKDIR /workspace

# System dependencies for PDF parsing and C++ bindings (Chroma/sqlite)
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the actual app inside the container
COPY backend/app ./backend/app
COPY frontend/ ./frontend/

# Environments (Default data path)
ENV DATA_DIR=/data
ENV PYTHONPATH=/workspace/backend

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
