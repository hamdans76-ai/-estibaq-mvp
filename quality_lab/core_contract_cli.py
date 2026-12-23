"""Private offline contract parity workflow. No inference or release action."""
import argparse
import json
from quality_lab.core_pair_csv import private_dir,private_read,rows,write_csv
from quality_lab.core_urgency_cli import load_batch,_read_json
from quality_lab.core_contract_parity import (Context,Result,freeze_manifest,private_inputs,
                                              freeze_capture,compare)

CONTEXT_FIELDS=("case_id","source","location")
INPUT_FIELDS=("case_id","text","source","location","input_sha256")


def _capture(root,manifest,pin,arm,steward):
    data=_read_json(root,f"{arm}_contract.json")
    if (type(data) is not dict or set(data)!={"engine_sha","capture_ref","origin","rows"}
            or type(data["rows"]) is not list):
        raise ValueError("invalid capture file")
    raw=tuple(Result(**r) for r in data["rows"])
    return freeze_capture(manifest,pin,arm,raw,steward=steward,engine_sha=data["engine_sha"],
                          capture_ref=data["capture_ref"],origin=data["origin"])


def execute(directory,command,*,candidate,urgency_pin,manifest_pin=None,
            legacy_pin=None,candidate_pin=None):
    root=private_dir(directory)
    batch,steward=load_batch(root)
    manifest=freeze_manifest(batch,urgency_pin,tuple(Context(**r) for r in rows(
                             private_read(root,"contract_contexts.csv"),CONTEXT_FIELDS)),
                             steward=steward,candidate_sha=candidate)
    if command=="manifest":
        packet=private_inputs(batch,urgency_pin,manifest,manifest.sha256,steward=steward)
        write_csv(root,"private_contract_inputs.csv",INPUT_FIELDS,packet)
        return {"cases":len(packet),"contract_manifest_sha256":manifest.sha256,
                "status":"awaiting_private_captures"}
    if manifest_pin!=manifest.sha256:
        raise ValueError("manifest pin mismatch")
    if command in ("legacy","candidate"):
        cap=_capture(root,manifest,manifest_pin,command,steward)
        return {"arm":command,"capture_sha256":cap.sha256,"cases":len(cap.results),
                "status":"capture_origin_unverified"}
    if command=="compare":
        old=_capture(root,manifest,manifest_pin,"legacy",steward)
        new=_capture(root,manifest,manifest_pin,"candidate",steward)
        return compare(manifest,manifest_pin,old,legacy_pin,new,candidate_pin,steward=steward)
    raise ValueError("invalid command")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory")
    p.add_argument("command",choices=("manifest","legacy","candidate","compare"))
    p.add_argument("--candidate",required=True)
    p.add_argument("--urgency-pin",required=True)
    for name in ("manifest-pin","legacy-pin","candidate-pin"):
        p.add_argument("--"+name)
    try:
        result=execute(**vars(p.parse_args()))
    except (ValueError,TypeError,KeyError,AttributeError,OSError,OverflowError,RecursionError):
        p.exit(2,"Private contract comparison refused input; check pins, roles and schema.\n")
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))


if __name__=="__main__":
    main()
