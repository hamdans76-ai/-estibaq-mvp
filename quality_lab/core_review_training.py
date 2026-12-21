"""Synthetic-only orchestration, with no automatic model promotion."""
from quality_lab.core_review_dataset import prepare
from quality_lab.core_learning_job import run_job

def train_reviewed(root,state,version,records,holdout,baseline_predict,*,tenant):
    if not isinstance(tenant,str) or not tenant.strip():
        raise ValueError('tenant required')
    holdout=list(holdout)
    if not holdout or any(r.get('tenant')!=tenant or r.get('is_test') is not True or r.get('split')!='independent_holdout' for r in holdout):
        raise ValueError('independent scoped lab holdout required')
    prepared=prepare(records,tenant,holdout)
    if prepared['conflicts'] or not prepared['rows']:
        raise ValueError('unresolved conflicts or empty training data')
    result=run_job(root,state,version,prepared['rows'],holdout,baseline_predict)
    return dict(result,preparation={k:v for k,v in prepared.items() if k!='rows'})
