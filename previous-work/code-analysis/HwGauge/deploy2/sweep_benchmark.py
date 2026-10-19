"""
sweep_benchmark.py
==================
Sweeps over (input_tokens, output_tokens) combinations and sends random-token
requests to the vllm_proxy, which handles energy logging to energy_results.csv.

Prompt generation uses the Qwen tokenizer inside the vLLM Docker container
to guarantee exact input token counts.

Usage:
    python sweep_benchmark.py
"""

import random
import time
import subprocess
import requests
from itertools import product

# ---------------------------------------------------------------------------
# CONFIG — edit these
# ---------------------------------------------------------------------------

PROXY_URL      = "http://localhost:8080/v1/completions"
MODEL_NAME     = "Qwen/Qwen2.5-7B-Instruct"
CONTAINER_NAME = "vllm-server"                          # docker container name
TOKENIZER_NAME = "Qwen/Qwen2.5-7B-Instruct"

# Token sweep ranges. Each combination is tested REPEATS times.
INPUT_TOKEN_SIZES  = [i for i in range(128, 2049, 128)]   # n values
OUTPUT_TOKEN_SIZES = [i for i in range(128, 2049, 128)]           # m values
REPEATS            = 1

# Seconds to wait between requests so GPU power returns to idle baseline.
COOLDOWN_SEC = 3

# Vocabulary range for random sampling (avoids special tokens).
VOCAB_START = 1000
VOCAB_END   = 151643   # Qwen2.5 vocab size

# ---------------------------------------------------------------------------
# Prompt generation via docker exec (exact token count)
# ---------------------------------------------------------------------------

_TOKENIZER_SCRIPT = """\
import random, sys
from transformers import AutoTokenizer

tokenizer_name = "{tokenizer_name}"
n_tokens       = {n_tokens}
vocab_start    = {vocab_start}
vocab_end      = {vocab_end}

t = AutoTokenizer.from_pretrained(tokenizer_name)
vocab_size = t.vocab_size

for attempt in range(20):
    ids = random.choices(range(vocab_start, min(vocab_end, vocab_size) - 10), k=n_tokens)
    text = t.decode(ids, skip_special_tokens=True)
    actual = len(t.encode(text, add_special_tokens=False))
    if actual == n_tokens:
        print(text)
        sys.exit(0)
    if actual > n_tokens:
        ids = ids[:n_tokens - (actual - n_tokens)]
    else:
        extra = random.choices(range(vocab_start, min(vocab_end, vocab_size) - 10), k=n_tokens - actual)
        ids = ids + extra
    text = t.decode(ids, skip_special_tokens=True)
    actual = len(t.encode(text, add_special_tokens=False))
    if actual == n_tokens:
        print(text)
        sys.exit(0)

print(text)
"""


def make_exact_prompt(n_tokens: int) -> str:
    """
    Runs the tokenizer inside the Docker container to produce a prompt
    that encodes to exactly n_tokens (best-effort, usually exact).
    """
    script = _TOKENIZER_SCRIPT.format(
        tokenizer_name=TOKENIZER_NAME,
        n_tokens=n_tokens,
        vocab_start=VOCAB_START,
        vocab_end=VOCAB_END,
    )
    result = subprocess.run(
        ["sudo", "docker", "exec", CONTAINER_NAME, "python3", "-c", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"docker exec failed (rc={result.returncode}):\n{result.stderr}"
        )
    return result.stdout.strip()


# ---------------------------------------------------------------------------
# Prompt cache — avoid re-running tokenizer for same (n, rep)
# ---------------------------------------------------------------------------

_prompt_cache: dict[tuple[int, int], str] = {}

def get_prompt(n_tokens: int, rep: int) -> str:
    key = (n_tokens, rep)
    if key not in _prompt_cache:
        _prompt_cache[key] = make_exact_prompt(n_tokens)
    return _prompt_cache[key]


# ---------------------------------------------------------------------------
# Single request
# ---------------------------------------------------------------------------

def send_request(prompt: str, output_tokens: int) -> dict | None:
    payload = {
        "model":       MODEL_NAME,
        "prompt":      prompt,
        "max_tokens":  output_tokens,
        "min_tokens":  output_tokens,
        "temperature": 1.0,
        "ignore_eos":  True,
        "stream":      False,
    }
    try:
        resp = requests.post(PROXY_URL, json=payload, timeout=600)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"  [Error] Request failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Main sweep
# ---------------------------------------------------------------------------

def run_sweep():
    combinations = list(product(INPUT_TOKEN_SIZES, OUTPUT_TOKEN_SIZES))
    total = len(combinations) * REPEATS

    print(f"Sweep plan: {len(INPUT_TOKEN_SIZES)} input sizes x "
          f"{len(OUTPUT_TOKEN_SIZES)} output sizes x {REPEATS} repeats "
          f"= {total} requests")
    print(f"Proxy  : {PROXY_URL}")
    print(f"Model  : {MODEL_NAME}")
    print(f"Cooldown between requests: {COOLDOWN_SEC}s")
    print()

    # Pre-generate all prompts upfront
    unique_inputs = sorted(set(INPUT_TOKEN_SIZES))
    print(f"Pre-generating {len(unique_inputs) * REPEATS} prompts via docker exec ...")
    for n in unique_inputs:
        for rep in range(1, REPEATS + 1):
            print(f"  tokenizing n={n} rep={rep} ...", end=" ", flush=True)
            p = get_prompt(n, rep)
            print(f"done ({len(p)} chars)")
    print()
    print("-" * 60)

    req_num = 0
    for (n, m) in combinations:
        for rep in range(1, REPEATS + 1):
            req_num += 1
            prompt = get_prompt(n, rep)

            print(f"[{req_num:>3}/{total}] input={n} output={m} rep={rep} ...",
                  end=" ", flush=True)

            t0 = time.time()
            result = send_request(prompt, m)
            elapsed = time.time() - t0

            if result:
                usage      = result.get("usage", {})
                actual_in  = usage.get("prompt_tokens", "?")
                actual_out = usage.get("completion_tokens", "?")
                print(f"done in {elapsed:.1f}s  "
                      f"(actual in={actual_in} out={actual_out})")
            else:
                print("FAILED")

            if req_num < total:
                time.sleep(COOLDOWN_SEC)

    print("-" * 60)
    print(f"All {total} requests sent.")
    print("Energy results will appear in energy_results.csv ~15s after the last request.")


if __name__ == "__main__":
    run_sweep()
