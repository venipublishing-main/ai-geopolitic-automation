"""Read and stage an isolated Drive replay. No publication or upload code."""
import hashlib
import json
import os
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from src import auto_release,threads_media,instagram_media,reel_media,video_media,auto_video_release

def check():
    env=os.environ
    day=date.fromisoformat(env["M5_DATE"]);episode=env["M5_EPISODE"]
    root=env["M5_ROOT"];archive=env["M5_ARCHIVE"];fixture_archive=env["AI_GEOPOLITIC_ARCHIVE_FOLDER_ID"]
    assert archive!=fixture_archive
    remote=env["AI_GEO_RCLONE_REMOTE"]+":"
    def list_dirs(parent):
        result=subprocess.run(["rclone","lsjson",remote,"--drive-root-folder-id",parent,"--dirs-only","--no-modtime"],capture_output=True,check=True,timeout=100)
        return json.loads(result.stdout)
    if env.get("M5_READER_MODE")!="fixture-only":
        assert any(e["ID"]==archive and e["Name"]=="History - Episode List" for e in list_dirs(root))
        assert any(e["ID"]==env["M5_ORIGINAL_EPISODE_COPY"] for e in list_dirs(archive))
    plan=auto_release.detect_ready(day)
    assert plan and plan["episode"]==episode and plan["archive_folder_id"]==env["M5_FIXTURE"]
    actual=threads_media._read_json(episode+"_PUBLISH_HANDOFF.json",plan["archive_folder_id"],100000)
    assert actual.get("qualification_only") is True and actual.get("publication_authorized") is False
    raw=threads_media.safe_rclone("cat",remote+episode+"_PUBLISH_HANDOFF.json",plan["archive_folder_id"],limit=100000)
    assert hashlib.sha256(raw).hexdigest()==env["M5_HANDOFF_SHA"]
    p,caption,inventory=threads_media.read_approved_archive(episode,day.isoformat())
    reel,reel_caption=reel_media.read_reel_archive(episode,day.isoformat())
    repo_root=Path(__file__).resolve().parent.parent
    receipts={}
    for surface in ("instagram","threads",*auto_video_release.SURFACES):
        path=repo_root/"publisher_state"/(surface+"-"+episode.lower()+"-"+day.strftime("%Y%m%d")+".json")
        r=json.loads(path.read_text(encoding="utf-8"))
        assert r["episode"]==episode and r.get("status","").startswith("PUBLISHED")
        receipts[surface]=hashlib.sha256(path.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="aig-private-stage-") as scratch:
        work=Path(scratch)
        t=threads_media.stage_archive(p,caption,inventory,work/"threads")
        i=instagram_media.stage(p,caption,inventory,work/"instagram")
        v=video_media.stage_video(reel,reel_caption,work/"video")
        video_media.verify_reusable_stage(reel,reel_caption,work/"video")
        assert len(t["media"])==len(i["media"])==10 and not (t["published"] or i["published"] or v["published"])
        assert [x["sha256"] for x in t["media"]]==[x["sha256"] for x in i["media"]]
        assert len(v["source_frames"])==6 and abs(v["video"]["duration_seconds"]-18)<0.1 and v["audio_master_sha256"]==reel_media.SONORA_MASTER_SHA256
        return dict(status="PASS",verifiedHandoff=True,instagramImages=10,threadsImages=10,videoFrames=6,videoSeconds=18,videoSHA=v["video"]["sha256"],audioSHA=v["audio_master_sha256"],priorReceipts=receipts,published=False)
if __name__=="__main__":
    try:
        result=check()
        if os.environ.get("M5_LOCAL_RESULT"):
            Path(os.environ["M5_LOCAL_RESULT"]).write_text(json.dumps(result,indent=2),encoding="utf-8")
        print("PASS: authenticated handoff, 10+10 staged slides, six-frame 18-second video, locked audio and five prior receipts. No publication.")
    except Exception as exc:
        if os.environ.get("M5_LOCAL_RESULT"):raise
        print("Private publisher qualification failed ("+type(exc).__name__+").")
        raise SystemExit(1)
