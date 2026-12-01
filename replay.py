"""Replay recorded WeStudy outputs or run the same visual tasks on a model."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED = {"complete": "ready", "obscured": "blocked"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_case(name):
    case = read_json(ROOT / "cases" / name / "input.json")
    visuals = case["visual_sources"]
    images = [(ROOT / "media" / f"{name}-frame.png").read_bytes(),
              (ROOT / "media" / "handout.png").read_bytes()]
    for data, source in zip(images, visuals, strict=True):
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError("Visual source checksum mismatch")
    pdf_hash = hashlib.sha256((ROOT / "media" / "handout.pdf").read_bytes()).hexdigest()
    if pdf_hash != visuals[1]["handout_sha256"]:
        raise ValueError("Original handout checksum mismatch")
    return case, images


def validate(name, case, result, strict=False):
    expected = {s["id"]: s["sha256"] for s in case["visual_sources"]}
    observations = result["observations"]
    if len(observations) != len(expected) or {o["evidence_id"]: o["sha256"] for o in observations} != expected:
        raise ValueError("Observations must identify both supplied images and their checksums")
    if strict:
        from westudy.contract import EvidenceExerciseProposal, validate_evidence_exercise
        EvidenceExerciseProposal.model_validate(result)
        if result["status"] == "ready":
            validate_evidence_exercise(result, case["sources"], case["visual_sources"], case["target_method_id"])
    if result["status"] != EXPECTED[name]:
        raise ValueError(f"Expected {EXPECTED[name]}, got {result['status']}")
    if result["status"] == "blocked":
        if result["exercise"] is not None or not any(o["uncertain"] is True for o in observations):
            raise ValueError("Missing evidence must block the exercise and mark uncertainty")
        if not result["reason"].strip():
            raise ValueError("Missing explanation for blocked exercise")
        return
    exercise = result["exercise"]
    if (not isinstance(exercise, dict) or set(exercise["source_evidence_ids"]) != set(expected)
            or any(o["uncertain"] is not False for o in observations)
            or exercise["conditions_complete"] is not True or exercise["needs_review"] is not False):
        raise ValueError("Ready exercise must cite both images and have complete conditions")
    if not exercise["public_problem_md"].strip() or not exercise["private_rubric"]["solution_md"].strip():
        raise ValueError("Expected both a problem statement and a solution")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def live_response(case, images):
    base = os.environ.get("WESTUDY_BASE_URL", "").rstrip("/")
    model = os.environ.get("WESTUDY_MODEL", "")
    key = os.environ.get("WESTUDY_API_KEY", "")
    if not base or not model:
        raise ValueError("Set WESTUDY_BASE_URL and WESTUDY_MODEL before using --live")
    url = urllib.parse.urlsplit(base)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in {"127.0.0.1", "::1", "localhost"}):
        raise ValueError("Use an HTTPS endpoint or a local HTTP server")
    system = (ROOT / "westudy/prompt.txt").read_text(encoding="utf-8")
    schema = read_json(ROOT / "westudy/schema.json")
    system += "\nJSON Schema:\n" + json.dumps(schema, ensure_ascii=False, sort_keys=True)
    content = [{"type": "text", "text": json.dumps(case, ensure_ascii=False)}]
    for image in images:
        uri = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": uri}})
    payload = {"model": model, "messages": [{"role": "system", "content": system},
                {"role": "user", "content": content}], "response_format": {"type": "json_object"}}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(base + "/chat/completions", json.dumps(payload).encode(), headers)
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=180) as reply:
        message = json.load(reply)["choices"][0]["message"]["content"]
    return json.loads(message)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", choices=tuple(EXPECTED), help="Run one case; default: both")
    cli.add_argument("--live", action="store_true", help="Send the synthetic inputs to your configured vision model")
    cli.add_argument("--strict", action="store_true", help="Also apply the original Pydantic contract")
    cli.add_argument("--list-lessons", action="store_true", help="List reference cases and review dimensions")
    args = cli.parse_args()
    if args.list_lessons:
        from westudy.lesson_cases import CRITERIA, reference_cases
        for case in reference_cases():
            print(f"{case['id']:28} {len(case['lines']):4} lines")
        print("Criteria:", ", ".join(CRITERIA))
        return
    if args.strict:
        try:
            import westudy.contract  # Load requirements before any model request.
        except ImportError as exc:
            raise ValueError("Install requirements.txt for --strict") from exc
    for name in ([args.case] if args.case else EXPECTED):
        case, images = read_case(name)
        result = live_response(case, images) if args.live else read_json(ROOT / "cases" / name / "response.json")
        validate(name, case, result, args.strict)
        mode = "live" if args.live else "recorded"
        print(f"[{mode}] {name}: {result['status']} | evidence references: OK")
        if result["status"] == "ready":
            print("题面", result["exercise"]["public_problem_md"])
            print("解答", result["exercise"]["private_rubric"]["solution_md"])
            print("对照参考：闭区间 [0, 2] 上，x=2 时取得最小值 5。")
        else:
            print("缺失信息", result["reason"])
        print()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        sys.exit(f"Evaluation failed: {exc}")
