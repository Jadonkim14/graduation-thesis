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

# Delay to ensure Prometheus has finished scraping the data points for the request duration.
# Reduced from 15s to 2s since scrape_interval is 100ms.
PROM_QUERY_DELAY = 2

# Prometheus query step in seconds (matches scrape_interval of 100ms)
PROM_STEP = "0.1"

CSV_COLUMNS = [
    "timestamp", "model", "input_tokens", "output_tokens", "total_tokens", "duration_sec",
    "avg_power_watts", "energy_joules"
]

app = FastAPI()

if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)

def integrate(x, y, start_time=None, end_time=None):
    """
    Performs numerical integration over time-series power samples.
    Result unit: Watts * seconds = Joules.

    - 0 points: return 0
    - 1 point : rectangle rule using actual request duration (not a hardcoded 1s window)
    - 2+ points: composite trapezoidal rule (correct for irregular intervals)

    x must be Unix timestamps in seconds so that (x[i+1] - x[i]) has units of
    seconds, giving np.trapezoid(y, x) the correct unit of W*s = J.
    """
    n = len(x)
    if n == 0:
        return 0.0
    if n == 1:
        # Use the actual request duration instead of a hardcoded 1s window.
        # Falls back to 0.1s (one scrape interval) if bounds are unavailable.
        if start_time is not None and end_time is not None:
            duration = end_time - start_time
        else:
            duration = 0.1
        return y[0] * duration
    # np.trapezoid(y, x): x in seconds, y in watts → result in joules
    return np.trapezoid(y, x)

async def get_energy_from_prom(start_time, end_time):
    """
    Fetches raw power samples from Prometheus at 100ms resolution and integrates
    them to compute total energy consumption in Joules.
    """
    params = {
        "query": POWER_METRIC,
        "start": start_time,
        "end": end_time,
        "step": PROM_STEP,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{PROM_URL}/api/v1/query_range", params=params)
            result = response.json()

            if result["status"] == "success" and result["data"]["result"]:
                values = result["data"]["result"][0]["values"]
                # Convert Prometheus format [[timestamp, value], ...] to floats.
                # Timestamps are Unix seconds (float), so integration yields W*s = J.
                timestamps = [float(v[0]) for v in values]
                powers = [float(v[1]) for v in values]

                if not timestamps:
                    return 0.0, 0.0

                total_energy = integrate(timestamps, powers, start_time, end_time)
                mean_power = sum(powers) / len(powers)

                return total_energy, mean_power
    except Exception as e:
        print(f"[Error] Prometheus range query failed: {e}")
    return 0.0, 0.0

async def background_energy_calc(request_data):
    """Asynchronously calculates energy consumption and appends the result to CSV."""
    # Wait for Prometheus scrape interval to catch up.
    # 2s is sufficient for a 100ms scrape_interval.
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
            request_data['prompt_tokens'],
            request_data['completion_tokens'],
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
