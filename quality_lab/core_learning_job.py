"""Lab orchestration; no automatic activation."""
from quality_lab.core_learning_cycle import train_candidate
from quality_lab.core_learning_archive import archive

def run_job(root,state,version,train,holdout,baseline_predict):
    result=train_candidate(state,version,train,holdout,baseline_predict)
    manifest=archive(root,version,result)
    return dict(registry=result['registry'],manifest=manifest)
