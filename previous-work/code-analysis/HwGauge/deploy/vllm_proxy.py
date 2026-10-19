import time
import csv
import os
import httpx
import asyncio
import numpy as np
from fastapi import FastAPI, Request, Response
from datetime import datetime

# --- Configuration ---
VLLM_URL = "http://localhost:8000"
PROM_URL = "http://localhost:9090"  # Prometheus Address
POWER_METRIC = "gpu_power_usage_watts"
LOG_FILE = "llm_energy_data.csv"

# Delay to ensure Prometheus has finished scraping the data points for the request duration
PROM_QUERY_DELAY = 15

CSV_COLUMNS = [
    "timestamp", "model", "total_tokens", "duration_sec",
    "avg_power_watts", "energy_joules"
]

app = FastAPI()

if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)

def integrate(x, y):
    """
    Performs numerical integration over time-series power samples.
    - 1 point : rectangle rule (power * estimated 1s window)
    - 2 points: trapezoidal rule
    - 3+ points: composite trapezoidal rule (suitable for irregular intervals)
    """
    n = len(x)
    if n == 0:
        return 0.0
    if n == 1:
        # Rectangle rule: treat the single sample as a 1-second window
        return y[0] * 1.0
    if n == 2:
        return 0.5 * (y[0] + y[1]) * (x[1] - x[0])
    return np.trapz(y, x)

async def get_energy_from_prom(start_time, end_time):
    """
    Fetches raw power samples from Prometheus and integrates them
    to compute total energy consumption in Joules.
    """
    params = {
        "query": f"{POWER_METRIC}",
        "start": start_time,
        "end": end_time,
        "step": "1s"
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{PROM_URL}/api/v1/query_range", params=params)
            result = response.json()

            if result["status"] == "success" and result["data"]["result"]:
                values = result["data"]["result"][0]["values"]
                # Convert Prometheus format [[timestamp, value], ...] to floats
                timestamps = [float(v[0]) for v in values]
                powers = [float(v[1]) for v in values]

                if not timestamps:
                    return 0.0, 0.0

                total_energy = integrate(timestamps, powers)
                mean_power = sum(powers) / len(powers)

                return total_energy, mean_power
    except Exception as e:
        print(f"[Error] Prometheus range query failed: {e}")
    return 0.0, 0.0

async def background_energy_calc(request_data):
    """Asynchronously calculates energy consumption and appends the result to CSV."""
    # Wait for Prometheus scrape interval to catch up
    await asyncio.sleep(PROM_QUERY_DELAY)

    energy_joules, avg_power = await get_energy_from_prom(
        request_data['start_raw'],
        request_data['end_raw']
    )

    with open(LOG_FILE, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            request_data['timestamp'],
            request_data['model'],
            request_data['tokens'],
            f"{request_data['duration']:.2f}",
            f"{avg_power:.2f}",
            f"{energy_joules:.2f}",
        ])
    print(f"[Log] Model: {request_data['model']} | Energy: {energy_joules:.2f} J | Avg Power: {avg_power:.2f} W")

@app.api_route("/{path:path}", methods=["POST", "GET"])
async def proxy_request(request: Request, path: str):
    start_raw = time.time()
    body = await request.body()

    # Forward the request to the vLLM server
    async with httpx.AsyncClient(timeout=None) as client:
        vllm_response = await client.request(
            method=request.method,
            url=f"{VLLM_URL}/{path}",
            content=body,
            headers=dict(request.headers),
        )

    end_raw = time.time()
    duration = end_raw - start_raw

    # Parse token usage and model metadata from the response
    tokens = 0
    model_name = "unknown"
    try:
        resp_json = vllm_response.json()
        tokens = resp_json.get("usage", {}).get("total_tokens", 0)
        model_name = resp_json.get("model", "unknown")
    except:
        pass

    # Bundle data for the background worker
    request_data = {
        "timestamp": datetime.fromtimestamp(start_raw).isoformat(),
        "start_raw": start_raw,
        "end_raw": end_raw,
        "duration": duration,
        "tokens": tokens,
        "model": model_name
    }

    # Fire-and-forget background task to avoid adding latency to the response
    asyncio.create_task(background_energy_calc(request_data))

    return Response(content=vllm_response.content, status_code=vllm_response.status_code)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)