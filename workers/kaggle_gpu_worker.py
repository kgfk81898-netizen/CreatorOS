#!/usr/bin/env python3
"""One-job Kaggle GPU worker for CreatorOS.

Run this from a Kaggle notebook with GPU + Internet enabled.
Required Kaggle Secret: CREATOROS_GPU_WORKER_TOKEN.
This worker claims one job, renders one short Wan 2.2 TI2V-5B clip, uploads it,
then exits. It does not expose a public web server or tunnel.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import requests

BASE_URL = os.environ.get("CREATOROS_BASE_URL", "https://creatoros-bmw1.onrender.com").rstrip("/")
TOKEN = os.environ.get("CREATOROS_GPU_WORKER_TOKEN", "").strip()
ROOT = Path(os.environ.get("CREATOROS_WORKER_ROOT", "/kaggle/working"))
COMFY_DIR = ROOT / "ComfyUI"
MODEL_DIR = COMFY_DIR / "models"
API = COMFY_DIR / "main.py"
ROOT.mkdir(parents=True, exist_ok=True)
COMFY_URL = "http://127.0.0.1:8188"
SESSION = requests.Session()
SESSION.headers.update({"Authorization": f"Bearer {TOKEN}"})
TIMEOUT = (15, 120)


def log(message: str) -> None:
    print(f"[CreatorOS Kaggle GPU] {message}", flush=True)


def require_gpu() -> None:
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle GPU is not active. Set Notebook Settings > Accelerator > GPU.")
    props = torch.cuda.get_device_properties(0)
    log(f"GPU: {props.name}; VRAM: {props.total_memory / (1024**3):.1f} GiB")
    if props.total_memory < 10 * 1024**3:
        raise RuntimeError("This Wan 2.2 workflow needs a GPU with at least 10 GiB VRAM; select Kaggle T4/P100 GPU.")


def claim_job() -> dict | None:
    if not TOKEN:
        raise RuntimeError("Missing Kaggle Secret CREATOROS_GPU_WORKER_TOKEN.")
    response = SESSION.post(f"{BASE_URL}/free-tools/gpu/worker/claim", timeout=TIMEOUT)
    response.raise_for_status()
    return response.json().get("job")


def run_checked(command: list[str], cwd: Path | None = None) -> None:
    log("$ " + " ".join(command))
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def install_comfyui() -> None:
    if not COMFY_DIR.exists():
        run_checked(["git", "clone", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI.git", str(COMFY_DIR)])
    run_checked([sys.executable, "-m", "pip", "install", "requests", "huggingface_hub", "--disable-pip-version-check"])
    run_checked([sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "--disable-pip-version-check"], cwd=COMFY_DIR)


def ensure_model(repo_id: str, filename: str, folder: str) -> Path:
    target = MODEL_DIR / folder / Path(filename).name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 100_000_000:
        log(f"Model already present: {target.name}")
        return target
    search_roots = [Path(item) for item in os.environ.get("CREATOROS_MODEL_CACHE_DIRS", "/kaggle/input").split(os.pathsep) if item.strip()]
    for search_root in search_roots:
        if search_root.exists():
            for candidate in search_root.rglob(Path(filename).name):
                if candidate.is_file() and candidate.stat().st_size > 100_000_000:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() or target.is_symlink():
                        target.unlink()
                    target.symlink_to(candidate)
                    log(f"Reusing attached model cache: {candidate}")
                    return target
    log(f"Downloading {filename}; large model files may take time.")
    from huggingface_hub import hf_hub_download
    downloaded = Path(hf_hub_download(repo_id=repo_id, filename=filename, local_dir=str(COMFY_DIR)))
    if downloaded.resolve() != target.resolve():
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        shutil.move(str(downloaded), str(target))
    if not target.exists() or target.stat().st_size < 100_000_000:
        raise RuntimeError(f"Model download is incomplete: {target}")
    return target


def prepare_models() -> None:
    ensure_model(
        "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
        "split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
        "diffusion_models",
    )
    ensure_model(
        "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
        "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        "text_encoders",
    )
    ensure_model(
        "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
        "split_files/vae/wan2.2_vae.safetensors",
        "vae",
    )


def start_comfyui() -> subprocess.Popen:
    log_file = open(ROOT / "creatoros-comfyui.log", "w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, str(API), "--listen", "127.0.0.1", "--port", "8188", "--lowvram"],
        cwd=str(COMFY_DIR),
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    for _ in range(180):
        if process.poll() is not None:
            log_file.flush()
            tail = (ROOT / "creatoros-comfyui.log").read_text(errors="replace")[-5000:]
            raise RuntimeError("ComfyUI stopped during startup:\n" + tail)
        try:
            response = requests.get(COMFY_URL + "/system_stats", timeout=3)
            if response.ok:
                log("ComfyUI is ready.")
                return process
        except requests.RequestException:
            pass
        time.sleep(2)
    process.terminate()
    raise RuntimeError("ComfyUI did not become ready within six minutes.")


def api_workflow(job: dict) -> dict:
    # API-format graph based on Comfy-Org's official Wan 2.2 5B workflow.
    # Small 832x480 / 49-frame output is intentional for Kaggle's 16 GiB GPUs.
    prompt = str(job["prompt"])[:1200]
    seed = int.from_bytes(os.urandom(8), "big") % (2**53)
    return {
        "37": {"class_type": "UNETLoader", "inputs": {
            "unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}},
        "38": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "39": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "48": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["37", 0], "shift": 8.0}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["38", 0], "text": prompt}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {
            "clip": ["38", 0],
            "text": "low quality, blurry, flicker, jitter, static frame, distorted anatomy, deformed hands, text, watermark, subtitles"}},
        "55": {"class_type": "Wan22ImageToVideoLatent", "inputs": {
            "width": int(job.get("width", 832)), "height": int(job.get("height", 480)),
            "length": int(job.get("frames", 49)), "batch_size": 1, "vae": ["39", 0]}},
        "3": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": int(job.get("steps", 12)), "cfg": 5.0,
            "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0,
            "model": ["48", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["55", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
        "57": {"class_type": "CreateVideo", "inputs": {"images": ["8", 0], "fps": int(job.get("fps", 24))}},
        "58": {"class_type": "SaveVideo", "inputs": {
            "video": ["57", 0], "filename_prefix": f"CreatorOS/{job['id']}", "format": "auto", "codec": "auto"}},
    }


def generate(job: dict) -> Path:
    client_id = str(uuid.uuid4())
    response = requests.post(COMFY_URL + "/prompt", json={"prompt": api_workflow(job), "client_id": client_id}, timeout=60)
    if not response.ok:
        raise RuntimeError(f"ComfyUI rejected workflow: {response.status_code} {response.text[:3000]}")
    prompt_id = response.json().get("prompt_id")
    if not prompt_id:
        raise RuntimeError("ComfyUI did not return prompt_id.")
    log(f"Generation queued in ComfyUI: {prompt_id}")
    deadline = time.time() + 10 * 60 * 60
    while time.time() < deadline:
        time.sleep(10)
        history_response = requests.get(f"{COMFY_URL}/history/{prompt_id}", timeout=30)
        history_response.raise_for_status()
        history = history_response.json().get(prompt_id)
        if not history:
            continue
        status = history.get("status", {})
        if status.get("status_str") == "error":
            raise RuntimeError("ComfyUI generation failed: " + json.dumps(status, ensure_ascii=False)[:3000])
        outputs = history.get("outputs", {})
        videos = []
        for node_output in outputs.values():
            videos.extend(node_output.get("videos", []) if isinstance(node_output, dict) else [])
        if videos:
            video = videos[0]
            params = {"filename": video["filename"], "subfolder": video.get("subfolder", ""), "type": video.get("type", "output")}
            result = requests.get(COMFY_URL + "/view", params=params, timeout=(20, 300))
            result.raise_for_status()
            out = ROOT / f"creatoros-{job['id']}.mp4"
            out.write_bytes(result.content)
            if out.stat().st_size < 10_000:
                raise RuntimeError("Generated MP4 is unexpectedly small.")
            log(f"Video rendered: {out} ({out.stat().st_size / 1024 / 1024:.1f} MiB)")
            return out
    raise TimeoutError("Wan 2.2 did not finish within the Kaggle worker time budget.")


def report_failure(job_id: str, error: str) -> None:
    try:
        SESSION.post(f"{BASE_URL}/free-tools/gpu/worker/jobs/{job_id}/fail",
                     json={"error": error[:1800]}, timeout=TIMEOUT).raise_for_status()
    except Exception as exc:
        log(f"Could not report failure to CreatorOS: {exc}")


def main() -> None:
    require_gpu()
    job = claim_job()
    if not job:
        log("No queued CreatorOS video jobs. Nothing to do; GPU session can be stopped.")
        return
    log(f"Claimed job {job['id']}; preparing Wan 2.2 TI2V-5B.")
    process = None
    try:
        install_comfyui()
        prepare_models()
        process = start_comfyui()
        output = generate(job)
        if output.stat().st_size > 35 * 1024 * 1024:
            raise RuntimeError("Output exceeds CreatorOS 35 MiB upload limit.")
        with output.open("rb") as stream:
            response = SESSION.post(
                f"{BASE_URL}/free-tools/gpu/worker/jobs/{job['id']}/complete",
                data=stream,
                headers={"Content-Type": "video/mp4"},
                timeout=(30, 600),
            )
        response.raise_for_status()
        log("Success: the MP4 is now stored in CreatorOS. Open the integrations page and refresh GPU jobs.")
    except Exception as exc:
        report_failure(job["id"], str(exc))
        raise
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    main()
