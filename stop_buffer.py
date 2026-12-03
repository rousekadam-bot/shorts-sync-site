"""Jednorázově: smaže z Bufferu naplánované (ještě nevydané) TikTok příspěvky."""
import os, json, requests
KEY = os.environ["BUFFER_API_KEY"]
IDS = ["6b0ea52e9e1db24696434763", "6b0ea56bd5b3e86c016685a5"]   # vtm-dil8, vtm-dil9

def gql(q, v=None):
    r = requests.post("https://api.buffer.com", json={"query": q, "variables": v or {}},
                      headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}, timeout=60)
    return r.status_code, r.text[:800]

for pid in IDS:
    for q in ['mutation($i: DeletePostInput!) { deletePost(input: $i) { __typename } }']:
        print(pid, gql(q, {"i": {"id": pid}}))
