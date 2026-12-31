"""Read PVPROG GitHub CI/release status using the configured Git credential helper."""

import argparse
import json
import os
import subprocess
import sys

import requests

REPO = "markusforsterhtlwy/pvprog"


def get(path, *, raw=False):
    result = subprocess.run(
        ["git", "-c", "credential.interactive=false", "credential", "fill"],
        input=f"protocol=https\nhost=github.com\npath={REPO}.git\n\n",
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
    )
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if fields.get("password"):
        headers["Authorization"] = "Bearer " + fields["password"]
    endpoint = f"https://api.github.com/repos/{REPO}" + ("/" + path if path else "")
    response = requests.get(endpoint, headers=headers, timeout=(10, 30))
    # Never print credentials, response headers, signed redirect URLs or raw error bodies.
    if response.status_code != 200:
        raise RuntimeError(f"GitHub API returned HTTP {response.status_code}")
    return response.content if raw else response.json()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag")
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--job-id", type=int, help="Read the last part of a completed job log")
    parser.add_argument("--repository", action="store_true", help="Read repository visibility")
    args = parser.parse_args()
    if args.repository:
        data = get("")
        print(
            json.dumps(
                {
                    key: data.get(key)
                    for key in ("full_name", "private", "visibility", "default_branch", "html_url")
                }
            )
        )
    elif args.job_id:
        log = get(f"actions/jobs/{args.job_id}/logs", raw=True).decode(
            "utf-8-sig", errors="replace"
        )
        print("\n".join(log.splitlines()[-160:]))
    elif args.tag:
        data = get("releases/tags/" + args.tag)
        print(
            json.dumps(
                {key: data.get(key) for key in ("tag_name", "html_url", "draft", "published_at")}
            )
        )
        print(
            json.dumps([{"name": asset["name"], "size": asset["size"]} for asset in data["assets"]])
        )
    elif args.run_id:
        data = get(f"actions/runs/{args.run_id}/jobs?per_page=100")
        print(
            json.dumps(
                [
                    {
                        "name": job["name"],
                        "conclusion": job["conclusion"],
                        "status": job["status"],
                        "url": job["html_url"],
                        "steps": [
                            {"name": step["name"], "conclusion": step["conclusion"]}
                            for step in job.get("steps", [])
                        ],
                    }
                    for job in data["jobs"]
                ]
            )
        )
    else:
        data = get("actions/runs?per_page=8")
        print(
            json.dumps(
                [
                    {
                        key: run.get(key)
                        for key in ("id", "name", "head_sha", "status", "conclusion", "html_url")
                    }
                    for run in data["workflow_runs"]
                ]
            )
        )
