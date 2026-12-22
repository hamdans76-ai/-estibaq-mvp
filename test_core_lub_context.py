import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from quality_lab import core_lub_context as lub


def fixtures():
    a = [("الطرد لم يصل", "تأجيل التوصيل طوال الأسبوع", "نعم", "لا", "سلبي"),
         ("يا زين خدمتكم بعد ساعة انتظار", "انتظار طويل حتى تسليم الشحنة", "نعم", "نعم", "سلبي"),
         ("جاء الطلب في موعده", "وصل المندوب مبكرا", "لا", "لا", "إيجابي"),
         ("وش رقم الفرع", "يسأل عن ساعات عمل الفرع", "لا", "لا", "محايد")]
    b = [("تعطل تطبيق الحجز", "لا يستطيع المستخدم حجز التذكرة", "نعم", "لا", "سلبي"),
         ("كفو على الخصم دافعين دبل", "خصمت المنصة الرسوم مرتين", "نعم", "نعم", "سلبي"),
         ("مشكورين تم الإصلاح", "أعاد الفني تشغيل الجهاز", "لا", "لا", "إيجابي"),
         ("كيف أفعل الحساب", "طلب شرح التسجيل للخدمة", "لا", "لا", "محايد")]
    return [dict(ID=f"{src}{i}", Source=src, Text=t, Context=c, Complaint=compl,
                 Sarcasm=s, Polarity_Intent=p, Polarity_Surface="إيجابي", Region="الوسطى", Customer_Service="نعم")
            for src, part in [("A",a),("B",b)] for i,(t,c,compl,s,p) in enumerate(part)]


class LUBTest(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(lub.normalized("إِشعــار ١١!"), lub.normalized("اشعار 22"))
    def test_source_holdout(self):
        train,test,meta=lub.split(fixtures(),"B")
        self.assertEqual({r["Source"] for r in train},{"A"})
        self.assertEqual({r["Source"] for r in test},{"B"})
        self.assertEqual(meta["test"],4)
        self.assertEqual(meta["cross_source_removed"],0)
    def test_cross_text_dedup(self):
        rows=fixtures()
        rows.append(dict(rows[0],ID="Bcopy",Source="B",Context="سياق مغاير لفحص التكرار"))
        _,test,meta=lub.split(rows,"B")
        self.assertEqual(len(test),4)
        self.assertEqual(meta["cross_source_removed"],1)
    def test_cross_context_dedup(self):
        rows=fixtures()
        rows.append(dict(rows[0],ID="Bcopy",Source="B",Text="تمديد تأخير خارج المعتاد"))
        _,test,meta=lub.split(rows,"B")
        self.assertEqual(len(test),4)
        self.assertEqual(meta["cross_source_removed"],1)
    def test_near_text_dedup(self):
        rows=fixtures()
        rows[0]["Text"]="الطرد المطلوب من الموقع الإلكتروني لم يصل في الموعد المحدد رغم الانتظار الطويل"
        rows.append(dict(rows[0],ID="Bcopy",Source="B",Text=rows[0]["Text"]+" أمس",
                         Context="سياق مستقل جديد"))
        _,_,meta=lub.split(rows,"B")
        self.assertEqual(meta["cross_source_removed"],1)
    def test_conflicting_duplicate(self):
        rows=fixtures()
        rows.extend([dict(rows[0],ID="Bcopy1",Source="B"),dict(rows[0],ID="Bcopy2",Source="B",Complaint="لا")])
        _,_,meta=lub.split(rows,"B")
        self.assertEqual(meta["test_internal_removed"],2)
    def test_bad_source(self):
        with self.assertRaises(ValueError):
            lub.split(fixtures(),"C")
    def test_feature_selection_and_metrics(self):
        train,test,_=lub.split(fixtures(),"B")
        features=lub.feature_sets(train,test)
        self.assertEqual(set(features),{"lex_text","lex_context","lex_text_context"})
        result=lub.evaluate(train,test,features)
        self.assertEqual(set(result),set(lub.TASKS))
        out=result["Complaint"]["lex_text"]
        self.assertEqual(sum(map(sum,out["confusion"])),4)
        self.assertEqual(out["surface_positive"]["complaint_n"],2)
        self.assertEqual(out["review_margin_0_5"]["selected"]+out["review_margin_0_5"]["abstained"],4)
    def test_dense_features(self):
        train,test,_=lub.split(fixtures(),"B")
        dense={(r["ID"],k):np.array([1.,0.]) for r in train+test for k in ("Text","Context")}
        f=lub.feature_sets(train,test,dense)
        self.assertEqual(f["bge_text_context"][0].shape,(4,4))
        self.assertAlmostEqual(float(np.linalg.norm(f["bge_text_context"][0][0])),1.)
    def test_read_schema_and_no_annotation_input(self):
        rows=fixtures()
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"data.csv"
            with p.open("w",encoding="utf-8",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=lub.FIELDS)
                writer.writeheader()
                writer.writerows({k:r.get(k,"annotation") for k in lub.FIELDS} for r in rows)
            with patch.object(lub,"EXPECTED_ROWS",len(rows)):
                parsed,digest=lub.read(p)
                self.assertEqual(len(parsed),8)
                self.assertEqual(len(digest),64)
                self.assertNotIn("Explanation",parsed[0])
                self.assertNotIn("Intended_Meaning",parsed[0])
                self.assertNotIn("Escalation_Risk",parsed[0])
            p.write_text("wrong,header\n",encoding="utf-8")
            with self.assertRaises(ValueError):
                lub.read(p)


if __name__ == "__main__":
    unittest.main()
