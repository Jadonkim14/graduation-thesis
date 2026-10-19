import requests
import time
import json

# --- Configuration ---
API_URL = "http://localhost:8080/v1/chat/completions"
MODEL_NAME = "Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4"
INPUT_FILE = "input.txt"  # Path to source text file


def load_text_from_file(file_path):
    """Reads text from a file, treating each non-empty line as a sentence."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
        return lines
    except Exception as e:
        print(f"[Error] Failed to read file: {e}")
        return []


def send_translation_request(text_content):
    """Sends a translation request to the vLLM server."""
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "system",
                "content": "You are a professional translator. Translate the following text into Chinese accurately."
            },
            {"role": "user", "content": text_content}
        ],
        "temperature": 0.7,
        "stream": False
    }

    try:
        start_wall = time.time()
        response = requests.post(API_URL, json=payload, timeout=120)
        response.raise_for_status()
        end_wall = time.time()

        res_json = response.json()
        
        # Extract content and usage info
        translated_text = res_json.get("choices", [{}])[0].get("message", {}).get("content", "No content")
        usage = res_json.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        total_tokens = usage.get("total_tokens", 0)

        duration = end_wall - start_wall
        
        print(f"\n{'='*50}")
        print(f"[Success] Latency: {duration:.2f}s | Tokens: {total_tokens} (P:{prompt_tokens}/C:{completion_tokens})")
        print(f"[Input Length]: {len(text_content)} chars")
        print(f"[Translation Output]:\n{translated_text}")
        print(f"{'='*50}\n")
        
        return True

    except Exception as e:
        print(f"[Error] Request failed: {e}")
        return False


def run_benchmark():
    print("Starting vLLM Stress Test & Benchmark...")
    print(f"Target Endpoint: {API_URL}")
    print("-" * 40)

    sentences = load_text_from_file(INPUT_FILE)
    if not sentences:
        print("[Error] No input data found. Please check input.txt.")
        return

    current_context = ""

    for i, sentence in enumerate(sentences):
        # Accumulate context to increase pressure
        current_context += sentence + " "

        print(f"Running Test Iteration {i+1} (Current Sentences: {i+1})...")

        success = send_translation_request(current_context)

        if success:
            # Cooling down to prevent instant OOM if memory is tight
            time.sleep(2)  

    print("-" * 40)
    print("Benchmark Completed!")


if __name__ == "__main__":
    run_benchmark()
