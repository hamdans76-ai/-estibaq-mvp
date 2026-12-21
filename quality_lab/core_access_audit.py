"""Synthetic access audit; trusted caller supplies key, identity and sink."""
import hashlib
import hmac
from datetime import datetime
from quality_lab.core_access import run_authorized

def audited_run(principal, tenant, membership_lookup, rows, documents, now, *, audit_sink, audit_key, **options):
    if not isinstance(audit_key,bytes) or len(audit_key)<32:
        raise ValueError('audit key must contain at least 32 bytes')
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError('aware timestamp required')
    def token(value):
        return hmac.new(audit_key,value.encode('utf-8'),hashlib.sha256).hexdigest() if isinstance(value,str) else None
    event={'principal_token':token(principal),'tenant_token':token(tenant),'timestamp':now.isoformat(),'action':'pipeline_access'}
    try:
        result=run_authorized(principal,tenant,membership_lookup,rows,documents,now,**options)
    except PermissionError:
        audit_sink(dict(event,outcome='denied'))
        raise
    except Exception:
        audit_sink(dict(event,outcome='error'))
        raise
    audit_sink(dict(event,outcome='completed'))
    return result
