import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from ec_fields_check import InputError, check_certificate, check_document

ROOT = Path(__file__).resolve().parent.parent
BASE = json.loads((ROOT / 'samples/valid.json').read_text())['certificates'][0]

def findings(check=None, **changes):
    c = dict(BASE, **changes)
    return [f for f in check_certificate(c) if check is None or f['check'] == check]

def select(check, severity=None, item=None, **changes):
    return [f for f in findings(check, **changes) if (severity is None or f['severity'] == severity) and (item is None or f['item'] == item)]

class Checks(unittest.TestCase):
    def test_tenths_valid_and_negative(self):
        for value in ('12.3', '-0.4', 'N/A', '-0.0'):
            self.assertFalse(select('format', item='B9', b9_bfe=value))

    def test_tenths_integer_warning(self):
        self.assertEqual(select('format', item='B9', b9_bfe='12')[0]['severity'], 'warning')

    def test_tenths_hundredths_error_and_half_up(self):
        self.assertEqual(round(12.25, 1), 12.2)
        for value, rounded in [('12.34','12.3'), ('12.25','12.3'), ('-0.04','0.0')]:
            f = select('format', 'error', 'B9', b9_bfe=value)[0]
            self.assertIn('-> '+rounded, f['message'])
            self.assertIn('half-up rounding convention', f['message'])

    def test_tenths_puerto_rico_meters(self):
        self.assertIn('nearest tenth of a meter', select('format', 'error', 'B9', b9_bfe='12.25', puerto_rico=True)[0]['message'])

    def test_datum_agreement_branches(self):
        for b, c in [('NAVD 1988','NAVD 1988'), ('N/A','NGVD 1929'), ('NAVD 1988','N/A'), ('Other: Local','Other: Local')]:
            self.assertFalse(select('format', item='C2', b11_datum=b, c2_datum=c))
        for conversion, severity in [('no','error'), ('yes','info')]:
            self.assertEqual(select('format', item='C2', c2_datum='NGVD 1929', c2_conversion=conversion)[0]['severity'], severity)

    def test_lat_lon_precision_dd_and_dms(self):
        for value, warning in [('39.504322',False), ('39.5043',True), ('29',True), ('39° 30\' 15.56"',False), ('39° 30\' 15.5"',True), ('29° 45\' 12" N',True), ('-0° 30\' 00.00"',False)]:
            self.assertEqual(bool(select('format','warning','A5',a5_lat=value)), warning)
        self.assertFalse(select('format','warning','A5',a5_lon='080° 05\' 09.12" W'))

    def test_form_print_date_info(self):
        for c in json.loads((ROOT/'samples/valid.json').read_text())['certificates']:
            f = [f for f in check_certificate(c) if f['item']=='Form']
            self.assertEqual(len(f), 1)
            self.assertIn('06/30/2026 is not a defect', f[0]['message'])

    def openings_matrix(self, p):
        keys = [p+s for s in ('_sqft','b_two_walls','c_count','d_sq_in','e_sq_ft','f_sq_ft')]
        def run(values):
            return findings('openings', **dict(zip(keys, values)))
        base = ['100','yes','2','140','400','540']
        self.assertFalse(run(base))
        for f in ('500','N/A'):
            x=base.copy(); x[5]=f
            self.assertEqual([v['severity'] for v in run(x)], ['error'])
        x=base.copy(); x[4:]=['0','N/A']
        self.assertFalse(run(x))
        x[5]='140'; self.assertEqual(run(x)[0]['severity'],'error')
        for f in ('0','N/A','10'):
            x=['100','no','0','0','0',f]
            self.assertEqual([v['severity'] for v in run(x)], ['error' if f=='10' else 'info'])
        x=['N/A','N/A','2','N/A','N/A','N/A']
        self.assertEqual(len(run(x)),1)
        self.assertEqual(run(x)[0]['item'],p.upper()+'.c')
        x=['100','N/A','N/A','N/A','N/A','N/A']
        self.assertEqual(len(run(x)),4)
        x=['100','yes','1','140','0','N/A']
        self.assertIn('derived, not a FEMA rule',run(x)[0]['message'])
        for f, expected in [('N/A',['warning']),('0',['warning','error'])]:
            self.assertEqual([v['severity'] for v in run(['100','no','3','0','0',f])],expected)
        for vals, expected in [
            (['100','no','0','140','400','540'], ['error']),
            (['100','no','0','140','0','N/A'], ['error']),
            (['100','no','0','0','400','N/A'], ['error']),
            (['100','no','0','140','400','500'], ['error', 'error']),
        ]:
            got = run(vals)
            self.assertEqual([v['severity'] for v in got], expected)
            self.assertEqual(got[0]['item'], p.upper()+'.c')

    def test_openings_a8_all_branches(self):
        self.openings_matrix('a8')

    def test_openings_a9_mirrors_a8(self):
        self.openings_matrix('a9')

    def test_diagram_c2b_and_c2c(self):
        self.assertTrue(select('diagram','error','C2.b',a7_diagram='7',c2_b='N/A'))
        self.assertTrue(select('diagram','warning','C2.b',a7_diagram='1A'))
        for zone, bfe in [('A', 'N/A'), ('AO', 'N/A'), ('AR/AO', 'N/A')]:
            self.assertFalse(select('diagram','error','C2.b',a7_diagram='3',b8_zone=zone,b9_bfe=bfe,e_present=True,c2_b='N/A'))
            self.assertTrue(select('diagram','error','C2.b',a7_diagram='3',b8_zone=zone,b9_bfe=bfe,e_present=False,c2_b='N/A'))
        for zone, bfe in [('AE', '10.0'), ('A', '10.0')]:
            self.assertTrue(select('diagram','error','C2.b',a7_diagram='3',b8_zone=zone,b9_bfe=bfe,e_present=True,c2_b='N/A'))
        params=dict(a7_diagram='5',b8_zone='VE',c2_c='N/A')
        self.assertTrue(select('diagram','error','C2.c',b13_seaward_limwa='yes',**params))
        self.assertFalse(select('diagram',item='C2.c',b13_seaward_limwa='no',**params))

    def test_diagram_h1a_and_h1b(self):
        for field, bad, good, item in [('h1_a','2A','3','H1.a'),('h1_b','3','8','H1.b')]:
            self.assertTrue(select('diagram','warning',item,a7_diagram=bad,**{field:'2.0'}))
            self.assertFalse(select('diagram',item=item,a7_diagram=good,**{field:'2.0'}))

    def test_diagram_section_e_and_c1_basis(self):
        for zone,bfe,warning in [('AE','10.0',True),('A','10.0',True),('A','N/A',False),('AO','10.0',False)]:
            self.assertEqual(bool(select('diagram','warning','Section E',e_present=True,b8_zone=zone,b9_bfe=bfe)),warning)
        for zone,expected in [('AO',True),('AR/AO',True),('A',False)]:
            self.assertEqual(bool(select('diagram','info','Section E',b8_zone=zone,b9_bfe='N/A')),expected)
        self.assertTrue(select('diagram','info','C1',c1_basis='under construction'))

    def test_grade_hag_lag_h1a_and_info(self):
        self.assertIn('derived, not a FEMA rule',select('grade','error','C2.g',c2_f='100.0',c2_g='99.9')[0]['message'])
        for h, warning in [('2.1',False),('2.4',True),('2.15',False)]:
            fs=select('grade','warning','H1.a',c2_a='102.0',c2_f='100.0',h1_a=h)
            self.assertEqual(bool(fs),warning)
            if fs:
                self.assertIn('Section C prevails',fs[0]['message'])
                self.assertIn('derived, not a FEMA rule',fs[0]['message'])
        self.assertTrue(select('format','error','H1.a',h1_a='2.15'))
        for item, key in [('C2.e','c2_e'),('C2.h','c2_h')]:
            self.assertIn('derived, not a FEMA rule',select('grade','info',item,**{key:'1.0'})[0]['message'])

    def test_input_validation_exit2_allowlists(self):
        self.assertEqual(check_document({'certificates':[]}),[])
        for doc in [{}, {'certificates':[], 'extra':1}]:
            with self.assertRaises(InputError): check_document(doc)
        cases=[('id','bad\n'),('a7_diagram','10'),('b8_zone','ABC'),('b11_datum','Other:    '),('c2_a',1),('e_present',1),('c2_a','foo'),('a5_lat','90.000001 N'),('a5_lat','90° 00\' 00.01" N'),('a5_lon','180.000001 E'),('a5_lat','39° 60\' 00.00" N'),('a5_lat','39.504322\n'),('a5_lat','39°\t30\' 15.56" N'),('a5_lat','N/A'),('a5_lat','-39.504322 N')]
        for key,value in cases:
            with self.subTest(key=key,value=value), self.assertRaises(InputError): check_certificate(dict(BASE,**{key:value}))
        c=copy.copy(BASE); del c['id']
        with self.assertRaises(InputError): check_certificate(c)

    def test_cli_samples_json_and_exit_codes(self):
        def run(*args):
            return subprocess.run([sys.executable,'-B','-m','ec_fields_check',*args],cwd=ROOT,capture_output=True,text=True)
        for name,code,summary in [('valid',0,(3,0,0,3)),('bad',1,(4,6,2,4))]:
            path='samples/'+name+'.json'
            text=run(path)
            self.assertEqual(text.returncode,code)
            self.assertEqual(text.stdout,(ROOT/'tests'/ (name+'.txt')).read_text())
            out=run('--json',path)
            self.assertEqual(out.returncode,code)
            data=json.loads(out.stdout)
            self.assertEqual(data['summary'],dict(files=1,certificates=summary[0],errors=summary[1],warnings=summary[2],infos=summary[3]))
        for args in [(),('--unknown',),('missing-file',),('tests/fixtures/invalid-json.json',),('tests/fixtures/missing-id.json',),('tests/fixtures/unknown-diagram.json',),('tests/fixtures/non-numeric-height.json',),('samples/valid.json','tests/fixtures/invalid-json.json')]:
            out=run(*args)
            self.assertEqual(out.returncode,2)
            self.assertEqual(out.stdout,'')
            self.assertTrue(out.stderr)
