"""Read one hash-pinned private qualification episode and stage locally."""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode


def main():
    settings = json.loads(os.environ.pop("PRIVATE_PACKET_INPUT"))
    access = settings.pop("access")
    def get(path, **params):
        req = Request("https://www.googleapis.com/drive/v3/" + path + "?" + urlencode(params))
        req.add_unredirected_header("Authorization", "Bearer " + access)
        with urlopen(req, timeout=60) as response:
            return response.read()
    assert json.loads(get("about", fields="user(emailAddress)"))["user"]["emailAddress"] == settings["owner"]
    with urlopen("https://oauth2.googleapis.com/tokeninfo?" + urlencode({"access_token":access}), timeout=30) as r:
        assert json.load(r)["scope"].split() == ["https://www.googleapis.com/auth/drive.readonly"]
    def check_meta(fid, parent):
        j = json.loads(get("files/" + fid, fields="parents,owners(emailAddress),trashed"))
        assert not j["trashed"] and j["parents"] == [parent] and [v["emailAddress"] for v in j["owners"]] == [settings["owner"]]
    check_meta(settings["packet"], settings["privateRoot"])
    check_meta(settings["folder"], settings["packet"])
    for rec in settings["records"]:
        check_meta(rec["id"], settings["folder"])
        assert hashlib.sha256(get("files/" + rec["id"], alt="media")).hexdigest() == rec["sha256"]
    handoff = json.loads(get("files/" + settings["handoff"], alt="media"))
    assert handoff["qualification_only"] is True and handoff["publication_authorized"] is False
    assert handoff["archive_folder_id"] == settings["folder"]
    os.environ.update(AI_GEOPOLITIC_ARCHIVE_FOLDER_ID=settings["packet"], AI_GEO_RCLONE_REMOTE="private_reader", RCLONE_CONFIG="/dev/null", RCLONE_CONFIG_PRIVATE_READER_TYPE="drive", RCLONE_CONFIG_PRIVATE_READER_TOKEN=json.dumps({"access_token":access,"token_type":"Bearer","expiry":settings["expiry"]}))
    from src import threads_media, instagram_media, reel_media, video_media
    day, episode = handoff["production_date_sast"], handoff["episode_id"]
    p, caption, files = threads_media.read_approved_archive(episode, day)
    reel, reel_caption = reel_media.read_reel_archive(episode, day)
    assert p["archive_folder_id"] == reel["archive_folder_id"] == settings["folder"]
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        th = threads_media.stage_archive(p, caption, files, work/"threads")
        ig = instagram_media.stage(p, caption, files, work/"instagram")
        video = video_media.stage_video(reel, reel_caption, work/"video")
        video_media.verify_reusable_stage(reel, reel_caption, work/"video")
        assert len(ig["media"]) == len(th["media"]) == 10
        assert [v["sha256"] for v in th["media"]] == [v["sha256"] for v in ig["media"]]
        assert len(video["source_frames"]) == 6 and abs(video["video"]["duration_seconds"]-18)<0.1
        assert video["audio_master_sha256"] == reel_media.SONORA_MASTER_SHA256
        assert all(i["published"] is False for i in (th,ig,video))
    print("PASS: dedicated reader, exact private handoff and QC, two carousel stages, six frames, 18-second video and locked soundtrack. No publication.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Stopped during private packet verification: " + type(exc).__name__)
        sys.exit(1)

