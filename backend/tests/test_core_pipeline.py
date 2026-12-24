"""Integration tests isolate the pilot in an in-memory SQLite database."""
import unittest
from datetime import timedelta
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app import main
from app.database import Base, get_db
from app.models import TelemetryEvent, InterventionTicket, AuditLedger

class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
        self.session=sessionmaker(bind=self.engine)
        self.patches=[patch.object(main,'engine',self.engine),patch.object(main,'SessionLocal',self.session),patch.object(main,'SEED_HISTORY',False)]
        for p in self.patches:p.start()
        def db():
            with self.session() as session:yield session
        main.app.dependency_overrides[get_db]=db
        self.client=TestClient(main.app)
        self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None)
        main.app.dependency_overrides.clear()
        for p in self.patches:p.stop()
        self.engine.dispose()
    def simulate(self,cause='biometric_cluster'):
        r=self.client.post('/api/v1/simulator/trigger',json={'lgd_panchayat_code':'DEMO_1','scenario_type':cause})
        self.assertEqual(r.status_code,200)
        return r.json()
    def tickets(self):return self.client.get('/api/v1/pilot').json()['tickets']
    def evidence(self,t):return self.client.post('/api/v1/demo/'+t['id']+'/success').json()['event_id']
    def resolve(self,t,event):return self.client.post('/api/v1/tickets/'+t['id']+'/resolve',json={'verification_event_id':event})
    def test_seed_and_duplicates(self):
        self.assertEqual(sum(a['accounts'] for a in self.client.get('/api/v1/pilot').json()['areas']),120)
        self.assertEqual(self.simulate()['tickets_created'],5)
        self.assertEqual(self.simulate()['tickets_created'],0)
        self.assertEqual(len(self.tickets()),5)
    def test_matching_success_and_idempotency(self):
        self.simulate();t=self.tickets()[0];e=self.evidence(t)
        self.assertEqual(self.resolve(t,e).status_code,200)
        with self.session() as db:count=db.query(AuditLedger).count()
        self.assertEqual(self.resolve(t,e).status_code,200)
        with self.session() as db:self.assertEqual(db.query(AuditLedger).count(),count)
        pilot=self.client.get('/api/v1/pilot').json()
        self.assertEqual(pilot['areas'][0]['stranded'],4)
    def test_missing_and_cross_account_evidence(self):
        self.simulate();a,b=self.tickets()[:2]
        self.assertEqual(self.resolve(a,'missing').status_code,409)
        self.assertEqual(self.resolve(a,self.evidence(b)).status_code,409)
    def test_stale_wrong_type_failed_and_wrong_channel_evidence(self):
        self.simulate();t=self.tickets()[0]
        for mutation in ['stale','type','failure','channel']:
            e=self.evidence(t)
            with self.session() as db:
                event=db.get(TelemetryEvent,e)
                if mutation=='stale':event.created_at=db.get(InterventionTicket,t['id']).created_at-timedelta(seconds=1)
                if mutation=='type':event.txn_type='BALANCE_ENQUIRY'
                if mutation=='failure':event.response_code='DEMO_FAIL'
                if mutation=='channel':event.channel='UPI'
                db.commit()
            self.assertEqual(self.resolve(t,e).status_code,409,mutation)
    def test_apbs_requires_credit_and_channel(self):
        self.simulate('apbs_desync');t=self.tickets()[0];e=self.evidence(t)
        with self.session() as db:
            db.get(TelemetryEvent,e).channel='AEPS';db.commit()
        self.assertEqual(self.resolve(t,e).status_code,409)
        self.assertEqual(self.resolve(t,self.evidence(t)).status_code,200)
    def test_validation(self):
        self.assertEqual(self.client.post('/api/v1/simulator/trigger',json={'lgd_panchayat_code':'missing'}).status_code,404)
        self.assertEqual(self.client.post('/api/v1/simulator/trigger',json={'lgd_panchayat_code':'DEMO_1','scenario_type':'invalid'}).status_code,422)
        self.assertEqual(self.client.post('/api/v1/simulator/trigger',json={'lgd_panchayat_code':'DEMO_1','name':'PII'}).status_code,422)
        self.assertEqual(self.client.post('/api/v1/demo/missing/success').status_code,404)

if __name__=='__main__':unittest.main()
