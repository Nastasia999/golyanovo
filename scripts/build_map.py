"""Собирает автономную картографическую подложку из выгрузок OpenStreetMap."""

import json
import os
from pathlib import Path

import requests
from shapely import make_valid
from shapely.geometry import LineString, Polygon, box, mapping
from shapely.ops import polygonize, unary_union


ROOT = Path(__file__).resolve().parents[1]
VIEW = box(37.741, 55.799, 37.850, 55.860)
# Детальная подложка для застроенной части. Лесной край берётся также из
# административного контура и крупных площадных объектов OSM.
TILES = [
    (37.753, 55.800, 37.785, 55.827), (37.785, 55.800, 37.815, 55.827),
    (37.815, 55.800, 37.845, 55.827), (37.753, 55.827, 37.800, 55.850),
    (37.800, 55.827, 37.845, 55.851), (37.785, 55.851, 37.845, 55.860),
]
ROADS = {
    'motorway': 'artery', 'trunk': 'artery', 'primary': 'artery',
    'secondary': 'main', 'tertiary': 'main', 'residential': 'local',
    'unclassified': 'local', 'pedestrian': 'path', 'construction': 'path',
}
LABELS = {'Щёлковское шоссе', 'Амурская улица', 'Байкальская улица',
          'Уссурийская улица', 'Алтайская улица', 'Красноярская улица',
          'Курганская улица', 'Камчатская улица', 'Уральская улица',
          'Хабаровская улица', 'Сахалинская улица'}


def fetch(session, endpoint, filename, params=None):
    """Сохраняет исходник в системной временной папке и читает кэш при повторе."""
    cache = Path(os.environ.get('TEMP') or '/tmp') / 'golyanovo-osm'
    cache.mkdir(exist_ok=True)
    path = cache / filename
    if not path.exists():
        for attempt in range(3):
            try:
                response = session.get('https://api.openstreetmap.org/api/0.6/' + endpoint,
                                       params=params, timeout=60)
                response.raise_for_status()
                break
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
        response.json()
        path.write_bytes(response.content)
    print(filename, path.stat().st_size, flush=True)
    return json.loads(path.read_bytes())['elements']


def compact(geometry):
    """Возвращает только пригодные для отрисовки типы с округлением до 1 м."""
    if geometry.is_empty:
        return []
    if geometry.geom_type.startswith('Multi') or geometry.geom_type == 'GeometryCollection':
        return [part for item in geometry.geoms for part in compact(item)]
    if geometry.geom_type not in {'LineString', 'Polygon'}:
        return []
    item = mapping(geometry)

    def rounded(values):
        return [round(value, 6) if isinstance(value, float) else rounded(value)
                for value in values]

    return [[item['type'], rounded(item['coordinates'])]]


def main():
    """Выгружает границу, улицы, парки, водоёмы и здания в JS для file://."""
    with requests.Session() as session:
        session.trust_env = False
        session.headers['User-Agent'] = 'Golyanovo student cartography/1.0 (educational atlas)'
        border_elements = fetch(session, 'relation/1319142/full.json', 'boundary-1319142.json')
        elements = {}
        for index, tile in enumerate(TILES):
            batch = fetch(session, 'map.json', f'tile-{index}.json',
                          {'bbox': ','.join(map(str, tile))})
            elements.update({(item['type'], item['id']): item for item in batch})
    border_nodes = {item['id']: (item['lon'], item['lat']) for item in border_elements
                    if item['type'] == 'node'}
    border_ways = {item['id']: item['nodes'] for item in border_elements if item['type'] == 'way'}
    relation = next(item for item in border_elements
                    if item['type'] == 'relation' and item['id'] == 1319142)
    outer = [LineString([border_nodes[node] for node in border_ways[member['ref']]])
             for member in relation['members'] if member['role'] == 'outer']
    boundary = unary_union(list(polygonize(outer)))
    assert boundary.is_valid and not boundary.is_empty

    nodes = {item['id']: (item['lon'], item['lat']) for item in elements.values()
             if item['type'] == 'node'}
    layers = {key: [] for key in ('green', 'water', 'building', 'rail', 'path',
                                  'local', 'main', 'artery', 'sport')}
    named = {}
    addresses = []
    for item in elements.values():
        tags = item.get('tags', {})
        name = tags.get('name', '')
        if item['type'] == 'node':
            if name or tags.get('addr:housenumber'):
                addresses.append([name, tags.get('addr:street'), tags.get('addr:housenumber'),
                                  [item['lon'], item['lat']]])
            continue
        if item['type'] != 'way' or not tags:
            continue
        coords = [nodes.get(node) for node in item['nodes']]
        if len(coords) < 2 or None in coords:
            continue
        line = LineString(coords)
        is_ring = len(coords) > 3 and coords[0] == coords[-1]
        category = ROADS.get(tags.get('highway'))
        if not category and tags.get('railway') in {'rail', 'light_rail'}:
            category = 'rail'
        if not category and is_ring:
            if tags.get('natural') == 'water' or 'water' in tags:
                category = 'water'
            elif tags.get('natural') in {'wood', 'scrub'} or tags.get('landuse') in {'forest', 'grass'} or tags.get('leisure') in {'park', 'garden'}:
                category = 'green'
            elif tags.get('leisure') in {'pitch', 'track', 'sports_centre'}:
                category = 'sport'
            elif 'building' in tags:
                category = 'building'
        if name or tags.get('addr:housenumber'):
            center = line.centroid
            addresses.append([name, tags.get('addr:street'),
                              tags.get('addr:housenumber'), [center.x, center.y]])
        if name in LABELS and category:
            named.setdefault(name, []).extend(compact(line))
        if not category:
            continue
        geometry = line
        if category in {'water', 'green', 'building', 'sport'}:
            geometry = make_valid(Polygon(coords))
            if category == 'building' and geometry.area < 0.000000045:
                continue
        tolerance = 0.000025 if category == 'building' else 0.000017
        layers[category].extend(compact(geometry.intersection(VIEW).simplify(tolerance)))
    for item in elements.values():
        tags = item.get('tags', {})
        if item['type'] != 'relation' or tags.get('type') != 'multipolygon' or tags.get('natural') != 'water':
            continue
        rings = {'outer': [], 'inner': []}
        for member in item['members']:
            way = elements.get(('way', member['ref']))
            if not way or member['role'] not in rings:
                continue
            coords = [nodes.get(node) for node in way['nodes']]
            if len(coords) >= 2 and None not in coords:
                rings[member['role']].append(LineString(coords))
        area = unary_union(list(polygonize(rings['outer'])))
        holes = unary_union(list(polygonize(rings['inner'])))
        layers['water'].extend(compact(area.difference(holes).intersection(VIEW).simplify(0.000017)))
    data = {'boundary': compact(boundary.simplify(0.000035)), 'layers': layers, 'roads': named}
    encoded = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    (ROOT / 'assets' / 'map-data.js').write_text('window.mapData = ' + encoded + ';\n', encoding='utf-8')
    scratch = Path(os.environ.get('TEMP') or '/tmp') / 'golyanovo-osm' / 'landmarks.json'
    scratch.write_text(json.dumps(addresses, ensure_ascii=False), encoding='utf-8')
    print({name: len(items) for name, items in layers.items()})


if __name__ == '__main__':
    main()
