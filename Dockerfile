FROM python:3.10-slim

WORKDIR /app

# System dependencies
COPY packages.txt .
RUN apt-get update && \
    apt-get install -y $(tr -d '\r' < packages.txt) wget && \
    rm -rf /var/lib/apt/lists/*

# Download Noto Sans Bengali font for PDF generation
RUN mkdir -p pdf_gen/fonts && \
    wget -q -O pdf_gen/fonts/NotoSansBengali-Regular.ttf \
    "https://fonts.gstatic.com/s/notosansbengali/v33/Cn-SJsCGWQxOjaGwMQ6fIiMywrNJIky6nvd8BjzVMvJx2mcSPVFpVEqE-6KmsolLudA.ttf"

# Python dependencies — install torch CPU-only wheel first (avoids 700 MB CUDA download)
COPY requirements.txt .
RUN pip install --no-cache-dir \
    torch==2.10.0 torchvision \
    --extra-index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt

# App code
COPY . .

# Pre-cache the sentence-transformers embedding model
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')" || true

# Build FAISS index from knowledge base
RUN python rag/build_index.py || true

# HF Spaces requires port 7860
EXPOSE 7860

ENV PORT=7860

CMD ["python", "run_frontend.py"]
