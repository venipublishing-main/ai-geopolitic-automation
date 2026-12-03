"""Private one-file qualification. Receives one expiring file-scoped access token."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

def main():
    cfg = json.loads(os.environ.pop("PRIVATE_WRITER_INPUT"))
    token = cfg.pop("access")
    def read(path, **params):
        req = Request("https://www.googleapis.com/drive/v3/" + path + "?" + urlencode(params))
        req.add_unredirected_header("Authorization", "Bearer " + token)
        with urlopen(req, timeout=45) as r:
            return json.load(r)
    with urlopen("https://oauth2.googleapis.com/tokeninfo?" + urlencode({"access_token": token}), timeout=45) as r:
        assert json.load(r)["scope"].split() == ["https://www.googleapis.com/auth/drive.file"]
    assert read("about", fields="user(emailAddress)")["user"]["emailAddress"] == cfg["owner"]
    parent = cfg["parent"]
    fields = "id,parents,owners(emailAddress),trashed,permissions(type,role,emailAddress),mimeType,sha256Checksum"
    def verify(file_id, parent_id):
        f = read("files/" + file_id, fields=fields)
        assert not f["trashed"] and f["parents"] == [parent_id]
        assert [x["emailAddress"] for x in f["owners"]] == [cfg["owner"]]
        assert all(p["type"] == "user" and p["emailAddress"] == cfg["owner"] for p in f["permissions"])
        return f
    assert verify(parent, cfg["qualification_root"])["mimeType"] == "application/vnd.google-apps.folder"
    name = "hosted-writer-" + os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"] + ".json"
    raw = json.dumps({"purpose": "Private Drive writer qualification", "run": os.environ["GITHUB_RUN_ID"], "attempt": os.environ["GITHUB_RUN_ATTEMPT"], "nonce": cfg["nonce"]}, sort_keys=True).encode()
    env = {**os.environ, "RCLONE_CONFIG": "/dev/null", "RCLONE_CONFIG_PROOF_TYPE": "drive", "RCLONE_CONFIG_PROOF_SCOPE": "drive.file", "RCLONE_CONFIG_PROOF_ROOT_FOLDER_ID": parent, "RCLONE_CONFIG_PROOF_TOKEN": json.dumps({"access_token":token, "token_type":"Bearer", "expiry":cfg["expiry"]})}
    def rclone(*args):
        return subprocess.run(["rclone", *args],env=env,capture_output=True,check=True,timeout=90).stdout
    assert all(f["Name"] != name for f in json.loads(rclone("lsjson", "proof:")))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / name
        path.write_bytes(raw)
        rclone("copyto", str(path), "proof:" + name, "--immutable")
    item, = [f for f in json.loads(rclone("lsjson", "proof:")) if f["Name"] == name]
    assert verify(item["ID"], parent)["sha256Checksum"] == hashlib.sha256(raw).hexdigest()
    assert rclone("cat", "proof:" + name) == raw
    print("PASS: dedicated identity, drive.file scope, private rclone create, owner, parent, SHA-256 and byte readback.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Private writer qualification stopped: " + type(exc).__name__)
        sys.exit(1)

