# Maths Tutor API

Runs the Maths Tutor language model on Render's free plan, with one Dockerfile.

The website sends a question. The model reads it and writes an equation. The website solves the equation, checks it and writes the steps.

## Before you start

Run `maths_tutor_for_render.ipynb` in Google Colab. It puts three files in a public Hugging Face repo:

- `model.gguf`, the small version of the model
- `answers.json`, the model's saved answers to your presentation questions
- `settings.json`, how sure the model must be

Render copies them into the image when it builds, so nothing is downloaded when the tutor wakes up.

## Put it on Render

1. Put this folder in its own GitHub repo.
2. In Render, choose **New > Web Service** and pick the repo. Render finds the Dockerfile.
3. Choose the **Free** plan.
4. Add these environment variables:

| Name | Value |
|---|---|
| `MODEL_REPO` | `yourname/maths-tutor` (the name the notebook printed) |
| `WEBSITE` | Your website address, for example `https://maths-tutor.vercel.app` |

5. Deploy. Then open the service address. It should say `"ready": true` after a minute or two.

If you change the model or the saved answers, use **Manual Deploy > Clear build cache & deploy**. A normal deploy can reuse the old files.

## What to expect on the free plan

- Saved questions come back at once.
- A new question takes about 30 to 40 seconds. Questions are answered one at a time.
- It sleeps after 15 minutes without visitors. Opening the tutor page wakes it, and leaving that page open keeps it awake.

## Backup on a laptop

With Docker installed:

```bash
docker build --build-arg MODEL_REPO=yourname/maths-tutor -t maths-tutor-api .
docker run -p 10000:10000 -e THREADS=4 maths-tutor-api
```

Then run the website with `VITE_TUTOR_API=http://localhost:10000`. This works without internet once it is built, and it is faster than the free plan.

## Other settings

| Name | Default | Meaning |
|---|---|---|
| `REPLY` | `equation` | `full` makes the model write every step. Too slow for the free plan |
| `THREADS` | `1` | How many CPU cores to use |

## Check it

```bash
curl https://your-service.onrender.com/health
curl https://your-service.onrender.com/explain -d '{"question":"3 pens cost ₦450. How much is one pen?","level":"jss","simpler":false}'
```

The engine is [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT). The model is based on Qwen3-0.6B (Apache 2.0).
