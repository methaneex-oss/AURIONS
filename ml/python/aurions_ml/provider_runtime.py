"""Configurable OpenAI-compatible local/hosted model inference (stdlib only)."""
from __future__ import annotations
import argparse, hashlib, json, math, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

class ProviderConfigurationError(ValueError): pass

def load_config(path: Path, *, route: str | None = None):
    try: raw=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as e: raise ProviderConfigurationError("cannot read provider config JSON") from e
    allowed={"base_url","model","api_key_env","timeout_seconds","total_timeout_seconds","max_tokens","max_retries","retry_backoff_seconds","model_selection"}
    if not isinstance(raw,dict): raise ProviderConfigurationError("provider config must be a JSON object")
    if raw.keys()-allowed: raise ProviderConfigurationError("provider config contains unknown fields")
    if not {"base_url","model"}<=raw.keys(): raise ProviderConfigurationError("config requires base_url and model")
    url,model=raw["base_url"],raw["model"]
    if not isinstance(url,str) or not isinstance(model,str) or not url.strip() or not model.strip(): raise ProviderConfigurationError("base_url and model must be non-empty strings")
    if len(model.encode("utf-8")) > 1024: raise ProviderConfigurationError("configured model identity exceeds 1024 UTF-8 bytes")
    if any(ord(c)<32 for c in url+model): raise ProviderConfigurationError("control characters are forbidden")
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme not in {"https","http"} or not parsed.hostname or parsed.username or parsed.password: raise ProviderConfigurationError("base_url must be valid HTTP(S) without embedded credentials")
    if parsed.query or parsed.fragment: raise ProviderConfigurationError("base_url cannot contain query or fragment")
    if parsed.scheme=="http" and parsed.hostname not in {"localhost","127.0.0.1","::1"}: raise ProviderConfigurationError("HTTP is allowed only for loopback local providers")
    loopback = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if route not in {None, "local", "cloud"}: raise ProviderConfigurationError("route must be local or cloud")
    if route == "local" and not loopback: raise ProviderConfigurationError("local route requires a loopback provider endpoint")
    if route == "cloud" and (parsed.scheme != "https" or loopback): raise ProviderConfigurationError("cloud route requires a non-loopback HTTPS provider endpoint")
    key_env=raw.get("api_key_env","")
    if not isinstance(key_env,str) or (key_env and not key_env.isidentifier()): raise ProviderConfigurationError("api_key_env must be an environment variable name")
    timeout=raw.get("timeout_seconds",45); total_timeout=raw.get("total_timeout_seconds",180); tokens=raw.get("max_tokens",512); retries=raw.get("max_retries",0); backoff=raw.get("retry_backoff_seconds",0.5)
    if isinstance(timeout,bool) or not isinstance(timeout,(int,float)) or not math.isfinite(timeout) or not 1<=timeout<=180: raise ProviderConfigurationError("timeout_seconds must be finite and between 1 and 180")
    if isinstance(total_timeout,bool) or not isinstance(total_timeout,(int,float)) or not math.isfinite(total_timeout) or not 1<=total_timeout<=180: raise ProviderConfigurationError("total_timeout_seconds must be finite and between 1 and 180")
    if total_timeout < timeout: raise ProviderConfigurationError("total_timeout_seconds must be at least timeout_seconds")
    if isinstance(tokens,bool) or not isinstance(tokens,int) or not 1<=tokens<=8192: raise ProviderConfigurationError("max_tokens must be an integer from 1 to 8192")
    if isinstance(retries,bool) or not isinstance(retries,int) or not 0<=retries<=3: raise ProviderConfigurationError("max_retries must be an integer from 0 to 3")
    if isinstance(backoff,bool) or not isinstance(backoff,(int,float)) or not math.isfinite(backoff) or not 0<=backoff<=10: raise ProviderConfigurationError("retry_backoff_seconds must be finite and between 0 and 10")
    selection = raw.get("model_selection")
    if selection is not None:
        if not isinstance(selection, dict) or set(selection) != {"task_domain", "database_path", "candidates"}:
            raise ProviderConfigurationError("model_selection requires task_domain, database_path and candidates")
        domain, database_path, candidates = selection["task_domain"], selection["database_path"], selection["candidates"]
        if not isinstance(domain, str) or not domain.strip() or len(domain.encode("utf-8")) > 128 or any(ord(c) < 32 for c in domain):
            raise ProviderConfigurationError("model_selection task_domain must be a bounded non-empty string")
        if not isinstance(database_path, str) or not database_path.strip() or any(ord(c) < 32 for c in database_path):
            raise ProviderConfigurationError("model_selection database_path must be a non-empty path")
        if database_path.strip() == ":memory:":
            raise ProviderConfigurationError("model_selection database_path must be persistent")
        if not Path(database_path).is_absolute():
            database_path = str((path.parent / database_path).resolve())
        if not isinstance(candidates, list) or not 2 <= len(candidates) <= 32:
            raise ProviderConfigurationError("model_selection requires 2 to 32 candidate model identities")
        if any(not isinstance(candidate, str) or not candidate.strip() or len(candidate.encode("utf-8")) > 1024 or any(ord(c) < 32 for c in candidate) for candidate in candidates):
            raise ProviderConfigurationError("model_selection candidates must be bounded non-empty model identities")
        candidate_refs = [candidate.strip() for candidate in candidates]
        if len(set(candidate_refs)) != len(candidate_refs) or model.strip() not in candidate_refs:
            raise ProviderConfigurationError("model_selection candidates must be unique and include the default model")
        selection = {"task_domain": domain.strip(), "database_path": database_path,
                     "candidates": candidate_refs}
    return {"base_url":url.rstrip("/"),"model":model.strip(),"api_key_env":key_env,"timeout_seconds":timeout,"total_timeout_seconds":total_timeout,"max_tokens":tokens,"max_retries":retries,"retry_backoff_seconds":backoff,"model_selection":selection}

