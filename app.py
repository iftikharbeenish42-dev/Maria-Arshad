from flask import Flask, render_template, request, jsonify
from itertools import combinations

app = Flask(__name__)

MASTER_ALLOY_LIBRARY = {
    "Al-50Si": {"Al": 50.0, "Si": 50.0},
    "Al-75Mg25": {"Al": 75.0, "Mg": 25.0},
    "Al-90Sr10": {"Al": 90.0, "Sr": 10.0},
    "Al-95Ti5": {"Al": 95.0, "Ti": 5.0},
    "Al-90Cu10": {"Al": 90.0, "Cu": 10.0},
    "Cu-50Zn": {"Cu": 50.0, "Zn": 50.0},
    "Cu-90Sn10": {"Cu": 90.0, "Sn": 10.0},
}
TOL = 1e-8

def parse_composition(text):
    result = {}
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError("Use Element=percentage, for example Si=7, Mg=0.4")
        element, value = item.split("=", 1)
        element = element.strip()
        if not element:
            raise ValueError("An element name cannot be blank.")
        percentage = float(value.strip())
        if not 0 < percentage < 100:
            raise ValueError("Each alloying-element percentage must be above 0 and below 100.")
        if element in result:
            raise ValueError("Element entered more than once: " + element)
        result[element] = percentage
    if not result:
        raise ValueError("Enter at least one alloying element.")
    if sum(result.values()) >= 100:
        raise ValueError("The total alloying-element percentage must be below 100%.")
    return result

def parse_master_alloy_line(line):
    if ":" not in line:
        raise ValueError("Use: Name: Element=%, Element=%")
    name, values = line.split(":", 1)
    composition = {}
    for item in values.split(","):
        item = item.strip()
        if "=" not in item:
            raise ValueError("Use Element=percentage in each master-alloy composition.")
        element, value = item.split("=", 1)
        element = element.strip()
        percentage = float(value.strip())
        if not element or not 0 <= percentage <= 100:
            raise ValueError("Invalid element or percentage in master alloy.")
        if element in composition:
            raise ValueError("Duplicate element in master alloy: " + element)
        composition[element] = percentage
    if not name.strip() or not composition:
        raise ValueError("Master alloy name and composition are required.")
    if abs(sum(composition.values()) - 100.0) > 1e-6:
        raise ValueError(f"Master alloy '{name.strip()}' must total exactly 100%.")
    return name.strip(), composition

def solve_linear_system(matrix, rhs):
    n = len(rhs)
    a = [list(map(float, matrix[i])) + [float(rhs[i])] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(a[row][col]))
        if abs(a[pivot][col]) < TOL:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        divisor = a[col][col]
        for j in range(col, n + 1):
            a[col][j] /= divisor
        for row in range(n):
            if row == col:
                continue
            factor = a[row][col]
            for j in range(col, n + 1):
                a[row][j] -= factor * a[col][j]
    return [a[i][n] for i in range(n)]

