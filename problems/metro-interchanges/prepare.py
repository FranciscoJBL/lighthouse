"""Red Movilidad Metro station directory, matched on shared names across two lines."""
import json

lines = ["1", "2", "3", "4", "4A", "5", "6"]
stations = {
    "San Pablo": ["1", "5"], "Los Héroes": ["1", "2"], "Universidad de Chile": ["1", "3"],
    "Baquedano": ["1", "5"], "Los Leones": ["1", "6"], "Tobalaba": ["1", "4"],
    "Puente Cal y Canto": ["2", "3"], "Santa Ana": ["2", "5"], "Franklin": ["2", "6"],
    "La Cisterna": ["2", "4A"], "Plaza de Armas": ["3", "5"], "Irarrázaval": ["3", "5"],
    "Ñuñoa": ["3", "6"], "Plaza Egaña": ["3", "4"], "Vicuña Mackenna": ["4", "4A"],
    "Vicente Valdés": ["4", "5"], "Ñuble": ["5", "6"],
}
edges = [[lines.index(label) for label in pair] for pair in stations.values()]
data = {"lines": lines, "stations": list(stations), "edges": edges, "requirements": [1, 2]}
predicate = """len(data['edges']) == len(data['stations'])
and all(len(edge) == 2 and 0 <= edge[0] < edge[1] < len(data['lines']) for edge in data['edges'])
and islist(answer) and len(answer) == len(data['requirements'])
and all(islist(row) and all(isint(i) and 0 <= i < len(data['edges']) for i in row)
        and all(row[k-1] < row[k] for k in range(1,len(row))) for row in answer)
and all(len(answer[j]) == (data['requirements'][j]*len(data['lines'])+1)//2
        and all(sum(1 for i in answer[j] if data['edges'][i][0] == line or data['edges'][i][1] == line)
            >= data['requirements'][j] for line in range(len(data['lines'])))
        for j in range(len(data['requirements'])))"""
print(json.dumps({"problem": "How many Santiago Metro interchanges suffice to cover every line once or twice?",
    "success": "Give a minimum set of distinct two-line transfer stations for each target. Each station counts once for each of its two lines.",
    "data": data, "contract": {"kind":"python","format":"Two increasing lists of zero-based station IDs. A feasible set must attain the incidence lower bound.",
                              "predicate":predicate}},ensure_ascii=False,indent=2))
