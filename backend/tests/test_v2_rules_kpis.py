"""v2 tests: Tier-1 rules, owner routing, restoration KPIs, audit chain."""
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app import main
from app.database import get_db
from app.kpis import kaplan_meier
from app.models import AuditLedger


class Base(unittest.TestCase):
    history = False
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        self.session = sessionmaker(bind=self.engine)
        self.patches = [patch.object(main, 'engine', self.engine), patch.object(main, 'SessionLocal', self.session),
                        patch.object(main, 'SEED_HISTORY', self.history)]
        for p in self.patches: p.start()
        def db():
            with self.session() as s: yield s
        main.app.dependency_overrides[get_db] = db
        self.client = TestClient(main.app); self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None, None, None); main.app.dependency_overrides.clear()
        for p in self.patches: p.stop()
        self.engine.dispose()
    def sim(self, kind, area='DEMO_1'):
        r = self.client.post('/api/v1/simulator/trigger', json={'lgd_panchayat_code': area, 'scenario_type': kind})
        self.assertEqual(r.status_code, 200); return r.json()
    def tickets(self): return self.client.get('/api/v1/pilot').json()['tickets']


class RoutingTest(Base):
    def test_owner_routing_by_scenario(self):
        expected = {'biometric_cluster': ('BC', 'R1', 'FIELD_SUPPORT', 'WITHDRAWAL'),
                    'bc_cash_out': ('BC', 'R1', 'FIELD_SUPPORT', 'WITHDRAWAL'),
                    'apbs_desync': ('BANK_BRANCH', 'R2', 'RBI_TAT_REVIEW', 'DBT_CREDIT'),
                    'fto_rejected': ('SCHEME_OFFICIAL', 'R3', 'SCHEME_RECORD', 'WAGE_PAYMENT')}
        for i, (kind, exp) in enumerate(expected.items()):
            self.sim(kind, f'DEMO_{i+1}')
            t = [t for t in self.tickets() if t['area'] == f'DEMO_{i+1}'][0]
            self.assertEqual((t['owner_type'], t['rule_id'], t['regulatory_track'], t['episode_type']), exp, kind)
            self.assertTrue(t['rule_reason'].startswith(exp[1]+' '))
            self.assertEqual(t['failed_attempts'], 3 if exp[1] == 'R1' else 1)

    def test_wage_evidence_must_be_wage_credit(self):
        self.sim('fto_rejected'); t = self.tickets()[0]
        e = self.client.post(f"/api/v1/demo/{t['id']}/success").json()['event_id']
        self.assertEqual(self.client.post(f"/api/v1/tickets/{t['id']}/resolve", json={'verification_event_id': e}).status_code, 200)
        self.sim('apbs_desync', 'DEMO_2'); t2 = [x for x in self.tickets() if x['area'] == 'DEMO_2'][0]
        # wage-credit evidence from another account cannot close a DBT episode
        self.assertEqual(self.client.post(f"/api/v1/tickets/{t2['id']}/resolve", json={'verification_event_id': e}).status_code, 409)

    def test_rule_catalogue_marks_unevaluated_rule(self):
        rules = self.client.get('/api/v1/rules').json()['rules']
        self.assertEqual([r['id'] for r in rules], ['R1', 'R2', 'R3', 'R4'])
        self.assertIn('catalogue', rules[3]['status'])

    def test_restoration_clock_starts_at_first_failure(self):
        self.sim('biometric_cluster'); 
        k = self.client.get('/api/v1/kpis').json()
        self.assertEqual(k['overall']['episodes'], 5); self.assertEqual(k['overall']['verified_restored'], 0)
        self.assertIsNone(k['overall']['median_restoration_days'])  # nothing restored yet -> no median
        t = self.tickets()[0]
        e = self.client.post(f"/api/v1/demo/{t['id']}/success").json()['event_id']
        self.client.post(f"/api/v1/tickets/{t['id']}/resolve", json={'verification_event_id': e})
        k = self.client.get('/api/v1/kpis').json()
        self.assertEqual(k['overall']['verified_restored'], 1)
        self.assertGreater(k['by_owner']['BC']['episodes'], 0)

    def test_audit_chain_verifies_and_detects_edit(self):
        self.sim('apbs_desync')
        self.assertTrue(self.client.get('/api/v1/audit/verify').json()['valid'])
        with self.session() as db:
            row = db.query(AuditLedger).order_by(AuditLedger.log_id).first(); row.payload_hash = 'tampered'; db.commit()
        self.assertFalse(self.client.get('/api/v1/audit/verify').json()['valid'])


class HistoryTest(Base):
    history = True
    def test_history_seed_gives_demonstrable_kpis(self):
        k = self.client.get('/api/v1/kpis').json()
        self.assertEqual(k['overall']['episodes'], 18)
        self.assertEqual(k['overall']['open'], 5)  # 5 of 18 HISTORY rows have no restore date
        self.assertIsNotNone(k['overall']['median_restoration_days'])
        self.assertGreater(k['overall']['sla_breaches'], 0)
        areas = {a['name'] for a in self.client.get('/api/v1/pilot').json()['areas']}
        self.assertTrue({'Khorabar', 'Piprauli'} <= areas)
        self.assertTrue(all(t['synthetic_history'] for t in self.tickets()))


class KaplanMeierTest(unittest.TestCase):
    def test_known_values(self):
        # 4 observed at 1,2,3,4 -> S: .75,.5 -> median 2
        self.assertEqual(kaplan_meier([(1, True), (2, True), (3, True), (4, True)])[1], 2)
    def test_censoring_moves_median(self):
        # censored at 1.5 removes one from risk set: S(1)=.75, S(2)=.75*.5=.375 -> median 2
        curve, med = kaplan_meier([(1, True), (1.5, False), (2, True), (3, True)])
        self.assertEqual(med, 2); self.assertAlmostEqual(curve[-1]['still_unresolved'], 0.0)
    def test_all_censored_has_no_median(self):
        self.assertIsNone(kaplan_meier([(5, False), (6, False)])[1])


if __name__ == '__main__': unittest.main()
