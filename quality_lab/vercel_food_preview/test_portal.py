import unittest, json
from unittest.mock import patch
from io import BytesIO
import app
A='00000000-0000-4000-8000-000000000001'
B='00000000-0000-4000-8000-000000000002'
class PortalTests(unittest.TestCase):
  def call(self,path,role=None,method='GET',payload=None,origin='https://lab.example.com'):
    raw=json.dumps(payload or {}).encode()
    env={'PATH_INFO':path,'REQUEST_METHOD':method,'HTTP_COOKIE':app.COOKIE+'='+('a'*32 if role else 'bad'), 'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(raw)),'wsgi.input':BytesIO(raw),'HTTP_ORIGIN':origin,'HTTP_X_ESTIBAQ_REQUEST':'1'}
    observed=[]
    def remote(path,token=None,method='GET',data=None):
      observed.append((path,method,data))
      if path.startswith('/auth/v1/signup?') or path.startswith('/auth/v1/recover?') or path.startswith('/auth/v1/logout?'): return {}
      if path=='/auth/v1/user' and method=='PUT': return {'id':A}
      if path=='/auth/v1/user': return {'id':A if role=='admin' else B,'email_confirmed_at':'confirmed'}
      if path.startswith('/rest/v1/estibaq_portal_admins'): return [{'user_id':A}] if role=='admin' else []
      if path.startswith('/rest/v1/estibaq_portal_invites'): return [{'user_id':B}] if role=='owner' else []
      if path.startswith('/rest/v1/estibaq_portal_applications'): return [{'status':'pending'}] if method=='POST' else []
      raise AssertionError(path)
    out=[]
    with patch.object(app,'remote',remote),patch.object(app,'config',return_value=('https://project.supabase.co','sb_publishable_xxxxxxxxxxx','https://lab.example.com')):
      resp=b''.join(app.app(env,lambda status,headers:out.append((status,headers))))
    return int(out[0][0].split()[0]),json.loads(resp) if path!='/' else resp,observed
  def test_no_unauthenticated_access(self):
    self.assertEqual(self.call('/api/platform')[0],401)
    self.assertEqual(self.call('/api/business')[0],401)
  def test_role_separation(self):
    self.assertEqual(self.call('/api/platform','owner')[0],403)
    self.assertEqual(self.call('/api/business','admin')[0],403)
    self.assertEqual(self.call('/api/me','admin')[1]['role'],'platform_owner')
    self.assertEqual(self.call('/api/me','owner')[1]['role'],'business_owner')
  def test_owner_scoped(self):
    code,body,calls=self.call('/api/business','owner')
    self.assertEqual(code,200)
    self.assertIn('owner_id=eq.'+B,calls[-1][0])
    self.assertEqual(body['applications'],[])
  def test_admin_only_review(self):
    self.assertEqual(self.call('/api/platform/review','owner','PATCH',{'id':A,'status':'approved'})[0],403)
    code,_,calls=self.call('/api/platform/review','admin','PATCH',{'id':A,'status':'approved'})
    self.assertEqual(code,409) # missing or non-pending
    self.assertIn('status=eq.pending',calls[-1][0])
  def test_csrf(self):
    self.assertEqual(self.call('/api/business','owner','POST',{},origin='https://other.example.com')[0],403)
  def test_submission_gate(self):
    x={'business_name':'Test','activity':'cafe','city':'Test','declared_count':2,'branches':[{'name':'One','city':'Test'}]}
    self.assertEqual(self.call('/api/business','owner','POST',x)[0],400)
    x['declared_count']=1
    code,_,calls=self.call('/api/business','owner','POST',x)
    self.assertEqual(code,201)
    self.assertEqual(calls[-1][2]['owner_id'],B)
    self.assertEqual(self.call('/api/business','owner','POST',dict(x,owner_id=A))[0],400)
    self.assertEqual(self.call('/api/business','owner','POST',dict(x,status='approved'))[0],400)
  def test_uninvited_denied(self):
    self.assertEqual(self.call('/api/me','uninvited')[0],403)
    self.assertEqual(self.call('/api/business','uninvited')[0],403)
  def test_owner_bootstrap_signup(self):
    with patch.dict(app.os.environ,{'ESTIBAQ_PILOT_REGISTRATION_ENABLED':'false','ESTIBAQ_OWNER_BOOTSTRAP_EMAIL':'owner@example.com'}):
      code,_,calls=self.call('/api/signup',None,'POST',{'email':'owner@example.com','password':'a'*12})
      self.assertEqual(code,200)
      self.assertEqual(calls[0][0],'/auth/v1/signup?redirect_to=https%3A%2F%2Flab.example.com')
      self.assertEqual(len(calls),1)
      code,_,calls=self.call('/api/signup',None,'POST',{'email':'other@example.com','password':'a'*12})
      self.assertEqual(code,403)
      self.assertEqual(calls,[])
  def test_recovery_request(self):
    code,_,calls=self.call('/api/recover',method='POST',payload={'email':'owner@example.com'})
    self.assertEqual(code,200)
    self.assertEqual(calls,[('/auth/v1/recover?redirect_to=https%3A%2F%2Flab.example.com','POST',{'email':'owner@example.com'})])
    self.assertEqual(self.call('/api/recover',method='POST',payload={'email':'bad'})[0],400)
    self.assertEqual(self.call('/api/recover',method='POST',payload={'email':'owner@example.com'},origin='https://other.example.com')[0],403)
  def test_recovery_password(self):
    token='a'*20+'.'+'b'*20+'.'+'c'*20
    code,_,calls=self.call('/api/reset-password',method='POST',payload={'access_token':token,'password':'x'*12})
    self.assertEqual(code,200)
    self.assertEqual(calls[1],('/auth/v1/user','PUT',{'password':'x'*12}))
    self.assertEqual(calls[-1][0],'/auth/v1/logout?scope=global')
    self.assertEqual(self.call('/api/reset-password',method='POST',payload={'access_token':'bad','password':'x'*12})[0],400)
    self.assertEqual(self.call('/api/reset-password',method='POST',payload={'access_token':token,'password':'short'})[0],400)
  def test_missing_configuration(self):
    with patch.dict(app.os.environ,{},clear=True):
      with self.assertRaises(app.Denied) as e: app.config()
      self.assertEqual(e.exception.status,503)
  def test_no_example_data_in_ui(self):
    raw=(app.ROOT/'index.html').read_text()
    self.assertNotIn('مجموعة ضيافة تجريبية',raw)
    self.assertNotIn('const fixtures',raw)
    self.assertNotIn('فرع 01',raw)
if __name__=='__main__': unittest.main(verbosity=2)
