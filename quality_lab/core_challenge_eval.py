"""Diagnostic only: draft labels are not validated ground truth."""
import json
from pathlib import Path
from collections import Counter
from quality_lab.core_nlp import analyze

def evaluate(rows):
    results=[]
    for row in rows:
        result=analyze(row['text'])
        expected=row['proposed_label']
        outcome=('abstained' if result['sentiment'] is None else
                 'draft_agreement' if result['sentiment']==expected else 'draft_disagreement')
        results.append(dict(id=row['id'],phenomenon=row['phenomenon'],
                            expected=expected,predicted=result['sentiment'],outcome=outcome))
    return dict(status='unreviewed_diagnostic_only',total=len(results),
                counts=dict(Counter(r['outcome'] for r in results)),cases=results)

if __name__=='__main__':
    rows=[json.loads(x) for x in Path('quality_lab/saudi_review_draft.jsonl').read_text().splitlines()]
    print(json.dumps(evaluate(rows),ensure_ascii=False))
