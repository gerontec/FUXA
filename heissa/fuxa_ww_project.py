#!/usr/bin/env python3
"""Generate a FUXA project that ports ww_hydraulik.php: WebAPI device polling ww_api.php,
one tag per value, and the hydraulic diagram as a FUXA view (values + temperature colours via ranges)."""
import json, math, os, sys

API = 'https://heissa.de/web1/ww_api.php'
DEV = 'd_ww_api'

FG, MUTED, STROKE = '#e5e7eb', '#9ca3af', '#cbd5e1'
HP, TANK, BOILER, ZEN, SOL, NOTE = '#16263a', '#3a2a1c', '#2a1a1c', '#15281a', '#3a3110', '#2a260e'

# colours like manufacturer schematics: supply (VL) red, return (RL) magenta, cold water green, DHW orange;
# the temperature (plant range 8..70 degC) sets the lightness: dark = cold, light = hot
T_MIN, T_MAX = 8, 70
HUE = {'vl': 0, 'rl': 300, 'dhw': 30, 'cold': 130}


def trgb(t, role='vl'):
    import colorsys
    f = min(max((t - T_MIN) / (T_MAX - T_MIN), 0.0), 1.0)
    return tuple(round(v * 255) for v in colorsys.hls_to_rgb(HUE[role] / 360, 0.32 + 0.43 * f, 1.0))


def hexc(c):
    return '#%02x%02x%02x' % c


def temp_ranges(kind, role='vl'):
    """1 K steps T_MIN..T_MAX; kind 'stroke' for pipes, 'fill' (darkened x0.38) for tanks."""
    out = []
    edges = [-50] + list(range(T_MIN, T_MAX + 1)) + [200]
    for lo, hi in zip(edges, edges[1:]):
        c = trgb(min(max(lo + 0.5, T_MIN), T_MAX), role)
        if kind == 'fill':
            c = tuple(round(v * 0.38) for v in c)
        out.append({'type': 2, 'min': lo, 'max': hi, 'color': hexc(c) if kind == 'fill' else '',
                    'stroke': hexc(c) if kind == 'stroke' else ''})
    return out


# ---- tags: one per ww_api.php value ------------------------------------------------------------
api = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else None
keys = list(api['values']) if api else []
tags = {}
for k in keys:
    v = api['values'][k]['value']
    typ = 'boolean' if isinstance(v, bool) else 'string' if isinstance(v, str) else 'number'
    tags['t_' + k] = {'id': 't_' + k, 'name': k, 'label': k, 'type': typ, 'address': f'values:{k}:value',
                      'description': api['values'][k]['description'], 'daq': {'enabled': False, 'interval': 60, 'changed': True}}
tags['t_timestamp'] = {'id': 't_timestamp', 'name': 'timestamp', 'label': 'timestamp', 'type': 'string', 'address': 'timestamp',
                       'daq': {'enabled': False, 'interval': 60, 'changed': True}}

# Dyness battery: second WebAPI device on dyness_api.php, tag ids t_dy_<key>
DY_API, DY_DEV = 'https://heissa.de/web1/dyness_api.php', 'd_dyness_api'
dy_api = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
dy_tags = {}
for k, e in (dy_api['values'].items() if dy_api else []):
    typ = 'boolean' if isinstance(e['value'], bool) else 'string' if isinstance(e['value'], str) else 'number'
    dy_tags['t_dy_' + k] = {'id': 't_dy_' + k, 'name': 'dy_' + k, 'label': k, 'type': typ, 'address': f'values:{k}:value',
                            'description': e['description'], 'daq': {'enabled': False, 'interval': 600, 'changed': True}}
dy_tags['t_dy_timestamp'] = {'id': 't_dy_timestamp', 'name': 'dy_timestamp', 'label': 'timestamp', 'type': 'string',
                             'address': 'timestamp', 'daq': {'enabled': False, 'interval': 600, 'changed': True}}

# Sofar HYD 20KTL-3PH (customer Bob): third WebAPI device on sofar_api.php, tag ids t_sf_<key>
SF_API, SF_DEV = 'https://heissa.de/web1/sofar_api.php', 'd_sofar_api'
sf_api = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None
sf_tags = {}
for k, e in (sf_api['values'].items() if sf_api else []):
    sf_tags['t_sf_' + k] = {'id': 't_sf_' + k, 'name': 'sf_' + k, 'label': k, 'type': 'number', 'address': f'values:{k}:value',
                            'description': e['description'], 'daq': {'enabled': False, 'interval': 300, 'changed': True}}

# ---- SVG ----------------------------------------------------------------------------------------
svg, svg_top, items = [], [], {}
IMG = 'https://heissa.de/web1/fuxa_img/'
SHIFT_X, SHIFT_Y = -20, -60
SCALE = 2  # whole drawing (canvas, shift group, image widgets) scaled by this factor
n = [0]
CUR_DEV = [DEV]  # device of the view being drawn

