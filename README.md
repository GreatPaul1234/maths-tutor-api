# Maths Tutor API

Runs the Maths Tutor language model on Render's free plan, with one Dockerfile.

The website sends a question. The model reads it and writes an equation. The website solves the equation, checks it and writes the steps.


## Backup on a laptop

With Docker installed:

```bash
docker build --build-arg MODEL_REPO=yourname/maths-tutor -t maths-tutor-api .
docker run -p 10000:10000 -e THREADS=4 maths-tutor-api
```

Then run the website with `VITE_TUTOR_API=http://localhost:10000`. This works without internet once it is built, and it is faster than the free plan.



```bash
curl https://your-service.onrender.com/health
curl https://your-service.onrender.com/explain -d '{"question":"3 pens cost ₦450. How much is one pen?","level":"jss","simpler":false}'
```

The engine is [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT). The model is based on Qwen3-0.6B (Apache 2.0).
