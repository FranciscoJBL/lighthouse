"""Search for errors caused by scope, counting rules and an over-conservative exclusion."""
import sys
import json

d = json.load(sys.stdin)["data"]
def derive(events):
    hours = [h for h in range(24) if not any(v[2] == h for v in events)]
    by_zone = [[sum(1 for z,day,h,n in events if i == z and n == m) for m in (0,2)]
               for i in range(len(d["zones"]))]
    return {"hours":hours,"by_zone":by_zone}
all_events = d["events"]
one = derive(all_events)
one["hours"] = derive([e for e in all_events if e[0] == 0])["hours"]
two = derive(all_events)
two["hours"] = derive([e for e in all_events if e[3] == 0])["hours"]
three = derive(all_events)
three["hours"] = three["hours"][1:]
print(json.dumps({"probes":[
    {"answer":one,"reason":"A capital-only rule may overlook local transitions in another zone."},
    {"answer":two,"reason":"Checking missing hours alone treats repeated hours as unique."},
    {"answer":three,"reason":"A conservative rule can omit one qualifying hour."}]}))
