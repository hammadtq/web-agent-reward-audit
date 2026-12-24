"""Local-only Ollama transport, shared by both optional inference scripts."""
import json
from http.client import HTTPConnection

OPTIONS = {"temperature": 0, "seed": 42, "num_predict": 32, "num_ctx": 4096}


def request(port, path, payload=None):
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    # HTTPConnection ignores HTTP_PROXY and does not follow redirects.
    conn = HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        conn.request("GET" if payload is None else "POST", path,
                     body=None if payload is None else json.dumps(payload).encode(),
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama returned {response.status}. Check the model and port.")
        return json.load(response)
    finally:
        conn.close()


def identify(model, port):
    if "cloud" in model.lower():
        raise ValueError("Use a locally installed model")
    for item in request(port, "/api/tags")["models"]:
        if item["name"] == model and item["size"] > 1_000_000:
            return {"model": model, "digest": item["digest"],
                    "ollama": request(port, "/api/version")["version"],
                    "options": OPTIONS}
    raise ValueError("Install the full model locally and use its exact tag")


def chat(prompt, model, port):
    if "cloud" in model.lower():
        raise ValueError("Use a locally installed model")
    reply = request(port, "/api/chat", {
        "model": model, "messages": [{"role": "user", "content": prompt}],
        "stream": False, "options": OPTIONS, "think": False,
    })
    if not reply.get("done") or not reply["message"].get("content", "").strip():
        raise ValueError("No complete model response")
    return reply["message"]["content"].strip()
