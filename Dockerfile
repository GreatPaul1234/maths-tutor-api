# The engine: llama.cpp, already built
FROM python:3.13-slim AS files
ARG LLAMA=b13692
ARG MODEL_REPO
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && mkdir -p /engine /model
RUN curl -fsSL --retry 3 "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA}/llama-${LLAMA}-bin-ubuntu-x64.tar.gz" | tar -xz -C /engine --strip-components=1
# The model goes inside the image, so nothing is downloaded when the tutor wakes up
RUN test -n "$MODEL_REPO" || { echo "Set MODEL_REPO in Render, for example yourname/maths-tutor" && exit 1; }
RUN for f in model.gguf answers.json settings.json; do curl -fsSL --retry 3 "https://huggingface.co/${MODEL_REPO}/resolve/main/$f" -o "/model/$f" || exit 1; done

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libssl3 libstdc++6 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=files /engine /engine
COPY --from=files /model /model
COPY app.py .
ENV PORT=10000 PYTHONUNBUFFERED=1
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port $PORT --no-access-log"]