# labels are written in German and translated here; FUXA_LANG=de keeps the German original
LANG = os.environ.get('FUXA_LANG', 'en')
EN = {
    'WW-Hydraulik live (FUXA)': 'Heatpump hydraulics', 'WW-Hydraulik': 'DHW Hydraulics', 'Stand': 'as of',
    'WP 22kW R290': 'HP 22kW R290', 'außen': 'outdoor', 'Verdampfer + Lüfter': 'Evaporator + fan',
    'Platten-WT': 'Plate HX', 'Kondensator': 'Condenser', 'Verdichter': 'Compressor', 'Heißgas': 'Hot gas',
    'Modus': 'Mode', 'Kältemittel R290 (Propan)': 'Refrigerant R290 (propane)',
    'Heizung 6 h (Grafana) ▸': 'Heating 6 h (Grafana) ▸', 'JAZ': 'SPF', 'Puffer': 'Buffer', 'WP-Fühler': 'HP sensor',
    'WW-Boiler': 'DHW boiler', 'Puffer-Wendel': 'Buffer coil', 'Solar-Wendel': 'Solar coil', 'Wendel oben': 'Upper coil', 'Wendel unten': 'Lower coil',
    'Heizstab 3×1,5 kW': 'Immersion heater 3×1.5 kW', 'Bimetall-Thermostat': 'bimetal thermostat', 'Schaltungen / 24 h': 'switch-ons / 24 h',
    'Solarthermie abgebaut 12/2026 · untere Wendel in Reihe': 'Solar thermal removed 12/2026 · lower coil in series', 'WW-Zapfung': 'DHW tap',
    'Kaltwasser': 'Cold water', 'WW gezapft': 'DHW tapped', 'WW-Pumpe': 'DHW pump', 'HK-Pumpe': 'Heating pump', 'Zenner-VL': 'Zenner flow',
    'Kessel': 'Vessel', 'VL nach Wendel': 'Flow after coil', 'Heizkreise': 'Heating circuits',
    '3 Wohnungen': '3 apartments', 'Batterie (Dyness) ▸': 'Battery (Dyness) ▸', 'Energieklasse C': 'EU energy class C', 'Höhe 1988 mm': 'height 1988 mm', '856 L · Verlust 128 W': '856 L · loss 128 W', 'Zenner gesamt': 'Zenner total', 'VL': 'Sup', 'RL': 'Ret', 'Zenner-RL': 'Zenner return',
    'Solarthermie': 'Solar thermal', 'WarmWasser Anteil': 'DHW share', '· Heizkreise': '· circuits',
    'WW = Zenner gesamt × (VL − Kessel) / (VL − RL) · Puffer = WW + HK':
        'DHW = total × (flow − vessel) / (flow − return) · buffer = DHW + HC',
    'Flow Ø 30 Tage': 'Flow Ø 30 days',
    'Dyness OpenAPI, alle 10 min': 'Dyness OpenAPI, every 10 min',
    '◂ Wärmepumpe': '◂ Heat pump', 'Victron (Venus) ▸': 'Victron (Venus) ▸', 'STACK100 · 13 Module': 'STACK100 · 13 modules', 'Ladezustand': 'State of charge',
    'von': 'of', 'Leistung': 'Power', '+ laden · − entladen': '+ charging · − discharging', 'Spannung': 'Voltage',
    'Strom': 'Current', 'Temperatur': 'Temperature', 'Ladegrenze': 'Charge limit', 'Entladegrenze': 'Discharge limit',
    'Zellen': 'Cells', 'Zelle max': 'Cell max', 'Zelle min': 'Cell min', 'Spreizung': 'Spread', 'Temp max': 'Temp max',
    'Zustand': 'Health', 'Zwangsladung': 'Force charge', 'h bis leer': 'h to empty', 'Zyklen': 'Cycles', 'Module': 'Modules', '× 16 Zellen': '× 16 cells',
    'Verlauf (dyness.php) ▸': 'History (dyness.php) ▸', 'Kunde Bob, Bobingen · LFP-Stapel': 'Customer Bob, Bobingen · LFP stack',
    'Hybrid-WR 3~ 20 kW': 'Hybrid inverter 3~ 20 kW', 'Netz': 'Grid', 'Verbrauch': 'Load', 'heute': 'today', 'Bezug heute': 'Import today',
    'Einspeisung heute': 'Export today', 'Haus': 'House', 'Akku heute': 'Battery today', 'kWh geladen': 'kWh charged',
    'kWh entladen': 'kWh discharged', 'Batteriespeicher Dyness': 'Dyness battery · Sofar inverter', '% vom Gesamt': '% of total', '°C (SPS)': '°C (PLC)',
}


def T(s):
    return EN.get(s, s) if LANG == 'en' else s


def nid(p='svg_'):
    n[0] += 1
    return f'{p}{n[0]:04d}'


def text(x, y, s, size=15, weight='normal', anchor='start', fill=FG):
    svg.append(f'<text id="{nid()}" x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
               f'font-family="sans-serif" fill="{fill}" stroke-width="0" xml:space="preserve">{T(s)}</text>')


def value(x, y, key, unit='', digits=1, size=17, weight='bold', anchor='start', fill=FG):
    gid, tid = nid('VAL_'), nid('VAL_')
    svg.append(f'<g id="{gid}" type="svg-ext-value" fill="{fill}" font-size="{size}" font-family="sans-serif" text-anchor="{anchor}" stroke-width="0">'
               f'<text id="{tid}" x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" font-family="sans-serif" '
               f'fill="{fill}" stroke-width="0" xml:space="preserve">–</text></g>')
    items[gid] = {'id': gid, 'type': 'svg-ext-value', 'name': key, 'label': 'Value',
                  'property': {'variableId': 't_' + key, 'variableSrc': CUR_DEV[0], 'events': [], 'actions': [],
                               'ranges': [{'type': 1, 'text': T(unit), 'fractionDigits': digits}]}}


def shape(tag, attrs, key=None, ranges=None, extra=None):
    sid = nid()
    a = ' '.join(f'{k}="{v}"' for k, v in attrs.items())
    svg.append(f'<{tag} id="{sid}" {a}/>')
    if key:
        items[sid] = {'id': sid, 'type': f'svg-ext-shapes-{tag}', 'name': key, 'label': 'Shapes',
                      'property': {'variableId': 't_' + key, 'variableSrc': CUR_DEV[0], 'events': [], 'actions': [], 'ranges': ranges}}
    return sid


