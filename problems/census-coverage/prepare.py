"""Transcription of the INE regional table, 2024 column only. Rebuild the checkable input."""

import json
from pathlib import Path

regions = {
    "Arica y Parinacota": 244569, "Tarapacá": 369806, "Antofagasta": 635416,
    "Atacama": 299180, "Coquimbo": 832864, "Valparaíso": 1896053,
    "Metropolitana de Santiago": 7400741, "O'Higgins": 987228, "Maule": 1123008,
    "Ñuble": 512289, "Biobío": 1613059, "La Araucanía": 1010423, "Los Ríos": 398230,
    "Los Lagos": 890284, "Aysén": 100745, "Magallanes": 166537,
}
total = 18480432
if len(regions) != 16 or sum(regions.values()) != total:
    raise ValueError("The regional transcription does not reconcile to the INE total")

predicate = """islist(answer['rank']) and len(answer['rank']) == len(data['n'])
and len(data['names']) == len(data['n']) and all(v > 0 for v in data['n'])
and sum(data['n']) == data['total']
and all(isint(i) and 0 <= i < len(data['n']) for i in answer['rank'])
and all(answer['rank'][i] != answer['rank'][j] for i in range(len(data['n'])) for j in range(i))
and all(data['n'][answer['rank'][j-1]] >= data['n'][answer['rank'][j]] for j in range(1,len(data['n'])))
and islist(answer['counts']) and len(answer['counts']) == len(data['targets'])
and all(isint(k) and 1 <= k <= len(data['n']) for k in answer['counts'])
and all(100*sum(data['n'][answer['rank'][j]] for j in range(answer['counts'][i]-1))
    < data['targets'][i]*data['total']
    <= 100*sum(data['n'][answer['rank'][j]] for j in range(answer['counts'][i]))
    for i in range(len(data['targets'])))
and answer['qualifying_pairs'] == sum(1 for i in range(len(data['n'])) for j in range(i)
    if 2*(data['n'][i]+data['n'][j]) >= data['total'])
and answer['margin'] == data['n'][answer['rank'][0]]+data['n'][answer['rank'][1]]-data['total']//2"""
problem = {
    "problem": "Which whole regions together account for at least half of Chile's 2024 census count?",
    "success": "Determine the minimum number of distinct regions at each target, count all pairs reaching half and give the leading pair's margin above half in persons.",
    "data": {"names": list(regions), "n": list(regions.values()), "total": total, "targets": [50,60,70,80,90,95,99]},
    "contract": {"kind": "python", "format": "Descending zero-based rank, minimum counts, qualifying_pairs and margin.",
                 "predicate": predicate}}
print(json.dumps(problem, ensure_ascii=False, indent=2))
