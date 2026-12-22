import unittest
from quality_lab.core_external_sts import STSPair,canonical,select,evaluate,metrics,_ranks,prior_texts,PRIOR_FILES


def row(a,b,score):
    return dict(sentence1=a,sentence2=b,score=score,langs="ar-ar")


def fixture():
    return [row(f"جملة عربية ألف {i}",f"عبارة عربية باء {i}",g) for i,g in enumerate([.1,.3,.5,.7,.9])]


class ExternalSTSTests(unittest.TestCase):
    def test_fixed_bins_and_manifest(self):
        pairs,counts,digest=select(fixture(),per_bin=1)
        self.assertEqual(len(pairs),5)
        self.assertEqual(counts["unique_selected_texts"],10)
        self.assertEqual(len(digest),64)
        self.assertEqual([p.score for p in pairs],[.1,.3,.5,.7,.9])
        self.assertEqual(select(list(reversed(fixture())),per_bin=1)[2],digest)

    def test_reverse_duplicates_excluded(self):
        rows=fixture(); a=rows[0]
        rows.append(row(a["sentence2"],a["sentence1"],a["score"]))
        _,counts,_=select(rows,per_bin=1)
        self.assertEqual(counts["duplicate_rows"],1)

    def test_conflicting_labels_excluded(self):
        rows=fixture(); a=rows[0]
        rows.append(row(a["sentence2"],a["sentence1"],.9))
        rows.append(row("مختلف ألف","مختلف باء",.1))
        _,counts,_=select(rows,per_bin=1)
        self.assertEqual(counts["conflicting_rows"],2)

    def test_normalized_identity_rejected(self):
        rows=fixture()+[row("أرْض","ارض",.9)]
        _,counts,_=select(rows,per_bin=1)
        self.assertEqual(counts["normalized_identity"],1)
        self.assertEqual(canonical("أرْض"),canonical("ارض"))

    def test_prior_text_exclusion(self):
        rows=fixture()+[row("بديل أول","بديل ثان",.1)]
        _,counts,_=select(rows,[rows[0]["sentence1"]],per_bin=1)
        self.assertEqual(counts["prior_text_overlap"],1)

    def test_malformed_rows_excluded(self):
        rows=fixture()+[row("not Arabic","test",.5),row("عربي","نص",float("nan")),row("عربي","نص",1.2)]
        _,counts,_=select(rows,per_bin=1)
        self.assertEqual(counts["malformed"],3)

    def test_repeated_text_across_bins_not_admitted(self):
        rows=fixture()
        rows[1]["sentence1"]=rows[0]["sentence1"]
        rows.append(row("بديل جيم","بديل دال",.3))
        pairs,counts,_=select(rows,per_bin=1)
        self.assertEqual(counts["unique_selected_texts"],10)
        self.assertEqual(len({canonical(x) for p in pairs for x in (p.left,p.right)}),10)

    def test_insufficient_bin_fails_closed(self):
        with self.assertRaisesRegex(ValueError,"insufficient"):
            select(fixture()[:-1],per_bin=1)

    def test_invalid_quota(self):
        with self.assertRaises(ValueError): select(fixture(),per_bin=0)

    def test_tied_ranks(self):
        self.assertEqual(_ranks([4,2,2,1]),[4,2.5,2.5,1])

    def test_metrics_known_values(self):
        x=metrics([0,.9,1],[0,.9,1])
        self.assertEqual((x["pearson"],x["spearman"],x["tp"],x["tn"],x["f1"]),(1,1,2,1,1))
        self.assertIsNone(metrics([0,1],[.1,.1])["pearson"])

    def test_eval_no_raw_data_or_training(self):
        pairs,_,_=select(fixture(),per_bin=1)
        def encode(texts):
            return [[1,0] if i%2==0 else [0,1] for i,_ in enumerate(texts)]
        out=evaluate(pairs,encode)
        self.assertEqual(out["n"],5)
        self.assertEqual(out["embedding_dimensions"],2)
        self.assertEqual(out["estibaq_independent_reviewed_pairs_added"],0)
        self.assertFalse(out["training_performed"])
        self.assertNotIn(pairs[0].left,str(out))
        self.assertEqual(out["dense"]["fn"],1)

    def test_encoder_count_and_dimension_validation(self):
        pairs,_,_=select(fixture(),per_bin=1)
        with self.assertRaisesRegex(ValueError,"count"): evaluate(pairs,lambda t:[[1,0]])
        with self.assertRaisesRegex(ValueError,"dimension"): evaluate(pairs,lambda t:[[1,0]]+[[1]]*(len(t)-1))
        with self.assertRaisesRegex(ValueError,"vector"): evaluate(pairs,lambda t:[[0,0]]*len(t))

    def test_reused_text_rejected_before_encoding(self):
        pairs=[STSPair("نص أول","نص ثان",.1), STSPair("نص أول","نص ثالث",.5)]
        def bad(_): self.fail("encoder called despite reused text")
        with self.assertRaisesRegex(ValueError,"reused"): evaluate(pairs,bad)

    def test_prior_file_and_inline_exclusion(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in PRIOR_FILES:
                path=root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps({"text":"عبارة قديمة"},ensure_ascii=False)+"\n",encoding="utf-8")
            w=root/".github/workflows/core-v2-bge-eval.yml"
            w.parent.mkdir(parents=True)
            w.write_text("          python - <<'PY'\n          examples=['نص سابق']\n          PY\n",encoding="utf-8")
            self.assertEqual(prior_texts(root),{canonical("عبارة قديمة"),canonical("نص سابق")})
