import json
from shapely.geometry import Point, shape
from shapely.strtree import STRtree


class WardIndex:
    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            self.collection = json.load(f)
        self.ids = [f["properties"]["ward_id"] for f in self.collection["features"]]
        self.shapes = [shape(f["geometry"]) for f in self.collection["features"]]
        self.tree = STRtree(self.shapes)

    def locate(self, lat, lng):
        point = Point(lng, lat)
        for i in self.tree.query(point):
            if self.shapes[int(i)].covers(point):
                return self.ids[int(i)]
        return None