def calculate_balance(base_element, purity, target, selected_alloys, batch_g):
    elements = list(target)
    required_variables = len(elements) + 1
    if len(selected_alloys) < len(elements):
        raise ValueError(
            f"For {len(elements)} alloying elements, enter at least "
            f"{len(elements)} suitable master alloys."
        )
    best = None
    for chosen in combinations(selected_alloys, len(elements)):
        materials = [("Base " + base_element, {base_element: purity})] + list(chosen)
        matrix = [[1.0] * required_variables]
        rhs = [batch_g]
        for element in elements:
            matrix.append([comp.get(element, 0.0) / 100.0 for _, comp in materials])
            rhs.append(batch_g * target[element] / 100.0)
        masses = solve_linear_system(matrix, rhs)
        if masses is None or any(x < -1e-6 for x in masses):
            continue
        masses = [max(0.0, x) for x in masses]
        if any(abs(sum(matrix[r][c] * masses[c] for c in range(required_variables)) - rhs[r]) > 1e-5
               for r in range(required_variables)):
            continue
        master_total = sum(masses[1:])
        if best is None or master_total < best[0]:
            best = (master_total, materials, masses)
    if best is None:
        raise ValueError(
            "No feasible material balance was found. Check the master-alloy "
            "compositions and whether they contain the required elements."
        )
    _, materials, masses = best
    base_charge = masses[0]
    impurity_mass = base_charge * (100.0 - purity) / 100.0
    base_element_mass = base_charge * purity / 100.0
    element_masses = {
        element: sum(masses[i] * materials[i][1].get(element, 0.0) / 100.0
                     for i in range(len(materials)))
        for element in elements
    }
    master_base_contribution = sum(
        masses[i] * materials[i][1].get(base_element, 0.0) / 100.0
        for i in range(1, len(materials))
    )
    final_base_element_mass = base_element_mass + master_base_contribution
    actual = {e: mass / batch_g * 100.0 for e, mass in element_masses.items()}
    actual[base_element] = final_base_element_mass / batch_g * 100.0
    actual["Unspecified impurities"] = impurity_mass / batch_g * 100.0
    return materials, masses, element_masses, actual, impurity_mass

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/api/suggestions")
def suggestions():
    base = request.args.get("base", "").strip()
    target_text = request.args.get("elements", "").strip()
    try:
        target = parse_composition(target_text)
    except Exception as exc:
        return jsonify({"suggestions": [], "note": str(exc)})
    found = []
    for name, comp in MASTER_ALLOY_LIBRARY.items():
        covered = [e for e in target if comp.get(e, 0) > 0]
        if base in comp and covered:
            found.append({
                "name": name,
                "composition": ", ".join(f"{e}={v:g}" for e, v in comp.items()),
                "covers": ", ".join(covered)
            })
    return jsonify({"suggestions": found,
                    "note": "Examples only. Confirm the actual master-alloy certificate/composition."})

@app.post("/api/calculate")
def calculate():
    data = request.get_json(silent=True) or {}
    try:
        base = str(data.get("base", "")).strip()
        if not base:
            raise ValueError("Base metal is required.")
        purity = float(data.get("purity", 0))
        if not 0 < purity <= 100:
            raise ValueError("Base-metal purity must be above 0 and no more than 100%.")
        mode = data.get("mode", "melt")
        if mode == "casting":
            casting_g = float(data.get("casting_weight", 0))
            yield_pct = float(data.get("yield_pct", 0))
            if casting_g <= 0 or not 0 < yield_pct <= 100:
                raise ValueError("Casting weight must be positive and yield must be between 0 and 100%.")
            batch_g = casting_g / (yield_pct / 100.0)
            weight_note = f"Casting target {casting_g:.3f} g at {yield_pct:.3f}% yield"
        else:
            batch_g = float(data.get("batch_g", 0))
            if batch_g <= 0:
                raise ValueError("Melt charge weight must be greater than zero.")
            weight_note = "Melt charge weight"
        target = parse_composition(str(data.get("target", "")))
        raw_alloys = str(data.get("alloys", "")).strip()
        selected = [parse_master_alloy_line(line.strip())
                    for line in raw_alloys.splitlines() if line.strip()]
        if not selected:
            raise ValueError("Enter at least one master alloy.")
        materials, masses, element_masses, actual, impurity_mass = calculate_balance(
            base, purity, target, selected, batch_g
        )
        charge = [
            {"material": material[0], "mass_g": mass, "mass_kg": mass / 1000.0}
            for material, mass in zip(materials, masses)
        ]
        return jsonify({
            "success": True,
            "weight_note": weight_note,
            "batch_g": batch_g,
            "batch_kg": batch_g / 1000.0,
            "charge": charge,
            "total_g": sum(masses),
            "element_masses": [{"element": e, "target_pct": target[e], "mass_g": element_masses[e]}
                               for e in target],
            "actual": [{"element": e, "percentage": p} for e, p in actual.items()],
            "impurity_mass": impurity_mass,
            "purity": purity
        })
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return jsonify({"success": False, "error": str(exc)}), 400

if __name__ == "__main__":
    app.run(debug=True)
