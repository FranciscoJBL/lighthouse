"""Reverse the extraction. Classify every naive wall label through pytz, with strict localization."""
from datetime import datetime, timedelta
import json
import sys
import pytz

msg = json.load(sys.stdin)
d, a = msg["data"], msg["answer"]
if pytz.OLSON_VERSION != d["release"]:
    raise RuntimeError("Mismatched IANA releases")
start = datetime.strptime(str(d["first"]),"%Y%m%d")
end = datetime.strptime(str(d["last"]),"%Y%m%d")+timedelta(days=1)
total = 0
recovered, counts = [], []
for z,key in enumerate(d["zones"]):
    zone = pytz.timezone(key)
    missing = repeated = 0
    t = start
    while t < end:
        try:
            zone.localize(t, is_dst=None)
        except pytz.NonExistentTimeError:
            recovered.append([z,int(t.strftime("%Y%m%d")),t.hour,0])
            missing += 1
        except pytz.AmbiguousTimeError:
            recovered.append([z,int(t.strftime("%Y%m%d")),t.hour,2])
            repeated += 1
        total += 1
        t += timedelta(hours=1)
    counts.append([missing,repeated])
hours = [h for h in range(24) if not any(e[2] == h for e in recovered)]
ok = recovered == d["events"] and a == {"hours":hours,"by_zone":counts}
print(json.dumps({"accept":ok, "reason":f"Strict local-time classification with pytz checked {total:,} labels. It recovered {len(recovered)} exceptions. Exact agreement with the recorded events and answer: {ok}."}))
