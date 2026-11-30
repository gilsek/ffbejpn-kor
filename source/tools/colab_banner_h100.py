#!/usr/bin/env python3
"""colab_banner_h100.py - Headless Colab H100 BF16 banner translator via Mac mini google-colab-cli.

Standalone runner for Japanese-to-Korean game banner translation using
Qwen/Qwen-Image-Edit-2511 (bfloat16) inside a persistent Colab Jupyter kernel.

Usage:
    python tools/colab_banner_h100.py status
    python tools/colab_banner_h100.py start
    python tools/colab_banner_h100.py run path/to/banner.png --jp "日本語" --ko "한국어"
    python tools/colab_banner_h100.py stop
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

DEFAULT_HOST = "macmini"
DEFAULT_SESSION = "banner-h100"
DEFAULT_GPU = "H100"
DEFAULT_MODEL = "Qwen/Qwen-Image-Edit-2511"
REMOTE_STAGE_DIR = "/tmp/banner_h100"
SAVED_RE = re.compile(r"^SAVED_REMOTE:\s*(.+)$", re.MULTILINE)


def _run_ssh_zsh(host: str, script: str, stream_output: bool = True) -> tuple[int, str]:
    lf_script = script.replace("\r\n", "\n").encode("utf-8")
    proc = subprocess.Popen(
        ["ssh", host, "zsh", "-s"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(lf_script)
    proc.stdin.close()
    chunks: list[str] = []
    for raw_line in iter(proc.stdout.readline, b""):
        line = raw_line.decode("utf-8", errors="replace")
        chunks.append(line)
        if stream_output:
            print(line, end="", flush=True)
    rc = proc.wait()
    return rc, "".join(chunks)


def _run_local(cmd: list[str]) -> int:
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


def _build_start_python(model_id: str) -> str:
    payload_b64 = base64.b64encode(json.dumps({"model_id": model_id}).encode("utf-8")).decode("ascii")
    return f"""
import base64, json, os, subprocess, sys
cfg = json.loads(base64.b64decode("{payload_b64}").decode("utf-8"))
model_id = cfg["model_id"]

os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
subprocess.run(["nvidia-smi"], check=False)

import torch
if not torch.cuda.is_available():
    raise RuntimeError("CUDA GPU가 감지되지 않았습니다.")

gpu_name = torch.cuda.get_device_name(0)
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
print(f"[start] GPU: {{gpu_name}} | VRAM: {{vram_gb:.1f}} GB", flush=True)

if globals().get("_BANNER_PIPE") is not None and globals().get("_BANNER_MODEL_ID") == model_id:
    print(f"[start] Pipeline already loaded for {{model_id}}; skipping reload.", flush=True)
else:
    print("[start] Installing dependencies...", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "hf_transfer", "transformers", "accelerate", "pillow", "safetensors"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "git+https://github.com/huggingface/diffusers"], check=True)

    import diffusers
    if model_id.endswith("2511") or model_id.endswith("2509"):
        PipelineCls = getattr(diffusers, "QwenImageEditPlusPipeline", None)
    else:
        PipelineCls = getattr(diffusers, "QwenImageEditPipeline", None)
    if PipelineCls is None:
        raise ImportError(f"diffusers에서 {{model_id}}용 파이프라인 클래스를 찾을 수 없습니다.")

    print(f"[start] Loading {{model_id}} ({{PipelineCls.__name__}}, bfloat16)...", flush=True)
    pipe = PipelineCls.from_pretrained(model_id, torch_dtype=torch.bfloat16)
    if vram_gb >= 65.0:
        pipe.to("cuda")
        print(f"[start] VRAM {{vram_gb:.1f}} GB >= 65 GB: pipe.to('cuda')", flush=True)
    else:
        pipe.enable_model_cpu_offload()
        print(f"[start] VRAM {{vram_gb:.1f}} GB < 65 GB: pipe.enable_model_cpu_offload()", flush=True)

    globals()["_BANNER_PIPE"] = pipe
    globals()["_BANNER_MODEL_ID"] = model_id
    print("[start] Ready.", flush=True)
""".lstrip()


def _build_run_python(params: dict) -> str:
    payload_b64 = base64.b64encode(json.dumps(params, ensure_ascii=False).encode("utf-8")).decode("ascii")
    return f"""
import base64, json, os, random, time, torch
from PIL import Image

cfg = json.loads(base64.b64decode("{payload_b64}").decode("utf-8"))
pipe = globals().get("_BANNER_PIPE")
if pipe is None:
    raise RuntimeError("_BANNER_PIPE가 로드되지 않았습니다. 먼저 'start' 명령을 실행하세요.")

input_path = cfg["remote_input"]
if not os.path.exists(input_path):
    raise FileNotFoundError(f"입력 파일을 찾을 수 없습니다: {{input_path}}")

orig_img = Image.open(input_path)
orig_size = orig_img.size
input_rgb = orig_img.convert("RGB")
print(f"[run] Input: {{input_path}} ({{orig_size[0]}}x{{orig_size[1]}}, mode={{orig_img.mode}})", flush=True)