class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so bearer credentials cannot be forwarded to another origin."""
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _open_without_redirects(request, timeout):
    opener = urllib.request.build_opener(_NoRedirectHandler())
    return opener.open(request, timeout=timeout)


def _retry_after_seconds(error, fallback):
    value = error.headers.get("Retry-After") if error.headers else None
    if value is None:
        return fallback
    try:
        return min(10.0, max(0.0, float(value)))
    except (TypeError, ValueError):
        return fallback


def _is_retryable_http(status):
    return status in {408, 425, 429} or 500 <= status <= 599


def chat(config,prompt,*,opener=None,sleep=time.sleep):
    if not isinstance(prompt,str) or not prompt.strip(): raise ValueError("prompt must be non-empty")
    if len(prompt.encode("utf-8"))>65536: raise ValueError("prompt exceeds 65536 UTF-8 bytes")
    selection = config.get("model_selection")
    if selection:
        from .model_performance import ModelCandidate, ModelPerformanceStore
        candidates = [ModelCandidate(model_ref) for model_ref in selection["candidates"]]
        selected = ModelPerformanceStore(selection["database_path"]).choose(selection["task_domain"], candidates)
        config["model"] = selected.model_ref
        config["model_selection_trace"] = {
            "task_domain": selection["task_domain"], "successes": selected.successes,
            "trials": selected.trials, "posterior_mean": selected.posterior_mean,
            "selection_score": selected.selection_score, "evaluator": "caller_classified",
        }
    env=config["api_key_env"]; key=os.environ.get(env,"") if env else ""
    if env and not key: raise ProviderConfigurationError(f"credential environment variable is unset: {env}")
    payload=json.dumps({"model":config["model"],"messages":[{"role":"user","content":prompt}],"max_tokens":config["max_tokens"]}).encode()
    req=urllib.request.Request(config["base_url"]+"/chat/completions",data=payload,headers={"Content-Type":"application/json","Accept":"application/json",**({"Authorization":"Bearer "+key} if key else {})},method="POST")
    max_retries = config.get("max_retries", 0)
    backoff = config.get("retry_backoff_seconds", 0.5)
    total_timeout = config.get("total_timeout_seconds", config["timeout_seconds"])
    deadline = time.monotonic() + total_timeout
    for attempt in range(max_retries + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("provider inference exceeded total timeout")
        attempt_timeout = min(config["timeout_seconds"], remaining)
        try:
            with (opener or _open_without_redirects)(req,timeout=attempt_timeout) as response: raw=response.read(1048577)
            break
        except urllib.error.HTTPError as e:
            if attempt < max_retries and _is_retryable_http(e.code):
                delay = min(_retry_after_seconds(e, backoff * (2 ** attempt)), max(0.0, deadline - time.monotonic()))
                if delay <= 0:
                    raise RuntimeError("provider inference exceeded total timeout") from None
                sleep(delay)
                continue
            raise RuntimeError(f"provider returned HTTP {e.code}") from None
        except (urllib.error.URLError,TimeoutError,OSError) as e:
            if attempt < max_retries:
                delay = min(backoff * (2 ** attempt), max(0.0, deadline - time.monotonic()))
                if delay <= 0:
                    raise RuntimeError("provider inference exceeded total timeout") from None
                sleep(delay)
                continue
            raise RuntimeError(f"provider request failed: {type(e).__name__}") from None
    if len(raw)>1048576: raise RuntimeError("provider response exceeded 1 MiB")
    try: text=json.loads(raw.decode("utf-8"))["choices"][0]["message"]["content"]
    except (UnicodeDecodeError,json.JSONDecodeError,KeyError,IndexError,TypeError): raise RuntimeError("provider response did not match chat-completions format") from None
    if not isinstance(text,str): raise RuntimeError("provider response content was not text")
    return text

def provider_error_code(error: Exception) -> str:
    message = str(error).lower()
    if isinstance(error, ProviderConfigurationError):
        if "credential" in message:
            return "credential"
        if "route" in message or "loopback" in message or "https" in message:
            return "route"
        return "configuration"
    if "total timeout" in message or "timed out" in message:
        return "timeout"
    if "http 401" in message or "http 403" in message:
        return "authentication"
    if "http 408" in message or "http 425" in message or "http 429" in message or "http 5" in message:
        return "transient_exhausted"
    if "request failed" in message:
        return "transport"
    if "response did not match" in message or "response exceeded" in message or "empty response" in message:
        return "response"
    if "prompt" in message or "stdin" in message:
        return "input"
    return "provider"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--route", choices=("local", "cloud"), required=True)
    prompt_source=p.add_mutually_exclusive_group()
    prompt_source.add_argument("--prompt",help="prompt text (visible in process arguments)")
    prompt_source.add_argument("--stdin",action="store_true",help="read prompt from standard input")
    p.add_argument("--check", action="store_true", help="validate configuration and credential availability without a network request")
    p.add_argument("--report-model", action="store_true",
                   help="prefix successful output with the configured model identity for the parent process")
    a=p.parse_args()
    if a.check and (a.stdin or a.prompt is not None or a.report_model):
        p.error("--check cannot be combined with --prompt, --stdin or --report-model")
    if a.check:
        try:
            config = load_config(a.config, route=a.route)
            if config["api_key_env"] and not os.environ.get(config["api_key_env"]):
                raise ProviderConfigurationError(
                    "credential environment variable is unset: " + config["api_key_env"]
                )
            print(json.dumps({
                "status": "ready",
                "route": a.route,
                "base_url": config["base_url"],
                "model": config["model"],
                "credential_configured": bool(config["api_key_env"]),
                "max_retries": config["max_retries"],
                "total_timeout_seconds": config["total_timeout_seconds"],
            }, sort_keys=True))
            return 0
        except (ProviderConfigurationError, ValueError) as error:
            print("AURIONS_PROVIDER_ERROR:" + provider_error_code(error), flush=True)
            print("aurions-provider: " + str(error), file=sys.stderr)
            return 1
    if a.stdin or a.prompt is None:
        if sys.stdin.isatty():
            p.error("provide --prompt or pipe prompt text to stdin")
        prompt=sys.stdin.read(65537)
        if len(prompt.encode("utf-8"))>65536:
            print("aurions-provider: prompt exceeds 65536 UTF-8 bytes",file=sys.stderr)
            return 1
    else:
        prompt=a.prompt
    prompt_sha256 = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    try:
        config = load_config(a.config, route=a.route)
        output = chat(config, prompt)
    except (ProviderConfigurationError,RuntimeError,ValueError) as e:
        print("AURIONS_PROVIDER_ERROR:" + provider_error_code(e), flush=True)
        print("aurions-provider: " + str(e), file=sys.stderr)
        return 1
    if a.report_model:
        print("AURIONS_PROVIDER_CONFIGURED_MODEL_HEX:" + config["model"].encode("utf-8").hex())
        print("AURIONS_PROVIDER_PROMPT_SHA256:" + prompt_sha256)
    print(output)
    return 0
if __name__=="__main__": raise SystemExit(main())
