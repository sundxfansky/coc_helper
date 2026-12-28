"""Resolve OpenLayout references against offline Home Village snapshots only."""

import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit

from localization import MessageError, tr
from public_layouts import VILLAGES

ARCHIVE = VILLAGES.parents[1] / 'extracts/derived/layout-resolution-catalog/layouts'
TYPES = json.loads(Path(__file__).with_name('preview-types.json').read_bytes())
IDENTIFIER = re.compile(r'TH([1-9]|1[0-9]):(HV|WB):[A-Za-z0-9_-]{32}')
MAX_BYTES = 2 * 1024 * 1024


def parse_link(value):
    invalid = MessageError('layout_link_invalid')
    if not isinstance(value, str) or len(value) > 2048:
        raise invalid
    text = value.strip().replace(r'clashofclans\://', 'clashofclans://', 1)
    if '#' in text or any(ord(c) <= 32 for c in text):
        raise invalid
    if text.startswith('TH'):
        identifier = unquote(text)
    else:
        try:
            if text.startswith('clashofclans://'):
                # This app scheme puts the parameters directly after ://, not in a host.
                query = text.removeprefix('clashofclans://').removeprefix('?')
            else:
                url = urlsplit(text)
                if (url.scheme != 'https' or url.netloc.lower() != 'link.clashofclans.com'
                        or not re.fullmatch(r'(?:/[a-zA-Z]{2}(?:-[a-zA-Z]{2})?)?/?', url.path)):
                    raise invalid
                query = url.query
            params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=16)
        except ValueError:
            raise invalid from None
        if params.get('action') != ['OpenLayout'] or len(params.get('id', [])) != 1:
            raise invalid
        identifier = params['id'][0]
    match = IDENTIFIER.fullmatch(identifier)
    if not match:
        raise invalid
    th = int(match[1])
    # Same file convention as serve.layout_metadata. The short hash is only an
    # index: always check the entire case-sensitive identifier in the record.
    digest = hashlib.sha256(identifier.encode('ascii')).hexdigest()[:16]
    return dict(layoutId=identifier, th=th, kind=match[2], key=f'th{th}-{digest}')


def checked_snapshot(reference, record):
    """Accept a saved resolver record or a compact {layoutId, objects} export."""
    invalid = MessageError('layout_snapshot_invalid')
    identifier, th = reference['layoutId'], reference['th']
    if not isinstance(record, dict):
        raise invalid
    if record.get('format') == 'json-clash-layout':
        if record.get('input', {}).get('normalized_identifier') != identifier:
            raise invalid
        record = record['source_resolution']
    if set(record) == {'objects', 'layoutId'}:
        if record['layoutId'] != identifier:
            raise invalid
        objects = record['objects']
        if not isinstance(objects, list) or not 1 <= len(objects) <= 44**2:
            raise invalid
        placements = []
        for point in objects:
            gid = point['global_id']
            spec = TYPES[str(gid)]
            table, kind = ('traps', 'trap') if spec['kind'] == 'trap' else ('buildings', 'building')
            if gid == 94_000_000:
                table, kind = 'hero_flags', 'village_object'
            placements.append(dict(kind=kind, data=dict(global_id=gid, table=table, name=spec['name']),
                                   x=point['x'], y=point['y'], level=None, orientation=None, state={}, wire_fields={}))
        record = dict(input=dict(action='OpenLayout', normalized_identifier=identifier),
                      resolution=dict(status='resolved'), provenance=dict(origin='local_coordinates'),
                      village=dict(village_type='home', town_hall_level=th,
                                   layout=dict(width=None, height=None, objects=placements)))
    village = record['village']
    layout = village['layout']
    objects = layout['objects']
    if (record['input']['normalized_identifier'] != identifier or record['input']['action'] != 'OpenLayout'
            or record['resolution']['status'] != 'resolved' or village['village_type'] != 'home'
            or type(village['town_hall_level']) is not int or village['town_hall_level'] != th
            or layout.get('town_hall_level', th) != th or not isinstance(objects, list)
            or not 1 <= len(objects) <= 44**2 or 'format' in record):
        raise invalid
    occupied = set()
    halls = 0
    for item in objects:
        data = item['data']
        gid, x, y = data['global_id'], item['x'], item['y']
        if (any(type(n) is not int for n in (gid, x, y)) or not isinstance(item.get('state', {}), dict)
                or not isinstance(item.get('wire_fields', {}), dict)):
            raise invalid
        spec = TYPES[str(gid)]
        table = 'traps' if spec['kind'] == 'trap' else 'buildings'
        if gid == 94_000_000:
            table = 'hero_flags'
        if not (gid == 94_000_000 and data['table'] == 'runtime_unmapped' and data['name'] is None):
            if data['table'] != table or data['name'] != spec['name']:
                raise invalid
        width, height = spec['width'], spec['height']
        if not (3 <= x <= 47 - width and 3 <= y <= 47 - height):
            raise invalid
        cells = {(x + i, y + j) for i in range(width) for j in range(height)}
        if occupied & cells:
            raise invalid
        occupied.update(cells)
        halls += spec['name'] == 'Town Hall'
    if halls != 1:
        raise invalid
    # Reject invalid Unicode / non-finite JSON numbers before echoing or caching an import.
    if len(json.dumps(record, allow_nan=False, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_BYTES:
        raise invalid
    return record


def resolve(request, archive=ARCHIVE):
    ref = parse_link(request.get('link') if isinstance(request, dict) else None)
    try:
        if 'snapshot' in request:
            record, source = request['snapshot'], 'file'
        else:
            filename = ref['key'] + '.json'
            for directory, source in ((VILLAGES, 'bundled'), (archive, 'archive')):
                path = directory / filename
                if path.is_file() and not path.is_symlink():
                    if path.stat().st_size > MAX_BYTES:
                        raise MessageError('layout_snapshot_invalid')
                    record = json.loads(path.read_bytes())
                    break
            else:
                return dict(ref, status='unresolved')
        return dict(ref, status='resolved', source=source, document=checked_snapshot(ref, record))
    except (KeyError, TypeError, AttributeError, ValueError, OSError, RecursionError):
        raise MessageError('layout_snapshot_invalid') from None


def respond(handler):
    if handler.headers.get_content_type() != 'application/json':
        return handler.json({'error': tr(handler.lang, 'json_expected')}, 415)
    try:
        length = int(handler.headers.get('Content-Length', '0'))
        if not 0 < length <= MAX_BYTES + 4096:
            raise MessageError('layout_snapshot_limit')
        result = resolve(json.loads(handler.rfile.read(length)))
    except MessageError as error:
        return handler.json({'error': error.localized(handler.lang)}, 400)
    except (ValueError, RecursionError):
        return handler.json({'error': tr(handler.lang, 'invalid_json')}, 400)
    if result['status'] == 'unresolved':
        return handler.json(dict(result, error=tr(handler.lang, 'layout_unresolved', th=result['th'], kind=result['kind'])), 404)
    return handler.json(result)
