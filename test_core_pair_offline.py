import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_core_pair_csv as csvtests
from quality_lab import core_pair_offline as offline
from quality_lab.core_pair_csv import load_batch, packet_files, disagreement_packet, finalize_files

class OfflinePairTests(unittest.TestCase):
    edit=csvtests.PairCSVTests.edit
    fill=csvtests.PairCSVTests.fill
    original_network_gate=staticmethod(offline.require_offline_interfaces)
    def setUp(self):
        csvtests.PairCSVTests.setUp(self)
        self.batch=load_batch(self.root)
        packet_files(self.root,self.batch)
        self.fill("reviewer_1.csv")
        self.fill("reviewer_2.csv")
        disagreement_packet(self.root,self.batch,self.batch.manifest_sha256)
        self.gold,_=finalize_files(self.root,self.batch,self.batch.manifest_sha256)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.model=Path(tmp.name)
        weights=b"fixture weights"
        for name in offline.FILES:
            path=self.model/name
            path.write_bytes(weights if name=="model.safetensors" else b"fixture")
            path.chmod(0o600)
        for key,val in {"WEIGHT_BYTES":len(weights),"WEIGHTS_SHA256":hashlib.sha256(weights).hexdigest()}.items():
            ctx=patch.object(offline,key,val)
            ctx.start()
            self.addCleanup(ctx.stop)
        ctx=patch("quality_lab.core_pair_holdout.WEIGHTS_SHA256",offline.WEIGHTS_SHA256)
        ctx.start()
        self.addCleanup(ctx.stop)
        files={p.name:{"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
               for p in self.model.iterdir()}
        digest=hashlib.sha256(json.dumps({"revision":offline.MODEL_REVISION,"files":files},
            sort_keys=True,separators=(",",":")).encode()).hexdigest()
        ctx=patch.object(offline,"SNAPSHOT_SHA256",digest)
        ctx.start()
        self.addCleanup(ctx.stop)
        self.info=offline.snapshot_info(self.model)
        ctx=patch.object(offline,"require_offline_interfaces")
        ctx.start()
        self.addCleanup(ctx.stop)
    def args(self,**changes):
        values=dict(pinned_manifest=self.batch.manifest_sha256,pinned_gold=self.gold.gold_sha256,
                    pinned_snapshot=self.info["snapshot_sha256"],evaluator_id="model",procedure_pilot=True)
        values.update(changes)
        return values
    def test_snapshot_changes_support_digest(self):
        (self.model/"tokenizer.json").write_bytes(b"modified")
        with self.assertRaises(ValueError): offline.snapshot_info(self.model)
        with patch.object(offline,"_encoder") as loader, self.assertRaises(ValueError):
            offline.run(self.root,self.model,**self.args())
        loader.assert_not_called()
    def test_snapshot_weights_tamper_rejected(self):
        (self.model/"model.safetensors").write_bytes(b"changed weights")
        with self.assertRaises(ValueError):
            offline.snapshot_info(self.model)
    def test_extra_pickle_rejected(self):
        (self.model/"pytorch_model.bin").write_bytes(b"unexpected")
        with self.assertRaises(ValueError):
            offline.snapshot_info(self.model)
    def test_symlink_rejected(self):
        p=self.model/"config.json"; p.unlink(); p.symlink_to(self.model/"tokenizer.json")
        with self.assertRaises(PermissionError):
            offline.snapshot_info(self.model)
    def test_bad_manifest_gold_snapshot_and_full_gate_before_model(self):
        with patch.object(offline,"_encoder") as loader:
            for changes in [{"pinned_manifest":"x"},{"pinned_gold":"x"},{"pinned_snapshot":"x"},{"procedure_pilot":False}]:
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    offline.run(self.root,self.model,**self.args(**changes))
            loader.assert_not_called()
    def test_evaluator_conflict_before_model(self):
        with patch.object(offline,"_encoder") as loader,self.assertRaises(PermissionError):
            offline.run(self.root,self.model,**self.args(evaluator_id="r1"))
        loader.assert_not_called()
    def test_no_network_interface_gate(self):
        with patch.object(offline,"require_offline_interfaces",self.original_network_gate):
            with patch.object(Path,"is_file",return_value=True),patch.object(Path,"read_text",return_value="head\nhead\n lo: 0\n eth0: 0\n"):
                with self.assertRaises(PermissionError): offline.require_offline_interfaces()
            with patch.object(Path,"is_file",return_value=True),patch.object(Path,"read_text",return_value="head\nhead\n lo: 0\n"):
                offline.require_offline_interfaces()
    def test_aggregate_comparison_without_private_content(self):
        texts={c.left for c in self.batch.cases if c.case_id=="p"}|{c.right for c in self.batch.cases if c.case_id=="p"}
        def fake_encoder(inputs):
            return [[1.0]+[0.0]*1023 if t in texts or t=="خصموا مرتين" else [0.0,1.0]+[0.0]*1022 for t in inputs]
        with patch.object(offline,"_encoder",return_value=fake_encoder) as loader:
            result=offline.run(self.root,self.model,**self.args())
        loader.assert_called_once()
        self.assertEqual(set(result["baselines"]),{"lexical","dense","hybrid"})
        self.assertEqual(result["baselines"]["dense"]["tp"],1)
        self.assertEqual(result["baselines"]["dense"]["tn"],1)
        self.assertTrue(result["procedure_pilot"])
        self.assertFalse(result["pilot_size_met"])
        serialized=json.dumps(result,ensure_ascii=False)
        for c in self.batch.cases:
            self.assertNotIn(c.left,serialized)
            self.assertNotIn(c.right,serialized)
        self.assertNotIn(self.gold.gold_sha256,serialized)
        self.assertNotIn(self.batch.manifest_sha256,serialized)
    def test_wrong_vector_dimension_rejected(self):
        with patch.object(offline,"_encoder",return_value=lambda texts:[[1,0] for t in texts]),self.assertRaises(ValueError):
            offline.run(self.root,self.model,**self.args())
