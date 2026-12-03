"""Resumable ChatGPT Space setup; only connected host tools perform writes."""
import hashlib
import json
import re
import sys
from pathlib import Path
BLUEPRINT=json.loads((Path(__file__).resolve().parents[1]/"references/space.json").read_text())

def job_creation_key(root_page_id,canonical_identity):
    """One stable key per Space and canonical job identity, not per batch."""
    for value in (root_page_id,canonical_identity):
        if not isinstance(value,str) or not value or value!=value.strip() or len(value)>4096 or any(ord(c)<32 for c in value):
            raise ValueError("Retain the real root Page ID and canonical job identity")
    if "://" in root_page_id or root_page_id.startswith("page_space_"):
        raise ValueError("Use root_page_id, not a Space ID or URL")
    payload=json.dumps([root_page_id,canonical_identity],ensure_ascii=False,separators=(",",":"))
    return "job-watch.job."+hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_calls(state):
    if state.get("fresh_build") is not True:
        raise ValueError("Read and reconcile existing Space structure instead")
    space=state.get("space")
    if not space:
        if state.get("space_creation_uncertain"):
            raise ValueError("List Spaces to reconcile uncertain creation before retrying")
        return [{"tool":"chatgpt_space_create_space","arguments":{"name":state.get("name",BLUEPRINT["home"])}}]
    root=space.get("root_page_id")
    if not root:
        raise ValueError("Retain actual returned root_page_id")
    if state.get("private_verified") is not True:
        return [{"tool":"chatgpt_space_read_page","arguments":{"page_id":root}},
                {"tool":"chatgpt_space_get_page_sharing","arguments":{"page_id":root}}]
    key=state.get("creation_key","")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,150}",key):
        raise ValueError("Keep a unique private creation_key across retries")
    pages=state.get("pages",{})
    if not isinstance(pages,dict):
        raise ValueError("Retain returned child Page objects by name")
    identities={root}
    for name,page in pages.items():
        if name not in BLUEPRINT["children"] or not isinstance(page,dict):
            raise ValueError("Reconcile unexpected child Page metadata")
        identity=page.get("id")
        if not isinstance(identity,str) or not identity.strip() or identity != identity.strip():
            raise ValueError("Retain each actual returned child Page id")
        if identity in identities:
            raise ValueError("Root and child Page identities must be distinct")
        identities.add(identity)
    for index,name in enumerate(BLUEPRINT["children"]):
        if not state.get("pages",{}).get(name):
            return [{"tool":"chatgpt_space_create_page","arguments":{
                "parent_page_id":root,"title":name,"idempotency_key":key+":page:"+str(index),
                "initial_blocks":["此頁隨本次 Job Watch 更新；個人條件與追蹤資料保留於私人 Space。"]}}]
    return []

if __name__=="__main__":
    try:
        print(json.dumps(build_calls(json.load(sys.stdin)),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError) as error:
        sys.exit(str(error))
