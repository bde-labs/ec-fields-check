from decimal import Decimal, ROUND_HALF_UP, localcontext
import re

class InputError(ValueError):
    pass

FIELDS = ('id a5_lat a5_lon a7_diagram a8_sqft a8b_two_walls a8c_count a8d_sq_in a8e_sq_ft a8f_sq_ft a9_sqft a9b_two_walls a9c_count a9d_sq_in a9e_sq_ft a9f_sq_ft b8_zone b9_bfe b11_datum b13_seaward_limwa c1_basis c2_datum c2_conversion c2_a c2_b c2_c c2_d c2_e c2_f c2_g c2_h e_present h1_a h1_b puerto_rico').split()
HEIGHTS = ['b9_bfe'] + ['c2_' + x for x in 'abcdefgh'] + ['h1_a', 'h1_b']
ZONES = set('A AE AH AO AR A99 V VE B C D X AR/A AR/AE AR/AH AR/AO'.split()) | {f'{p}{i}' for p in ('A', 'V', 'AR/A') for i in range(1, 31)}

def coordinate(value, latitude):
    hemi = 'NS' if latitude else 'EW'
    dd = re.fullmatch(r'\A(?P<sign>-)?(?P<deg>0|[1-9][0-9]*)(?:\.(?P<frac>[0-9]+))?(?:[ ]*(?P<hemi>[' + hemi + r']))?\Z', value)
    dms = re.fullmatch(r'\A(?P<sign>-)?(?P<deg>[0-9]{1,3})°[ ]*(?P<min>[0-9]{1,2})\x27[ ]*(?P<sec>[0-9]{1,2})(?:\.(?P<frac>[0-9]+))?"(?:[ ]*(?P<hemi>[' + hemi + r']))?\Z', value)
    m = dd or dms
    if not m or (m['sign'] == '-' and m['hemi']):
        raise InputError('invalid coordinate')
    frac = m['frac'] or ''
    if dd:
        if Decimal(m['deg'] + ('.' + frac if frac else '')) > (90 if latitude else 180):
            raise InputError('coordinate out of range')
    else:
        sec = Decimal(m['sec'] + ('.' + frac if frac else ''))
        with localcontext() as ctx:
            ctx.prec = max(28, len(frac) + 10)
            total = Decimal(int(m['deg'])) * 3600 + Decimal(int(m['min'])) * 60 + sec
        if int(m['min']) >= 60 or sec >= 60 or total > (324000 if latitude else 648000):
            raise InputError('coordinate out of range')
    return ('DD' if dd else 'DMS', len(frac))

def validate(c):
    if type(c) is not dict or set(c) != set(FIELDS):
        raise InputError('certificate must have exactly the required keys')
    for k in FIELDS:
        if type(c[k]) is not (bool if k in ('e_present', 'puerto_rico') else str):
            raise InputError(f'invalid type for {k}')
    if not re.fullmatch(r'\A[A-Za-z0-9._-]+\Z', c['id']):
        raise InputError('invalid id')
    enums = {'a7_diagram': set('1A 1B 2A 2B 3 4 5 6 7 8 9'.split()), 'b8_zone': ZONES, 'a8b_two_walls': {'yes', 'no', 'N/A'}, 'a9b_two_walls': {'yes', 'no', 'N/A'}, 'b13_seaward_limwa': {'yes', 'no'}, 'c2_conversion': {'yes', 'no'}, 'c1_basis': {'construction drawings', 'under construction', 'finished construction'}}
    for k, allowed in enums.items():
        if c[k] not in allowed:
            raise InputError(f'invalid {k}')
    for k in ('b11_datum', 'c2_datum'):
        if c[k] not in ('NGVD 1929', 'NAVD 1988', 'N/A') and not re.fullmatch(r'\AOther: [\x21-\x7e](?:[\x20-\x7e]*[\x21-\x7e])?\Z', c[k]):
            raise InputError(f'invalid {k}')
    for k in HEIGHTS:
        if c[k] != 'N/A' and not re.fullmatch(r'\A-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z', c[k]):
            raise InputError(f'invalid {k}')
    for p in ('a8', 'a9'):
        for suffix in ('c_count', '_sqft', 'd_sq_in', 'e_sq_ft', 'f_sq_ft'):
            k = p + suffix
            pattern = r'\A(?:0|[1-9][0-9]*)\Z' if suffix == 'c_count' else r'\A(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z'
            if c[k] != 'N/A' and not re.fullmatch(pattern, c[k]):
                raise InputError(f'invalid {k}')
    coordinate(c['a5_lat'], True)
    coordinate(c['a5_lon'], False)

