"""Run publisher qualification in Actions with no social inputs or write scopes on GitHub."""
import json,os,subprocess,sys
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from datetime import datetime,timedelta,timezone
def main():
    cfg=json.loads(os.environ.pop("M5_SETTINGS"))
    env=os.environ.copy()
    cid=env.pop("OAUTH_CLIENT");csecret=env.pop("OAUTH_CLIENT_SECRET")
    # The live reader is only a transitional fixture reader. A dedicated
    # environment-scoped grant supersedes it once separately consented.
    token=json.loads(env.pop("M5_READER") or env.pop("BRIDGE_READER"))
    env.pop("BRIDGE_READER",None)
    data=urlencode(dict(client_id=cid,client_secret=csecret,grant_type="refresh_token",refresh_token=token["refresh_token"])).encode()
    with urlopen(Request("https://oauth2.googleapis.com/token",data=data),timeout=45) as r:access=json.load(r)
    req=Request("https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)")
    req.add_unredirected_header("Authorization","Bearer "+access["access_token"])
    with urlopen(req,timeout=45) as r:email=json.load(r)["user"]["emailAddress"]
    assert email==cfg["reader"]
    if cfg["mode"]=="destination":
        assert access["scope"].split()==["https://www.googleapis.com/auth/drive.readonly"]
    token={"access_token":access["access_token"],"token_type":"Bearer","expiry":(datetime.now(timezone.utc)+timedelta(seconds=access["expires_in"]-60)).isoformat()}
    # Downstream rclone receives an expiring token only.
    env.update(cfg["inputs"])
    env.update(M5_READER_MODE=cfg["mode"],RCLONE_CONFIG="/dev/null",RCLONE_CONFIG_AIG_M5_TYPE="drive",RCLONE_CONFIG_AIG_M5_TOKEN=json.dumps(token),AI_GEO_RCLONE_REMOTE="aig_m5")
    result=subprocess.run([sys.executable,"-m","src.m5_private_qualification"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=1600)
    if result.returncode:raise ValueError("publisher-validation")
    print("PASS: Google identity, authenticated handoff, carousel stages, video stage and five duplicate receipts. No publication.")
if __name__=="__main__":
    try:main()
    except Exception as e:
        print("Qualification stopped: "+type(e).__name__);sys.exit(1)