mode = cfg["mode"]
jp_text = cfg["jp"].strip()
ko_text = cfg["ko"].strip()
custom_prompt = cfg["prompt"].strip()

if custom_prompt:
    prompt = custom_prompt
elif mode == "replace_pair":
    prompt = (
        f"Replace the Japanese text '{{jp_text}}' with Korean text '{{ko_text}}', "
        "keeping the exact same typography style, color gradient, metallic/glow effects, "
        "outline, layout, characters, and background. Do not alter any non-text artwork."
    )
elif mode == "translate_all":
    prompt = (
        f"Translate all Japanese text in this game banner into natural Korean ('{{ko_text}}'), "
        "preserving the exact same font style, colors, effects, layout, characters, and background."
    )
else:
    prompt = (
        "Remove all Japanese text and captions from this banner and cleanly reconstruct "
        "the underlying background and artwork without leaving any artifacts."
    )

base_seed = random.randint(0, 2**31 - 1) if cfg["seed"] < 0 else int(cfg["seed"])
n_vars = max(1, int(cfg["variations"]))
stem = os.path.splitext(os.path.basename(input_path))[0]
out_dir = "/content/outputs"
os.makedirs(out_dir, exist_ok=True)

print(f"[run] Prompt: {{prompt}}", flush=True)
for i in range(n_vars):
    cur_seed = base_seed + i
    t0 = time.time()
    generator = torch.Generator(device="cuda").manual_seed(cur_seed)
    with torch.inference_mode():
        result = pipe(
            image=input_rgb,
            prompt=prompt,
            negative_prompt=" ",
            num_inference_steps=int(cfg["steps"]),
            true_cfg_scale=float(cfg["cfg"]),
            generator=generator,
        )
    out_img = result.images[0]
    if cfg["keep_size"] and out_img.size != orig_size:
        out_img = out_img.resize(orig_size, Image.Resampling.LANCZOS)
    out_path = os.path.join(out_dir, f"{{stem}}_seed{{cur_seed}}.png")
    out_img.save(out_path)
    print(f"[run] Done #{{i + 1}} seed={{cur_seed}} in {{time.time() - t0:.1f}}s -> {{out_path}}", flush=True)
    print(f"SAVED_REMOTE: {{out_path}}", flush=True)
""".lstrip()


def cmd_status(host: str) -> int:
    rc, _ = _run_ssh_zsh(
        host,
        "export PATH=/opt/homebrew/bin:$HOME/.local/bin:$PATH\ncolab usage\ncolab sessions\n",
        stream_output=True,
    )
    return rc


def cmd_start(host: str, gpu: str, session: str, model_id: str) -> int:
    q_session = shlex.quote(session)
    q_gpu = shlex.quote(gpu)
    start_py = _build_start_python(model_id)
    remote_script = f"""
export PATH=/opt/homebrew/bin:$HOME/.local/bin:$PATH
if ! colab sessions | grep -q {q_session}; then
  echo "[colab_banner_h100] Creating {gpu} session '{session}'..."
  colab new --gpu {q_gpu} -s {q_session}
fi
echo "[colab_banner_h100] Preparing {model_id} (bfloat16)..."
colab exec -s {q_session} --timeout 1800 <<'__COLAB_PY__'
{start_py}
__COLAB_PY__
"""
    rc, _ = _run_ssh_zsh(host, remote_script, stream_output=True)
    return rc


def cmd_run(args: argparse.Namespace) -> int:
    local_img = Path(args.image_path).resolve()
    if not local_img.is_file():
        print(f"ERROR: Image file not found: {local_img}", file=sys.stderr)
        return 1

    if not args.prompt.strip():
        if args.mode == "replace_pair" and (not args.jp.strip() or not args.ko.strip()):
            print("ERROR: --mode replace_pair requires both --jp and --ko (or provide --prompt).", file=sys.stderr)
            return 1
        if args.mode == "translate_all" and not args.ko.strip():
            print("ERROR: --mode translate_all requires --ko (or provide --prompt).", file=sys.stderr)
            return 1

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    fname = local_img.name
    mac_stage_path = f"{REMOTE_STAGE_DIR}/{fname}"
    colab_input_path = f"/content/inputs/{fname}"

    q_session = shlex.quote(args.session)
    q_stage_dir = shlex.quote(REMOTE_STAGE_DIR)
    q_mac_stage = shlex.quote(mac_stage_path)
    q_colab_input = shlex.quote(colab_input_path)

    rc, _ = _run_ssh_zsh(args.host, f"mkdir -p {q_stage_dir}\n", stream_output=False)
    if rc != 0:
        return rc

    print(f"[local] Uploading {local_img} -> {args.host}:{mac_stage_path}")
    rc = _run_local(["scp", str(local_img), f"{args.host}:{mac_stage_path}"])
    if rc != 0:
        return rc

    run_py = _build_run_python({
        "remote_input": colab_input_path,
        "mode": args.mode,
        "jp": args.jp,
        "ko": args.ko,
        "prompt": args.prompt,
        "steps": args.steps,
        "cfg": args.cfg,
        "seed": args.seed,
        "variations": args.variations,
        "keep_size": args.keep_size,
    })

    remote_script = f"""
