import csv,json,os,tempfile,unittest
from pathlib import Path
from quality_lab.core_pair_csv import *

class PairCSVTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=private_dir(self.tmp.name)
        conf=dict(tenant="lab",steward_id="steward",reviewer_ids=["r1","r2"],
                  adjudicator_id="adj",model_author_ids=["model"],independent_human_synthetic_only=True)
        fd=os.open(self.root/"config.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:json.dump(conf,f)
        pairs=[dict(case_id="p",left="الشحنة تأخرت اليوم",right="التوصيل تأخر امس",left_group="g1",right_group="g2",source_ref="fixture",author_id="author",rights_confirmed="true"),
               dict(case_id="n",left="خصموا مرتين",right="الدعم لم يرد اليوم",left_group="g3",right_group="g4",source_ref="fixture",author_id="author",rights_confirmed="true")]
        write_csv(self.root,"pairs.csv",PAIR_FIELDS,pairs)
        write_csv(self.root,"exclusions.csv",EXCLUSION_FIELDS,[dict(partition=p,case_id=p,group_id=p,text="نص سابق "+p) for p in ["training","development","prior_evaluation"]])
    def edit(self,name,fields,change):
        path=self.root/name
        data=rows(path,fields)
        change(data)
        path.unlink()
        write_csv(self.root,name,fields,data)
    def fill(self,name,alternate=False):
        def apply(data):
            for r in data:
                if r["case_id"]=="p":
                    r.update(left_issue="delivery_delay",right_issue="delivery_delay",relation="same_issue")
                    if alternate:r.update(right_issue="",relation="uncertain")
                else:r.update(left_issue="double_charge",right_issue="support_no_response",relation="different_issue")
        self.edit(name,REVIEW_FIELDS,apply)
    def test_prepare_blind_private(self):
        b=load_batch(self.root); packet_files(self.root,b)
        data=rows(self.root/"reviewer_1.csv",REVIEW_FIELDS)
        self.assertEqual(len(data),2)
        self.assertEqual(data[0]["relation"],"")
        self.assertEqual((self.root/"reviewer_1.csv").stat().st_mode & 0o777,0o600)
    def test_complete_agreement(self):
        b=load_batch(self.root);packet_files(self.root,b)
        self.fill("reviewer_1.csv");self.fill("reviewer_2.csv")
        self.assertEqual(disagreement_packet(self.root,b,b.manifest_sha256)["disagreements"],0)
        _,m=finalize_files(self.root,b,b.manifest_sha256)
        self.assertEqual(m["review_submissions"],4);self.assertFalse(m["pilot_size_met"])
        self.assertEqual(m["exact_agreement"],1)
    def test_disagreement_adjudication(self):
        b=load_batch(self.root);packet_files(self.root,b)
        self.fill("reviewer_1.csv");self.fill("reviewer_2.csv",True)
        self.assertEqual(disagreement_packet(self.root,b,b.manifest_sha256)["disagreements"],1)
        with self.assertRaises(ValueError):
            finalize_files(self.root,b,b.manifest_sha256)
        self.edit("adjudication.csv",GOLD_FIELDS,lambda d:d[0].update(left_issue="delivery_delay",right_issue="delivery_delay",relation="same_issue"))
        _,m=finalize_files(self.root,b,b.manifest_sha256)
        self.assertEqual(m["exact_agreement"],.5)
    def test_missing_reviews_blocked(self):
        b=load_batch(self.root);packet_files(self.root,b)
        self.fill("reviewer_1.csv")
        with self.assertRaises(ValueError):
            disagreement_packet(self.root,b,b.manifest_sha256)
    def test_changed_packet_blocked(self):
        b=load_batch(self.root);packet_files(self.root,b)
        self.fill("reviewer_1.csv");self.fill("reviewer_2.csv")
        self.edit("reviewer_2.csv",REVIEW_FIELDS,lambda d:d[0].update(left="نص معدل"))
        with self.assertRaises(ValueError):
            disagreement_packet(self.root,b,b.manifest_sha256)
    def test_rights_confirmation_blocked(self):
        self.edit("pairs.csv",PAIR_FIELDS,lambda d:d[0].update(rights_confirmed="false"))
        with self.assertRaises(ValueError):
            load_batch(self.root)
    def test_no_overwrite(self):
        b=load_batch(self.root);packet_files(self.root,b)
        with self.assertRaises(FileExistsError):
            packet_files(self.root,b)
    def test_formula_cells_rejected(self):
        with self.assertRaises(ValueError):safe_cell(" =1+1")
    def test_wrong_permissions(self):
        (self.root/"pairs.csv").chmod(0o644)
        with self.assertRaises(PermissionError):load_batch(self.root)
    def test_git_directory_rejected(self):
        (self.root/".git").mkdir()
        with self.assertRaises(ValueError):private_dir(self.root)
