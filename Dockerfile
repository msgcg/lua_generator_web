FROM nvidia/cuda:12.6.0-devel-ubuntu24.04

WORKDIR /app

# Environment
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DJANGO_SETTINGS_MODULE=lua_generator.settings
ENV DEBIAN_FRONTEND=noninteractive

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    python3-dev \
    python3-pip \
    luajit \
    build-essential \
    cmake \
    git \
    cuda-cudart-dev-12-6 \
    cuda-command-line-tools-12-6 \
    && rm -rf /var/lib/apt/lists/*

# Создаем символическую ссылку, чтобы компоновщик (linker) нашел библиотеку-заглушку CUDA во время сборки
RUN ln -s /usr/local/cuda/targets/x86_64-linux/lib/stubs/libcuda.so /usr/local/cuda/targets/x86_64-linux/lib/libcuda.so.1

COPY requirements.txt .

# Set CMake args for llama-cpp-python with CUDA support
ENV CMAKE_ARGS="-DGGML_CUDA=ON"
ENV FORCE_CMAKE=1
ENV BUILD_VERBOSE=1

# Ensure CUDA libraries are findable
ENV CUDA_HOME=/usr/local/cuda
ENV PATH=/usr/local/cuda/bin:$PATH
ENV CPLUS_INCLUDE_PATH=/usr/local/cuda/include:$CPLUS_INCLUDE_PATH

# Install Python dependencies
RUN pip install --no-cache-dir --break-system-packages llama-cpp-python
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt

# Copy application code and models into the image
COPY . .

# Ensure folders exist
RUN mkdir -p media/attachments media/staticfiles models db

# Collect static files
RUN python3 manage.py collectstatic --noinput

EXPOSE 8080

CMD ["python3", "manage.py", "runserver", "0.0.0.0:8080"]