def pipe(d, key=None, width=6, color=MUTED, arrow=True, role='vl'):
    attrs = {'d': d, 'fill': 'none', 'stroke': color, 'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}
    if arrow:
        attrs['marker-end'] = 'url(#arr)'
    shape('path', attrs, key, temp_ranges('stroke', role) if key else None)


def box(x, y, w, h, fill, rx=14):
    shape('rect', {'x': x, 'y': y, 'width': w, 'height': h, 'rx': rx, 'fill': fill, 'stroke': STROKE, 'stroke-width': 1.2})


def coil(xc, y0, y1, hw, turns):
    p = []
    for i in range(241):
        f = i / 240
        p.append(f'{round(xc + hw * math.sin(f * turns * 2 * math.pi), 1)},{round(y0 + (y1 - y0) * f, 1)}')
    return 'M' + ' L'.join(p)


def pump(xc, yc, key, direction, r=13):
    """Circulation pump symbol: circle green while key is 1 (running), triangle points in flow direction."""
    shape('circle', {'cx': xc, 'cy': yc, 'r': r, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.5}, key,
          [{'type': 2, 'min': 0, 'max': 0, 'color': '#0f1c2b', 'stroke': ''}, {'type': 2, 'min': 1, 'max': 1, 'color': '#22a35a', 'stroke': ''}])
    a = r * 0.6
    tri = {'up': f'M{xc},{yc - a} L{xc - a},{yc + a * 0.7} L{xc + a},{yc + a * 0.7} Z',
           'down': f'M{xc},{yc + a} L{xc - a},{yc - a * 0.7} L{xc + a},{yc - a * 0.7} Z'}[direction]
    shape('path', {'d': tri, 'fill': STROKE, 'stroke': 'none'})


def image(x, y, w, h, base_url, key, states):
    """FUXA image widget; states = [(min, max, url)] as loadImage actions. Unmatched values show base_url
    (needs the loadImage fallback of gerontec/FUXA feature/load-image-default). Placed outside the shift group."""
    gid, did = nid('OXC_'), nid('OXC_')
    x, y, w, h = (x + SHIFT_X) * SCALE, (y + SHIFT_Y) * SCALE, w * SCALE, h * SCALE
    svg_top.append(f'<g id="{gid}" type="svg-ext-own_ctrl-image" style="pointer-events:none" stroke-width="0">'
                   f'<rect x="{x}" y="{y}" width="{w}" height="{h}" stroke-width="0" fill="none" id="{nid()}"/>'
                   f'<foreignObject x="{x}" y="{y}" width="{w}" height="{h}" id="H-{did}">'
                   f'<div xmlns="http://www.w3.org/1999/xhtml" id="D-{did}" style="width:100%;height:100%;"></div></foreignObject></g>')
    items[gid] = {'id': gid, 'type': 'svg-ext-own_ctrl-image', 'name': key, 'label': 'HtmlImage',
                  'property': {'address': base_url, 'variableId': '', 'events': [],
                               'actions': [{'variableId': 't_' + key, 'type': 'loadImage', 'range': {'min': lo, 'max': hi},
                                            'options': {'url': url}} for lo, hi, url in states]}}


def tank(xc, ytop, ybot, rx, ry, fill, key, role='vl'):
    """cylinder: body + top ellipse coloured by key, static bottom arc"""
    tr = temp_ranges('fill', role)
    shape('rect', {'x': xc - rx, 'y': ytop, 'width': 2 * rx, 'height': ybot - ytop, 'fill': fill, 'stroke': STROKE, 'stroke-width': 1.2}, key, tr)
    shape('ellipse', {'cx': xc, 'cy': ytop, 'rx': rx, 'ry': ry, 'fill': fill, 'stroke': STROKE, 'stroke-width': 1.2}, key, tr)
    shape('path', {'d': f'M{xc - rx},{ybot} a{rx},{ry} 0 0 0 {2 * rx},0', 'fill': fill, 'stroke': STROKE, 'stroke-width': 1.2})


# header line (replaces the HTML header of ww_hydraulik.php)
text(30, 86, 'WW-Hydraulik live (FUXA)', 17, 'bold')
text(260, 86, 'Stand', 13, fill=MUTED)
value(300, 86, 'timestamp', '', None, 13, 'normal', fill=MUTED)

# heat pump: full-height box with the main parts of the R290 monobloc (refrigerant circuit, heating mode)
box(30, 100, 210, 635, HP)
text(118, 128, 'WP 22kW R290', 16, 'bold', 'middle')
image(196, 104, 36, 36, IMG + 'hp_normal.svg', 'defrost_active', [(1, 1, IMG + 'hp_defrost.svg')])
text(130, 152, 'außen', 13, anchor='end', fill=MUTED)
value(136, 152, 'outdoor_temp', '°C', 1, 13, 'normal', fill=MUTED)


def refrig(d, color, arrow=False):
    """refrigerant line: coloured while the compressor runs, grey when off"""
    attrs = {'d': d, 'fill': 'none', 'stroke': MUTED, 'stroke-width': 3, 'stroke-linejoin': 'round'}
    if arrow:
        attrs['marker-end'] = 'url(#arr)'
    shape('path', attrs, 'compressor_freq', [{'type': 2, 'min': -1, 'max': 0.5, 'color': '', 'stroke': MUTED},
                                             {'type': 2, 'min': 0.5, 'max': 500, 'color': '', 'stroke': color}])


HOTGAS, LIQUID, SUCTION = '#ef4444', '#f59e0b', '#38bdf8'
# evaporator (finned coil) with fan
shape('rect', {'x': 50, 'y': 168, 'width': 170, 'height': 76, 'rx': 4, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.2})
shape('path', {'d': ' '.join(f'M{x},172 L{x},240' for x in range(58, 220, 8)), 'stroke': '#3b5068', 'stroke-width': 1.5, 'fill': 'none'})
shape('circle', {'cx': 135, 'cy': 206, 'r': 30, 'fill': '#16263a', 'stroke': STROKE, 'stroke-width': 1.2})
shape('path', {'d': ''.join(f'M135,206 Q{round(135 + 26 * math.cos(a + 0.6), 1)},{round(206 + 26 * math.sin(a + 0.6), 1)} '
                            f'{round(135 + 26 * math.cos(a), 1)},{round(206 + 26 * math.sin(a), 1)} Z '
                            for a in (0, 2.094, 4.189)), 'fill': MUTED, 'stroke': 'none'})
shape('circle', {'cx': 135, 'cy': 206, 'r': 4, 'fill': STROKE})
text(165, 262, 'Verdampfer + Lüfter', 12, anchor='middle', fill=MUTED)

# 4-way valve (reverses the circuit for defrost)
shape('rect', {'x': 80, 'y': 290, 'width': 40, 'height': 26, 'rx': 3, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.2})
text(100, 307, '4WV', 11, 'bold', 'middle')

# plate heat exchanger = condenser
shape('rect', {'x': 155, 'y': 295, 'width': 45, 'height': 120, 'rx': 3, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.2})
shape('path', {'d': ' '.join(f'M159,{y} L196,{y}' for y in range(303, 410, 8)), 'stroke': '#3b5068', 'stroke-width': 1.5, 'fill': 'none'})
text(178, 433, 'Platten-WT', 11, anchor='middle', fill=MUTED)
text(178, 447, 'Kondensator', 11, anchor='middle', fill=MUTED)

# compressor
shape('circle', {'cx': 100, 'cy': 500, 'r': 30, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.5})
shape('path', {'d': 'M80,478 L120,490 L120,510 L80,522', 'fill': 'none', 'stroke': STROKE, 'stroke-width': 1.5})
text(100, 550, 'Verdichter', 13, anchor='middle', fill=MUTED)
value(100, 574, 'compressor_freq', 'Hz', None, anchor='middle')
value(100, 596, 'heat_pump_electric_power', 'kW el', 1, 15, 'normal', 'middle')

# expansion valve (bow tie)
shape('path', {'d': 'M37,418 L53,418 L37,442 L53,442 Z', 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.5})
text(58, 435, 'EEV', 12, fill=MUTED)

# refrigerant circuit: compressor -> 4WV -> condenser -> EEV -> evaporator -> 4WV -> compressor
refrig('M112,472 L112,316', HOTGAS)
refrig('M120,303 L155,303', HOTGAS, True)
refrig('M178,415 L178,422 L225,422 L225,612 L45,612 L45,442', LIQUID)
refrig('M45,418 L45,256 L60,256 L60,244', SUCTION, True)
refrig('M100,244 L100,290', SUCTION)
refrig('M88,316 L88,472', SUCTION, True)
text(178, 290, 'Heißgas', 11, anchor='middle', fill=MUTED)

# water side with internal circulation pump
pipe('M200,325 L240,325', 'heat_pump_outlet_temp', arrow=False)
pipe('M240,385 L200,385', 'heat_pump_inlet_temp', arrow=False, role='rl')
shape('circle', {'cx': 222, 'cy': 385, 'r': 9, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.5})
shape('path', {'d': 'M226,385 L219,380 L219,390 Z', 'fill': STROKE})

text(135, 648, 'Modus', 13, anchor='end', fill=MUTED)
value(141, 648, 'heat_pump_mode', '(3 = DHW)', None, 13, 'normal', fill=MUTED)
text(135, 670, 'Kältemittel R290 (Propan)', 13, anchor='middle', fill=MUTED)
text(100, 692, 'Flow set', 13, anchor='end', fill=MUTED)
value(105, 692, 'heat_pump_flow_set_pct', '% of 3800l/h', None, 13, 'normal', fill=MUTED)

# power supply: CEE 400 V 3~ socket (5 pins L1 L2 L3 N + PE at 6 o'clock)
shape('path', {'d': 'M296,160 L240,160', 'fill': 'none', 'stroke': '#78716c', 'stroke-width': 5, 'stroke-linecap': 'round'})
shape('rect', {'x': 296, 'y': 128, 'width': 64, 'height': 64, 'rx': 8, 'fill': '#7f1d1d', 'stroke': STROKE, 'stroke-width': 1.2})
shape('circle', {'cx': 328, 'cy': 160, 'r': 24, 'fill': '#dc2626', 'stroke': '#fca5a5', 'stroke-width': 1.2})
for i, a in enumerate((90, 162, 234, 306, 18)):
    r = 15
    shape('circle', {'cx': round(328 + r * math.cos(math.radians(a)), 1), 'cy': round(160 + r * math.sin(math.radians(a)), 1),
                     'r': 4.5 if i == 0 else 3.2, 'fill': '#1f0a0a'})
# small 6 h chart tile above the CEE socket: click opens the Grafana public dashboard (no login) as popup;
# Grafana has allow_embedding=false, so no FUXA iframe
GRAFANA_6H = ('https://heissa.de:2999/public-dashboards/da615a84e4af45caa6127c4fbec05824'
              '?from=now-6h&to=now&timezone=browser&refresh=1m&viewPanel=panel-1')
box(296, 92, 250, 30, '#111827', 6)
shape('path', {'d': 'M304,116 L316,110 L326,113 L338,102 L350,106 L362,98', 'fill': 'none', 'stroke': '#f87171', 'stroke-width': 1.5})
shape('path', {'d': 'M304,118 L318,116 L330,117 L342,112 L354,114 L362,111', 'fill': 'none', 'stroke': '#60a5fa', 'stroke-width': 1.5})
text(372, 112, 'Heizung 6 h (Grafana) ▸', 13, 'bold')
sid = shape('rect', {'x': 296, 'y': 92, 'width': 250, 'height': 30, 'rx': 6, 'fill': '#ffffff', 'fill-opacity': 0.001, 'stroke': 'none'})
items[sid] = {'id': sid, 'type': 'svg-ext-shapes-rect', 'name': 'grafana_6h', 'label': 'Shapes',
              'property': {'variableId': '', 'events': [{'type': 'click', 'action': 'oncard', 'actparam': GRAFANA_6H,
                                                         'actoptions': {'width': 900, 'height': 520, 'newTab': False}}],
                           'actions': [], 'ranges': []}}


def click_tile(x, y, w, h, name, event):
    """transparent rect on top of a drawn tile that carries a FUXA click event"""
    sid = shape('rect', {'x': x, 'y': y, 'width': w, 'height': h, 'rx': 6, 'fill': '#ffffff', 'fill-opacity': 0.001, 'stroke': 'none'})
    items[sid] = {'id': sid, 'type': 'svg-ext-shapes-rect', 'name': name, 'label': 'Shapes',
                  'property': {'variableId': '', 'events': [dict(type='click', **event)], 'actions': [], 'ranges': []}}


box(600, 64, 180, 28, '#0f2a1c', 6)
text(690, 83, 'Batterie (Dyness) ▸', 13, 'bold', 'middle', '#4ade80')
click_tile(600, 64, 180, 28, 'nav_dyness', {'action': 'onOpenTab', 'actparam': 'https://fuxadyness.heissa.de/', 'actoptions': {'newTab': False}})
# backlink to venus.heissa.de (its heat pump tile links here)
box(800, 64, 180, 28, '#1e1b3a', 6)
text(890, 83, 'Victron (Venus) ▸', 13, 'bold', 'middle', '#c4b5fd')
click_tile(800, 64, 180, 28, 'nav_venus', {'action': 'onOpenTab', 'actparam': 'https://venus.heissa.de/', 'actoptions': {'newTab': False}})
text(372, 154, 'CEE 400 V', 14, 'bold')
text(372, 172, '3~ L1 L2 L3 N PE', 11, fill=MUTED)

# Modbus RTU: RS485 A/B from the heat pump (slave 1) and the SDM72D (slave 7) to the Raspi kellertreppe
BUS_A, BUS_B = '#fde047', '#93c5fd'
shape('rect', {'x': 212, 'y': 700, 'width': 26, 'height': 22, 'rx': 2, 'fill': '#0f1c2b', 'stroke': STROKE, 'stroke-width': 1.2})
text(208, 712, 'ID 1', 11, anchor='end', fill=MUTED)
text(222, 709, 'A', 8, 'bold', 'middle', BUS_A)
text(230, 719, 'B', 8, 'bold', 'middle', BUS_B)
shape('path', {'d': 'M238,706 L262,706 M250,706 L250,572 L262,572', 'fill': 'none', 'stroke': BUS_A, 'stroke-width': 2})
shape('path', {'d': 'M238,714 L262,714 M254,714 L254,582 L262,582', 'fill': 'none', 'stroke': BUS_B, 'stroke-width': 2})
shape('circle', {'cx': 250, 'cy': 706, 'r': 2.5, 'fill': BUS_A})
shape('circle', {'cx': 254, 'cy': 714, 'r': 2.5, 'fill': BUS_B})
text(322, 548, 'RS485 Modbus RTU', 11, anchor='middle', fill=MUTED)
box(262, 558, 120, 58, '#1c1c2a', 6)
text(322, 575, 'SDM72D', 13, 'bold', 'middle')
text(322, 591, 'ID 7', 11, anchor='middle', fill=MUTED)
text(318, 609, 'JAZ', 12, anchor='end', fill=MUTED)
value(324, 609, 'jaz', '', 2, 13)
box(262, 626, 120, 98, '#1c1c2a', 6)
text(322, 645, 'Raspi', 14, 'bold', 'middle')
text(322, 661, 'kellertreppe', 12, anchor='middle', fill=MUTED)
text(322, 678, '192.168.178.218', 12, anchor='middle')
text(322, 696, 'ttyUSB33 (Prolific)', 11, anchor='middle', fill=MUTED)
text(322, 712, 'Poll 60 s → wagodb', 11, anchor='middle', fill=MUTED)

# buffer
tank(395, 240, 510, 75, 18, TANK, 'buffer_tank_temp')
text(395, 350, 'Puffer', 16, 'bold', 'middle')
value(395, 380, 'buffer_tank_temp', '°C', 1, anchor='middle')
text(395, 404, 'WP-Fühler', 13, anchor='middle', fill=MUTED)
text(395, 426, '856 L · Verlust 128 W', 12, anchor='middle', fill=MUTED)
text(395, 442, 'Energieklasse C', 12, anchor='middle', fill=MUTED)
text(395, 458, 'Höhe 1988 mm', 12, anchor='middle', fill=MUTED)
text(395, 472, 'SUNEX', 13, 'bold', 'middle', fill=MUTED)
text(395, 490, 'FISH S4 1000U', 13, anchor='middle', fill=MUTED)

# HP loop
pipe('M240,325 L320,325', 'heat_pump_outlet_temp')
pipe('M320,385 L240,385', 'heat_pump_inlet_temp', role='rl')
value(280, 312, 'heat_pump_outlet_temp', '°C', 1, 15, 'normal', 'middle')
value(280, 410, 'heat_pump_inlet_temp', '°C', 1, 15, 'normal', 'middle')

# DHW boiler with coils
tank(720, 190, 650, 100, 20, BOILER, 'dhw_temp', 'dhw')
text(852, 215, 'WW-Boiler', 16, 'bold')
text(852, 238, '269 L', 15, 'bold')
# since 12/2026 (solar thermal removed): lower coil S1 in series behind the upper coil S2, heat pump/buffer only
shape('path', {'d': coil(720, 245, 445, 70, 6), 'fill': 'none', 'stroke': MUTED, 'stroke-width': 4}, 'buffer_tank_temp', temp_ranges('stroke'))
pipe('M720,445 L838,445 L838,575 L720,575', 'coil_outlet_temp', 4)  # series link outside the boiler, like the real connections
shape('path', {'d': coil(720, 575, 625, 55, 2), 'fill': 'none', 'stroke': MUTED, 'stroke-width': 4}, 'coil_outlet_temp', temp_ranges('stroke'))
text(708, 480, 'Wendel oben', 13, anchor='end', fill=MUTED)
text(720, 648, 'Wendel unten', 13, anchor='middle', fill=MUTED)
# immersion heater between the coils (since 2026-12-06, 3 x 1500 W star, own bimetal thermostat; see rep_heizstab.py)
shape('rect', {'x': 600, 'y': 496, 'width': 22, 'height': 28, 'rx': 3, 'fill': '#3a3a3a', 'stroke': STROKE, 'stroke-width': 1.2})
shape('path', {'d': 'M622,503 L774,503 A7,7 0 0 1 774,517 L622,517', 'fill': 'none', 'stroke': '#d0603a', 'stroke-width': 4, 'stroke-linecap': 'round'})
shape('path', {'d': 'M622,510 L766,510', 'fill': 'none', 'stroke': '#d0603a', 'stroke-width': 2})
# electric energy of the last 24 h (ww_api.php heater_energy_24h = element on-hours x 1.5 kW)
value(596, 548, 'heater_energy_24h', 'kWh / 24 h', 1, 15, 'bold', 'end')
value(596, 568, 'heater_switch_on_24h', 'Schaltungen / 24 h', None, 13, 'normal', 'end', fill=MUTED)
text(630, 540, 'Heizstab 3×1,5 kW', 12, fill=MUTED)
text(630, 555, 'Bimetall-Thermostat', 11, fill=MUTED)

# tap and cold water
pipe('M785,175 L785,95', 'dhw_temp', 5, role='dhw')
text(795, 110, 'WW-Zapfung', 13, fill=MUTED)
pipe('M560,700 L640,700 L640,662', None, 9, MUTED, False)
pipe('M560,700 L640,700 L640,655', None, 5, hexc(trgb(40, 'cold')))
text(552, 722, '~8 °C', 13, anchor='end', fill=MUTED)
text(552, 704, 'Kaltwasser', 13, anchor='end', fill=MUTED)

# sensors on boiler
shape('line', {'x1': 820, 'y1': 265, 'x2': 845, 'y2': 265, 'stroke': STROKE})
text(852, 260, 'WW gezapft')
value(852, 284, 'dhw_temp', '°C', 1)
value(852, 304, 'dhw_temp_rate', 'K/h (30 min)', 1, 13, 'normal', fill=MUTED)

# primary series loop
pipe('M470,290 L560,290 L560,130 L720,130 L720,245', 'zenner_supply_temp')
shape('circle', {'cx': 640, 'cy': 130, 'r': 7, 'fill': ZEN, 'stroke': STROKE})
text(634, 114, 'Zenner-VL', anchor='end')
pump(560, 210, 'dhw_pump_on', 'up')
text(540, 215, 'WW-Pumpe', 13, anchor='end', fill=MUTED)
value(640, 114, 'zenner_supply_temp', '°C · DN25', None, 15, 'normal')
pipe('M720,625 L960,625 L960,460 L1240,460 L1240,335 L1290,335', 'heating_supply_temp')
shape('rect', {'x': 845, 'y': 597, 'width': 60, 'height': 56, 'rx': 6, 'fill': BOILER, 'stroke': STROKE, 'stroke-width': 1.2},
      'coil_outlet_temp', temp_ranges('fill'))
shape('line', {'x1': 875, 'y1': 597, 'x2': 875, 'y2': 580, 'stroke': STROKE})
shape('circle', {'cx': 875, 'cy': 580, 'r': 4, 'fill': STROKE})
text(875, 548, 'Kessel', anchor='middle')
value(875, 572, 'coil_outlet_temp', '°C', 1, anchor='middle')
shape('circle', {'cx': 985, 'cy': 460, 'r': 7, 'fill': ZEN, 'stroke': STROKE})
text(915, 444, 'VL nach Wendel')
value(1033, 444, 'heating_supply_temp', '°C (SPS)', 1, 15, 'normal')

# heating circuits
box(1290, 275, 180, 120, ZEN)
text(1380, 325, 'Heizkreise', 16, 'bold', 'middle')
text(1380, 350, '3 Wohnungen', anchor='middle')
pipe('M1380,395 L1380,735 L395,735 L395,530', 'zenner_return_temp', role='rl')

# Zenner meter in the return
box(1290, 425, 180, 120, ZEN)
text(1380, 450, 'Zenner gesamt', 16, 'bold', 'middle')
text(1318, 474, 'VL', anchor='end')
value(1323, 474, 'zenner_supply_temp', '°C', None, 15, 'normal')
text(1398, 474, 'RL', anchor='end')
value(1403, 474, 'zenner_return_temp', '°C', None, 15, 'normal')
value(1380, 498, 'zenner_flow', 'l/min', 1, 15, 'normal', 'middle')
value(1380, 528, 'zenner_power', 'kW', 1, anchor='middle')
text(890, 725, 'RL' if LANG == 'de' else 'Return', anchor='end')
value(896, 725, 'zenner_return_temp', '°C (Zenner)', None, 15, 'normal')
shape('circle', {'cx': 1380, 'cy': 600, 'r': 7, 'fill': ZEN, 'stroke': STROKE})
text(1394, 605, 'Zenner-RL', 13, fill=MUTED)
pump(1380, 410, 'heating_pump_on', 'down')
text(1360, 415, 'HK-Pumpe', 13, anchor='end', fill=MUTED)

# solar thermal removed 12/2026
text(1000, 680, 'Solarthermie abgebaut 12/2026 · untere Wendel in Reihe', 13, fill=MUTED)

# result box
box(1000, 70, 470, 150, NOTE, 10)
text(1015, 98, 'WarmWasser Anteil', 16, 'bold')
value(1015, 130, 'power_dhw', 'kW', 1, 26)
value(1130, 130, 'power_dhw_share', '% vom Gesamt', None, 20, 'normal')
text(1015, 155, 'Zenner gesamt')
value(1124, 155, 'power_total', 'kW', 1, 15, 'normal')
text(1205, 155, '· Heizkreise')
value(1290, 155, 'power_heating', 'kW (Ø 10 min)', 1, 15, 'normal')
text(1015, 177, 'WW = Zenner gesamt × (VL − Kessel) / (VL − RL) · Puffer = WW + HK', 13, fill=MUTED)
text(1015, 199, 'Flow Ø 30 Tage', 13, fill=MUTED)
value(1112, 199, 'zenner_flow_avg30d', 'l/min', 1, 13, 'normal', fill=MUTED)

W, H = 1460 * SCALE, 690 * SCALE


def make_view(vid, name):
    """wrap the collected svg/svg_top/items into a FUXA view and start a new drawing"""
    svgcontent = (f'<svg width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg" xmlns:svg="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
                  '<defs><marker id="arr" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse">'
                  '<path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker></defs>'
                  f'<g><title>Layer 1</title><g id="svg_shift" transform="scale({SCALE}) translate({SHIFT_X},{SHIFT_Y})">' + ''.join(svg) + '</g>' + ''.join(svg_top) + '</g></svg>')
    v = {'id': vid, 'name': name, 'profile': {'width': W, 'height': H, 'bkcolor': '#000000ff', 'margin': 0},
         'items': dict(items), 'variables': {}, 'svgcontent': svgcontent, 'type': 'svg'}
    svg.clear(); svg_top.clear(); items.clear()
    return v


view = make_view('v_ww_hydraulik', T('WW-Hydraulik'))

# ---- Dyness battery view -----------------------------------------------------------------------
CUR_DEV[0] = DY_DEV
DY_IMG = '/_images/dyness/stack100-13s.png'  # uploaded via POST /api/upload (destination images/dyness), 268x751 px
GREEN, ORANGE = '#22c55e', '#f59e0b'
text(30, 86, 'Batteriespeicher Dyness', 17, 'bold')
text(380, 86, 'Stand', 13, fill=MUTED)
value(425, 86, 'dy_timestamp', '', None, 13, 'normal', fill=MUTED)
text(640, 86, 'Dyness OpenAPI, alle 10 min', 13, fill=MUTED)
box(1290, 64, 180, 28, '#16263a', 6)
text(1380, 83, '◂ Wärmepumpe', 13, 'bold', 'middle', '#93c5fd')
click_tile(1290, 64, 180, 28, 'nav_ww', {'action': 'onOpenTab', 'actparam': 'https://fuxa.heissa.de/', 'actoptions': {'newTab': False}})

# tower picture
svg.append(f'<image id="{nid()}" x="60" y="105" width="215" height="602" href="{DY_IMG}" xlink:href="{DY_IMG}" preserveAspectRatio="xMidYMid meet"/>')
text(167, 728, 'STACK100 · 13 Module', 13, anchor='middle', fill=MUTED)

# SOC gauge: 10 segments, segment i lights up from SOC >= 10*i + 5
text(330, 120, 'SOC', 14, 'bold', 'middle')
for i in range(10):
    y = 620 - i * 50
    col = GREEN if i >= 2 else ORANGE
    shape('rect', {'x': 300, 'y': y, 'width': 60, 'height': 42, 'rx': 4, 'fill': '#1f2937', 'stroke': STROKE, 'stroke-width': 1},
          'dy_soc', [{'type': 2, 'min': -1, 'max': 10 * i + 5, 'color': '#1f2937', 'stroke': ''},
                     {'type': 2, 'min': 10 * i + 5, 'max': 101, 'color': col, 'stroke': ''}])
value(330, 698, 'dy_soc', '%', None, 22, anchor='middle')

# main values
box(410, 120, 330, 250, '#0f2a1c', 10)
text(430, 150, 'Ladezustand', 15, fill=MUTED)
value(430, 200, 'dy_soc', '%', None, 44)
# SOC extremes of the last 24 h with the time first reached (YYYYMMDD-hh:mm from dyness_api.php)
text(600, 150, '24 h', 13, fill=MUTED)
for i, (lab, key) in enumerate([('max', 'soc_max_24h'), ('min', 'soc_min_24h')]):
    text(600, 175 + i * 44, lab, 13, fill=MUTED)
    value(640, 175 + i * 44, 'dy_' + key, '%', None, 15)
    value(600, 194 + i * 44, 'dy_' + key + '_time', '', None, 13, 'normal', fill=MUTED)
value(430, 240, 'dy_remaining_kwh', 'kWh', 1, 20, 'normal')
text(430, 264, 'von', 15, fill=MUTED)
value(462, 264, 'dy_rated_kwh', 'kWh', 2, 15, 'normal', fill=MUTED)
text(430, 290, 'Leistung', 15, fill=MUTED)
shape('circle', {'cx': 440, 'cy': 330, 'r': 9, 'fill': MUTED}, 'dy_battery_power_kw',
      [{'type': 2, 'min': -1000, 'max': -0.05, 'color': ORANGE, 'stroke': ''}, {'type': 2, 'min': -0.05, 'max': 0.05, 'color': MUTED, 'stroke': ''},
       {'type': 2, 'min': 0.05, 'max': 1000, 'color': GREEN, 'stroke': ''}])
value(460, 338, 'dy_battery_power_kw', 'kW', 2, 26)
value(620, 338, 'dy_battery_status', '', None, 16, 'normal', fill=MUTED)
text(430, 360, '+ laden · − entladen', 12, fill=MUTED)

# electrical / cells
box(770, 120, 330, 250, '#16263a', 10)
text(790, 150, 'Pack', 15, 'bold')
for i, (lab, key, unit, dig) in enumerate([('Spannung', 'dy_battery_voltage', 'V', 1), ('Strom', 'dy_battery_current', 'A', 2),
                                           ('Temperatur', 'dy_battery_temp', '°C', 1), ('Ladegrenze', 'dy_charge_limit_a', 'A', 0),
                                           ('Entladegrenze', 'dy_discharge_limit_a', 'A', 0)]):
    text(790, 185 + i * 36, lab, 15, fill=MUTED)
    value(940, 185 + i * 36, key, unit, dig, 17)

box(1130, 120, 330, 250, '#16263a', 10)
text(1150, 150, 'Zellen', 15, 'bold')
for i, (lab, key, unit, dig) in enumerate([('Zelle max', 'dy_cell_max_v', 'V', 3), ('Zelle min', 'dy_cell_min_v', 'V', 3),
                                           ('Spreizung', 'dy_cell_diff_mv', 'mV', 0), ('Temp max', 'dy_cell_max_temp', '°C', 1),
                                           ('Temp min', 'dy_cell_min_temp', '°C', 1)]):
    text(1150, 185 + i * 36, lab, 15, fill=MUTED)
    value(1290, 185 + i * 36, key, unit, dig, 17)

# health + history (right column)
box(1130, 400, 330, 50, '#111827', 8)
text(1295, 431, 'Verlauf (dyness.php) ▸', 15, 'bold', 'middle')
click_tile(1130, 400, 330, 50, 'dyness_history',
           {'action': 'oncard', 'actparam': 'https://heissa.de/web1/dyness.php', 'actoptions': {'width': 1100, 'height': 700, 'newTab': False}})
box(1130, 470, 330, 175, '#1c1c2a', 10)
text(1150, 500, 'Zustand', 15, 'bold')
for i, (lab, key, unit) in enumerate([('SOH', 'dy_soh', '%'), ('Zyklen', 'dy_cycle_count', ''), ('Module', 'dy_box_count', '× 16 Zellen')]):
    text(1150, 530 + i * 26, lab, 15, fill=MUTED)
    value(1260, 530 + i * 26, key, unit, None, 17)
# last force charge (TOU): charging at the SOC floor while drawing > 0.9 kW from the grid (detected in dyness_api.php); dot orange while active
text(1150, 608, 'Zwangsladung', 15, fill=MUTED)
value(1260, 608, 'dy_last_force_charge_time', '', None, 15)
shape('circle', {'cx': 1440, 'cy': 603, 'r': 7, 'fill': MUTED}, 'dy_force_charge_active',
      [{'type': 2, 'min': 0, 'max': 0, 'color': MUTED, 'stroke': ''}, {'type': 2, 'min': 1, 'max': 1, 'color': ORANGE, 'stroke': ''}])
# standby self discharge of the BMS and hours until empty without PV/charging (deep discharge risk); dot red < 48 h, orange < 96 h
text(1150, 634, 'Standby', 15, fill=MUTED)
value(1260, 634, 'dy_standby_drain_w', 'W', None, 15)
value(1310, 634, 'dy_standby_hours_to_empty', 'h bis leer', None, 15)
shape('circle', {'cx': 1440, 'cy': 629, 'r': 7, 'fill': MUTED}, 'dy_standby_hours_to_empty',
      [{'type': 2, 'min': 0, 'max': 48, 'color': '#ef4444', 'stroke': ''}, {'type': 2, 'min': 48, 'max': 96, 'color': ORANGE, 'stroke': ''},
       {'type': 2, 'min': 96, 'max': 100000, 'color': GREEN, 'stroke': ''}])
text(1130, 662, 'Kunde Bob, Bobingen · LFP-Stapel', 13, fill=MUTED)
text(1130, 684, 'API: heissa.de/web1/dyness_api.php', 13, fill=MUTED)
text(1130, 706, '+ heissa.de/web1/sofar_api.php', 13, fill=MUTED)

# Sofar HYD 20KTL-3PH hybrid inverter (drawn): white housing, dark display panel, heat sink fins
INV_X, INV_Y = 450, 410
shape('rect', {'x': INV_X, 'y': INV_Y, 'width': 170, 'height': 270, 'rx': 12, 'fill': '#e5e7eb', 'stroke': STROKE, 'stroke-width': 1.5})
shape('rect', {'x': INV_X + 14, 'y': INV_Y + 18, 'width': 142, 'height': 110, 'rx': 6, 'fill': '#1f2937'})
text(INV_X + 85, INV_Y + 46, 'SOFAR', 18, 'bold', 'middle', '#ffffff')
shape('rect', {'x': INV_X + 30, 'y': INV_Y + 58, 'width': 110, 'height': 52, 'rx': 3, 'fill': '#0b3b4a', 'stroke': '#38bdf8', 'stroke-width': 1})
CUR_DEV[0] = SF_DEV
value(INV_X + 85, INV_Y + 92, 'sf_output_power', 'kW AC', 2, 16, 'bold', 'middle', '#7dd3fc')
CUR_DEV[0] = DY_DEV
for j, c in enumerate(('#22c55e', '#f59e0b', '#ef4444')):
    shape('circle', {'cx': INV_X + 60 + j * 25, 'cy': INV_Y + 150, 'r': 4, 'fill': c})
shape('path', {'d': ' '.join(f'M{x},{INV_Y + 185} L{x},{INV_Y + 255}' for x in range(INV_X + 20, INV_X + 155, 10)),
               'stroke': '#9ca3af', 'stroke-width': 3, 'fill': 'none'})
text(INV_X + 85, INV_Y + 300, 'Sofar HYD 20KTL-3PH', 14, 'bold', 'middle')
text(INV_X + 85, INV_Y + 318, 'Hybrid-WR 3~ 20 kW', 12, anchor='middle', fill=MUTED)

# DC link battery <-> inverter, coloured by direction (orange = discharging, green = charging)
shape('path', {'d': f'M275,690 L284,690 L284,742 L405,742 L405,{INV_Y + 220} L{INV_X},{INV_Y + 220}', 'fill': 'none', 'stroke': MUTED, 'stroke-width': 5,
               'stroke-linejoin': 'round'}, 'dy_battery_power_kw',
      [{'type': 2, 'min': -1000, 'max': -0.05, 'color': '', 'stroke': ORANGE}, {'type': 2, 'min': -0.05, 'max': 0.05, 'color': '', 'stroke': MUTED},
       {'type': 2, 'min': 0.05, 'max': 1000, 'color': '', 'stroke': GREEN}])
value(412, 660, 'dy_battery_voltage', 'V DC', 0, 12, 'normal', 'start', MUTED)

# PV, grid, load on the right of the inverter (live kW where the inverter reports it, else today's energy)
CUR_DEV[0] = SF_DEV
PV_C, GRID_C, LOAD_C = '#facc15', '#a78bfa', '#38bdf8'
for (y, title, col, rows, live) in [
        (410, 'PV', PV_C, [('PV1', 'sf_pv1_power', 'kW', 2), ('PV2', 'sf_pv2_power', 'kW', 2), ('heute', 'sf_pv_today', 'kWh', 1)], 'sf_pv_power'),
        (510, 'Netz', GRID_C, [('Bezug heute', 'sf_grid_purchase_today', 'kWh', 1), ('Einspeisung heute', 'sf_grid_feed_in_today', 'kWh', 1)], None),
        (610, 'Verbrauch', LOAD_C, [('Haus', 'sf_load_power', 'kW', 2), ('heute', 'sf_load_today', 'kWh', 1)], 'sf_load_power')]:
    line = {'d': f'M{INV_X + 170},{y + 40} L720,{y + 40}', 'fill': 'none', 'stroke': MUTED, 'stroke-width': 4}
    if live:
        shape('path', line, live, [{'type': 2, 'min': -1, 'max': 0.05, 'color': '', 'stroke': MUTED},
                                   {'type': 2, 'min': 0.05, 'max': 1000, 'color': '', 'stroke': col}])
    else:
        shape('path', dict(line, stroke=col))
    box(720, y, 370, 85, '#111827', 8)
    text(738, y + 26, title, 15, 'bold', fill=col)
    for i, (lab, key, unit, dig) in enumerate(rows):
        text(738 + (i % 2) * 185, y + 52 + (i // 2) * 24, lab, 13, fill=MUTED)
        value(738 + (i % 2) * 185 + (75 if len(lab) < 6 else 120), y + 52 + (i // 2) * 24, key, unit, dig, 14)
CUR_DEV[0] = DY_DEV
text(738, 718, 'Akku heute', 13, fill=MUTED)
CUR_DEV[0] = SF_DEV
value(830, 718, 'sf_battery_charge_today', 'kWh geladen', 1, 13, 'normal')
value(990, 718, 'sf_battery_discharge_today', 'kWh entladen', 1, 13, 'normal')
CUR_DEV[0] = DY_DEV

dy_view = make_view('v_dyness', T('Batteriespeicher Dyness'))

PROJECT = os.environ.get('FUXA_PROJECT', 'ww')
if PROJECT == 'dyness':
    views, title = [dy_view], T('Batteriespeicher Dyness')
    devices = {DY_DEV: {'id': DY_DEV, 'name': 'dyness_api', 'type': 'WebAPI', 'enabled': True, 'polling': 60000,
                        'property': {'address': DY_API, 'method': 'GET', 'format': 'JSON'}, 'tags': dy_tags},
               SF_DEV: {'id': SF_DEV, 'name': 'sofar_api', 'type': 'WebAPI', 'enabled': True, 'polling': 60000,
                        'property': {'address': SF_API, 'method': 'GET', 'format': 'JSON'}, 'tags': sf_tags}}
else:
    views, title = [view], T('WW-Hydraulik')
    devices = {DEV: {'id': DEV, 'name': 'ww_api', 'type': 'WebAPI', 'enabled': True, 'polling': 60000,
                     'property': {'address': API, 'method': 'GET', 'format': 'JSON'}, 'tags': tags}}
project = {
    'version': '1.01', 'name': title,
    'server': {'id': '0', 'name': 'FUXA Server', 'type': 'FuxaServer', 'property': {}},
    'devices': devices,
    'hmi': {'views': views, 'layout': {'start': views[0]['id'], 'navigation': {'mode': 'void', 'type': 'inline', 'items': []},
                                        'header': {'title': title, 'bkcolor': '#000000', 'fontcolor': FG}, 'showdev': False,
                                        'zoom': 'autoresize', 'inputdialog': 'false', 'hidenavigation': True}},
    'charts': [], 'alarms': [], 'notifications': [], 'scripts': [], 'reports': [], 'texts': [], 'plugin': [],
}
json.dump(project, sys.stdout, ensure_ascii=False)
