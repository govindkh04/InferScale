# InferScale

InferScale is a small, smart gateway for AI requests. It accepts OpenAI-style chat requests and distributes them across three workers. The gateway is designed to stream answers as they are produced, avoid sending work to unhealthy workers, handle overload and worker failures, and collect measurements that can be used to evaluate its behavior.

The project starts with local mock workers, so the system can be built and exercised without a GPU or a real language model. A real model is an optional Level 2 extension. The gateway keeps shared state in memory; a database and Redis are outside this project's scope.

> Project status: this README describes the intended project and workflow. It does not claim that features are implemented. Benchmark results will be added only after experiments have been run and measured.

## Goals and feature order

Complete the required Core features first. Start at most one Level 2 option only after the Core is complete. Any innovation is also postponed until the Core gate has passed.

### Core

1. Provide an OpenAI-style API with API-key checking and validated requests.
2. Relay server-sent-event response chunks from a worker to the client and release the worker even if the client disconnects.
3. Provide a fake AI worker with health, metrics, and failure controls.
4. Load workers from configuration and check their health every two seconds.
5. Support round-robin and least-connections routing.
6. Apply backpressure: wait at most 10 seconds for capacity, return HTTP 503 with `Retry-After` when full, and immediately refuse when more than 100 requests are already waiting.
7. Retry once on another worker only when a worker fails before the first response token.
8. Cache eligible requests when `temperature` is zero.
9. Export metrics and write one JSON log entry per request.
10. Include unit and integration tests and a one-command Docker Compose startup.

### Optional Level 2

After Core is complete, choose at most one: least-loaded routing, a Prometheus and Grafana dashboard, a real model worker, or GitHub Actions checks with Ruff. These are extensions, not prerequisites for the Core project.

## Architecture and request flow

```text
Client (curl or OpenAI client)
          |
          v
Gateway API and API-key check
          |
          +--> eligible response cache
          |
          v
Scheduler and routing policy
          |
          v
Streaming proxy <--> Worker pool (three mock workers initially)
          |
          +--> metrics and request log
```

For a request, the gateway validates the key and body, checks the cache when eligible, then waits for and selects a healthy worker. It opens the worker stream and relays chunks as they arrive. A worker failure before the first token can trigger one retry; after streaming starts, the request is not retried. The gateway releases worker capacity and records the request when the stream ends or the client disconnects.

## Repository layout

The layout below follows the project allocation. The descriptions state each file's intended responsibility; they do not mean the file has already been implemented.

```text
inferscale/
├── gateway/
│   ├── main.py             # Creates the FastAPI app and manages startup/background health checks.
│   ├── api.py              # API endpoints and API-key authentication.
│   ├── schemas.py          # Pydantic request and response models.
│   ├── proxy.py            # Streams worker responses and handles safe pre-token retry.
│   ├── pool.py             # Worker records, health state, and worker metrics polling.
│   ├── policies.py         # Pure worker-selection functions; no network calls.
│   ├── scheduler.py        # Worker acquisition/release, queue waiting, and overload responses.
│   ├── cache.py            # In-memory response cache with the specified eligibility and expiry.
│   ├── metrics.py          # Prometheus metrics and JSON-lines request logging.
│   └── config.py           # Settings read from environment variables.
├── mock_worker/
│   └── main.py             # Fake streaming AI worker used for local development and tests.
├── config/
│   └── workers.yaml        # Addresses and settings for the three configured workers.
├── benchmarks/
│   ├── locustfile.py       # Locust workload definitions.
│   ├── prompts/            # Fixed experiment prompts; do not edit after the first experiment run.
│   ├── run_experiment.py   # Runs an experiment and saves raw CSV and run settings.
│   ├── analyze.py          # Turns measured raw results into tables and charts.
│   └── results/            # Experiment outputs, added after measurement.
├── scripts/
│   ├── smoke_test.sh       # Quick check that the running service responds.
│   └── kill_worker.sh      # Helper for exercising worker-failure behavior.
├── tests/
│   ├── unit/               # Isolated tests for policies and gateway components.
│   └── integration/        # End-to-end checks using the mock workers.
├── docs/
│   ├── weekly-log.md       # Weekly progress, blockers, learning, next steps, and hours.
│   └── report.md           # Final measured experiment report and interpretation.
├── docker-compose.yml      # Starts the gateway and mock workers together.
├── requirements.txt        # Exact Python dependency versions for reproducible setup.
└── README.md               # Project overview, layout, and run/use instructions.
```

## Development workflow

The allocation describes a four-week sequence. Keep the order even when working to a shorter personal deadline: finish the current foundation, then proceed through Core; defer Level 2 and innovation until Core works.

