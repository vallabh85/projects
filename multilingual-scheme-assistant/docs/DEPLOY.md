# Local runs and Render deployment

## Docker

From the multilingual-scheme-assistant directory with Docker running:

```bash
docker build -t scheme-atlas .
docker run --rm -p 127.0.0.1:7860:7860 -e HF_HUB_OFFLINE=1 scheme-atlas
```

Open [the app](http://127.0.0.1:7860/ui/) or [interactive API docs](http://127.0.0.1:7860/docs). The first build needs internet access for Python packages and E5 weights. The image builds the index as a non-root user. Keep the default reranker disabled in offline mode unless you add its weights to the build. The image deliberately excludes .env and raw downloads. Rebuild after any seed changes.

## Render

1. Connect your GitHub account to [Render](https://render.com/docs/docker) and select **New Web Service** for the projects repository.
2. Select the main branch, set Root Directory to `multilingual-scheme-assistant`, runtime to Docker, and the Dockerfile path to `./Dockerfile` relative to that root. Use the Dockerfile command. It reads PORT at runtime.
3. Use CPU hosting with enough memory for PyTorch, E5 and Gradio. Monitor memory at first inference. Verify costs before provisioning. Keep OLLAMA_MODEL=off, USE_RERANKER=false and HF_HUB_OFFLINE=1. Do not put API keys in the image.
4. Set the health check path to `/health`. This measures liveness only. After the service starts, test `/ui/`, `/docs` and a real POST to `/ask` with a synthetic query. Verify the links and the uncertain response for an unrelated prompt.
5. Before collecting real traffic, add access control, rate limits, abuse protections, a retention policy and monitoring without private prompts. A single lock serializes local inference. Evaluate concurrency and cold starts before changing worker counts. The included checks do not certify production readiness.

## Optional local model

For development on the host, install [Ollama](https://ollama.com/), start its local server and run `ollama pull qwen2.5:3b`. Review the model license. Set `OLLAMA_MODEL=qwen2.5:3b` in the local .env file and restart the Python app. The default address is http://127.0.0.1:11434. Keep it bound to loopback. Use synthetic examples.

The model receives the description locally to translate it into English and extract a strict JSON profile. A second constrained generation selects a supported scheme ID and the first section to explain. The renderer supplies the actual claim text and links. Inspect the API mode field: direct, local-llm, or local-llm-planned. Missing or malformed responses fall back to deterministic components. A rejected or unknown plan ID produces an uncertain answer. Never rely on a language model to authorize benefits.
