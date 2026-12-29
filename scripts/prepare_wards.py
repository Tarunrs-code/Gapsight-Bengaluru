"""Convert the DataMeet/KGIS BBMP ward file into the compact file the app loads.

Source: https://github.com/datameet/Municipal_Spatial_Data (Bangalore/BBMP.geojson, 243 wards).
Verify the licence and boundary date before any official use.
"""
import json, sys
from shapely.geometry import shape, mapping
from pyproj import Transformer
from shapely.ops import transform

src, dst = sys.argv[1], sys.argv[2]
fwd = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True).transform
out = []
for f in json.load(open(src))["features"]:
    p = f["properties"]
    g = shape(f["geometry"]).simplify(0.00015, preserve_topology=True)
    no = int(p["KGISWardNo"])
    c = g.representative_point()
    out.append({"type": "Feature",
        "properties": {"ward_id": "W%03d" % no, "ward_no": no, "ward_name": p["KGISWardName"].strip(),
                       "area_sq_km": round(transform(fwd, g).area / 1e6, 3),
                       "lat": round(c.y, 5), "lng": round(c.x, 5)},
        "geometry": json.loads(json.dumps(mapping(g), separators=(",", ":")))})
    # round coordinates
def rnd(o):
    return [rnd(x) for x in o] if isinstance(o, list) else round(o, 5)
for f in out: f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
out.sort(key=lambda f: f["properties"]["ward_no"])
json.dump({"type": "FeatureCollection", "features": out}, open(dst, "w"), separators=(",", ":"))
print(len(out), "wards written")
