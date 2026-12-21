"""In-memory lab chain; external trusted checkpoint required to detect truncation."""
import hashlib
import hmac
import json

def _mac(key, seq, previous, event):
    payload=json.dumps([seq,previous,event],sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    return hmac.new(key,payload.encode(),hashlib.sha256).hexdigest()

class AuditChain:
    def __init__(self,key):
        if not isinstance(key,bytes) or len(key)<32:
            raise ValueError('invalid chain key')
        self._key=key
        self.entries=[]
    def append(self,event):
        event=json.loads(json.dumps(event,allow_nan=False))
        seq=len(self.entries)+1
        previous=self.entries[-1]['mac'] if self.entries else '0'*64
        self.entries.append(dict(seq=seq,previous=previous,event=event,mac=_mac(self._key,seq,previous,event)))
    def checkpoint(self):
        return (len(self.entries),self.entries[-1]['mac'] if self.entries else '0'*64)
    def verify(self,checkpoint):
        previous='0'*64
        try:
            for seq,entry in enumerate(self.entries,1):
                if entry['seq']!=seq or entry['previous']!=previous:
                    return False
                expected=_mac(self._key,seq,previous,entry['event'])
                if not hmac.compare_digest(expected,entry['mac']):
                    return False
                previous=expected
            return checkpoint==(len(self.entries),previous)
        except (KeyError,TypeError,ValueError):
            return False