def check_certificate(raw, file_label='<memory>', index=0):
    validate(raw)
    c = raw
    result = []
    def emit(check, severity, item, message):
        result.append(dict(file=file_label, id=c['id'], check=check, severity=severity, item=item, message=message))
    for k in HEIGHTS:
        v = c[k]
        item = {'b9_bfe': 'B9', 'h1_a': 'H1.a', 'h1_b': 'H1.b'}.get(k, 'C2.' + k[-1])
        unit = 'meter' if c['puerto_rico'] else 'foot'
        if v == 'N/A':
            continue
        digits = len(v.partition('.')[2])
        if digits == 0:
            emit('format', 'warning', item, f"{item} value '{v}' should be reported to the nearest tenth of a {unit}")
        elif digits > 1:
            with localcontext() as ctx:
                ctx.prec = max(28, len(v) + 2)
                q = Decimal(v).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
            if q == 0:
                q = Decimal('0.0')
            emit('format', 'error', item, f"{item} value '{v}' has more than one decimal place; round to the nearest tenth of a {unit} -> {q} (half-up rounding convention, not specified by FEMA)")
    b, d = c['b11_datum'], c['c2_datum']
    if b != 'N/A' and d != 'N/A' and b != d:
        if c['c2_conversion'] == 'no':
            emit('format', 'error', 'C2', f"C2 datum '{d}' differs from B11 datum '{b}' with C2 conversion 'no'; C2 must use the same datum on which the BFE is based")
        else:
            emit('format', 'info', 'C2', 'C2 datum differs from B11 datum; the conversion source must be in the Section D comments (not checked)')
    for k, name, lat in [('a5_lat', 'latitude', True), ('a5_lon', 'longitude', False)]:
        kind, digits = coordinate(c[k], lat)
        if kind == 'DD' and digits < 6:
            emit('format', 'warning', 'A5', f"A5 {name} '{c[k]}' has {digits} decimal places; enter decimal degrees to at least six decimal places")
        if kind == 'DMS' and digits < 2:
            emit('format', 'warning', 'A5', f"A5 {name} '{c[k]}' has {digits} decimal places in seconds; enter seconds to at least two decimal places")
    emit('format', 'info', 'Form', 'Form FF-206-FY-22-152 printed expiration date 06/30/2026 applies to the blank form only; a form print date after 06/30/2026 is not a defect in a completed certificate')
    for p in ('a8', 'a9'):
        P = p.upper()
        values = [c[p + s] for s in ('b_two_walls', 'c_count', 'd_sq_in', 'e_sq_ft', 'f_sq_ft')]
        b, count, d, e, f = values
        if c[p + '_sqft'] == 'N/A':
            for letter, v in zip('bcdef', values):
                if v != 'N/A':
                    emit('openings', 'error', f'{P}.{letter}', f"{P}.{letter} must be 'N/A' when {P} area is 'N/A'")
            continue
        for letter, v in zip('bcde', values):
            if v == 'N/A':
                emit('openings', 'error', f'{P}.{letter}', f"{P}.{letter} is required when {P} area is present")
        if b != 'N/A' and count != 'N/A' and b == 'yes' and Decimal(count) < 2:
            emit('openings', 'error', f'{P}.c', f'{P}.c must be at least 2 when openings are on two walls (derived, not a FEMA rule)')
        if 'N/A' in (count, d, e):
            continue
        n, dv, ev = Decimal(count), Decimal(d), Decimal(e)
        if n > 0 and dv == 0 and ev == 0:
            emit('openings', 'warning', f'{P}.c', f'{P} has openings but no opening area')
        elif n == 0 and (dv > 0 or ev > 0):
            emit('openings', 'error', f'{P}.c', f'{P}.c is 0 but opening area is positive ({P}.d={d}, {P}.e={e})')
        if dv > 0 and ev > 0:
            if f == 'N/A':
                emit('openings', 'error', f'{P}.f', f'{P}.f is required when both opening areas are positive')
            else:
                with localcontext() as ctx:
                    ctx.prec = max(28, len(d) + len(e) + 2)
                    total = dv + ev
                if Decimal(f) != total:
                    emit('openings', 'error', f'{P}.f', f"{P}.f is '{f}' but expected {P}.d + {P}.e = {total} sq ft (non-engineered sq in count 1:1 with rated sq ft per Technical Bulletin 1)")
        elif n == 0 and dv == 0 and ev == 0:
            if f == 'N/A' or Decimal(f) == 0:
                emit('openings', 'info', f'{P}.f', f"{P}.f: the form's two rules disagree when there are no openings")
            else:
                emit('openings', 'error', f'{P}.f', f'{P}.f must be zero or N/A when there are no openings')
        elif f != 'N/A':
            emit('openings', 'error', f'{P}.f', f"{P}.f must be 'N/A' unless both opening areas are positive")
    diag, zone = c['a7_diagram'], c['b8_zone']
    eligible = zone in ('AO', 'AR/AO') or (zone == 'A' and c['b9_bfe'] == 'N/A')
    section_c_required = not (c['e_present'] and eligible)
    if section_c_required and diag not in ('1A', '1B') and c['c2_b'] == 'N/A':
        emit('diagram', 'error', 'C2.b', f"C2.b is 'N/A' for Building Diagram {diag}; C2.b is required for diagrams 2A through 9")
    elif diag in ('1A', '1B') and c['c2_b'] != 'N/A':
        emit('diagram', 'warning', 'C2.b', f'C2.b is not normally applicable to Building Diagram {diag}')
    if section_c_required and diag in ('5', '6') and zone.startswith('V') and c['b13_seaward_limwa'] == 'yes' and c['c2_c'] == 'N/A':
        emit('diagram', 'error', 'C2.c', f"C2.c is 'N/A' for Building Diagram {diag} in coastal zone {zone} seaward of LiMWA; C2.c is required")
    for k, allowed, item in [('h1_a', {'1A', '1B', '3', '5', '6', '7', '8', '9'}, 'H1.a'), ('h1_b', {'2A', '2B', '4', '6', '7', '8', '9'}, 'H1.b')]:
        if c[k] != 'N/A' and diag not in allowed:
            emit('diagram', 'warning', item, f'{item} is not applicable to Building Diagram {diag}')
    if c['e_present'] and not eligible:
        emit('diagram', 'warning', 'Section E', 'Section E is not eligible for this zone and BFE; complete Section C instead')
    elif not c['e_present'] and zone in ('AO', 'AR/AO'):
        emit('diagram', 'info', 'Section E', 'Section E is applicable to this zone')
    if c['c1_basis'] != 'finished construction':
        emit('diagram', 'info', 'C1', 'A post-construction certificate will be required')
    f, g, a, h = (c[k] for k in ('c2_f', 'c2_g', 'c2_a', 'h1_a'))
    if f != 'N/A' and g != 'N/A' and Decimal(g) < Decimal(f):
        emit('grade', 'error', 'C2.g', f'C2.g (HAG {g}) is below C2.f (LAG {f}) (derived, not a FEMA rule)')
    if 'N/A' not in (a, f, h):
        with localcontext() as ctx:
            ctx.prec = max(28, sum(len(x) for x in (a, f, h)) + 2)
            difference = Decimal(a) - Decimal(f)
            delta = abs(difference - Decimal(h))
        if delta > Decimal('0.15'):
            emit('grade', 'warning', 'H1.a', f'H1.a ({h}) differs from C2.a - C2.f ({difference}) by {delta} (> 0.15); Section C prevails for insurance and compliance when both are present (derived, not a FEMA rule)')
    for k, item in [('c2_e', 'C2.e'), ('c2_h', 'C2.h')]:
        if c[k] != 'N/A':
            emit('grade', 'info', item, f'{item} is present; review this elevation separately (derived, not a FEMA rule)')
    return result

def check_document(doc, file_label='<memory>'):
    if type(doc) is not dict or set(doc) != {'certificates'} or type(doc['certificates']) is not list:
        raise InputError('document must contain only a certificates list')
    for c in doc['certificates']:
        validate(c)
    return [finding for i, c in enumerate(doc['certificates']) for finding in check_certificate(c, file_label, i)]
