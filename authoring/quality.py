"""Pose and frame checks for externally textured rigs. No automatic file writes."""

from dataclasses import dataclass, replace
from math import dist, isfinite

from .inspect_pose import inspect
from .project import _area, _edges


@dataclass(frozen=True)
class Clearance:
    # Two mesh points that must not cross along the supplied screen normal.
    first: tuple[str, int]
    second: tuple[str, int]
    normal: tuple[float, float]
    minimum: float

    def __post_init__(self):
        if abs(dist((0,0), self.normal)-1)>1e-6 or not all(map(isfinite,(*self.normal,self.minimum))):
            raise ValueError("Expected a unit contact normal and a finite gap")


def audit(renderer, model, views, *, contacts=(), pins=(), max_area=4., max_stretch=2.5,
          reference=None, unchanged=(), repeat=None, intentional_axes=(), **limits):
    """Return the usual inspection frames including distortion, clearance and ink diagnostics."""
    if not (1<max_area<1e6 and 1<max_stretch<1e6):
        raise ValueError("Invalid expansion limit")
    frames = inspect(renderer,model,views,**limits)
    encoded = model.encode()
    width,height = model.canvas
    if unchanged and (reference is None or len(reference)!=4*width*height):
        raise ValueError("Expected a reference RGBA image")
    for frame in frames:
        points = {part["id"]:part["vertices"] for part in frame.info["parts"]}
        seen = frame.drawn()
        # Compare expansion to the authored pose, e.g. an intentionally opening lip seam.
        # Flip, shrink and gap checks above still use the unmodified rest mesh.
        baseline = {}
        if intentional_axes:
            target = {k:frame.info["parameters"][k] for k in intentional_axes}
            info,_ = renderer.preview_many(encoded,target)
            baseline = {part["id"]:part["vertices"] for part in info["parts"]}
        def vertex(key):
            return points[key[0]][key[1]]
        for pair in contacts:
            a,b = vertex(pair.first),vertex(pair.second)
            gap = sum((y-x)*n for x,y,n in zip(a,b,pair.normal,strict=True))
            if {pair.first[0],pair.second[0]}<=seen and gap<pair.minimum:
                frame.report("contact",pair.first[0],a,gap,pair.minimum,peer=pair.second)
        for key,target,radius in pins:
            position = vertex(key)
            error = dist(position,target)
            if key[0] in seen and error>radius:
                frame.report("drift",key[0],position,error,radius)
        for part in model.parts:
            if part.id not in seen:
                continue
            for index,tri in enumerate(part.triangles):
                rest = [baseline.get(part.id,part.vertices)[i][:2] for i in tri]
                moved = [points[part.id][i] for i in tri]
                area = _area(_edges(rest))
                if not area:
                    continue
                ratio = _area(_edges(moved))/area
                if ratio>max_area:
                    frame.report("expansion",part.id,moved[0],ratio,max_area,triangle=index)
                for i in range(3):
                    length = dist(rest[i],rest[i-1])
                    if length>1e-4 and dist(moved[i],moved[i-1])>length*max_stretch:
                        frame.report("stretch",part.id,moved[i],dist(moved[i],moved[i-1])/length,
                                     max_stretch,triangle=index)
                        break
        for x,y,tolerance in unchanged:
            if not (0<=x<width and 0<=y<height):
                raise ValueError("Invalid protected pixel")
            i = (y*width+x)*4
            delta = max(abs(frame.rgba[j]-reference[j]) for j in range(i,i+4))
            if delta>tolerance:
                frame.report("ink","canvas",[x,y],delta,tolerance)
    if repeat is not None:
        if not 1<=repeat<=len(frames)//2:
            raise ValueError("Expected at least two complete periods")
        if all(a.rgba==b.rgba for a,b in zip(frames,frames[repeat:])):
            frames[-1].report("repeat","canvas",None,repeat,0)
    return frames


def polish(renderer, model, views, controls, *, gains=(.85,.6,.35), **limits):
    """Attenuate only approved axes on failing samples and replay all neighboring poses."""
    controls = tuple(controls)
    views = list(views)
    defaults = {a[0]:a[2] for a in [model.parameter,*model.axes]}
    if not set(controls)<=defaults.keys():
        raise ValueError("Unknown repair axis")
    original = audit(renderer,model,views,**limits)
    best, chosen = original,views
    trials = []
    for gain in gains:
        if not 0<gain<1:
            raise ValueError("Expected a nonzero reduction")
        if not any(f.issues for f in best):
            break
        candidate = []
        for v,frame in zip(views,original):
            values = dict(v.values)
            if frame.issues:
                for axis in controls:
                    if axis in values:
                        values[axis] = defaults[axis]+(values[axis]-defaults[axis])*gain
            candidate.append(replace(v,values=values))
        tested = audit(renderer,model,candidate,**limits)
        def faults(frame):
            return {(issue["code"],issue["part"]) for issue in frame.issues}
        accept = (all(faults(b)<=faults(a) and (a.issues or (a.rgba==b.rgba and a.info==b.info))
                      for a,b in zip(best,tested))
                  and sum(len(f.issues) for f in tested)<sum(len(f.issues) for f in best))
        trials.append((gain,accept))
        if accept:
            chosen,best = candidate,tested
    return chosen,original,best,trials
