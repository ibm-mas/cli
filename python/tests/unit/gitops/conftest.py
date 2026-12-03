# *****************************************************************************
# Copyright (c) 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Fixtures for the ``mas gitops-bootstrap`` repository Secret tests.

The bash helpers are run in a subprocess against a fake ``oc`` executable that keeps a tiny Secret
store in a JSON file, and a ``jinjanate_commmon`` stand-in that renders templates with Jinja2.
Only the real ``jq`` binary is required.  Credentials used by the tests are dummy values.
"""

import base64
import json
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Optional

import pytest

MASCLI_DIR = Path(__file__).resolve().parents[4] / "image" / "cli" / "mascli"
BOOTSTRAP_FUNCTION = MASCLI_DIR / "functions" / "gitops_bootstrap"

FAKE_OC = textwrap.dedent("""\
    #!{python}
    import base64, json, os, sys, yaml

    args = sys.argv[1:]
    with open(os.environ["FAKE_OC_LOG"], "a") as log:
        log.write(" ".join(args) + "\\n")


    def load():
        with open(os.environ["FAKE_OC_STATE"]) as f:
            return json.load(f)


    def save(state):
        with open(os.environ["FAKE_OC_STATE"], "w") as f:
            json.dump(state, f)


    def opt(*flags):
        for flag in flags:
            if flag in args:
                return args[args.index(flag) + 1]
        return None


    def fail(message):
        sys.stderr.write(message + "\\n")
        sys.exit(1)


    def storeObject(state, obj):
        # Emulate the API server: stringData is merged over data (base64) and never stored
        data = obj.setdefault("data", {{}})
        for key, value in (obj.pop("stringData", None) or {{}}).items():
            data[key] = base64.b64encode(value.encode()).decode()
        state["counter"] += 1
        obj["metadata"]["resourceVersion"] = str(state["counter"])
        state["secrets"].setdefault(obj["metadata"]["namespace"], {{}})[obj["metadata"]["name"]] = obj


    def readFile():
        with open(opt("-f")) as f:
            return yaml.safe_load(f.read())


    command = args[0] if args else ""
    state = load()
    if command == "get" and args[1] == "secret":
        ns = opt("-n")
        secrets = state["secrets"].get(ns, {{}})
        if "-l" in args:
            if os.environ.get("FAKE_OC_FAIL_LIST"):
                fail("simulated failure listing secrets")
            key, value = opt("-l").split("=", 1)
            items = [s for s in secrets.values() if s["metadata"].get("labels", {{}}).get(key) == value]
            print(json.dumps({{"items": items}}))
        else:
            name = args[2]
            if name not in secrets:
                if "--ignore-not-found" in args:
                    sys.exit(0)
                fail("NotFound")
            if opt("-o") == "name":
                print("secret/" + name)
            else:
                print(json.dumps(secrets[name]))
                if os.environ.get("FAKE_OC_BUMP_ON_GET"):
                    # Simulate a concurrent modification after the Secret was read
                    state["counter"] += 1
                    secrets[name]["metadata"]["resourceVersion"] = str(state["counter"])
                    save(state)
    elif command == "create" and "--dry-run=client" in args:
        print(json.dumps(readFile()))
    elif command == "create":
        obj = readFile()
        if obj["metadata"]["name"] in state["secrets"].get(obj["metadata"]["namespace"], {{}}):
            fail("AlreadyExists")
        storeObject(state, obj)
        save(state)
        print("secret/" + obj["metadata"]["name"] + " created")
    elif command == "replace":
        obj = readFile()
        current = state["secrets"].get(obj["metadata"]["namespace"], {{}}).get(obj["metadata"]["name"])
        if current is None:
            fail("NotFound")
        if obj["metadata"].get("resourceVersion") != current["metadata"]["resourceVersion"]:
            fail("Conflict: the object has been modified")
        storeObject(state, obj)
        save(state)
        print("secret/" + obj["metadata"]["name"] + " replaced")
    else:
        fail("unsupported fake oc command: " + command)
    """)

FAKE_JINJANATE = textwrap.dedent("""\
    #!{python}
    import os, sys, jinja2

    template = jinja2.Template(open(sys.argv[1]).read())
    sys.stdout.write(template.render(**os.environ))
    """)


class BootstrapHarness:
    """Runs bash helpers from the gitops_bootstrap function file against a fake ``oc``."""

    def __init__(self, tmp_path: Path):
        self.tmpPath = tmp_path
        self.function = BOOTSTRAP_FUNCTION
        self.binDir = tmp_path / "bin"
        self.binDir.mkdir()
        self.statePath = tmp_path / "state.json"
        self.logPath = tmp_path / "oc.log"
        self.logPath.write_text("")
        self.statePath.write_text(json.dumps({"secrets": {}, "counter": 100}))
        for name, script in (("oc", FAKE_OC), ("jinjanate_commmon", FAKE_JINJANATE)):
            path = self.binDir / name
            path.write_text(script.format(python=sys.executable))
            path.chmod(0o755)

    @staticmethod
    def b64(value: str) -> str:
        """Return the base64 encoding of a string."""
        return base64.b64encode(value.encode()).decode()

    @staticmethod
    def repoSecret(
        name: str,
        url: str,
        namespace: str = "openshift-gitops",
        secretType: Optional[str] = "git",
        secretTypeLabel: str = "repository",
        data: Optional[dict] = None,
        labels: Optional[dict] = None,
        annotations: Optional[dict] = None,
    ) -> dict:
        """Build a Secret as returned by the API server (``data`` is base64 encoded)."""
        plain = {"url": url, "username": "old-user", "password": "old-password"}  # pragma: allowlist secret
        if secretType is not None:
            plain["type"] = secretType
        plain.update(data or {})
        metadata = {
            "name": name,
            "namespace": namespace,
            "labels": {"argocd.argoproj.io/secret-type": secretTypeLabel, **(labels or {})},
            "resourceVersion": "1",
            "uid": f"uid-{name}",
        }
        if annotations:
            metadata["annotations"] = annotations
        return {"apiVersion": "v1", "kind": "Secret", "metadata": metadata, "type": "Opaque", "data": {k: BootstrapHarness.b64(v) for k, v in plain.items()}}

    def seed(self, *secrets: dict) -> None:
        """Add Secrets to the fake cluster."""
        state = json.loads(self.statePath.read_text())
        for secret in secrets:
            state["secrets"].setdefault(secret["metadata"]["namespace"], {})[secret["metadata"]["name"]] = secret
        self.statePath.write_text(json.dumps(state))

    def secrets(self, namespace: str = "openshift-gitops") -> dict:
        """Return the raw Secrets of a namespace keyed by name."""
        return json.loads(self.statePath.read_text())["secrets"].get(namespace, {})

    def decoded(self, name: str, namespace: str = "openshift-gitops") -> dict:
        """Return the decoded ``data`` of a Secret."""
        return {k: base64.b64decode(v).decode() for k, v in self.secrets(namespace)[name].get("data", {}).items()}

    def calls(self) -> list:
        """Return the logged ``oc`` invocations (arguments only, never stdin or file contents)."""
        return self.logPath.read_text().splitlines()

    def writeCalls(self) -> list:
        """Return the logged ``oc`` invocations that can change the cluster."""
        return [c for c in self.calls() if c.startswith(("create -f", "replace", "delete", "apply")) and "--dry-run" not in c]

    def run(self, script: str = "gitops_bootstrap_ensure_repo_secret", env: Optional[dict] = None, path: Optional[str] = None):
        """Run a bash snippet after sourcing the function file and return the completed process."""
        environment = {
            "PATH": path if path is not None else f"{self.binDir}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            "TMPDIR": str(self.tmpPath),
            "CLI_DIR": str(MASCLI_DIR),
            "FAKE_OC_STATE": str(self.statePath),
            "FAKE_OC_LOG": str(self.logPath),
            "ARGOCLUSTER_NAMESPACE": "openshift-gitops",
        }
        environment.update(env or {})
        return subprocess.run(["bash", "-c", f'source "{BOOTSTRAP_FUNCTION}"; {script}'], env=environment, capture_output=True, text=True)


@pytest.fixture
def harness(tmp_path):
    """Provide a bootstrap harness backed by an empty fake cluster."""
    return BootstrapHarness(tmp_path)
