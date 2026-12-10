"""Single-destination, non-streaming chat. No redirects, retries or fallback."""
import http.client
import json
import re
import socket
import ssl
from urllib.parse import urlsplit


class InputError(ValueError):
    """A message that can safely be displayed to the user."""


def string(value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise InputError(f"Enter a valid {label} (up to {maximum} characters).")
    return value.strip()


def endpoint(config):
    provider = config.get("provider")
    if provider not in ("ollama", "compatible"):
        raise InputError("Choose Ollama, Compatible API or Offline demo.")
    model = string(config.get("model"), "model name", 200)
    url = string(config.get("url"), "server address", 2048)
    try:
        parts = urlsplit(url)
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise InputError("Invalid server address or port.") from None
    if (parts.scheme not in ("http", "https") or not host or port == 0
            or parts.username is not None or parts.password is not None
            or re.search(r"[\\\s?#\x00-\x1f\x7f]", url) or not url.isascii()):
        raise InputError("Use an HTTP(S) address without credentials, query or fragment.")
    if host not in ("localhost", "127.0.0.1", "::1"):
        if parts.scheme != "https" or config.get("consent") is not True:
            raise InputError("An external server requires HTTPS and explicit sharing consent.")
    key = config.get("key", "")
    if not isinstance(key, str) or len(key) > 4096 or (key and not re.fullmatch(r"[!-~]+", key)):
        raise InputError("Invalid API key format.")
    if provider == "ollama" and (key or model.lower().endswith((":cloud", "-cloud"))):
        raise InputError("Select an installed local Ollama model and leave the API key empty.")
    return provider, model, parts, key


def exchange(parts, path, key="", payload=None):
    connection = (http.client.HTTPSConnection if parts.scheme == "https"
                  else http.client.HTTPConnection)(parts.hostname, parts.port, timeout=30)
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    try:
        connection.request("POST" if body else "GET", parts.path.rstrip("/") + path, body, headers)
        response = connection.getresponse()
        if response.status != 200:
            raise InputError(f"Server returned HTTP {response.status}. Check the address, model and credentials.")
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise InputError("The provider response exceeded the size limit.")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise InputError("Unexpected provider response.")
        return result
    except (TimeoutError, socket.timeout):
        raise InputError("The provider timed out. Check the server or try a smaller model.") from None
    except (OSError, ssl.SSLError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
        raise InputError("Cannot read the provider response. Check the server and TLS configuration.") from None
    finally:
        connection.close()


def messages_from(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 21 or len(items) % 2 == 0:
        raise InputError("Start with a user message and keep at most ten prior turns.")
    result = []
    for index, item in enumerate(items):
        role = "assistant" if index % 2 else "user"
        if not isinstance(item, dict) or item.get("role") != role:
            raise InputError("Invalid conversation order.")
        result.append({"role": role, "content": string(item.get("content"), "message", 12000)})
    return result


def perform(config, items=None):
    if not isinstance(config, dict):
        raise InputError("Invalid provider settings.")
    messages = messages_from(items) if items is not None else None
    if config.get("provider") == "demo":
        if messages is None:
            return "Offline demo is ready."
        return f'Offline demo received “{messages[-1]["content"][:240]}”. This reply was generated on this device.'
    provider, model, parts, key = endpoint(config)
    ollama = provider == "ollama"
    if messages is None:
        data = exchange(parts, "/api/tags" if ollama else "/models", key)
        entries = data.get("models" if ollama else "data")
        if not isinstance(entries, list):
            raise InputError("The server returned an invalid model list.")
        names = {m.get("name" if ollama else "id") for m in entries if isinstance(m, dict)
                 and isinstance(m.get("name" if ollama else "id"), str)}
        if model not in names and not (ollama and model + ":latest" in names):
            raise InputError("Model missing from the server list. Check the name or install it yourself.")
        return "Server ready. Selected model found."
    if ollama:
        info = exchange(parts, "/api/show", payload={"model": model, "verbose": False})
        if info.get("remote_model") or info.get("remote_host"):
            raise InputError("This Ollama model routes to a remote service. Select a local model.")
    data = exchange(parts, "/api/chat" if ollama else "/chat/completions", key,
                    {"model": model, "messages": messages, "stream": False})
    try:
        reply = data["message"] if ollama else data["choices"][0]["message"]
        return string(reply["content"], "provider reply", 12000)
    except (KeyError, IndexError, TypeError):
        raise InputError("The provider returned no usable text.") from None