### Week 1 - Foundation

- Set up the repository, `.gitignore`, virtual environment, and weekly log.
- Build the mock worker with streaming, `/health`, `/metrics`, and `POST /fail`.
- Build the gateway API skeleton, request validation, API-key check, and request ID header.
- Add the streaming proxy and worker pool with health checks every two seconds.
- Check streaming with `curl -N` and the OpenAI Python client.

**Week 1 check:** streaming tokens arrive one by one and end with `data: [DONE]`; a wrong key returns 401; a stopped worker is skipped within about six seconds.

### Week 2 - Routing and reliability

- Route with round-robin by default or least-connections by setting `POLICY=least_connections`; test both pure selection policies.
- Add bounded queueing and 503 backpressure responses.
- Retry once on another worker only if failure happens before the first token.
- Check distribution, overload, and worker-failure behavior.

### Week 3 - Core completion

- Add response caching, metrics, and request logs.
- Add the load script, tests, and Docker Compose startup.
- Confirm every Core feature works before considering optional work.

### Week 4 - Measurement and hand-in

- Run the three specified experiments, with three runs each, and preserve raw data and settings.
- Analyze only measured results, create the report charts, and describe mock-worker limits honestly.
- Complete the report, one small innovation if the Core gate has passed, and the live demo preparation.

## API and local usage

The planned gateway endpoints are:

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/v1/chat/completions` | Accept a chat request and stream its response. |
| `GET` | `/v1/models` | List the model identifier exposed by the gateway. |
| `GET` | `/health` | Report gateway health. |
| `GET` | `/metrics` | Expose Prometheus metrics. |

The gateway API key is read from the `API_KEY` environment variable. Worker addresses will be read from `config/workers.yaml`.

### Run the mock worker

From the repository root, install the pinned dependencies and start a mock worker on port 8001. Start two more instances in separate terminals on ports 8002 and 8003 to bring up all configured workers.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn mock_worker.main:app --host 127.0.0.1 --port 8001
```

In another terminal, check health and request a streamed response:

```powershell
curl.exe http://127.0.0.1:8001/health
curl.exe -N http://127.0.0.1:8001/v1/chat/completions `
  -H "Content-Type: application/json" `
  -d '{"model":"mock-model","messages":[{"role":"user","content":"Hello"}],"stream":true}'
```

To switch worker failures on or off, send `{"enabled":true}` or `{"enabled":false}` to `POST /fail`. For example:

```powershell
curl.exe -X POST http://127.0.0.1:8001/fail `
  -H "Content-Type: application/json" `
  -d '{"enabled":true}'
```

### Run the gateway

In a separate terminal, set a local development key and start the gateway on port 8000:

```powershell
$env:API_KEY = "dev-key"
.\.venv\Scripts\python.exe -m uvicorn gateway.main:app --host 127.0.0.1 --port 8000
```

`GET /health` and `GET /v1/models` are available. The chat route validates requests, checks the bearer key, and selects among healthy workers listed in `config/workers.yaml`. The gateway checks worker health every two seconds. It uses round-robin by default; set `$env:POLICY = "least_connections"` before starting the gateway to choose the other implemented policy.

Run the policy unit tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

With both services running, send a streaming request through the gateway:

```powershell
curl.exe -N http://127.0.0.1:8000/v1/chat/completions `
  -H "Authorization: Bearer dev-key" `
  -H "Content-Type: application/json" `
  -d '{"model":"inferscale-mock","messages":[{"role":"user","content":"Hello"}],"stream":true}'
```

## Experiments and results

No experiment data is included yet. Results belong here or in `docs/report.md` only after the experiment has been run. Keep prompt files fixed after the first run, record each run's configuration and commit, and leave unmeasured values blank rather than estimating them.

Planned experiments:

1. Compare round-robin and least-connections using mixed requests and three workers.
2. Compare the repeated-request workload with response caching off and on.
3. Observe request failures, retry behavior, detection time, and recovery during a worker failure.

The benchmark report should distinguish mock-worker measurements from any optional real-model measurements.

## Project practices

- Commit small, understandable changes regularly and keep the commit history as a record of progress.
- Keep a weekly log in `docs/weekly-log.md` with what finished, blockers, learning, next steps, and hours.
- Pin exact dependency versions in `requirements.txt`.
- Do not commit API keys or other secrets.
- Be able to explain the design and disclose outside or AI assistance in the final report.

## References

The project allocation recommends the official Python, FastAPI, HTTPX, server-sent events, OpenAI API, pytest, Locust, Prometheus, and Docker documentation. The detailed resource list and project acceptance criteria are in the supplied project allocation PDF.