export PATH=/opt/homebrew/bin:$HOME/.local/bin:$PATH
colab exec -s {q_session} --timeout 60 <<'__MK_INPUT__'
import os; os.makedirs('/content/inputs', exist_ok=True)
__MK_INPUT__
colab upload -s {q_session} {q_mac_stage} {q_colab_input}
colab exec -s {q_session} --timeout 600 <<'__COLAB_RUN__'
{run_py}
__COLAB_RUN__
"""
    rc, out = _run_ssh_zsh(args.host, remote_script, stream_output=True)
    if rc != 0:
        return rc

    remote_outputs = [m.strip() for m in SAVED_RE.findall(out) if m.strip()]
    if not remote_outputs:
        print("ERROR: No SAVED_REMOTE outputs found in Colab output.", file=sys.stderr)
        return 1

    for rpath in remote_outputs:
        rname = Path(rpath).name
        mac_out_path = f"{REMOTE_STAGE_DIR}/{rname}"
        dl_script = (
            "export PATH=/opt/homebrew/bin:$HOME/.local/bin:$PATH\n"
            f"colab download -s {q_session} {shlex.quote(rpath)} {shlex.quote(mac_out_path)}\n"
        )
        rc, _ = _run_ssh_zsh(args.host, dl_script, stream_output=True)
        if rc != 0:
            return rc
        local_out = out_dir / rname
        rc = _run_local(["scp", f"{args.host}:{mac_out_path}", str(local_out)])
        if rc != 0:
            return rc
        print(f"[local] Saved: {local_out}")

    return 0


def cmd_stop(host: str, session: str) -> int:
    q_session = shlex.quote(session)
    rc, _ = _run_ssh_zsh(
        host,
        f"export PATH=/opt/homebrew/bin:$HOME/.local/bin:$PATH\ncolab stop -s {q_session}\ncolab usage\n",
        stream_output=True,
    )
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(description="Headless Colab H100 BF16 banner translator via Mac mini")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show Colab compute units and active sessions")
    p_status.add_argument("--host", default=DEFAULT_HOST, help=f"SSH host alias (default: {DEFAULT_HOST})")

    p_start = sub.add_parser("start", help="Start Colab H100 session and load Qwen-Image-Edit BF16")
    p_start.add_argument("--gpu", default=DEFAULT_GPU, choices=["T4", "L4", "G4", "A100", "H100"], help=f"GPU type (default: {DEFAULT_GPU})")
    p_start.add_argument("--session", default=DEFAULT_SESSION, help=f"Colab session name (default: {DEFAULT_SESSION})")
    p_start.add_argument("--model", default=DEFAULT_MODEL, help=f"Hugging Face model ID (default: {DEFAULT_MODEL})")
    p_start.add_argument("--host", default=DEFAULT_HOST, help=f"SSH host alias (default: {DEFAULT_HOST})")

    p_run = sub.add_parser("run", help="Upload banner image, translate/edit on Colab, and download results")
    p_run.add_argument("image_path", help="Local Japanese banner image path")
    p_run.add_argument("--mode", default="replace_pair", choices=["replace_pair", "translate_all", "erase_only"])
    p_run.add_argument("--jp", default="", help="Original Japanese text on banner")
    p_run.add_argument("--ko", default="", help="Target Korean text")
    p_run.add_argument("--prompt", default="", help="Custom prompt (overrides --mode template)")
    p_run.add_argument("--steps", type=int, default=40, help="Inference steps (default: 40)")
    p_run.add_argument("--cfg", type=float, default=4.0, help="true_cfg_scale (default: 4.0)")
    p_run.add_argument("--seed", type=int, default=42, help="Base seed (-1 for random, default: 42)")
    p_run.add_argument("--variations", type=int, default=2, help="Number of seed variations (default: 2)")
    p_run.add_argument("--keep-size", action=argparse.BooleanOptionalAction, default=True, help="Resize output back to original dimensions (default: True)")
    p_run.add_argument("--out", default="build/out/banner_h100_test", help="Local output directory")
    p_run.add_argument("--session", default=DEFAULT_SESSION, help=f"Colab session name (default: {DEFAULT_SESSION})")
    p_run.add_argument("--host", default=DEFAULT_HOST, help=f"SSH host alias (default: {DEFAULT_HOST})")

    p_stop = sub.add_parser("stop", help="Stop Colab session")
    p_stop.add_argument("--session", default=DEFAULT_SESSION, help=f"Colab session name (default: {DEFAULT_SESSION})")
    p_stop.add_argument("--host", default=DEFAULT_HOST, help=f"SSH host alias (default: {DEFAULT_HOST})")

    args = parser.parse_args()
    if args.command == "status":
        return cmd_status(args.host)
    if args.command == "start":
        return cmd_start(args.host, args.gpu, args.session, args.model)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "stop":
        return cmd_stop(args.host, args.session)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
